# 每日新聞抓取器

每天 07:00 自動抓取 AI 新聞與康健健康新聞，生成單一 HTML 檔案（每天覆蓋）。

## 檔案說明

| 檔案 | 用途 |
|------|------|
| `fetch_news.py` | 主要腳本：抓 RSS → 翻譯英文 → 生成 index.html |
| `github_rank.py` | GitHub 熱門專案排行：抓取＋篩選＋ETag 快取＋產生兩個排行榜 |
| `github_rank_cache.json` | GitHub 查詢快取（含 ETag 與上次排名），不納入版控 |
| `index.html` | 產出的新聞頁面（每天自動覆蓋） |
| `run_log.txt` | 抓取執行紀錄 |
| `deploy_log.txt` | Firebase 部署紀錄 |
| `run_hidden.vbs` | 隱藏式啟動器（排程呼叫它，全程不彈視窗） |
| `網址.txt` | 線上新聞網址（固定，每天自動更新內容） |
| `firebase.json` / `.firebaserc` | Firebase Hosting 設定（獨立 site：daily-ai-news-sk） |

## 線上網址

```
https://daily-ai-news-sk.web.app
```

## 手動執行

```powershell
C:\Users\TW-10\Documents\firebase雲端資料夾\.venv\Scripts\python.exe fetch_news.py
```

（需在 `每日AI新聞` 資料夾內執行，或先 `cd` 進來）

## GitHub 熱門欄

第 4 個分頁，資料來自 GitHub Search API（免金鑰，每天 4 次請求）：

| 欄位 | 邏輯 |
|------|------|
| ⭐ AI 應用星數 Top 5 | `topic:ai`／`topic:llm`／`topic:agent` 合併去重，排除 awesome／roadmap／tutorial 等清單類，依星數取前 5 |
| 🚀 近 30 天爆款 Top 5 | 同上但三個 topic 都要有，且建立於 90 天內；不足 5 個時自動放寬到 60／90 天（實際天數顯示於標題） |

- 卡片上的 `↑2` 表示比上次抓取上升 2 名
- 卡片描述顯示為中文翻譯，下方小字保留英文原文（僅在 description 為英文時才翻譯）
- 譯文存在 `github_rank_cache.json` 的 `translations` 欄位，repo 沒換人就重用舊譯不重翻；翻譯失敗則退回只顯示英文
- 查詢帶 ETag 條件式請求：資料沒變時 GitHub 回 304，不計入 rate limit、不下載內容，直接沿用 `github_rank_cache.json`
- 想提高限額可設定環境變數 `GITHUB_TOKEN`
- 抓取失敗時沿用快取舊資料並在頁面顯示警示，不影響其他分頁

## 新聞來源（皆為 AI 專屬 RSS）

| 來源 | 語言 | 網址 |
|------|------|------|
| iThome（AI 分類） | 中文 | https://www.ithome.com.tw/rss/cat/ai |
| 科技新報（AI 分類） | 中文 | https://technews.tw/category/ai/feed/ |
| TechCrunch AI | 英文（自動翻中文） | https://techcrunch.com/category/artificial-intelligence/feed/ |
| MIT Technology Review | 英文（自動翻中文） | https://www.technologyreview.com/feed/ |

> 註：原本想用的 INSIDE 已停用 RSS（各網址皆 404），故以 iThome 替代。

## 健康欄來源（康健）

健康分頁來源為康健官網 API（`https://api-ch.commonhealth.com.tw/api/v3.0`，非 RSS）：

| 區塊 | 端點 | 說明 |
|------|------|------|
| 最新健康內容 | `/api/v3.0/latest_article/channel/focus/list?page=1&limit=10` | 全部頻道最新 10 篇 |
| 熱門話題 | `/api/v3.0/theme/online` | 每日輪播主題（每天 00:00 換檔），內文全列 |

> API 需帶 `api-key` header（康健前端公開 client key，定義於 `fetch_news.py` 的 `API_CH_KEY`）。

## 排程任務

- 名稱：`每日AI新聞抓取`
- 觸發：每天 07:00（電腦若關機，開機後自動補跑）
- 執行步驟：排程呼叫 `wscript.exe run_hidden.vbs`，由 VBS 以「視窗完全隱藏」方式依序執行：
  1. `.venv\Scripts\python.exe fetch_news.py`（抓取＋翻譯＋生成 HTML）
  2. `firebase deploy --only hosting --project opencode-sk`（部署到線上網址）
- 完全不會彈出黑視窗、不搶鍵盤焦點，不影響你使用電腦
- 調整時間：開啟「工作排程器」→ 工作排程器程式庫 → 每日AI新聞抓取 → 內容

## 可調整參數（fetch_news.py 頂部）

| 參數 | 預設 | 說明 |
|------|------|------|
| `HOURS_WINDOW` | 30 | 只抓最近 30 小時的新聞 |
| `MAX_PER_FEED` | 6 | 每個來源最多幾則 |
| `FEEDS` | 4 家 | 增減來源直接改這裡 |

## GitHub 欄翻譯參數（github_rank.py 頂部）

| 參數 | 預設 | 說明 |
|------|------|------|
| `TOP_N` | 5 | 每個排行榜顯示幾個專案（也是每日最多翻譯幾筆） |
| `CACHE_FILE` | `github_rank_cache.json` | 快取檔名（內含 `translations` 譯文欄位） |

## 常見問題

- **翻譯品質有機器感**：目前用免費 Google 翻譯端點，零成本。想要品質更好可改用 OpenAI API（需金鑰，每次成本極低）。
- **某個來源抓不到**：看 `run_log.txt`，或手動執行看錯誤訊息。
- **想加來源**：在 `FEEDS` 加一筆 `{"name": "...", "lang": "zh/en", "url": "...rss網址"}` 即可。
