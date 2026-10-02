# -*- coding: utf-8 -*-
"""GitHub 熱門專案排行

負責 GitHub Search API 的查詢組法、資料解析、篩選、排序、ETag 快取、描述中文翻譯與 HTML 產出。
被 fetch_news.py 呼叫，輸出兩個排行榜：AI 應用星數 Top N、近 N 天爆款 Top N。

描述翻譯：以 is_english() 判斷是否為英文描述（以英文為主者，含含英文的混合描述），
呼叫 google_translate() 翻成 zh-TW，譯文快取在 github_rank_cache.json 的 translations 欄位；
譯文空白的 repo 重用舊譯不重翻，翻譯失敗則退回只顯示原文描述。
"""
import sys
import os
import json
import re
import html
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import requests

TAIWAN_TZ = timezone(timedelta(hours=8))

GITHUB_SEARCH_URL = "https://api.github.com/search/repositories"
CACHE_FILE = "github_rank_cache.json"
MIN_STARS = 1000          # 成熟榜單星數門檻
MIN_STARS_RECENT = 50     # 爆款榜單星數門檻
TOPICS = ["ai", "llm", "agent"]
FETCH_PER_QUERY = 20
HOT_WINDOWS = [30, 60, 90]   # 爆款時間窗，由短到長
MAX_DAYS = HOT_WINDOWS[-1]
TOP_N = 5
DESC_LIMIT = 100
# 整個翻譯階段的時間預算（秒）。排程是每天 07:00 無人值守執行，
# 每次 google_translate 最多兩個 client 各 timeout=15 秒，兩榜最多 TOP_N*2=10 筆，
# Google 故障時最壞會多花約 300 秒；且失敗刻意不寫快取，等於每天重複付這個成本。
# 超過預算就放棄剩下的翻譯，卡片退回原文，頁面照常產出。
TRANSLATE_BUDGET = 90

# 清單／教學／資源整理型倉庫的排除關鍵字（不分大小寫，比對 full_name 與 description）
EXCLUDE_KEYWORDS = [
    "awesome", "roadmap", "tutorial", "course", "curriculum", "ebook", "book",
    "reading", "paper", "interview", "cheatsheet", "cheat-sheet", "learn",
    "guide", "notes", "slides",
]

UA = {"User-Agent": "daily-ai-news", "Accept": "application/vnd.github+json"}

# Google 翻譯端點專用標頭：dict-chrome-ex 模仿瀏覽器，必須送瀏覽器 UA，
# 不可沿用上面 GitHub API 導向的 UA（Accept: application/vnd.github+json
# 會讓 Google 回空或失敗，且失敗是靜默的，只會讓頁面顯示英文）。
TRANSLATE_UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
}


def clean_description(text, limit=DESC_LIMIT):
    """壓平空白並截斷描述。GitHub description 為純文字，不需去除 HTML 標籤。"""
    if not text:
        return ""
    text = re.sub(r"\s+", " ", str(text)).strip()
    if len(text) > limit:
        return text[:limit].rstrip() + "…"
    return text


def is_english(text, threshold=0.5):
    """判斷字串是否為英文。

    以 ASCII 字母數與 CJK 字母數的比例推斷，預設門檻 0.5。
    計算式：latin / (latin + cjk) > threshold。
    空字串與非字串回傳 False。
    """
    if not text:
        return False
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    total = latin + cjk
    if total == 0:
        return False
    return latin / total > threshold


def google_translate(text, src="en", dst="zh-TW"):
    """用 Google 免金鑰端點翻譯成繁體中文，失敗回傳原文字串。

    依序嘗試 dict-chrome-ex 與 gtx 兩個 client，例外或空回應都視為該 client
    失敗並續試下一個，兩個都失敗才回傳原文。
    """
    if not text:
        return ""
    url = "https://translate.googleapis.com/translate_a/single"
    for client in ("dict-chrome-ex", "gtx"):
        params = {"client": client, "sl": src, "tl": dst, "dt": "t", "q": text}
        try:
            r = requests.get(url, params=params, headers=TRANSLATE_UA, timeout=15)
            r.raise_for_status()
            parts = r.json()[0]
            out = "".join(p[0] for p in parts if p and p[0])
            # 與 fetch_news.google_translate 的差異：空回應不直接 return，
            # 否則 join 出 "" 會短路掉第二個 client，非空原文就被清成空字串。
            if out:
                return out
        except Exception as e:
            print(f"  [GitHub] 描述翻譯失敗（{client}）: {e}")
            continue
    return text


