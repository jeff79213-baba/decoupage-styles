# 設計：GitHub 專案排行 description 中文翻譯

- 建立日期：2026-10-01
- 專案資料夾：`每日AI新聞`（每日 AI 新聞網站）
- 影響檔案：`github_rank.py`、`github_rank_cache.json` 快取結構、`test_news.py`、`README.md`

## 目標

GitHub 排行分頁（`📈 GitHub 排行`）目前只顯示 GitHub API 回傳的英文 `description`，使用者在不懂英文的情況下無法快速判斷專案在做什麼。

本設計讓每一張 GitHub 卡片都顯示**中文翻譯描述**為主、**原文描述**（不保證是英文）為輔。

## 非目標

- 不翻譯 `full_name`（owner/repo 是識別碼，翻譯會失去對應 GitHub 的功能）
- 不翻譯新聞分頁（既有 `translate_if_english` 已處理）
- 不更動翻譯服務（沿用既有的 Google `translate_a/single` 免金鑰方案）
- 不新增任何 CSS 樣式定義（複用 `.summary` 與 `.orig`）

## 顯示形式

沿用新聞卡片既有的雙語排版風格：

```html
<div class='card gh-card'>
  <div class='gh-rank'>1</div>
  <div class='gh-main'>
    <a href='...' target='_blank' rel='noopener'>owner/repo</a>
    <span class='gh-move'>↑2</span>
    <div class='summary'>中文翻譯描述</div>      <!-- 主文字 -->
    <div class='orig'>原始描述（不一定是英文）</div>  <!-- 小字灰體 -->
    <div class='meta'>...</div>
  </div>
</div>
```

- `.summary` 與 `.orig` 兩個 CSS class 已存在於 `fetch_news.py` 的 `CSS` 常數（`.orig{color:var(--muted);font-size:12px;...}`），**不需新增 CSS**。
- `github_rank.GH_CSS` 只在需要時補 GitHub 專屬樣式，本設計不需要補。

## 翻譯範圍與判斷

- 只翻譯 `description`。
- 用 `is_english(text, threshold=0.5)` 判斷，條件是 `latin / (latin + cjk) > 0.5`；只有為**假**才跳過、不呼叫翻譯 API。
  - ⚠️ **實測修正**：0.5 是「拉丁字母比例門檻」，不是真正的語言偵測。一段以中文為主、但含足夠英文字元的描述（例如中文描述裡帶品牌名 `MemoryBridge`）仍會被判定為英文而**照樣翻譯**。實測 10 張卡片中有 2 張的原文本來就是簡體中文（`jiabaobei/memory-bridge`、`See-Sol-Lab/DeepSeekGUI`），仍被送翻。
  - 因此下方 `.orig` 小字固定是**原文**（不保證是英文），不能假設它一定是英文。
- `description` 為空字串 → 不翻譯、不產生任何描述行。
- 全站共 10 張卡片（top 5 + hot 5），單次執行最多 10 次翻譯請求。

## 模組相依

`fetch_news.py` 在模組層級 `import github_rank`，因此 `github_rank.py` **不可**反向 `import fetch_news`（循環相依）。

解法：把 `is_english()` 與 `google_translate()` 兩個純函式**複製**到 `github_rank.py`。

- 兩個函式皆為無狀態純函式，各約 15 行，複製成本低
- `dict-chrome-ex` → `gtx` 的兩段式 fallback 沿用 `fetch_news.py`
- ⚠️ **實作修正（原設計此處有誤）**：headers **不**沿用 `fetch_news.py` 的 `UA`。該模組的 `UA` 是為 GitHub API 設計的（`User-Agent: daily-ai-news` + `Accept: application/vnd.github+json`），Google 翻譯端點不接受這種 API 導向的 UA。`github_rank.py` 因此另設專用的 `TRANSLATE_UA`（`Mozilla/5.0 (Windows NT 10.0; Win64; x64) … Chrome/126.0 Safari/537.36`），只帶在翻譯請求上；GitHub Search 請求仍用原本的 `UA`，兩者刻意分開。
- 測試以 `mock.patch("github_rank.google_translate")` 注入，不影響 `fetch_news` 既有測試

