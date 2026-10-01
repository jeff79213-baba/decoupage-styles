# GitHub 排行 description 中文翻譯 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** GitHub 排行分頁的每一張卡片都以中文翻譯描述為主、英文原文為輔，讓不懂英文的使用者能判斷專案在做什麼。

**Architecture:** 在 `github_rank.py` 內新增 `is_english()`、`google_translate()`、`translate_repos()` 三個函式。`fetch_github_rank()` 在選出 top／hot 之後呼叫 `translate_repos()`，把譯文寫進 `github_rank_cache.json` 新增的 `translations` 欄位（key 為 `full_name`，value 為 `{source, zh}`）。`gh_card_html()` 依 `desc_zh` 是否有值決定輸出雙語或單語。翻譯失敗時 `desc_zh` 留空，卡片退回只顯示英文，頁面照常出來。

**Tech Stack:** Python 3（標準函式庫 + `requests`）、`unittest`、`unittest.mock`、既有 Google `translate_a/single` 免金鑰翻譯端點

**設計規格：** `docs/superpowers/specs/2026-10-01-github-repo-translation-design.md`

## Global Constraints

- 所有 Python 檔案為 UTF-8 編碼，開頭保留 `# -*- coding: utf-8 -*-`
- 中文訊息與註解一律使用**繁體中文**
- Python 執行一律使用專案虛擬環境：
  `C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe`
- 測試執行一律在 `每日AI新聞` 資料夾內進行
- 翻譯服務固定為 `https://translate.googleapis.com/translate_a/single`，目標語言 `zh-TW`
- `github_rank.py` **不得** `import fetch_news`（`fetch_news.py` 已在模組層級 import `github_rank`，反向 import 會造成循環相依）
- `translations` 在 `github_rank_cache.json` 中為**選用**欄位，舊快取缺此欄位時 `cache_is_valid` 仍須回傳 `True`
- 所有寫入 HTML 的使用者可控文字（`description`、`desc_zh`、`full_name`、`html_url`）都必須經過 `html.escape()`
- 每次修改程式碼後自動 `git add` + `git commit`

## File Structure

| 檔案 | 動作 | 責任 |
|------|------|------|
| `github_rank.py` | 修改 | 新增翻譯函式、更新快取驗證閘、主流程串接、卡片 HTML 雙語輸出 |
| `test_news.py` | 修改 | 新增翻譯函式／快取驗證／HTML 輸出的測試 |
| `README.md` | 修改 | 說明 GitHub 欄位的 description 中文翻譯行為 |

`index.html` **不需手動修改** — 它是 `fetch_news.py` 每天自動產生的輸出檔。`.summary` 與 `.orig` 兩個 CSS class 已在 `fetch_news.py` 的 `CSS` 常數中定義，直接複用，不新增 CSS。

---

### Task 1: `is_english()` 與 `google_translate()`

**Files:**
- Modify: `github_rank.py`（在 `clean_description()` 函式之後插入）
- Test: `test_news.py`

**Interfaces:**
- Consumes: 無（這是所有後續任務的基礎）
- Produces:
  - `is_english(text, threshold=0.5) -> bool` — `text` 為字串，回傳 ASCII 字母佔比是否超過 `threshold`
  - `google_translate(text, src="en", dst="zh-TW") -> str` — 翻譯失敗回傳原文字串

- [ ] **Step 1: 寫失敗的測試**

在 `test_news.py` 中，找到 `class TestIsExcluded` 這一行，在它**之前**插入新的測試類別：