def fmt_stars(n):
    """星數／fork 數以千分位顯示。"""
    return f"{int(n or 0):,}"


def build_query(topics, min_stars, created_after=None):
    """組 GitHub Search query 字串。topic 之間為 AND 關係。"""
    parts = [f"topic:{t}" for t in topics]
    parts.append(f"stars:>{min_stars}")
    if created_after:
        parts.append(f"created:>={created_after}")
    return " ".join(parts)


def build_search_url(query, etag=None):
    """回傳 (url, headers)。有 etag 時帶 If-None-Match 做條件式請求；
    環境變數 GITHUB_TOKEN 存在時附帶 Bearer 認證。"""
    url = GITHUB_SEARCH_URL + "?" + urlencode({
        "q": query, "sort": "stars", "order": "desc", "per_page": FETCH_PER_QUERY,
    })
    headers = dict(UA)
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if etag:
        headers["If-None-Match"] = etag
    return url, headers


def parse_repo(item):
    """從 GitHub Search item dict 抽出呈現所需欄位；非 dict 或缺 full_name 回 None。"""
    if not isinstance(item, dict):
        return None
    full_name = (item.get("full_name") or "").strip()
    if not full_name:
        return None
    return {
        "full_name": full_name,
        "html_url": item.get("html_url") or "",
        "description": clean_description(item.get("description")),
        "language": item.get("language") or "",
        "stars": int(item.get("stargazers_count") or 0),
        "forks": int(item.get("forks_count") or 0),
        "created_at": item.get("created_at") or "",
    }


def is_excluded(repo):
    """名稱或描述命中清單類關鍵字即排除（不分大小寫）。"""
    text = f"{repo.get('full_name', '')} {repo.get('description', '')}".lower()
    return any(kw in text for kw in EXCLUDE_KEYWORDS)


def merge_repos(repo_lists):
    """跨多組查詢合併：依 full_name 去重、排除清單類、依星數降冪；
    星數相同以 full_name 字典序升冪打破平手，確保順序可預期。"""
    seen = set()
    out = []
    for repos in repo_lists or []:
        for repo in repos or []:
            name = repo.get("full_name")
            if not name or name in seen or is_excluded(repo):
                continue
            seen.add(name)
            out.append(repo)
    out.sort(key=lambda r: (-r.get("stars", 0), r.get("full_name", "")))
    return out


def pick_top(repos, n=TOP_N):
    """取星數排序後的前 n 筆（輸入須已排序）。"""
    if n <= 0:
        return []
    return list(repos or [])[:n]


def parse_created(raw):
    """解析 GitHub 的 'YYYY-MM-DDTHH:MM:SSZ' 為 UTC datetime；失敗回 None。"""
    if not raw or not isinstance(raw, str):
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def repo_age_days(repo, now):
    """repo 建立至 now 的天數；日期無法解析回 None。"""
    created = parse_created(repo.get("created_at"))
    if created is None:
        return None
    return (now.astimezone(timezone.utc) - created).days


def pick_hot(repos, now, windows=None, n=TOP_N):
    """由短到長試各時間窗挑選爆款。

    輸入須已依星數降冪排序（由呼叫端的 merge_repos 負責），此函式只做時間窗過濾，
    不改變順序。

    回傳 (清單, 實際採用天數)。某窗內達 n 筆即採用該窗並取前 n 筆；
    所有窗都不足時回傳累積筆數最多的窗（可能少於 n 筆，不補假資料）。
    """
    windows = windows or HOT_WINDOWS
    if n <= 0:
        return [], windows[0]
    ages = {}
    for repo in repos or []:
        age = repo_age_days(repo, now)
        if age is not None:
            ages[repo.get("full_name")] = age
    best = ([], windows[0])
    for days in windows:
        picked = [r for r in repos or []
                  if r.get("full_name") in ages and 0 <= ages[r["full_name"]] <= days]
        if len(picked) >= n:
            return picked[:n], days
        if len(picked) > len(best[0]):
            best = (picked[:n], days)
    return best