## 快取設計

`github_rank_cache.json` 新增頂層 key `translations`：

```json
{
  "updated_at": "2026-10-01 07:00",
  "queries": { "...": "不變" },
  "ranks":    { "top": [], "hot": [] },
  "translations": {
    "owner/repo-a": {"source": "English description…", "zh": "中文翻譯…"},
    "owner/repo-b": {"source": "English description…", "zh": "中文翻譯…"}
  }
}
```

- key = `full_name`，value = `{source, zh}`
- `source` 存**當時翻譯時的英文原文**，作為失效判斷依據

### 為什麼存 `source` 而不只存 `zh`

repo 的 description 會被作者更新。若只存 `full_name → zh`，description 一變就永遠顯示舊譯文。存 `source` 就能比對：原文不同 → 重新翻譯。

### 重用規則

| 情況 | 動作 | 網路請求 |
|------|------|---------|
| 快取有 `full_name`，且 `source` == 目前 `description` | 直接重用 `zh` | 0 |
| 快取有 `full_name`，但 `source` != 目前 `description` | 重新翻譯並覆寫 | 1 |
| 快取無此 `full_name`，且 `is_english()` 為真 | 翻譯並寫入 | 1 |
| 快取無此 `full_name`，且非英文 | 不翻譯，`desc_zh` 留空 | 0 |
| 翻譯失敗（兩個 client 都例外或回傳空） | `desc_zh` 留空，**不寫入快取** | 2（失敗） |

翻譯失敗不寫入快取的用意：下次執行還會重試；若寫入空字串則永久卡在無翻譯狀態。

### `translations` 的生命週期

- 每日寫入整份 `translations`（與現有 `queries` / `ranks` 整份覆寫的策略一致）
- 只保留本輪進榜的 repo 條目，離榜的 repo 條目自然消失
- 檔案體積估計：10 筆 × 約 200 bytes = 約 2 KB，對現有 28 KB 快取影響可忽略

## `cache_is_valid()` 更新

在既有驗證閘之後新增 `translations` 檢查：

```
if "translations" in data:
    translations = data["translations"]
    非 dict          -> False
    每個 value 非 dict -> False
    "source" 非 str  -> False
    "zh" 非 str      -> False
```

沿用現有作廢策略：驗證閘不過 → **整份快取作廢重抓**，不做部分救回。

向後相容：舊快取沒有 `translations` key → 驗證通過（用 `in` 判斷而非必填），本次執行重新翻譯並寫入。

## 新增函式

### `is_english(text, threshold=0.5)` — `github_rank.py`

複製自 `fetch_news.py`。統計 ASCII 字母數與 CJK 字母數，回傳 `latin / total > threshold`。空字串回傳 `False`。

### `google_translate(text, src="en", dst="zh-TW")` — `github_rank.py`

複製自 `fetch_news.py`。依序嘗試 `dict-chrome-ex`、`gtx` 兩個 client，全部失敗回傳原文字串。

### `translate_repos(repos, translations)` → `list[dict]`

```python
def translate_repos(repos, translations):
    """為 repos 補上 desc_zh 中文翻譯，translations 原地更新。"""
```

逐 repo 處理，回傳**新的 repo dict 列表**（不原地修改傳入的 `repos`）：

- `desc` = `repo.get("description")`，`name` = `repo.get("full_name")`
- `desc` 空 → `desc_zh = ""`，跳過
- 命中快取且 `entry["source"] == desc` → `desc_zh = entry["zh"]`，跳過
- `is_english(desc)` 為假 → `desc_zh = ""`，跳過
- 呼叫 `google_translate(desc)`；結果等於 `desc` 或為空 → `desc_zh = ""`，不寫快取
- 否則 `desc_zh = 譯文`，寫入 `translations[name] = {"source": desc, "zh": 譯文}`