```python
class TestGithubIsEnglish(unittest.TestCase):
    def test_pure_english_is_english(self):
        self.assertTrue(gh.is_english("An agent that grows with you"))

    def test_pure_chinese_is_not_english(self):
        self.assertFalse(gh.is_english("一個會跟你一起成長的 AI 代理"))

    def test_empty_string_is_not_english(self):
        self.assertFalse(gh.is_english(""))

    def test_none_is_not_english(self):
        self.assertFalse(gh.is_english(None))

    def test_no_letters_is_not_english(self):
        self.assertFalse(gh.is_english("12345 !!! ---"))

    def test_threshold_is_respected(self):
        title = "AI toolkit 中文"
        self.assertTrue(gh.is_english(title, 0.5))
        self.assertFalse(gh.is_english(title, 0.8))

    def test_mostly_chinese_with_latin_brand_is_not_english(self):
        self.assertFalse(gh.is_english("OpenAI 開放新的模型 API"))

    def test_mostly_english_with_chinese_brand_is_english(self):
        self.assertTrue(gh.is_english("The new OpenAI model is here"))


class _FakeGoogleResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class TestGithubGoogleTranslate(unittest.TestCase):
    def test_returns_joined_translation(self):
        payload = [[["一個代理", "An", None], ["會成長", None, None]]]
        with mock.patch.object(gh.requests, "get", return_value=_FakeGoogleResponse(payload)):
            self.assertEqual(gh.google_translate("An agent"), "一個代理會成長")

    def test_falls_back_to_second_client_on_exception(self):
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(params["client"])
            if params["client"] == "dict-chrome-ex":
                raise RuntimeError("boom")
            return _FakeGoogleResponse([[["譯文"]]])

        with mock.patch.object(gh.requests, "get", side_effect=get):
            self.assertEqual(gh.google_translate("source"), "譯文")
        self.assertEqual(calls, ["dict-chrome-ex", "gtx"])

    def test_returns_original_when_all_clients_fail(self):
        with mock.patch.object(gh.requests, "get", side_effect=RuntimeError("down")):
            self.assertEqual(gh.google_translate("source text"), "source text")

    def test_empty_text_returns_empty_string(self):
        self.assertEqual(gh.google_translate(""), "")

    def test_targets_zh_tw(self):
        payload = [[["譯文"]]]
        with mock.patch.object(gh.requests, "get", return_value=_FakeGoogleResponse(payload)) as get:
            gh.google_translate("source")
        self.assertEqual(get.call_args.kwargs["params"]["tl"], "zh-TW")
```