def rank_moves(current, previous):
    """比對本次與上次的 full_name 順序，回傳 {full_name: 標記}。

    正數為上升（↑N，≥3 為 ↑↑N）、負數為下降（↓N）、持平或上次無此筆者不標記。
    """
    prev = {name: i for i, name in enumerate(previous or [])}
    moves = {}
    for i, name in enumerate(current or []):
        if name not in prev:
            continue
        delta = prev[name] - i
        if delta > 0:
            moves[name] = ("↑↑" if delta >= 3 else "↑") + str(delta)
        elif delta < 0:
            moves[name] = "↓" + str(-delta)
    return moves


def apply_moves(repos, moves):
    """把名次升降標記寫入每個 repo 的 move 欄位（無變化為空字串）；回傳新清單。"""
    out = []
    for repo in repos or []:
        item = dict(repo)
        item["move"] = (moves or {}).get(item.get("full_name"), "")
        out.append(item)
    return out


def translate_repos(repos, translations, budget=TRANSLATE_BUDGET):
    """為每個 repo 補上 desc_zh 中文翻譯，translations 原地更新。

    重用規則（依序判斷）：
    1. description 為空 → desc_zh 留空，不翻譯
    2. 快取有同 full_name 且 source 等於目前 description 且 zh 非空白 → 直接重用（零網路請求）
    3. 非英文 → desc_zh 留空，不翻譯
    4. 其餘 → 呼叫 google_translate，成功則寫入 translations；失敗則不寫入（下次重試）

    譯文為空白視為失敗（等同回傳原文）：google_translate 不做 strip()，Google 偶爾
    會回傳純空白。那是真值，一旦寫進快取就會在 source 不變的每次執行中被重用，
    卡片主文字變成永久空白列且不會自癒，因此寧可留空下次重試。

    budget 為整個函式的時間預算（秒，預設 TRANSLATE_BUDGET）；超時後不再嘗試
    剩餘的翻譯並印出提示，避免 Google 故障時排程每次都被拖住數分鐘。

    translations 非 dict（手改壞的快取）時視為空 dict 並印出警告。

    回傳新的 repo dict 列表，不修改傳入的 dict。
    """
    if not isinstance(translations, dict):
        # 非 dict 無法原地更新，只能捨棄。不提示的話譯文只會出現在本次輸出、
        # 完全不寫回，看起來像翻譯成功卻永遠不被快取，是靜默的資料損失。
        print("  [GitHub] translations 快取結構異常（非 dict），本次譯文不會寫回")
        translations = {}
    out = []
    deadline = time.monotonic() + budget if budget and budget > 0 else None
    exhausted = False
    for repo in repos or []:
        item = dict(repo)
        item["desc_zh"] = ""
        desc = repo.get("description") or ""
        if desc:
            name = repo.get("full_name") or ""
            cached = translations.get(name)
            cached_zh = cached.get("zh") if isinstance(cached, dict) else None
            if (isinstance(cached, dict) and cached.get("source") == desc
                    and cached_zh and cached_zh.strip()):
                item["desc_zh"] = cached_zh
            elif not exhausted and is_english(desc):
                if deadline is not None and time.monotonic() > deadline:
                    exhausted = True
                    print(f"  [GitHub] 描述翻譯超過 {budget:.0f} 秒預算，"
                          f"剩餘專案改顯示原文")
                else:
                    zh = google_translate(desc)
                    if zh and zh.strip() and zh != desc:
                        item["desc_zh"] = zh
                        translations[name] = {"source": desc, "zh": zh}
        out.append(item)
    return out


def load_cache(path=CACHE_FILE):
    """讀取快取；檔案不存在或 JSON 損毀回空 dict。"""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        print(f"  [GitHub] 快取讀取失敗（將重新抓取）: {e}")
        return {}