`description` 欄位本身**保持英文原值不變**，供 `.orig` 顯示。

### `gh_card_html()` 修改

現有：

```python
desc_html = f"<div class='summary'>{html.escape(desc)}</div>" if desc else ""
```

改為：

```python
zh = repo.get("desc_zh") or ""
if zh:
    desc_html = (f"<div class='summary'>{html.escape(zh)}</div>"
                 f"<div class='orig'>{html.escape(desc)}</div>")
elif desc:
    desc_html = f"<div class='summary'>{html.escape(desc)}</div>"
else:
    desc_html = ""
```

兩個分支都用 `html.escape()` 包裹，維持既有 XSS 防護。

## 主流程插入點

`fetch_github_rank()` 現有流程：

```python
top = apply_moves(top, ...)
hot = apply_moves(hot, ...)

stale = failed == len(plan)
updated_at = ...
save_cache(cache_path, {
    "updated_at": updated_at,
    "queries": new_queries,
    "ranks": {...},
})
```

改為在 `apply_moves` 之後、`save_cache` 之前插入：

```python
translations = cache.get("translations") or {}
if not isinstance(translations, dict):
    translations = {}

top = translate_repos(top, translations)
hot = translate_repos(hot, translations)

save_cache(cache_path, {
    "updated_at": updated_at,
    "queries": new_queries,
    "ranks": {...},
    "translations": translations,
})
```

- 翻譯在 `apply_moves` 之後 → repo dict 已帶 `move`，`translate_repos` 用 `dict(repo)` 複製時不會遺失
- `top` 與 `hot` 有重疊 repo 時會翻譯兩次，但第二次命中快取（`translations` 已更新）→ 實際只呼叫一次網路請求
- 整段包在 `fetch_news.py` 既有的 `try/except` 內，翻譯失敗不會中斷整條新聞流程

## 邊界情況

| 情況 | 行為 |
|------|------|
| `description` 為空 | 只顯示名稱與 meta，不顯示描述行 |
| 原文以中文為主但含英文（如中文描述帶品牌名 `MemoryBridge`） | `is_english()` 仍為真（拉丁字母比例 > 0.5），**照樣翻譯**；`.summary` 放譯文、`.orig` 放中文原文 |
| 原文為純中文（latin 比例 ≤ 0.5） | `is_english()` 為假，不呼叫翻譯，只顯示原文（`.summary`），無 `.orig` 行 |
| Google 翻譯失敗 | `desc_zh` 空，卡片退回只顯示原文描述（不一定是英文） |
| 翻譯結果與原文完全相同 | 視為失敗，`desc_zh` 空 |
| 快取 `translations` 型別錯誤，或欄位內任一筆畸形 | **整份快取作廢重抓**（`cache_is_valid` 回 False，四個 ETag 與兩份 ranks 全部丟棄），不是只捨棄 `translations` 這一個欄位 |
| repo 離榜 | 下次執行時 `translations` 整份覆寫，條目消失 |
| repo 更新 description | `source` 不符 → 重新翻譯 |
| Google API 延遲 | 既有 `timeout=15`，逾時視為失敗 |
| 全部翻譯失敗 | 頁面照常顯示原文描述，功能降級不中斷 |

## 測試補齊（`test_news.py`）

沿用現有 `unittest` 風格，`github_rank` 相關測試以 `gh.` 前綴操作。