- [ ] **Step 2: 執行測試確認失敗**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestGithubIsEnglish test_news.TestGithubGoogleTranslate -v
```

預期：ERROR，訊息含 `AttributeError: module 'github_rank' has no attribute 'is_english'`

- [ ] **Step 3: 寫實作**

在 `github_rank.py` 中，找到 `clean_description()` 函式的**結束**（`return text` 那行的下一個空行之後），在 `fmt_stars()` 函式**之前**插入：

```python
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

    依序嘗試 dict-chrome-ex 與 gtx 兩個 client，兩者都失敗才回傳原文。
    """
    if not text:
        return ""
    url = "https://translate.googleapis.com/translate_a/single"
    for client in ("dict-chrome-ex", "gtx"):
        params = {"client": client, "sl": src, "tl": dst, "dt": "t", "q": text}
        try:
            r = requests.get(url, params=params, headers=UA, timeout=15)
            r.raise_for_status()
            parts = r.json()[0]
            return "".join(p[0] for p in parts if p and p[0])
        except Exception:
            continue
    return text
```

- [ ] **Step 4: 執行測試確認通過**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestGithubIsEnglish test_news.TestGithubGoogleTranslate -v
```

預期：14 個測試全部 OK

- [ ] **Step 5: 執行完整測試套件確認沒有回歸**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news 2>&1 | Select-Object -Last 5
```

預期：最後一行是 `OK`

- [ ] **Step 6: Commit**

```powershell
git add github_rank.py test_news.py
git commit -m "feat: GitHub 排行新增 is_english 與 google_translate 工具函式"
```

---

### Task 2: `cache_is_valid()` 驗證 `translations`

**Files:**
- Modify: `github_rank.py`（`cache_is_valid()` 函式內）
- Modify: `github_rank.py`（`cache_is_valid()` 的 docstring）
- Test: `test_news.py`

**Interfaces:**
- Consumes: 無
- Produces: `cache_is_valid(data) -> bool`（既有簽章不變），新增對 `data["translations"]` 的驗證：
  - 欄位不存在 → 通過（向後相容）
  - 非 dict → 回傳 `False`
  - 任一 value 非 dict → 回傳 `False`
  - 任一 value 的 `source` 或 `zh` 非 str → 回傳 `False`
  - 空的 `{}` → 通過

- [ ] **Step 1: 寫失敗的測試**

在 `test_news.py` 中，找到 `def test_integer_updated_at_is_invalid(self):` 這個測試方法，在它之後、`class TestBuildGithubHtml` 之前插入：

```python
    def test_missing_translations_key_is_valid(self):
        self.assertTrue(gh.cache_is_valid({"queries": {}}))

    def test_empty_translations_is_valid(self):
        self.assertTrue(gh.cache_is_valid({"queries": {}, "translations": {}}))

    def test_well_formed_translations_is_valid(self):
        cache = {"queries": {}, "translations": {
            "owner/repo": {"source": "An agent", "zh": "一個代理"}}}
        self.assertTrue(gh.cache_is_valid(cache))

    def test_translations_list_is_invalid(self):
        self.assertFalse(gh.cache_is_valid({"queries": {}, "translations": []}))

    def test_translation_entry_string_is_invalid(self):
        cache = {"queries": {}, "translations": {"owner/repo": "bad"}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_translation_missing_source_is_invalid(self):
        cache = {"queries": {}, "translations": {"owner/repo": {"zh": "一個代理"}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_translation_with_non_string_zh_is_invalid(self):
        cache = {"queries": {}, "translations": {
            "owner/repo": {"source": "An agent", "zh": 123}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_translation_key_non_string_is_invalid(self):
        cache = {"queries": {}, "translations": {7: {"source": "a", "zh": "b"}}}
        self.assertFalse(gh.cache_is_valid(cache))
```

- [ ] **Step 2: 執行測試確認失敗**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestCacheIsValid -v
```

預期：多個 FAIL（例如 `test_translations_list_is_invalid` 失敗，實際回傳 `True`）

- [ ] **Step 3: 寫實作**

在 `github_rank.py` 的 `cache_is_valid()` 中，找到這一段：

```python
        updated_at = data.get("updated_at")
```

在它**之前**插入：

```python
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
```

同時更新 `cache_is_valid()` 的 docstring。在 docstring 中找到這一行：

```
    updated_at 為 str 或 None。
```

在它之後插入一行：

```
    translations 為選用欄位：dict，key 為 str（full_name），value 為
    {"source": str, "zh": str}。缺此欄位視為合法（向後相容舊快取）。
```

- [ ] **Step 4: 執行測試確認通過**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestCacheIsValid -v
```

預期：全部 OK

- [ ] **Step 5: 執行完整測試套件**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news 2>&1 | Select-Object -Last 5
```

預期：`OK`

- [ ] **Step 6: Commit**

```powershell
git add github_rank.py test_news.py
git commit -m "feat: 快取驗證閘納入 translations 欄位結構檢查"
```

---

### Task 3: `translate_repos()`

**Files:**
- Modify: `github_rank.py`（在 `apply_moves()` 函式之後插入）
- Test: `test_news.py`

**Interfaces:**
- Consumes: Task 1 的 `is_english(text, threshold=0.5)`、`google_translate(text, src="en", dst="zh-TW")`
- Produces:
  - `translate_repos(repos, translations) -> list[dict]`
    - `repos`: repo dict 列表，每筆含 `full_name`、`description`
    - `translations`: dict，被**原地更新**，key 為 `full_name`，value 為 `{"source": str, "zh": str}`
    - 回傳**新的** repo dict 列表（不修改傳入的 dict），每筆新增 `desc_zh` 欄位（str，可能是空字串）

- [ ] **Step 1: 寫失敗的測試**

在 `test_news.py` 中，找到 `class TestBuildGithubHtml(unittest.TestCase):` 這一行，在它**之前**插入：

```python
class TestTranslateRepos(unittest.TestCase):
    def repo(self, name="owner/repo", desc="An agent that grows with you"):
        return {"full_name": name, "html_url": f"https://github.com/{name}",
                "description": desc, "language": "Python", "stars": 100,
                "forks": 1, "created_at": "2026-08-30T00:00:00Z", "move": ""}

    def test_translates_english_description(self):
        translations = {}
        with mock.patch("github_rank.google_translate", return_value="一個會跟你成長的代理") as m:
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(out[0]["desc_zh"], "一個會跟你成長的代理")
        self.assertEqual(m.call_count, 1)

    def test_description_field_stays_english(self):
        with mock.patch("github_rank.google_translate", return_value="譯文"):
            out = gh.translate_repos([self.repo()], {})
        self.assertEqual(out[0]["description"], "An agent that grows with you")

    def test_writes_translation_to_cache(self):
        translations = {}
        with mock.patch("github_rank.google_translate", return_value="譯文"):
            gh.translate_repos([self.repo()], translations)
        self.assertEqual(translations["owner/repo"],
                         {"source": "An agent that grows with you", "zh": "譯文"})

    def test_cache_hit_makes_no_network_call(self):
        translations = {"owner/repo": {"source": "An agent that grows with you",
                                       "zh": "舊譯文"}}
        with mock.patch("github_rank.google_translate",
                        side_effect=AssertionError("不該呼叫翻譯")) as m:
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(out[0]["desc_zh"], "舊譯文")
        self.assertEqual(m.call_count, 0)

    def test_cache_hit_does_not_rewrite_entry(self):
        entry = {"source": "An agent that grows with you", "zh": "舊譯文"}
        translations = {"owner/repo": entry}
        with mock.patch("github_rank.google_translate"):
            gh.translate_repos([self.repo()], translations)
        self.assertIs(translations["owner/repo"], entry)

    def test_changed_description_retranslates(self):
        translations = {"owner/repo": {"source": "舊的英文描述", "zh": "舊譯文"}}
        with mock.patch("github_rank.google_translate", return_value="新譯文") as m:
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(out[0]["desc_zh"], "新譯文")
        self.assertEqual(m.call_count, 1)
        self.assertEqual(translations["owner/repo"]["source"],
                         "An agent that grows with you")

    def test_non_english_description_not_translated(self):
        with mock.patch("github_rank.google_translate",
                        side_effect=AssertionError("不該呼叫翻譯")) as m:
            out = gh.translate_repos([self.repo(desc="一個中文專案")], {})
        self.assertEqual(out[0]["desc_zh"], "")
        self.assertEqual(m.call_count, 0)

    def test_empty_description_not_translated(self):
        with mock.patch("github_rank.google_translate",
                        side_effect=AssertionError("不該呼叫翻譯")):
            out = gh.translate_repos([self.repo(desc="")], {})
        self.assertEqual(out[0]["desc_zh"], "")

    def test_translation_failure_leaves_desc_zh_empty(self):
        translations = {}
        with mock.patch("github_rank.google_translate", return_value=""):
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(out[0]["desc_zh"], "")
        self.assertEqual(translations, {})

    def test_identical_translation_counts_as_failure(self):
        translations = {}
        with mock.patch("github_rank.google_translate",
                        side_effect=lambda s: s):
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(out[0]["desc_zh"], "")
        self.assertEqual(translations, {})

    def test_malformed_cache_entry_is_ignored(self):
        translations = {"owner/repo": "bad"}
        with mock.patch("github_rank.google_translate", return_value="譯文"):
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(out[0]["desc_zh"], "譯文")
        self.assertEqual(translations["owner/repo"],
                         {"source": "An agent that grows with you", "zh": "譯文"})

    def test_does_not_mutate_input_repo(self):
        repo = self.repo()
        with mock.patch("github_rank.google_translate", return_value="譯文"):
            gh.translate_repos([repo], {})
        self.assertNotIn("desc_zh", repo)

    def test_empty_repos_returns_empty_list(self):
        self.assertEqual(gh.translate_repos([], {}), [])

    def test_none_repos_returns_empty_list(self):
        self.assertEqual(gh.translate_repos(None, {}), [])

    def test_duplicate_repo_translated_once(self):
        translations = {}
        with mock.patch("github_rank.google_translate", return_value="譯文") as m:
            gh.translate_repos([self.repo(), self.repo()], translations)
        self.assertEqual(m.call_count, 1)
```

- [ ] **Step 2: 執行測試確認失敗**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestTranslateRepos -v
```

預期：ERROR，訊息含 `AttributeError: module 'github_rank' has no attribute 'translate_repos'`

- [ ] **Step 3: 寫實作**

在 `github_rank.py` 中，找到 `apply_moves()` 函式的**結束**（`return out` 那行之後），在 `load_cache()` 函式**之前**插入：

```python
def translate_repos(repos, translations):
    """為每個 repo 補上 desc_zh 中文翻譯，translations 原地更新。

    重用規則（依序判斷）：
    1. description 為空 → desc_zh 留空，不翻譯
    2. 快取有同 full_name 且 source 等於目前 description → 直接重用 zh（零網路請求）
    3. 非英文 → desc_zh 留空，不翻譯
    4. 其餘 → 呼叫 google_translate，成功則寫入 translations；失敗則不寫入（下次重試）

    回傳新的 repo dict 列表，不修改傳入的 dict。
    """
    translations = translations if isinstance(translations, dict) else {}
    out = []
    for repo in repos or []:
        item = dict(repo)
        item["desc_zh"] = ""
        desc = repo.get("description") or ""
        if desc:
            name = repo.get("full_name") or ""
            cached = translations.get(name)
            if isinstance(cached, dict) and cached.get("source") == desc:
                item["desc_zh"] = cached.get("zh") or ""
            elif is_english(desc):
                zh = google_translate(desc)
                if zh and zh != desc:
                    item["desc_zh"] = zh
                    translations[name] = {"source": desc, "zh": zh}
        out.append(item)
    return out
```

- [ ] **Step 4: 執行測試確認通過**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestTranslateRepos -v
```

預期：16 個測試全部 OK

- [ ] **Step 5: 執行完整測試套件**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news 2>&1 | Select-Object -Last 5
```

預期：`OK`

- [ ] **Step 6: Commit**

```powershell
git add github_rank.py test_news.py
git commit -m "feat: translate_repos 為 GitHub 專案補中文描述並重用快取譯文"
```

---

### Task 4: `fetch_github_rank()` 串接翻譯流程

**Files:**
- Modify: `github_rank.py`（`fetch_github_rank()` 函式內）
- Test: `test_news.py`

**Interfaces:**
- Consumes: Task 3 的 `translate_repos(repos, translations) -> list[dict]`
- Produces: `fetch_github_rank()` 的回傳 dict 中，`top` 與 `hot` 每一筆 repo 都帶有 `desc_zh`；寫入的 `github_rank_cache.json` 頂層有 `translations` 欄位

- [ ] **Step 1: 寫失敗的測試**

在 `test_news.py` 中，找到 `def test_second_run_uses_etag_from_cache(self):` 這個測試方法，在它**之後**、`class TestBuildGithubHtml` 之前插入（縮排 4 空格，屬於 `class TestFetchGithubRank`）：

```python
    def test_top_and_hot_repos_get_desc_zh(self):
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        for section in (data["top"], data["hot"]):
            for repo in section:
                self.assertEqual(repo["desc_zh"], "譯文")

    def test_description_field_remains_english(self):
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        for repo in data["top"]:
            self.assertEqual(repo["description"], "d")

    def test_writes_translations_to_cache(self):
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertIn("translations", cache)
        self.assertEqual(cache["translations"]["a/one"], {"source": "d", "zh": "譯文"})

    def test_cache_written_with_translations_is_valid(self):
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertTrue(gh.cache_is_valid(gh.load_cache(self.tmp)))

    def test_second_run_reuses_cached_translation(self):
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        with self.ok(None), \
                mock.patch("github_rank.google_translate",
                           side_effect=AssertionError("不該重新翻譯")) as m:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(data["top"][0]["desc_zh"], "譯文")
        self.assertEqual(m.call_count, 0)

    def test_old_cache_without_translations_is_reused(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {"topic_ai": {"etag": 'W/"e"', "repos": [gh_repo("a/one", 500, 3)]},
                        "topic_llm": {"etag": 'W/"e"', "repos": []},
                        "topic_agent": {"etag": 'W/"e"', "repos": []},
                        "recent": {"etag": 'W/"e"', "repos": []}},
            "ranks": {"top": ["a/one"], "hot": []},
        })
        self.assertNotIn("translations", gh.load_cache(self.tmp))
        with self.ok(None), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(data["top"][0]["desc_zh"], "譯文")
        self.assertIn("translations", gh.load_cache(self.tmp))

    def test_translation_failure_still_returns_repos(self):
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value=""):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(data["top"][0]["desc_zh"], "")
        self.assertEqual(data["top"][0]["full_name"], "a/one")
        self.assertFalse(data["stale"])

    def test_dropped_repo_translation_is_pruned_from_cache(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {}, "ranks": {},
            "translations": {
                "a/gone": {"source": "old description", "zh": "舊譯文"},
                "a/one": {"source": "d", "zh": "譯文"},
            },
        })
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate",
                           side_effect=AssertionError("應重用快取")):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertNotIn("a/gone", cache["translations"])
        self.assertIn("a/one", cache["translations"])

    def test_translation_cache_stays_bounded_to_ranked_repos(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {}, "ranks": {},
            "translations": {
                f"a/gone-{i}": {"source": "old", "zh": "舊"} for i in range(50)
            },
        })
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(set(gh.load_cache(self.tmp)["translations"]), {"a/one"})

    def test_move_field_survives_translation(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {}, "ranks": {"top": ["a/old", "a/one"], "hot": []},
        })
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(data["top"][0]["move"], "↑1")
        self.assertEqual(data["top"][0]["desc_zh"], "譯文")

    def test_desc_zh_not_written_to_query_repos_cache(self):
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch("github_rank.google_translate", return_value="譯文"):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        for entry in cache["queries"].values():
            for cached_repo in entry["repos"]:
                self.assertNotIn("desc_zh", cached_repo)
```

- [ ] **Step 2: 執行測試確認失敗**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestFetchGithubRank -v
```

預期：多個 FAIL（`KeyError: 'desc_zh'`）

- [ ] **Step 3: 寫實作**

在 `github_rank.py` 的 `fetch_github_rank()` 中，找到這兩行：

```python
    top = apply_moves(top, rank_moves([r["full_name"] for r in top], prev_top))
    hot = apply_moves(hot, rank_moves([r["full_name"] for r in hot], prev_hot))
```

在 `hot = apply_moves(...)` 這行**之後**插入：

```python
    prior = cache.get("translations") or {}
    if not isinstance(prior, dict):
        prior = {}
    top = translate_repos(top, prior)
    hot = translate_repos(hot, prior)
    # 只保留目前進榜 repo 的譯文，離榜者不累積（快取檔不會無限膨脹）
    ranked = {r["full_name"] for r in top} | {r["full_name"] for r in hot}
    translations = {name: prior[name] for name in ranked if name in prior}
```

接著找到 `save_cache()` 呼叫：

```python
    save_cache(cache_path, {
        "updated_at": updated_at,
        "queries": new_queries,
        "ranks": {"top": [r["full_name"] for r in top],
                  "hot": [r["full_name"] for r in hot]},
    })
```

改為：

```python
    save_cache(cache_path, {
        "updated_at": updated_at,
        "queries": new_queries,
        "ranks": {"top": [r["full_name"] for r in top],
                  "hot": [r["full_name"] for r in hot]},
        "translations": translations,
    })
```

- [ ] **Step 3b: 檢查改動範圍**

```powershell
git diff -- github_rank.py
```

預期：僅 Task 4 Step 3 的兩處改動（`translations` 讀取與裁剪、`save_cache` 新增欄位），無其他無關變更

- [ ] **Step 4: 執行測試確認通過**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestFetchGithubRank -v
```

預期：全部 OK

- [ ] **Step 5: 執行完整測試套件**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news 2>&1 | Select-Object -Last 5
```

預期：`OK`

- [ ] **Step 6: Commit**

```powershell
git add github_rank.py test_news.py
git commit -m "feat: fetch_github_rank 串接描述翻譯並寫入快取 translations"
```

---

### Task 5: `gh_card_html()` 雙語輸出

**Files:**
- Modify: `github_rank.py`（`gh_card_html()` 函式內）
- Test: `test_news.py`

**Interfaces:**
- Consumes: repo dict 上的 `desc_zh` 欄位（Task 4 產生）
- Produces: `gh_card_html(rank, repo, show_date=False) -> str`，簽章不變。輸出規則：
  - `desc_zh` 有值 → `<div class='summary'>中文</div><div class='orig'>英文</div>`
  - `desc_zh` 空或缺 key、`description` 有值 → `<div class='summary'>英文</div>`
  - 兩者都空 → 不輸出描述區塊

- [ ] **Step 1: 寫失敗的測試**

在 `test_news.py` 中，找到 `def test_single_quote_in_description_is_escaped(self):` 這個測試方法，在它**之後**、`class TestPageWithGithubTab` 之前插入：

```python
    def card_with_zh(self, desc="An agent that grows with you", zh="一個會跟你成長的代理"):
        repo = self.repo(desc=desc)
        repo["desc_zh"] = zh
        return gh.gh_card_html(1, repo)

    def test_card_renders_chinese_in_summary(self):
        html = self.card_with_zh()
        self.assertIn("<div class='summary'>一個會跟你成長的代理</div>", html)

    def test_card_renders_english_in_orig(self):
        html = self.card_with_zh()
        self.assertIn("<div class='orig'>An agent that grows with you</div>", html)

    def test_card_summary_comes_before_orig(self):
        html = self.card_with_zh()
        self.assertLess(html.index("class='summary'"), html.index("class='orig'"))

    def test_card_without_desc_zh_shows_english_only(self):
        repo = self.repo()
        self.assertNotIn("desc_zh", repo)
        html = gh.gh_card_html(1, repo)
        self.assertIn("<div class='summary'>An agent that grows with you</div>", html)
        self.assertNotIn("class='orig'", html)

    def test_card_with_empty_desc_zh_shows_english_only(self):
        repo = self.repo()
        repo["desc_zh"] = ""
        html = gh.gh_card_html(1, repo)
        self.assertNotIn("class='orig'", html)

    def test_card_with_none_desc_zh_shows_english_only(self):
        repo = self.repo()
        repo["desc_zh"] = None
        html = gh.gh_card_html(1, repo)
        self.assertNotIn("class='orig'", html)

    def test_card_escapes_html_in_chinese_translation(self):
        html = self.card_with_zh(zh="<script>alert(1)</script>譯文")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_card_escapes_single_quote_in_chinese_translation(self):
        html = self.card_with_zh(zh="safe' onmouseover='alert(1)")
        self.assertNotIn("onmouseover='", html)
        self.assertIn("&#x27;", html)

    def test_build_html_renders_both_languages(self):
        repo = self.repo()
        repo["desc_zh"] = "一個會跟你成長的代理"
        html = gh.build_github_html(self.data(top=[repo]))
        self.assertIn("一個會跟你成長的代理", html)
        self.assertIn("class='orig'", html)

    def test_build_html_without_desc_zh_has_no_orig(self):
        html = gh.build_github_html(self.data(top=[self.repo()]))
        self.assertNotIn("class='orig'", html)
```

- [ ] **Step 2: 執行測試確認失敗**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestBuildGithubHtml -v
```

預期：3 個 FAIL（中文與 `.orig` 相關測試）

- [ ] **Step 3: 寫實作**

在 `github_rank.py` 的 `gh_card_html()` 中，找到這兩行：

```python
    desc = repo.get("description") or ""
    desc_html = f"<div class='summary'>{html.escape(desc)}</div>" if desc else ""
```

改為：

```python
    desc = repo.get("description") or ""
    zh = repo.get("desc_zh") or ""
    if zh:
        desc_html = (f"<div class='summary'>{html.escape(zh)}</div>"
                     f"<div class='orig'>{html.escape(desc)}</div>")
    elif desc:
        desc_html = f"<div class='summary'>{html.escape(desc)}</div>"
    else:
        desc_html = ""
```

- [ ] **Step 4: 執行測試確認通過**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news.TestBuildGithubHtml -v
```

預期：全部 OK

- [ ] **Step 5: 執行完整測試套件**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news 2>&1 | Select-Object -Last 5
```

預期：`OK`

- [ ] **Step 6: Commit**

```powershell
git add github_rank.py test_news.py
git commit -m "feat: GitHub 卡片中文描述為主、英文原文為輔雙語排版"
```

---

### Task 6: README 說明與端到端驗證

**Files:**
- Modify: `README.md`
- Modify: `每日AI新聞/github_rank_cache.json`（由實際執行產生，不納入版控）

**Interfaces:**
- Consumes: Task 1–5 的全部成果
- Produces: 文件更新 + 一次真實抓取驗證

- [ ] **Step 1: 更新 README 的 GitHub 熱門欄段落**

在 `README.md` 中找到這一行：

```
- 卡片上的 `↑2` 表示比上次抓取上升 2 名
```

在它**之後**插入兩行：

```
- 卡片描述顯示為中文翻譯，下方小字保留英文原文（僅在 description 為英文時才翻譯）
- 譯文存在 `github_rank_cache.json` 的 `translations` 欄位，repo 沒換人就重用舊譯不重翻；翻譯失敗則退回只顯示英文
```

- [ ] **Step 2: 更新 README 的可調整參數說明**

在 `README.md` 中找到這一段：

```
| `FEEDS` | 4 家 | 增減來源直接改這裡 |
```

在該表格之後、「## 常見問題」之前插入：

```
## GitHub 欄翻譯參數（github_rank.py 頂部）

| 參數 | 預設 | 說明 |
|------|------|------|
| `TOP_N` | 5 | 每個排行榜顯示幾個專案（也是每日最多翻譯幾筆） |
| `CACHE_FILE` | `github_rank_cache.json` | 快取檔名（內含 `translations` 譯文欄位） |
```

- [ ] **Step 3: 執行真實抓取驗證**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe fetch_news.py
```

預期：輸出 `[GitHub] 產出: 5 個專案、近 30 天 5 個專案`，且無 Python 例外堆疊。

- [ ] **Step 4: 檢查 GitHub 面板是否每張卡片都有 `.orig`**

新聞分頁也會輸出 `.orig`，因此必須先把 HTML 切出 GitHub 面板再數：

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -c "h=open('index.html',encoding='utf-8').read();g=h.split('id=\"github\" class=\"panel\"')[1].split('</div><!--')[0] if 'id=\"github\" class=\"panel\"' in h else h[h.index('gh-rank'):];print('gh-card',g.count('gh-card'),'summary',g.count(chr(39)+'summary'+chr(39)),'orig',g.count(chr(39)+'orig'+chr(39)))"
```

預期：`gh-card 10`、`summary 10`、`orig 10`（top 5 + hot 5，每張卡片各一筆）

- [ ] **Step 5: 檢查快取是否寫入 translations**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -c "import json;d=json.load(open('github_rank_cache.json',encoding='utf-8'));t=d.get('translations',{});print('筆數',len(t));[print(k,v) for k,v in list(t.items())[:2]]"
```

預期：印出 `筆數 N`（N 為 5～10，依 top 與 hot 的聯集大小）與前兩筆 `owner/repo {'source': 'English...', 'zh': '中文...'}`

- [ ] **Step 6: 檢查 GitHub 面板的中文譯文內容**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -c "import re;h=open('index.html',encoding='utf-8').read();i=h.index('gh-rank');g=h[i:i+3000];[print(re.search(r'class=.summary.>(.*?)</div>',s).group(1)) for s in re.findall(r'class=.summary.>.*?</div>',g)[:3]]"
```

預期：印出 3 行中文描述（英文專案描述翻譯後的文字）

- [ ] **Step 7: 執行完整測試套件做最終確認**

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news 2>&1 | Select-Object -Last 5
```

預期：`OK`

- [ ] **Step 8: Commit**

```powershell
git add README.md
git commit -m "docs: README 說明 GitHub 欄描述翻譯行為與參數"
```

- [ ] **Step 9: 部署**

```powershell
firebase deploy --only hosting --project opencode-sk
```

預期：部署成功訊息，並回報使用者「已上傳部署完成」

---

## Self-Review 記錄

**規格覆蓋檢查：**

| 規格章節 | 對應任務 |
|---------|---------|
| 顯示形式（`.summary` 中文 + `.orig` 英文） | Task 5 |
| 翻譯範圍與判斷（只翻 `description`、`is_english`） | Task 1、Task 3 |
| 模組相依（不得 import `fetch_news`） | Global Constraints；Task 1 直接在 `github_rank.py` 定義函式 |
| 快取設計（`translations` 欄位結構） | Task 2、Task 4 |
| 為什麼存 `source`（失效判斷） | Task 2 docstring、Task 3 `test_changed_description_retranslates` |
| 重用規則表（5 種情況） | Task 3 測試逐條覆蓋 |
| `cache_is_valid()` 更新 | Task 2 |
| 新增函式（`is_english`、`google_translate`、`translate_repos`） | Task 1、Task 3 |
| `gh_card_html()` 修改 | Task 5 |
| 主流程插入點 | Task 4 |
| 邊界情況表 | Task 1（空字串／None）、Task 3（空描述／中文描述／翻譯失敗／相同譯文／畸形快取／重複 repo／空與 None 輸入）、Task 4（舊快取無欄位／翻譯失敗仍出頁／`move` 欄位保留）、Task 5（`desc_zh` 空／None／缺 key） |
| 測試補齊表（10 個類別） | Task 1（`TestGithubIsEnglish`、`TestGithubGoogleTranslate`）、Task 2（併入 `TestCacheIsValid`）、Task 3（`TestTranslateRepos`）、Task 4（併入 `TestFetchGithubRank`）、Task 5（併入 `TestBuildGithubHtml`） |
| 網路請求影響 | Task 4 `test_second_run_reuses_cached_translation` 驗證零請求重用 |
| 已知取捨 | 不需實作，記錄於規格文件 |

**型別一致性檢查：**

- `is_english(text, threshold=0.5)` 在 Task 1 定義，Task 3 呼叫時只用預設門檻 → 一致
- `google_translate(text, src="en", dst="zh-TW")` 在 Task 1 定義，Task 3 以 `google_translate(desc)` 呼叫 → 一致
- `translate_repos(repos, translations)` 在 Task 3 定義回傳 `list[dict]` 且新增 `desc_zh`；Task 4 依序接在 `apply_moves` 之後、`save_cache` 之前；Task 5 讀 `repo.get("desc_zh")` → 一致
- `translations` 欄位結構 `{full_name: {"source": str, "zh": str}}` 在 Task 2 驗證、Task 4 寫入、Task 3 讀取 → 一致
- `gh_card_html(rank, repo, show_date=False)` 簽章在 Task 5 未變更 → 一致

**Placeholder 掃描：** 無 TBD／TODO／未定義函式引用。所有程式碼區塊均為可直接執行的完整內容。