def cache_is_valid(data):
    """檢查快取整體結構是否符合預期；任一處不符即回 False（呼叫端視為冷啟動）。

    只放行由 save_cache 寫出的形狀：queries 為 dict，其每個值為 dict，
    repos 必須為 dict 元素清單且每筆 full_name、description 為 str、stars 為 int，
    etag（若存在）為 str 或 None；ranks（若存在）為 dict，其每個值為 str 清單；
    updated_at（若存在）為 str 或 None。
    translations 為選用欄位：dict，key 為 str（full_name），value 為
    {"source": str, "zh": str}。缺此欄位視為合法（向後相容舊快取）。
    結構不符的快取一律不可信，必須整份捨棄而非修修补補——否則會沿用不可信的
    ETag，導致 304 命中後把壞資料當成最新資料寫回。
    """
    try:
        if not isinstance(data, dict) or not data:
            return False

        queries = data.get("queries")
        if not isinstance(queries, dict):
            return False
        for entry in queries.values():
            if not isinstance(entry, dict):
                return False
            etag = entry.get("etag")
            if etag is not None and not isinstance(etag, str):
                return False
            if "repos" not in entry:
                return False
            repos = entry["repos"]
            if not isinstance(repos, list):
                return False
            for repo in repos:
                if not isinstance(repo, dict):
                    return False
                if not isinstance(repo.get("full_name"), str):
                    return False
                if type(repo.get("stars")) is not int:
                    return False
                # description 必須是 str：translate_repos 會把它餵給 is_english()，
                # 非 str 會讓整個 GitHub 分頁在 fetch_news 的例外處理裡消失一整天。
                if not isinstance(repo.get("description"), str):
                    return False

        if "ranks" in data:
            ranks = data["ranks"]
            if not isinstance(ranks, dict):
                return False
            for names in ranks.values():
                if not isinstance(names, list):
                    return False
                if any(not isinstance(name, str) for name in names):
                    return False

        if "translations" in data:
            translations = data["translations"]
            if not isinstance(translations, dict):
                return False
            for name, entry in translations.items():
                if not isinstance(name, str) or not isinstance(entry, dict):
                    return False
                if not isinstance(entry.get("source"), str):
                    return False
                if not isinstance(entry.get("zh"), str):
                    return False

        updated_at = data.get("updated_at")
        if updated_at is not None and not isinstance(updated_at, str):
            return False
        return True
    except Exception:
        return False


def save_cache(path, data):
    """原子寫入快取：先寫暫存檔再 os.replace，避免中斷產生半損毀檔。
    寫入失敗僅記錄，不中斷主流程。"""
    tmp = f"{path}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except (OSError, TypeError, ValueError) as e:
        print(f"  [GitHub] 快取寫入失敗（不影響本次輸出）: {e}")
        try:
            os.remove(tmp)
        except OSError:
            pass


def search_repos(query, etag=None, session=None):
    """查詢 GitHub Search API。

    回傳 (repos, etag)：
    - (list, etag)  HTTP 200，資料最新
    - (None, etag)  HTTP 304，資料未變更，呼叫端應沿用快取
    - (None, None) 請求失敗，呼叫端應沿用快取（可能為空）
    """
    url, headers = build_search_url(query, etag)
    getter = (session or requests).get
    try:
        r = getter(url, headers=headers, timeout=20)
    except Exception as e:
        print(f"  [GitHub] 查詢失敗: {e}")
        return None, None
    if r.status_code == 304:
        return None, etag
    if r.status_code == 403:
        reset = r.headers.get("X-RateLimit-Reset", "?")
        print(f"  [GitHub] 已被限額（403），預計 {reset} 後恢復")
        return None, None
    if r.status_code == 422:
        print(f"  [GitHub] query 語法錯誤（422）: {query} → {r.text[:200]}")
        return None, None
    if r.status_code != 200:
        print(f"  [GitHub] 非預期狀態 {r.status_code}: {query}")
        return None, None
    try:
        items = r.json().get("items") or []
        repos = [parsed for parsed in (parse_repo(it) for it in items) if parsed]
    except Exception as e:
        print(f"  [GitHub] 回應解析失敗: {e}")
        return None, None
    return repos, r.headers.get("ETag")