| 測試類別（`test_news.py` 實作） | 覆蓋重點 |
|----------|----------|
| `TestGithubIsEnglish` | 英文為真、中文為假、混雜比例、空字串／`None`／無字母、`threshold` 參數 |
| `TestGithubGoogleTranslate` | mock `requests.get` 回傳譯文、兩個 client 逐段 fallback、全部失敗回傳原文、使用瀏覽器 UA 而非 GitHub API UA、預設目標語言 `zh-TW` |
| `TestTranslateRepos` | 快取命中零網路請求且不覆寫、`source` 變動重翻、非英文不呼叫翻譯、翻譯失敗／譯文等於原文／譯文只有空白皆視為失敗且不寫快取、`translations` 畸形時忽略該筆、不就地修改傳入的 `repos`、無 `full_name` 不寫入 `None` key、重複 repo 只翻一次 |
| `TestCacheIsValid` | 合法 `translations` 回 True；`translations` 非 dict／value 非 dict／`source` 或 `zh` 非 str／key 非 str 一律回 False；舊快取無此 key、空 dict 回 True |
| `TestBuildGithubHtml` | 卡片同時輸出 `.summary`（中文）與 `.orig`（原文）、`.summary` 在 `.orig` 之前、無／空／`None` 的 `desc_zh` 只輸出原文、中文譯文的 HTML 跳脫、譯文不截斷、端到端含 `desc_zh` 的資料 |

> ⚠️ 原設計列出 10 個測試類別，實作後收斂為上列 5 類：`TestGoogleTranslateGithub` 更名為 `TestGithubGoogleTranslate`，其餘 8 類的案例併入 `TestTranslateRepos`、`TestCacheIsValid`、`TestBuildGithubHtml`。涵蓋範圍等於或優於原計畫——原表列出的每一個案例都仍然存在，只是歸類方式不同（另有原設計未預期的補強：畸形 `translations` 條目的忽略、`None` 快取 key 防護、空白譯文不汙染快取、專用 UA 斷言）。`test_news.py` 全數 279 項測試通過。

執行：

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe -m unittest test_news -v
```

## 網路請求影響

| 項目 | 數量 |
|------|------|
| 每次執行新增翻譯請求 | 0～10（僅新進榜 repo，且 `is_english()` 為真） |
| 既有翻譯請求（新聞分頁） | 不變 |
| GitHub Search API | 不變（4 次） |

翻譯流量全部打在 Google 翻譯端點上，對 GitHub 的匿名 rate limit **零影響**。

## 已知取捨

1. **函式複製而非共用模組**：`is_english` / `google_translate` 在兩個檔案各一份。未來若要消除重複，可抽成 `translate_util.py`，但不屬本設計範圍。
2. **Google 免金鑰翻譯**：沿用既有做法，非官方 API 無 SLA。已用快取降低請求頻率，且失敗不影響出頁。
3. **譯文品質（實測確認的已知限制，不修正）**：免費 Google 端點除了語氣生硬，還有兩類實際發生過的問題：
   - **繁簡混雜**：同一則譯文可能一部分繁體、一部分簡體（例如 `n8n` 那張卡片出現「将视觉构建与定制相结合」）。
   - **AI 領域用語誤譯**：`agent` → 「代理商」、`agent harness` → 「代理利用」（語意被摧毀），也有專案被譯成「龍蝦方式」之類的無意義結果。

   這是免費端點的固有限制，修不掉的：重試會得到同樣結果；加一道簡→繁轉換需要新相依套件，而且會把品牌名（`OpenAI`、`LangChain`…）也一併轉錯。設計上的緩解是 **`.orig` 小字永遠保留原文**，使用者可直接對照；README 的常見問題也據實列出這兩項。
4. **全有全無的快取驗證**：`translations` 只要有一點結構異常，`cache_is_valid()` 就整份快取作廢（本文件「`cache_is_valid()` 更新」一節原本就這樣寫），四個 ETag 與兩份 ranks 都得重抓。取捨理由是部分救回快取的複雜度遠高於收益——快取只有幾十 KB，重抓成本低。

## 後續可延伸（不在本設計範圍）

- 手動修正特定 repo 的譯文（在地 override 對照表）
- 翻譯 `full_name` 加上中文用途說明
- 譯文長度截斷（Google 可能回傳比原文長的結果）