def fetch_query_cached(name, query, cache):
    """帶 ETag 條件式請求一組查詢，失敗或 304 時沿用快取內資料。

    回傳 (repos, status, etag)，status 為：
    - "ok"            HTTP 200，repos 為最新資料
    - "not_modified"  HTTP 304，repos 沿用快取
    - "error"         請求失敗，repos 沿用快取（可能為空清單）
    """
    prev = (cache.get("queries") or {}).get(name) or {}
    prev_etag = prev.get("etag")
    repos, etag = search_repos(query, prev_etag)
    if repos is not None:
        return repos, "ok", etag
    if etag is not None and etag == prev_etag:
        return prev.get("repos") or [], "not_modified", etag
    return prev.get("repos") or [], "error", None


def fetch_github_rank(now=None, cache_path=CACHE_FILE):
    """主流程：抓四組查詢、合併篩選、選出兩欄、計算名次升降、寫回快取。

    回傳 {top, hot, hot_days, updated_at, stale}。
    stale 為 True 表示本次所有查詢都失敗、頁面顯示的是舊快取資料。
    """
    if now is None:
        now = datetime.now(TAIWAN_TZ)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=TAIWAN_TZ)
    cache = load_cache(cache_path)
    if not cache_is_valid(cache):
        cache = {}
    prev_ranks = cache.get("ranks", {})
    prev_top = prev_ranks.get("top", [])
    prev_hot = prev_ranks.get("hot", [])

    min_date = (now - timedelta(days=MAX_DAYS)).strftime("%Y-%m-%d")
    plan = [(f"topic_{t}", build_query([t], MIN_STARS)) for t in TOPICS]
    plan.append(("recent", build_query(TOPICS, MIN_STARS_RECENT, created_after=min_date)))

    new_queries = {}
    unchanged = 0
    failed = 0
    for name, query in plan:
        repos, status, etag = fetch_query_cached(name, query, cache)
        if status == "not_modified":
            unchanged += 1
        elif status == "error":
            failed += 1
        new_queries[name] = {"etag": etag, "repos": repos}

    top_pool = merge_repos([new_queries[f"topic_{t}"]["repos"] for t in TOPICS])
    hot_pool = merge_repos([new_queries["recent"]["repos"]])

    top = pick_top(top_pool)
    hot, hot_days = pick_hot(hot_pool, now)
    top = apply_moves(top, rank_moves([r["full_name"] for r in top], prev_top))
    hot = apply_moves(hot, rank_moves([r["full_name"] for r in hot], prev_hot))

    prior = cache.get("translations") or {}
    if not isinstance(prior, dict):
        prior = {}
    top = translate_repos(top, prior)
    hot = translate_repos(hot, prior)
    # 只保留目前進榜 repo 的譯文，離榜者不累積（快取檔不會無限膨脹）
    ranked = {r["full_name"] for r in top} | {r["full_name"] for r in hot}
    translations = {name: prior[name] for name in ranked if name in prior}

    stale = failed == len(plan)
    updated_at = cache.get("updated_at") if stale else now.strftime("%Y-%m-%d %H:%M")
    stale = bool(stale and updated_at)

    save_cache(cache_path, {
        "updated_at": updated_at,
        "queries": new_queries,
        "ranks": {"top": [r["full_name"] for r in top],
                  "hot": [r["full_name"] for r in hot]},
        "translations": translations,
    })

    note = f"（{unchanged} 組未變更、{failed} 組失敗）" if (unchanged or failed) else ""
    stale_note = "，顯示舊資料" if stale else ""
    print(f"  [GitHub] 星數榜 {len(top)} 則、爆款榜 {len(hot)} 則（{hot_days} 天內）"
          f"{note}{stale_note}")
    return {"top": top, "hot": hot, "hot_days": hot_days,
            "updated_at": updated_at, "stale": stale}


GH_CSS = """
    .gh-card{display:flex;gap:12px;align-items:flex-start}
    .gh-rank{flex:0 0 28px;height:28px;line-height:28px;text-align:center;border-radius:8px;
            background:var(--accent);color:#fff;font-weight:700;font-size:14px}
    .gh-main{flex:1;min-width:0}
    .gh-main a{text-decoration:none;color:var(--ink);font-weight:600;font-size:15px}
    .gh-main a:hover{color:var(--accent)}
    .gh-move{color:#059669;font-size:12px;font-weight:700;margin-left:6px}
    .gh-warn{color:#b45309;font-size:13px;margin-bottom:10px}
    @media(max-width:480px){.gh-rank{flex:0 0 24px;height:24px;line-height:24px;font-size:13px}}
    """


def gh_card_html(rank, repo, show_date=False):
    """單張 GitHub 排行卡：名次、名稱、名次升降、描述、語言／星數／fork／建立日期。

    描述採雙語排版：有中文譯文時中文為主行、英文原文為 .orig 輔行；
    譯文缺漏時退為單一英文摘要行。
    """
    move = repo.get("move") or ""
    move_html = f"<span class='gh-move'>{html.escape(move)}</span>" if move else ""
    desc = repo.get("description") or ""
    zh = repo.get("desc_zh") or ""
    if zh:
        desc_html = (f"<div class='summary'>{html.escape(zh)}</div>"
                     f"<div class='orig'>{html.escape(desc)}</div>")
    elif desc:
        desc_html = f"<div class='summary'>{html.escape(desc)}</div>"
    else:
        desc_html = ""
    lang = repo.get("language") or ""
    lang_html = f"<span class='badge'>{html.escape(lang)}</span>" if lang else ""
    date_html = ""
    if show_date:
        day = (repo.get("created_at") or "")[:10]
        if day:
            date_html = f"<span>建立於 {html.escape(day)}</span>"
    return (
        f"<div class='card gh-card'>"
        f"<div class='gh-rank'>{rank}</div>"
        f"<div class='gh-main'>"
        f"<a href='{html.escape(repo.get('html_url', ''))}' target='_blank' rel='noopener'>"
        f"{html.escape(repo.get('full_name', ''))}</a>{move_html}"
        f"{desc_html}"
        f"<div class='meta'>{lang_html}"
        f"<span class='badge'>★ {fmt_stars(repo.get('stars', 0))}</span>"
        f"<span>fork {fmt_stars(repo.get('forks', 0))}</span>{date_html}</div>"
        f"</div></div>"
    )


def build_github_html(data):
    """產生 GitHub 分頁內容：星數榜與爆款榜兩個 section。

    data 為 fetch_github_rank 的回傳或 None。兩欄皆空時顯示單一失敗訊息。
    """
    data = data or {}
    top = data.get("top") or []
    hot = data.get("hot") or []
    days = data.get("hot_days") or HOT_WINDOWS[0]
    if not top and not hot:
        return ("<section><h2>GitHub 熱門</h2>"
                "<p>今天抓不到 GitHub 資料，請稍後再試。</p></section>")

    warn = ""
    if data.get("stale"):
        warn = ("<p class='gh-warn'>⚠ 今天更新失敗，顯示最後一次成功抓取的資料"
                f"（{html.escape(data.get('updated_at') or '無記錄')}）</p>")

    sec = []
    if top:
        cards = "\n".join(gh_card_html(i, r) for i, r in enumerate(top, 1))
        sec.append(f"<section><h2>⭐ AI 應用星數 Top {len(top)} "
                   f"<span class='count'>(topic:ai / llm / agent)</span></h2>{cards}</section>")
    else:
        sec.append("<section><h2>⭐ AI 應用星數 Top 5</h2>"
                   "<p>目前查不到符合條件的 AI 應用專案。</p></section>")
    if hot:
        cards = "\n".join(gh_card_html(i, r, show_date=True) for i, r in enumerate(hot, 1))
        sec.append(f"<section><h2>🚀 近 {days} 天爆款 Top {len(hot)} "
                   f"<span class='count'>(近期新建高星數)</span></h2>{cards}</section>")
    else:
        sec.append(f"<section><h2>🚀 近 {days} 天爆款 Top 5</h2>"
                   "<p>目前查不到近期的 AI 專案。</p></section>")
    return warn + "\n".join(sec)
