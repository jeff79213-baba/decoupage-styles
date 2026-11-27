# -*- coding: utf-8 -*-
"""每日 AI 新聞 — 純函式單元測試（stdlib unittest）
執行：python -m unittest test_news -v
"""
import sys
import os
import io
import contextlib
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_news as fn
import github_rank as gh

TW = timezone(timedelta(hours=8))


class TestMatchBrands(unittest.TestCase):
    def test_gemini(self):
        self.assertEqual(fn.match_brands("Gemini 新功能上線", ""), ["Gemini"])

    def test_chatgpt_openai(self):
        self.assertEqual(fn.match_brands("ChatGPT 推出新版本", ""), ["ChatGPT"])

    def test_case_insensitive(self):
        self.assertEqual(fn.match_brands("GEMINI 大更新", ""), ["Gemini"])

    def test_claude(self):
        self.assertEqual(fn.match_brands("Claude 3.7", ""), ["Claude"])

    def test_multiple_brands(self):
        got = set(fn.match_brands("Gemini vs ChatGPT", ""))
        self.assertEqual(got, {"Gemini", "ChatGPT"})

    def test_match_in_summary(self):
        self.assertEqual(fn.match_brands("某標題", "Anthropic 發表新模型"), ["Claude"])

    def test_no_match(self):
        self.assertEqual(fn.match_brands("台積電先進製程", ""), [])

    def test_other_brands(self):
        self.assertEqual(fn.match_brands("DeepSeek 發布新模型", ""), ["其他"])


class TestMergeAgentItems(unittest.TestCase):
    def item(self, title, link, time, brands, source="S"):
        return {"title": title, "link": link, "summary": "", "time": time,
                "brands": brands, "source": source}

    def test_dedupe_by_link(self):
        a = self.item("A", "http://x", None, ["Gemini"])
        b = self.item("B", "http://x", None, ["Claude"])
        self.assertEqual(len(fn.merge_agent_items([a, b])), 1)

    def test_sort_by_time_desc(self):
        old = self.item("old", "http://1", datetime(2026, 8, 14, 10, 0, tzinfo=TW), ["Gemini"])
        new = self.item("new", "http://2", datetime(2026, 8, 15, 10, 0, tzinfo=TW), ["ChatGPT"])
        out = fn.merge_agent_items([old, new])
        self.assertEqual([i["title"] for i in out], ["new", "old"])

    def test_skips_non_brand_items(self):
        it = self.item("台積電", "http://1", None, [])
        self.assertEqual(fn.merge_agent_items([it]), [])


class TestAgentQuery(unittest.TestCase):
    def test_contains_brand_keywords(self):
        q = fn.agent_query()
        self.assertIn("Gemini", q)
        self.assertIn("ChatGPT", q)
        self.assertIn("Claude", q)
        self.assertIn(" OR ", q)
        self.assertNotIn('"其他"', q)
        self.assertIn("deepseek", q.lower())


class TestIsEnglish(unittest.TestCase):
    def test_english_detected(self):
        self.assertTrue(fn.is_english("Neocloud Lambda secures $1B in debt to buy more chips"))
        self.assertTrue(fn.is_english("An Anthropic researcher just gave us a peek at self-improving AI"))

    def test_chinese_not_detected(self):
        self.assertFalse(fn.is_english("台積電先進製程 晶圓代工增溫，需求回溫"))

    def test_mixed_chinese_title_not_detected(self):
        self.assertFalse(fn.is_english("ChatGPT續宰AI流量龍頭 泰國全球排名第26"))

    def test_mixed_openai_title_not_detected(self):
        self.assertFalse(fn.is_english("OpenAI提出網路集體防禦行動，獲Google、Anthropic及微軟等上百家企業呼應"))

    def test_empty_false(self):
        self.assertFalse(fn.is_english(""))

    def test_zh_google_news_title_with_publisher_suffix(self):
        title = "創作者因推廣Claude慘遭「微取消」，她說使用AI正成社會禁忌 - Business Insider Taiwan"
        self.assertTrue(fn.is_english(title, 0.5))
        self.assertFalse(fn.is_english(title, 0.8))


class TestTranslateIfEnglish(unittest.TestCase):
    def test_translates_english_keeps_orig(self):
        item = {"title": "Neocloud secures $1B", "summary": "English summary here", "link": "http://x"}
        with mock.patch("fetch_news.google_translate", return_value="中文翻譯") as mt:
            fn.translate_if_english(item, "en")
        self.assertEqual(item["title"], "中文翻譯")
        self.assertEqual(item["summary"], "中文翻譯")
        self.assertEqual(item["orig"], {"title": "Neocloud secures $1B", "summary": "English summary here"})
        self.assertEqual(mt.call_count, 2)

    def test_zh_item_with_publisher_suffix_untouched(self):
        item = {"title": "創作者因推廣Claude慘遭「微取消」，她說使用AI正成社會禁忌 - Business Insider Taiwan",
                "summary": "她說使用AI正成社會禁忌 Business Insider Taiwan", "link": "http://x"}
        with mock.patch("fetch_news.google_translate", side_effect=AssertionError("不應呼叫翻譯")):
            fn.translate_if_english(item, "zh")
        self.assertEqual(item["title"], "創作者因推廣Claude慘遭「微取消」，她說使用AI正成社會禁忌 - Business Insider Taiwan")
        self.assertNotIn("orig", item)

    def test_pure_english_title_translated_even_in_zh_feed(self):
        item = {"title": "Researcher shows how Claude Code can be tricked by asking it to summarize a website",
                "summary": "A short English summary here.", "link": "http://x"}
        with mock.patch("fetch_news.google_translate", return_value="中文翻譯") as mt:
            fn.translate_if_english(item, "zh")
        self.assertEqual(item["title"], "中文翻譯")
        self.assertEqual(item["orig"]["title"], "Researcher shows how Claude Code can be tricked by asking it to summarize a website")

    def test_translation_failure_no_orig(self):
        item = {"title": "Neocloud secures $1B", "summary": "English summary here", "link": "http://x"}
        with mock.patch("fetch_news.google_translate", side_effect=lambda s: s):
            fn.translate_if_english(item)
        self.assertEqual(item["title"], "Neocloud secures $1B")
        self.assertNotIn("orig", item)

    def test_chinese_item_untouched(self):
        item = {"title": "台積電先進製程 需求回溫", "summary": "晶圓代工出貨成長", "link": "http://x"}
        with mock.patch("fetch_news.google_translate", side_effect=AssertionError("不應呼叫翻譯")):
            fn.translate_if_english(item)
        self.assertEqual(item["title"], "台積電先進製程 需求回溫")
        self.assertNotIn("orig", item)


class TestGoogleTranslate(unittest.TestCase):
    def test_falls_back_when_first_client_blocked(self):
        calls = []

        def fake_get(url, params=None, headers=None, timeout=None):
            calls.append(params["client"])

            class R:
                pass

            r = R()
            if params["client"] == "dict-chrome-ex":
                r.raise_for_status = lambda: (_ for _ in ()).throw(
                    Exception("429 Too Many Requests")
                )
            else:
                r.raise_for_status = lambda: None
                r.json = lambda: [[["你好世界", "Hello world", None, None]]]
            return r

        with mock.patch("fetch_news.requests.get", side_effect=fake_get):
            result = fn.google_translate("Hello world")
        self.assertEqual(result, "你好世界")
        self.assertEqual(calls, ["dict-chrome-ex", "gtx"])

    def test_returns_original_on_all_fail(self):
        with mock.patch("fetch_news.requests.get", side_effect=Exception("network down")):
            self.assertEqual(fn.google_translate("Hello world"), "Hello world")


class TestChTime(unittest.TestCase):
    def test_parses_valid_datetime(self):
        dt = fn.parse_ch_time("2026-09-04 14:27:08")
        self.assertEqual(dt, datetime(2026, 9, 4, 14, 27, 8, tzinfo=TW))

    def test_invalid_returns_none(self):
        self.assertIsNone(fn.parse_ch_time("not a date"))
        self.assertIsNone(fn.parse_ch_time(""))
        self.assertIsNone(fn.parse_ch_time(None))


class TestChArticle(unittest.TestCase):
    def _raw(self, **over):
        base = {"id": 1, "type": "article", "item_id": 94534,
                "title": "兩大癲癇藥成做菜辛香料？",
                "preface": "前言摘要", "item_datetime": "2026-09-04 14:27:08",
                "channel_name": "生活智慧", "link": "https://www.commonhealth.com.tw/article/94534"}
        base.update(over)
        return base

    def test_parses_article_fields(self):
        a = fn.parse_ch_article(self._raw())
        self.assertEqual(a["title"], "兩大癲癇藥成做菜辛香料？")
        self.assertEqual(a["link"], "https://www.commonhealth.com.tw/article/94534")
        self.assertEqual(a["summary"], "前言摘要")
        self.assertEqual(a["channel"], "生活智慧")
        self.assertEqual(a["time"], datetime(2026, 9, 4, 14, 27, 8, tzinfo=TW))

    def test_skips_non_article_type(self):
        expert = {"id": 1, "type": "expert", "title": "專家", "link": "http://x"}
        self.assertIsNone(fn.parse_ch_article(expert))

    def test_skips_missing_title(self):
        self.assertIsNone(fn.parse_ch_article(self._raw(title="   ")))

    def test_bad_time_gives_none(self):
        a = fn.parse_ch_article(self._raw(item_datetime="bad"))
        self.assertIsNone(a["time"])


class TestChApi(unittest.TestCase):
    def test_latest_failure_returns_empty(self):
        with mock.patch("fetch_news.ch_api_get", return_value={}):
            self.assertEqual(fn.fetch_ch_latest(), [])

    def test_latest_parses_filters_and_sorts(self):
        data = {"items": {"list": [
            {"type": "article", "title": "舊新聞", "preface": "p",
             "item_datetime": "2026-09-03 10:00:00", "channel_name": "醫療", "link": "http://a"},
            {"type": "article", "title": "新新聞", "preface": "q",
             "item_datetime": "2026-09-04 10:00:00", "channel_name": "運動", "link": "http://b"},
            {"type": "expert", "title": "要跳過", "preface": "", "id": 99},
        ]}}
        with mock.patch("fetch_news.ch_api_get", return_value=data):
            items = fn.fetch_ch_latest()
        self.assertEqual([i["title"] for i in items], ["新新聞", "舊新聞"])
        self.assertEqual(items[0]["channel"], "運動")

    def test_theme_failure_returns_empty_tuple(self):
        with mock.patch("fetch_news.ch_api_get", return_value={}):
            self.assertEqual(fn.fetch_ch_theme(), (None, None, []))

    def test_theme_parses(self):
        data = {"items": {"title": "AI上工你準備好了嗎？", "description": "主題描述",
                          "items": [
                              {"type": "article", "title": "主題文", "preface": "s",
                               "item_datetime": "2026-04-15 16:30:25", "channel_name": "醫療",
                               "link": "http://t"}]}}
        with mock.patch("fetch_news.ch_api_get", return_value=data):
            title, desc, items = fn.fetch_ch_theme()
        self.assertEqual(title, "AI上工你準備好了嗎？")
        self.assertEqual(desc, "主題描述")
        self.assertEqual([i["title"] for i in items], ["主題文"])


class TestBuildHealthHtml(unittest.TestCase):
    def _item(self, title, channel="營養", time=None):
        return {"title": title, "link": "http://c", "summary": "摘要",
                "time": time, "channel": channel}

    def test_latest_section(self):
        html = fn.build_health_html([self._item("健康文章")], None, None, [])
        self.assertIn("最新健康內容", html)
        self.assertIn("健康文章", html)
        self.assertIn("康健", html)
        self.assertIn("營養", html)

    def test_theme_section(self):
        html = fn.build_health_html([], "AI上工你準備好了嗎？", "主題描述",
                                    [self._item("主題文章", "運動")])
        self.assertIn("熱門話題：AI上工你準備好了嗎？", html)
        self.assertIn("主題文章", html)
        self.assertIn("主題描述", html)

    def test_empty_state(self):
        html = fn.build_health_html([], None, None, [])
        self.assertIn("今天抓不到康健內容，請稍後再試。", html)
        self.assertIn("今天抓不到熱門話題，請稍後再試。", html)


class TestBuildPageHtml(unittest.TestCase):
    def test_page_has_tabs_and_agent_badges(self):
        results = {
            "iThome": [{"title": "一般新聞", "link": "http://a", "summary": "", "time": None,
                        "source": "iThome", "brands": []}],
        }
        agent = [{"title": "Gemini 更新", "link": "http://b", "summary": "", "time": None,
                  "brands": ["Gemini"], "source": "Google News"}]
        html = fn.build_page_html(results, agent, "2026-08-15 00:00")
        self.assertIn('data-tab="ai-news"', html)
        self.assertIn('data-tab="ai-agent"', html)
        self.assertIn("switchTab('ai-news')", html)
        self.assertIn("brand-tag", html)
        self.assertIn("Gemini", html)
        self.assertIn("Google News", html)
        self.assertIn("一般新聞", html)

    def test_empty_agent_message(self):
        html = fn.build_page_html({}, [], "2026-08-15 00:00")
        self.assertIn("今天沒有抓到品牌 AI 新聞", html)

    def test_bilingual_item_renders_orig(self):
        results = {
            "TechCrunch AI": [{"title": "中文標題", "summary": "中文摘要", "link": "http://a",
                               "time": None, "source": "TechCrunch AI", "brands": [],
                               "orig": {"title": "English title", "summary": "English summary"}}],
        }
        html = fn.build_page_html(results, [], "2026-08-29 00:00")
        self.assertIn("class='orig'", html)
        self.assertIn("English title", html)
        self.assertIn("English summary", html)

    def test_chinese_item_no_orig_line(self):
        results = {
            "iThome": [{"title": "一般新聞", "summary": "一般摘要", "link": "http://a",
                        "time": None, "source": "iThome", "brands": []}],
        }
        html = fn.build_page_html(results, [], "2026-08-29 00:00")
        self.assertNotIn("class='orig'", html)

    def test_agent_bilingual_renders_orig(self):
        agent = [{"title": "中文標題", "summary": "中文摘要", "link": "http://b", "time": None,
                  "brands": ["Gemini"], "source": "Google News",
                  "orig": {"title": "English title", "summary": "English summary"}}]
        html = fn.build_page_html({}, agent, "2026-08-29 00:00")
        self.assertIn("English title", html)
        self.assertIn("English summary", html)

    def test_page_has_health_tab_and_panel(self):
        health = {"latest": [{"title": "健康文章", "link": "http://c", "summary": "摘要",
                              "time": None, "channel": "營養"}],
                  "theme_title": "AI上工你準備好了嗎？", "theme_desc": "主題描述",
                  "theme_items": [{"title": "主題文章", "link": "http://d", "summary": "",
                                   "time": None, "channel": "醫療"}]}
        html = fn.build_page_html({}, [], "2026-09-05 00:00", health=health)
        self.assertIn('data-tab="health"', html)
        self.assertIn('id="health"', html)
        self.assertIn("最新健康內容", html)
        self.assertIn("熱門話題：AI上工你準備好了嗎？", html)
        self.assertIn("健康文章", html)
        self.assertIn("主題文章", html)
        self.assertIn("每日新聞", html)
        self.assertNotIn("每日 AI 新聞", html)

    def test_health_none_renders_empty_state(self):
        html = fn.build_page_html({}, [], "2026-09-05 00:00")
        self.assertIn('data-tab="health"', html)
        self.assertIn("今天抓不到康健內容", html)


class TestBuildQuery(unittest.TestCase):
    def test_single_topic_with_star_threshold(self):
        self.assertEqual(gh.build_query(["ai"], 1000), "topic:ai stars:>1000")

    def test_multiple_topics_are_anded(self):
        q = gh.build_query(["ai", "llm", "agent"], 50)
        self.assertEqual(q, "topic:ai topic:llm topic:agent stars:>50")

    def test_created_after_appended(self):
        q = gh.build_query(["ai"], 50, created_after="2026-06-26")
        self.assertEqual(q, "topic:ai stars:>50 created:>=2026-06-26")

    def test_created_after_none_omitted(self):
        self.assertNotIn("created:", gh.build_query(["ai"], 50))


class TestBuildSearchUrl(unittest.TestCase):
    def test_contains_sort_order_and_per_page(self):
        url, headers = gh.build_search_url("topic:ai stars:>1000")
        self.assertTrue(url.startswith(gh.GITHUB_SEARCH_URL + "?"))
        self.assertIn("sort=stars", url)
        self.assertIn("order=desc", url)
        self.assertIn(f"per_page={gh.FETCH_PER_QUERY}", url)
        self.assertIn("topic%3Aai", url)

    def test_etag_becomes_if_none_match(self):
        _, headers = gh.build_search_url("q", etag='W/"abc"')
        self.assertEqual(headers["If-None-Match"], 'W/"abc"')

    def test_no_etag_no_conditional_header(self):
        _, headers = gh.build_search_url("q")
        self.assertNotIn("If-None-Match", headers)

    def test_user_agent_always_present(self):
        _, headers = gh.build_search_url("q")
        self.assertEqual(headers["User-Agent"], "daily-ai-news")

    def test_no_token_means_no_authorization(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            _, headers = gh.build_search_url("q")
        self.assertNotIn("Authorization", headers)

    def test_token_env_adds_authorization(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "ghp_test"}, clear=True):
            _, headers = gh.build_search_url("q")
        self.assertEqual(headers["Authorization"], "Bearer ghp_test")


class TestParseRepo(unittest.TestCase):
    def item(self, **kw):
        base = {"full_name": "owner/repo", "html_url": "https://github.com/owner/repo",
                "description": "A tool", "language": "Python",
                "stargazers_count": 1234, "forks_count": 56,
                "created_at": "2026-08-01T10:00:00Z"}
        base.update(kw)
        return base

    def test_maps_all_fields(self):
        r = gh.parse_repo(self.item())
        self.assertEqual(r["full_name"], "owner/repo")
        self.assertEqual(r["html_url"], "https://github.com/owner/repo")
        self.assertEqual(r["description"], "A tool")
        self.assertEqual(r["language"], "Python")
        self.assertEqual(r["stars"], 1234)
        self.assertEqual(r["forks"], 56)
        self.assertEqual(r["created_at"], "2026-08-01T10:00:00Z")

    def test_missing_full_name_returns_none(self):
        self.assertIsNone(gh.parse_repo(self.item(full_name="")))

    def test_non_dict_returns_none(self):
        self.assertIsNone(gh.parse_repo("not a dict"))

    def test_null_counters_become_zero(self):
        r = gh.parse_repo(self.item(stargazers_count=None, forks_count=None, language=None))
        self.assertEqual(r["stars"], 0)
        self.assertEqual(r["forks"], 0)
        self.assertEqual(r["language"], "")


class TestCleanDescription(unittest.TestCase):
    def test_collapses_whitespace(self):
        self.assertEqual(gh.clean_description("a  b\n c"), "a b c")

    def test_truncates_with_ellipsis(self):
        got = gh.clean_description("x" * 200, limit=20)
        self.assertTrue(got.endswith("…"))
        self.assertEqual(len(got), 21)

    def test_none_returns_empty(self):
        self.assertEqual(gh.clean_description(None), "")


class TestFmtStars(unittest.TestCase):
    def test_thousand_separator(self):
        self.assertEqual(gh.fmt_stars(45231), "45,231")

    def test_zero(self):
        self.assertEqual(gh.fmt_stars(0), "0")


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
        text = "AI toolkit 繁體中文翻譯工具"
        self.assertTrue(gh.is_english(text, 0.5))
        self.assertFalse(gh.is_english(text, 0.8))

    def test_mostly_chinese_with_latin_brand_is_not_english(self):
        self.assertFalse(gh.is_english("OpenAI 開放新的模型 API 與相關應用範例"))

    def test_mostly_english_with_chinese_brand_is_english(self):
        # 23 個拉丁字母 / 5 個漢字 = 0.821：含真實漢字，仍以拉丁字母為主
        self.assertTrue(gh.is_english("以 LangChain 為核心的 agent framework"))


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

    def test_empty_payload_falls_through_to_second_client(self):
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(params["client"])
            if params["client"] == "dict-chrome-ex":
                return _FakeGoogleResponse([[]])
            return _FakeGoogleResponse([[["譯文"]]])

        with mock.patch.object(gh.requests, "get", side_effect=get):
            self.assertEqual(gh.google_translate("source"), "譯文")
        self.assertEqual(calls, ["dict-chrome-ex", "gtx"])

    def test_all_segments_empty_falls_through_to_second_client(self):
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(params["client"])
            if params["client"] == "dict-chrome-ex":
                return _FakeGoogleResponse([[None, [], ["", "x", None, None]]])
            return _FakeGoogleResponse([[["譯文"]]])

        with mock.patch.object(gh.requests, "get", side_effect=get):
            self.assertEqual(gh.google_translate("source"), "譯文")
        self.assertEqual(calls, ["dict-chrome-ex", "gtx"])

    def test_empty_payload_from_both_clients_returns_original(self):
        with mock.patch.object(gh.requests, "get",
                               return_value=_FakeGoogleResponse([[]])) as get:
            self.assertEqual(gh.google_translate("source text"), "source text")
        self.assertEqual(get.call_count, 2)

    def test_returns_original_when_all_clients_fail(self):
        with mock.patch.object(gh.requests, "get", side_effect=RuntimeError("down")):
            self.assertEqual(gh.google_translate("source text"), "source text")

    def test_sends_browser_user_agent_not_github_accept(self):
        with mock.patch.object(gh.requests, "get",
                               return_value=_FakeGoogleResponse([[["譯文"]]])) as get:
            gh.google_translate("source")
        headers = get.call_args.kwargs["headers"]
        self.assertEqual(headers["User-Agent"], gh.TRANSLATE_UA["User-Agent"])
        self.assertIn("Mozilla/5.0", headers["User-Agent"])
        self.assertNotIn("Accept", headers)
        self.assertNotIn("daily-ai-news", headers["User-Agent"])

    def test_empty_text_returns_empty_string(self):
        with mock.patch.object(gh.requests, "get") as get:
            self.assertEqual(gh.google_translate(""), "")
        get.assert_not_called()

    def test_targets_zh_tw_by_default(self):
        payload = [[["譯文"]]]
        with mock.patch.object(gh.requests, "get", return_value=_FakeGoogleResponse(payload)) as get:
            gh.google_translate("source")
        kwargs = get.call_args.kwargs
        self.assertEqual(kwargs["params"]["tl"], "zh-TW")
        self.assertEqual(kwargs["params"]["sl"], "en")
        self.assertEqual(kwargs["params"]["dt"], "t")
        self.assertEqual(kwargs["params"]["q"], "source")
        self.assertEqual(kwargs["timeout"], 15)

    def test_dst_argument_overrides_target_language(self):
        payload = [[["译文"]]]
        with mock.patch.object(gh.requests, "get", return_value=_FakeGoogleResponse(payload)) as get:
            gh.google_translate("source", dst="zh-CN")
        kwargs = get.call_args.kwargs
        self.assertEqual(kwargs["params"]["tl"], "zh-CN")
        self.assertEqual(kwargs["params"]["sl"], "en")
        self.assertEqual(kwargs["params"]["dt"], "t")
        self.assertEqual(kwargs["timeout"], 15)


class TestIsExcluded(unittest.TestCase):
    def test_awesome_prefix_excluded(self):
        self.assertTrue(gh.is_excluded({"full_name": "owner/awesome-ai", "description": "清單"}))

    def test_keyword_in_description_excluded(self):
        self.assertTrue(gh.is_excluded({"full_name": "owner/tool", "description": "A ROADMAP for AI"}))

    def test_normal_app_not_excluded(self):
        self.assertFalse(gh.is_excluded({"full_name": "owner/agent-cli",
                                         "description": "Run AI agents from the terminal"}))

    def test_missing_fields_not_excluded(self):
        self.assertFalse(gh.is_excluded({}))


class TestMergeRepos(unittest.TestCase):
    def r(self, name, stars):
        return {"full_name": name, "description": "", "language": "", "stars": stars,
                "forks": 0, "html_url": "", "created_at": "2026-01-01T00:00:00Z"}

    def test_dedupes_across_lists(self):
        out = gh.merge_repos([[self.r("a/1", 10)], [self.r("a/1", 10), self.r("b/2", 5)]])
        self.assertEqual([x["full_name"] for x in out], ["a/1", "b/2"])

    def test_drops_excluded(self):
        out = gh.merge_repos([[self.r("a/awesome-x", 999), self.r("b/2", 5)]])
        self.assertEqual([x["full_name"] for x in out], ["b/2"])

    def test_sorted_by_stars_desc(self):
        out = gh.merge_repos([[self.r("a/1", 10), self.r("b/2", 500)]])
        self.assertEqual([x["full_name"] for x in out], ["b/2", "a/1"])

    def test_tie_broken_by_name_ascending(self):
        out = gh.merge_repos([[self.r("z/last", 100), self.r("a/first", 100)]])
        self.assertEqual([x["full_name"] for x in out], ["a/first", "z/last"])

    def test_none_list_tolerated(self):
        out = gh.merge_repos([None, [self.r("a/1", 1)]])
        self.assertEqual(len(out), 1)


class TestPickTop(unittest.TestCase):
    def r(self, name, stars):
        return {"full_name": name, "stars": stars}

    def test_takes_first_five(self):
        repos = [self.r(f"a/{i}", 100 - i) for i in range(9)]
        self.assertEqual(len(gh.pick_top(repos)), 5)

    def test_keeps_input_order(self):
        repos = [self.r("a/1", 10), self.r("b/2", 20)]
        self.assertEqual([x["full_name"] for x in gh.pick_top(repos)], ["a/1", "b/2"])

    def test_fewer_than_five_returns_all(self):
        self.assertEqual(len(gh.pick_top([self.r("a/1", 1)])), 1)

    def test_empty(self):
        self.assertEqual(gh.pick_top([]), [])

    def test_zero_returns_empty(self):
        repos = [self.r("a/1", 10), self.r("b/2", 20)]
        self.assertEqual(gh.pick_top(repos, n=0), [])

    def test_negative_returns_empty(self):
        repos = [self.r("a/1", 10), self.r("b/2", 20)]
        self.assertEqual(gh.pick_top(repos, n=-1), [])


class TestParseCreated(unittest.TestCase):
    def test_parses_github_timestamp(self):
        got = gh.parse_created("2026-08-01T10:00:00Z")
        self.assertEqual(got.year, 2026)
        self.assertEqual(got.tzinfo, timezone.utc)

    def test_invalid_returns_none(self):
        self.assertIsNone(gh.parse_created("not a date"))

    def test_none_returns_none(self):
        self.assertIsNone(gh.parse_created(None))


class TestRepoAgeDays(unittest.TestCase):
    def test_age_from_now(self):
        repo = {"created_at": "2026-08-26T00:00:00Z"}
        now = datetime(2026, 9, 25, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(gh.repo_age_days(repo, now), 30)

    def test_unparsable_returns_none(self):
        self.assertIsNone(gh.repo_age_days({"created_at": ""}, datetime.now(TW)))


class TestPickHot(unittest.TestCase):
    NOW = datetime(2026, 9, 25, 0, 0, tzinfo=timezone.utc)

    def repo(self, name, age_days, stars):
        created = (self.NOW - timedelta(days=age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"full_name": name, "created_at": created, "stars": stars}

    def test_uses_30_day_window_when_full(self):
        repos = [self.repo(f"a/{i}", 10, 100 + i) for i in range(6)]
        picked, days = gh.pick_hot(repos, self.NOW)
        self.assertEqual(days, 30)
        self.assertEqual(len(picked), 5)

    def test_widens_to_60_days_when_30_insufficient(self):
        repos = [self.repo("old/60", 55, 10), self.repo("old/61", 58, 20),
                 self.repo("new/5", 5, 30), self.repo("new/6", 6, 40),
                 self.repo("new/7", 7, 50)]
        picked, days = gh.pick_hot(repos, self.NOW)
        self.assertEqual(days, 60)
        self.assertEqual(len(picked), 5)

    def test_widens_to_90_days_when_60_insufficient(self):
        repos = [self.repo("a/70", 70, 10), self.repo("b/80", 80, 20),
                 self.repo("c/85", 85, 30), self.repo("d/88", 88, 40)]
        picked, days = gh.pick_hot(repos, self.NOW)
        self.assertEqual(days, 90)
        self.assertEqual(len(picked), 4)

    def test_beyond_longest_window_excluded(self):
        repos = [self.repo("old/200", 200, 999), self.repo("new/1", 1, 10)]
        picked, days = gh.pick_hot(repos, self.NOW)
        self.assertEqual([x["full_name"] for x in picked], ["new/1"])
        self.assertEqual(days, 30)

    def test_empty_repos(self):
        picked, days = gh.pick_hot([], self.NOW)
        self.assertEqual(picked, [])
        self.assertEqual(days, 30)

    def test_preserves_sorted_input_order(self):
        # pick_hot 不自行排序；排序由呼叫端的 merge_repos 負責，此處只驗證順序不被破壞
        repos = [self.repo("b/high", 5, 900), self.repo("c/mid", 6, 100),
                 self.repo("d/x", 7, 50), self.repo("a/low", 8, 10), self.repo("e/y", 9, 5)]
        picked, _ = gh.pick_hot(repos, self.NOW)
        self.assertEqual([x["full_name"] for x in picked],
                         ["b/high", "c/mid", "d/x", "a/low", "e/y"])

    def test_unparsable_created_at_excluded_from_huge_window(self):
        repos = [{"full_name": "bad/empty", "created_at": "", "stars": 100},
                 {"full_name": "bad/text", "created_at": "not a date", "stars": 90}]
        picked, _ = gh.pick_hot(repos, self.NOW)
        self.assertEqual(picked, [])
        picked, days = gh.pick_hot(repos, self.NOW, windows=[10 ** 9])
        self.assertEqual(picked, [])
        self.assertEqual(days, 10 ** 9)

    def test_zero_returns_empty_default_window(self):
        picked, days = gh.pick_hot([self.repo("a/1", 5, 100)], self.NOW, n=0)
        self.assertEqual(picked, [])
        self.assertEqual(days, 30)


class TestRankMoves(unittest.TestCase):
    def test_rose_and_fell_by_one(self):
        self.assertEqual(gh.rank_moves(["b", "a"], ["a", "b"]), {"b": "↑1", "a": "↓1"})

    def test_big_jump_uses_double_arrow(self):
        moves = gh.rank_moves(["e", "b", "c", "d", "a"], ["a", "b", "c", "d", "e"])
        self.assertEqual(moves["e"], "↑↑4")

    def test_unchanged_position_not_shown(self):
        self.assertEqual(gh.rank_moves(["a", "b"], ["a", "b"]), {})

    def test_new_repo_not_shown(self):
        self.assertEqual(gh.rank_moves(["new", "a"], ["a", "b"]), {"a": "↓1"})

    def test_missing_repo_not_shown(self):
        self.assertEqual(gh.rank_moves(["a"], ["a", "b"]), {})

    def test_no_previous_data_gives_nothing(self):
        self.assertEqual(gh.rank_moves(["a", "b"], None), {})


class TestApplyMoves(unittest.TestCase):
    def test_adds_move_field(self):
        out = gh.apply_moves([{"full_name": "a/1"}], {"a/1": "↑2"})
        self.assertEqual(out[0]["move"], "↑2")

    def test_missing_move_is_empty_string(self):
        out = gh.apply_moves([{"full_name": "a/1"}], {})
        self.assertEqual(out[0]["move"], "")

    def test_does_not_mutate_input(self):
        src = [{"full_name": "a/1"}]
        gh.apply_moves(src, {"a/1": "↑2"})
        self.assertNotIn("move", src[0])


class _FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("no json payload")
        return self._payload


class _FakeSession:
    def __init__(self, response=None, exc=None):
        self._response = response
        self._exc = exc
        self.calls = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append({"url": url, "headers": headers or {}, "timeout": timeout})
        if self._exc:
            raise self._exc
        return self._response


def gh_item(name="owner/repo", stars=100):
    return {"full_name": name, "html_url": f"https://github.com/{name}",
            "description": "d", "language": "Python", "stargazers_count": stars,
            "forks_count": 1, "created_at": "2026-09-01T00:00:00Z"}


class TestLoadCache(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "_tmp_gh_cache.json")
        self.addCleanup(lambda: os.path.exists(self.tmp) and os.remove(self.tmp))

    def test_missing_file_returns_empty(self):
        self.assertEqual(gh.load_cache(self.tmp), {})

    def test_broken_json_returns_empty(self):
        with open(self.tmp, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(gh.load_cache(self.tmp), {})

    def test_non_dict_json_returns_empty(self):
        with open(self.tmp, "w", encoding="utf-8") as f:
            f.write("[1, 2]")
        self.assertEqual(gh.load_cache(self.tmp), {})

    def test_roundtrip(self):
        gh.save_cache(self.tmp, {"updated_at": "x", "queries": {}})
        self.assertEqual(gh.load_cache(self.tmp), {"updated_at": "x", "queries": {}})


class TestSaveCache(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "_tmp_gh_cache.json")
        self.addCleanup(lambda: os.path.exists(self.tmp) and os.remove(self.tmp))
        self.addCleanup(lambda: os.path.exists(self.tmp + ".tmp")
                        and os.remove(self.tmp + ".tmp"))

    def test_creates_file(self):
        gh.save_cache(self.tmp, {"a": 1})
        self.assertTrue(os.path.exists(self.tmp))

    def test_no_temp_file_left_behind(self):
        gh.save_cache(self.tmp, {"a": 1})
        self.assertFalse(os.path.exists(self.tmp + ".tmp"))

    def test_unicode_preserved(self):
        gh.save_cache(self.tmp, {"desc": "中文"})
        self.assertEqual(gh.load_cache(self.tmp)["desc"], "中文")

    def test_write_failure_does_not_raise(self):
        gh.save_cache(os.path.join(self.tmp, "nested", "x.json"), {"a": 1})

    def test_serialization_failure_does_not_raise_or_leave_temp(self):
        gh.save_cache(self.tmp, {"bad": object()})
        self.assertFalse(os.path.exists(self.tmp + ".tmp"))

    def test_serialization_failure_preserves_existing_file(self):
        with open(self.tmp, "w", encoding="utf-8") as f:
            f.write('{"old": true}')
        gh.save_cache(self.tmp, {"bad": object()})
        with open(self.tmp, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"old": true}')


class TestSearchReposOk(unittest.TestCase):
    def test_returns_parsed_repos(self):
        sess = _FakeSession(_FakeResponse(200, {"items": [gh_item()]}))
        repos, etag = gh.search_repos("topic:ai", session=sess)
        self.assertEqual(len(repos), 1)
        self.assertEqual(repos[0]["full_name"], "owner/repo")
        self.assertEqual(etag, None)

    def test_returns_response_etag(self):
        resp = _FakeResponse(200, {"items": []}, headers={"ETag": 'W/"e1"'})
        _, etag = gh.search_repos("q", session=_FakeSession(resp))
        self.assertEqual(etag, 'W/"e1"')

    def test_skips_items_without_full_name(self):
        sess = _FakeSession(_FakeResponse(200, {"items": [gh_item(), {"full_name": ""}]}))
        repos, _ = gh.search_repos("q", session=sess)
        self.assertEqual(len(repos), 1)

    def test_skips_item_with_missing_full_name_key(self):
        item = gh_item()
        del item["full_name"]
        sess = _FakeSession(_FakeResponse(200, {"items": [gh_item(), item]}))
        repos, _ = gh.search_repos("q", session=sess)
        self.assertEqual(len(repos), 1)

    def test_passes_timeout(self):
        sess = _FakeSession(_FakeResponse(200, {"items": []}))
        gh.search_repos("q", session=sess)
        self.assertEqual(sess.calls[0]["timeout"], 20)


class TestSearchReposNotModified(unittest.TestCase):
    def test_304_returns_none_and_etag(self):
        resp = _FakeResponse(304, None)
        repos, etag = gh.search_repos("q", etag='W/"old"', session=_FakeSession(resp))
        self.assertIsNone(repos)
        self.assertEqual(etag, 'W/"old"')

    def test_sends_if_none_match(self):
        sess = _FakeSession(_FakeResponse(304, None))
        gh.search_repos("q", etag='W/"old"', session=sess)
        self.assertEqual(sess.calls[0]["headers"]["If-None-Match"], 'W/"old"')


class TestSearchReposErrors(unittest.TestCase):
    def test_timeout_returns_none_none(self):
        repos, etag = gh.search_repos("q", session=_FakeSession(exc=Exception("timeout")))
        self.assertIsNone(repos)
        self.assertIsNone(etag)

    def test_403_returns_none_none(self):
        repos, etag = gh.search_repos("q", session=_FakeSession(_FakeResponse(403, None)))
        self.assertIsNone(repos)
        self.assertIsNone(etag)

    def test_422_returns_none_none(self):
        repos, etag = gh.search_repos("q", session=_FakeSession(_FakeResponse(422, None)))
        self.assertIsNone(repos)
        self.assertIsNone(etag)

    def test_500_returns_none_none(self):
        repos, etag = gh.search_repos("q", session=_FakeSession(_FakeResponse(500, None)))
        self.assertIsNone(repos)
        self.assertIsNone(etag)

    def test_bad_json_returns_none_none(self):
        sess = _FakeSession(_FakeResponse(200, None))
        repos, etag = gh.search_repos("q", session=sess)
        self.assertIsNone(repos)
        self.assertIsNone(etag)

    def test_non_dict_items_returns_none_none(self):
        sess = _FakeSession(_FakeResponse(200, {"items": 7}))
        repos, etag = gh.search_repos("q", session=sess)
        self.assertIsNone(repos)
        self.assertIsNone(etag)

    def test_array_payload_returns_none_none(self):
        sess = _FakeSession(_FakeResponse(200, [1, 2]))
        repos, etag = gh.search_repos("q", session=sess)
        self.assertIsNone(repos)
        self.assertIsNone(etag)

    def test_missing_items_returns_success_with_etag(self):
        sess = _FakeSession(_FakeResponse(200, {}, headers={"ETag": 'W/"empty"'}))
        self.assertEqual(gh.search_repos("q", session=sess), ([], 'W/"empty"'))

    def test_null_items_returns_success_with_etag(self):
        sess = _FakeSession(_FakeResponse(200, {"items": None},
                                           headers={"ETag": 'W/"empty"'}))
        self.assertEqual(gh.search_repos("q", session=sess), ([], 'W/"empty"'))

    def test_malformed_repo_field_returns_none_none(self):
        item = gh_item()
        item["stargazers_count"] = "abc"
        sess = _FakeSession(_FakeResponse(200, {"items": [item]}))
        repos, etag = gh.search_repos("q", session=sess)
        self.assertIsNone(repos)
        self.assertIsNone(etag)


def gh_repo(name="owner/repo", stars=100, age_days=5):
    created = (datetime(2026, 9, 25, tzinfo=timezone.utc) - timedelta(days=age_days))
    return {"full_name": name, "html_url": f"https://github.com/{name}",
            "description": "d", "language": "Python", "stars": stars, "forks": 1,
            "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ")}


class TestCacheIsValid(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "_tmp_gh_cache.json")
        self.addCleanup(lambda: os.path.exists(self.tmp) and os.remove(self.tmp))
        self.addCleanup(lambda: os.path.exists(self.tmp + ".tmp")
                        and os.remove(self.tmp + ".tmp"))

    def test_empty_dict_is_invalid(self):
        self.assertFalse(gh.cache_is_valid({}))

    def test_cache_written_by_fetch_github_rank_is_valid(self):
        now = datetime(2026, 9, 25, 7, 0, tzinfo=TW)
        # 翻譯 stub 成回傳原文，否則 fetch_github_rank 會真的連 Google 翻譯端點
        with mock.patch.object(gh, "search_repos",
                               return_value=([gh_repo()], 'W/"e"')), \
                mock.patch.object(gh, "google_translate",
                                  side_effect=lambda t, *a, **k: t):
            gh.fetch_github_rank(now=now, cache_path=self.tmp)
        self.assertTrue(gh.cache_is_valid(gh.load_cache(self.tmp)))

    def test_queries_list_is_invalid(self):
        self.assertFalse(gh.cache_is_valid({"queries": []}))

    def test_query_entry_string_is_invalid(self):
        self.assertFalse(gh.cache_is_valid({"queries": {"topic_ai": "bad"}}))

    def test_query_entry_missing_repos_is_invalid(self):
        cache = {"queries": {"topic_ai": {"etag": 'W/"e"'}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_query_entry_with_non_string_etag_is_invalid(self):
        cache = {"queries": {"topic_ai": {"etag": 7, "repos": []}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_query_entry_with_empty_repos_is_valid(self):
        cache = {"queries": {"topic_ai": {"etag": None, "repos": []}}}
        self.assertTrue(gh.cache_is_valid(cache))

    def test_repos_with_non_dict_is_invalid(self):
        cache = {"queries": {"topic_ai": {"repos": ["bad"]}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_repo_missing_full_name_is_invalid(self):
        repo = gh_repo()
        del repo["full_name"]
        cache = {"queries": {"topic_ai": {"repos": [repo]}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_repo_with_string_stars_is_invalid(self):
        repo = gh_repo(stars="bad")
        cache = {"queries": {"topic_ai": {"repos": [repo]}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_repo_with_non_string_description_is_invalid(self):
        # 非 str 的 description 會餵進 is_english() 拋 TypeError，
        # 被 fetch_news 的例外處理吃掉後整個 GitHub 分頁消失一整天。
        repo = gh_repo()
        repo["description"] = 123
        cache = {"queries": {"topic_ai": {"repos": [repo]}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_repo_missing_description_is_invalid(self):
        repo = gh_repo()
        del repo["description"]
        cache = {"queries": {"topic_ai": {"repos": [repo]}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_valid_cache_survives_translate_repos_and_card_render(self):
        # 端到端防線：一份通過驗證閘的快取必須真的能走完翻譯與卡片輸出，
        # 驗證閘與下游消費者之間不允許有落差。
        cache = {"queries": {"topic_ai": {"etag": None, "repos": [gh_repo()]}}}
        self.assertTrue(gh.cache_is_valid(cache))
        with mock.patch("github_rank.google_translate", return_value="譯文"):
            repos = gh.translate_repos(cache["queries"]["topic_ai"]["repos"],
                                       cache.setdefault("translations", {}))
        html = gh.build_github_html({"top": repos, "hot": []})
        self.assertIn("gh-card", html)

    def test_ranks_list_is_invalid(self):
        self.assertFalse(gh.cache_is_valid({"queries": {}, "ranks": []}))

    def test_string_rank_list_is_invalid(self):
        cache = {"queries": {}, "ranks": {"top": "owner/repo"}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_rank_list_with_non_string_is_invalid(self):
        cache = {"queries": {}, "ranks": {"top": [{}]}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_integer_updated_at_is_invalid(self):
        self.assertFalse(gh.cache_is_valid({"queries": {}, "updated_at": 1}))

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

    def test_translation_nested_value_list_is_invalid(self):
        cache = {"queries": {}, "translations": {"owner/repo": ["An agent", "一個代理"]}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_translation_with_dict_source_is_invalid(self):
        cache = {"queries": {}, "translations": {
            "owner/repo": {"source": {"text": "An agent"}, "zh": "一個代理"}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_translation_with_dict_zh_is_invalid(self):
        cache = {"queries": {}, "translations": {
            "owner/repo": {"source": "An agent", "zh": {"zh": "一個代理"}}}}
        self.assertFalse(gh.cache_is_valid(cache))

    def test_translations_string_is_invalid(self):
        self.assertFalse(gh.cache_is_valid({"queries": {}, "translations": "bad"}))


class TestFetchQueryCached(unittest.TestCase):
    def test_ok_returns_fresh_repos(self):
        with mock.patch.object(gh, "search_repos", return_value=([{"full_name": "a/1"}], 'W/"e"')):
            repos, status, etag = gh.fetch_query_cached("topic_ai", "q", {})
        self.assertEqual(status, "ok")
        self.assertEqual(repos[0]["full_name"], "a/1")
        self.assertEqual(etag, 'W/"e"')

    def test_304_falls_back_to_cache(self):
        cache = {"queries": {"topic_ai": {"etag": 'W/"old"', "repos": [{"full_name": "a/1"}]}}}
        with mock.patch.object(gh, "search_repos", return_value=(None, 'W/"old"')):
            repos, status, etag = gh.fetch_query_cached("topic_ai", "q", cache)
        self.assertEqual(status, "not_modified")
        self.assertEqual(repos[0]["full_name"], "a/1")

    def test_error_falls_back_to_cache(self):
        cache = {"queries": {"topic_ai": {"etag": 'W/"old"', "repos": [{"full_name": "a/1"}]}}}
        with mock.patch.object(gh, "search_repos", return_value=(None, None)):
            repos, status, etag = gh.fetch_query_cached("topic_ai", "q", cache)
        self.assertEqual(status, "error")
        self.assertEqual(repos[0]["full_name"], "a/1")
        self.assertIsNone(etag)

    def test_error_with_no_cache_returns_empty(self):
        with mock.patch.object(gh, "search_repos", return_value=(None, None)):
            repos, status, _ = gh.fetch_query_cached("topic_ai", "q", {})
        self.assertEqual(repos, [])
        self.assertEqual(status, "error")


class TestFetchGithubRank(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "_tmp_gh_rank.json")
        # 先清掉上一輪（可能被中斷）殘留的快取與暫存檔，避免跨輪污染，
        # 也避免殘留檔讓測試誤判為「有舊快取可用」。
        for leftover in (self.tmp, self.tmp + ".tmp"):
            if os.path.exists(leftover):
                os.remove(leftover)
        self.addCleanup(lambda: os.path.exists(self.tmp) and os.remove(self.tmp))
        self.addCleanup(lambda: os.path.exists(self.tmp + ".tmp")
                        and os.remove(self.tmp + ".tmp"))
        # 整個類別一律 stub 翻譯，讓單元測試不連 Google 端點：套件必須離線且可重現，
        # 不能被 429、斷網或端點延遲影響。stub 回傳原文，等同正式環境「翻譯失敗」的
        # 實際行為；需要真的拿到譯文的測試會在方法內另外覆蓋這個 patch。
        translate_patch = mock.patch.object(
            gh, "google_translate", side_effect=lambda t, *a, **k: t)
        translate_patch.start()
        self.addCleanup(translate_patch.stop)
        self.now = datetime(2026, 9, 25, 7, 0, tzinfo=TW)

    def ok(self, repos, etag='W/"e"'):
        return mock.patch.object(gh, "search_repos", return_value=(repos, etag))

    def test_builds_top_and_hot_from_queries(self):
        with self.ok([gh_repo("a/top", 900, 200), gh_repo("a/hot", 800, 3)]):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertIn("a/top", [r["full_name"] for r in data["top"]])
        self.assertEqual([r["full_name"] for r in data["hot"]], ["a/hot"])
        self.assertEqual(data["hot_days"], 30)
        self.assertFalse(data["stale"])

    def test_excludes_list_repos_from_top(self):
        repos = [gh_repo("a/awesome-list", 9999, 200), gh_repo("a/real", 100, 200)]
        with self.ok(repos):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual([r["full_name"] for r in data["top"]], ["a/real"])

    def test_uses_four_queries(self):
        with self.ok([]) as m:
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(m.call_count, 4)

    def test_writes_cache_with_ranks(self):
        with self.ok([gh_repo("a/one", 500, 3)]):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertIn("a/one", cache["ranks"]["top"])
        self.assertIn("topic_ai", cache["queries"])
        self.assertIn("recent", cache["queries"])

    def test_all_fail_marks_stale_and_uses_old_cache(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {"topic_ai": {"etag": None, "repos": [gh_repo("a/old", 300, 200)]},
                        "topic_llm": {"etag": None, "repos": []},
                        "topic_agent": {"etag": None, "repos": []},
                        "recent": {"etag": None, "repos": []}},
            "ranks": {"top": ["a/old"], "hot": []},
        })
        with mock.patch.object(gh, "search_repos", return_value=(None, None)):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertTrue(data["stale"])
        self.assertEqual(data["updated_at"], "2026-09-24 07:00")
        self.assertEqual([r["full_name"] for r in data["top"]], ["a/old"])

    def test_all_fail_no_cache_returns_empty(self):
        with mock.patch.object(gh, "search_repos", return_value=(None, None)):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(data["top"], [])
        self.assertEqual(data["hot"], [])
        self.assertIsNone(data["updated_at"])
        self.assertFalse(data["stale"])

    def test_200_without_etag_is_successful_and_updates_timestamp(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {},
            "ranks": {},
        })
        response = _FakeResponse(200, {"items": []})
        with mock.patch.object(gh.requests, "get", return_value=response) as get:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(get.call_count, 4)
        self.assertFalse(data["stale"])
        self.assertEqual(data["updated_at"], "2026-09-25 07:00")

    def test_non_dict_ranks_falls_back_as_empty(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {},
            "ranks": ["oops"],
        })
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch.object(gh, "rank_moves", return_value={}) as moves:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual([r["full_name"] for r in data["top"]], ["a/one"])
        self.assertEqual([call.args[1] for call in moves.call_args_list], [[], []])

    def test_non_list_previous_ranks_falls_back_as_empty(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {},
            "ranks": {"top": "a/old", "hot": "a/old"},
        })
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch.object(gh, "rank_moves", return_value={}) as moves:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual([r["full_name"] for r in data["top"]], ["a/one"])
        self.assertEqual([call.args[1] for call in moves.call_args_list], [[], []])

    def test_malformed_cache_with_304_responses_uses_cold_start(self):
        seeded_etag = 'W/"malformed"'
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {
                "topic_ai": {"etag": seeded_etag, "repos": "not-a-list"},
            },
            "ranks": {},
        })
        with mock.patch.object(gh, "search_repos",
                               return_value=(None, seeded_etag)) as search:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertFalse(data["stale"])
        self.assertTrue(gh.cache_is_valid(cache))
        self.assertEqual(cache["queries"]["topic_ai"]["repos"], [])
        self.assertEqual(
            [call.args[1] for call in search.call_args_list],
            [None, None, None, None],
        )

    def test_query_missing_repos_with_304_responses_uses_cold_start(self):
        seeded_etag = 'W/"missing-repos"'
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {
                "topic_ai": {"etag": seeded_etag},
            },
            "ranks": {},
        })
        with mock.patch.object(gh, "search_repos",
                               return_value=(None, seeded_etag)) as search:
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertTrue(gh.cache_is_valid(cache))
        self.assertEqual(
            [call.args[1] for call in search.call_args_list],
            [None, None, None, None],
        )

    def test_partial_failure_uses_successful_data_without_stale(self):
        successful = {
            "topic:ai stars:>1000": [gh_repo("a/ai", 900, 200)],
            "topic:ai topic:llm topic:agent stars:>50 "
            "created:>=2026-06-27": [gh_repo("a/hot", 700, 3)],
        }

        def search(query, etag=None):
            if query in successful:
                return successful[query], None
            return None, None

        with mock.patch.object(gh, "search_repos", side_effect=search) as fetch:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(fetch.call_count, 4)
        self.assertFalse(data["stale"])
        self.assertEqual(data["updated_at"], "2026-09-25 07:00")
        self.assertIn("a/ai", [r["full_name"] for r in data["top"]])
        self.assertEqual([r["full_name"] for r in data["hot"]], ["a/hot"])

    def test_naive_now_uses_taiwan_twelve_hours_for_ninety_day_cutoff(self):
        naive_now = self.now.replace(tzinfo=None)
        with self.ok([]) as search, \
                mock.patch.object(gh, "pick_hot", wraps=gh.pick_hot) as pick_hot:
            gh.fetch_github_rank(now=naive_now, cache_path=self.tmp)
        recent_query = search.call_args_list[-1].args[0]
        actual_now = pick_hot.call_args.args[1]
        self.assertEqual(
            recent_query,
            "topic:ai topic:llm topic:agent stars:>50 created:>=2026-06-27",
        )
        self.assertEqual(actual_now.tzinfo, gh.TAIWAN_TZ)

    def test_obsolete_query_not_carried_to_new_cache(self):
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {
                "obsolete": {"etag": 'W/"old"', "repos": [gh_repo("a/old")]},
            },
            "ranks": {},
        })
        with self.ok([]):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertNotIn("obsolete", cache["queries"])
        self.assertEqual(
            set(cache["queries"]),
            {"topic_ai", "topic_llm", "topic_agent", "recent"},
        )

    def test_move_field_not_written_to_query_repos_cache(self):
        repo = gh_repo("a/one", 500, 3)
        gh.save_cache(self.tmp, {
            "updated_at": "2026-09-24 07:00",
            "queries": {},
            "ranks": {"top": ["a/old", "a/one"], "hot": ["a/old", "a/one"]},
        })
        with self.ok([repo]):
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertEqual(data["top"][0]["move"], "↑1")
        for entry in cache["queries"].values():
            for cached_repo in entry["repos"]:
                self.assertNotIn("move", cached_repo)

    def test_second_run_uses_etag_from_cache(self):
        with self.ok([gh_repo("a/one", 500, 3)]):
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        with self.ok(None) as m:
            gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(m.call_args_list[0][0][1], 'W/"e"')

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
        # 正式環境翻譯失敗時 google_translate 回傳的是「原文」而非空字串，
        # 這裡刻意模擬那條路徑（translate_repos 判定 zh == desc 就不寫回快取）。
        with self.ok([gh_repo("a/one", 500, 3)]), \
                mock.patch.object(gh, "google_translate",
                                  side_effect=lambda t, *a, **k: t):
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

    def test_hot_only_repo_translation_is_cached_after_prune(self):
        # 只有 recent 查詢回資料，star 榜必然是空的，專案只存在於爆款榜。
        # 這是關鍵：若專案同時在兩榜，star 榜那次的呼叫就會先寫進共用的快取物件，
        # 掩蓋「hot 用 dict(prior) 複製」或「裁切只留 top」這兩種退化。
        successful = {
            "topic:ai topic:llm topic:agent stars:>50 "
            "created:>=2026-06-27": [gh_repo("a/hotonly", 700, 3)],
        }

        def search(query, etag=None):
            if query in successful:
                return successful[query], None
            return None, None

        with mock.patch.object(gh, "search_repos", side_effect=search), \
                mock.patch.object(gh, "google_translate", return_value="譯文") as m:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertEqual(data["top"], [])
        self.assertEqual([r["full_name"] for r in data["hot"]], ["a/hotonly"])
        # star 榜空的是因為查不到，不該因此多翻譯一次
        self.assertEqual(m.call_count, 1)
        self.assertEqual(data["hot"][0]["desc_zh"], "譯文")
        # 譯文必須真的寫回快取：只在 top 欄的裁切會把它當成離榜專案丟掉，
        # 導致往後每次執行都要重新翻譯（多打網路請求 + 譯文無聲流失）。
        self.assertEqual(cache["translations"]["a/hotonly"], {"source": "d", "zh": "譯文"})

    def test_top_only_repo_translation_survives_prune(self):
        # 只有 topic_ai 回資料，recent 查詢失敗，專案只存在於星數榜。
        # 這是 test_hot_only_repo_translation_is_cached_after_prune 的鏡像，
        # 專門釘住裁切公式的 top 側：hot 側有測試護著，top 側若退化成只保留
        # hot 榜，top-only 專案的譯文會被當成離榜專案丟掉，每次執行都重新翻譯。
        successful = {
            "topic:ai stars:>1000": [gh_repo("a/toponly", 900, 200)],
        }

        def search(query, etag=None):
            if query in successful:
                return successful[query], None
            return None, None

        with mock.patch.object(gh, "search_repos", side_effect=search), \
                mock.patch.object(gh, "google_translate", return_value="譯文") as m:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        cache = gh.load_cache(self.tmp)
        self.assertEqual([r["full_name"] for r in data["top"]], ["a/toponly"])
        self.assertEqual(data["hot"], [])
        # 爆款榜空的是因為查不到，該次 translate_repos 不該多翻譯一次
        self.assertEqual(m.call_count, 1)
        self.assertEqual(data["top"][0]["desc_zh"], "譯文")
        # 譯文必須真的寫回快取：裁切只留 hot 榜時會把它丟掉，
        # 導致往後每次執行都要重新翻譯（多打網路請求 + 譯文無聲流失）。
        self.assertEqual(cache["translations"]["a/toponly"], {"source": "d", "zh": "譯文"})

    def test_both_boards_share_one_translations_object(self):
        # 兩榜都非空且是不同專案，「共用同一個快取物件」才有意義：
        # 若某次呼叫傳的是 dict(prior) 複本，那次翻譯寫進的譯文會隨複本被丟掉，
        # 永遠不寫回快取（譯文無聲流失 + 每天重複打網路請求）。
        successful = {
            "topic:ai stars:>1000": [gh_repo("a/toponly", 900, 200)],
            "topic:ai topic:llm topic:agent stars:>50 "
            "created:>=2026-06-27": [gh_repo("a/hotonly", 700, 3)],
        }

        def search(query, etag=None):
            if query in successful:
                return successful[query], None
            return None, None

        with mock.patch.object(gh, "search_repos", side_effect=search), \
                mock.patch.object(gh, "google_translate", return_value="譯文"), \
                mock.patch.object(gh, "translate_repos",
                                  wraps=gh.translate_repos) as translate:
            data = gh.fetch_github_rank(now=self.now, cache_path=self.tmp)
        self.assertEqual(len(data["top"]), 1)
        self.assertEqual(len(data["hot"]), 1)
        # 兩榜都會呼叫 translate_repos（即使某一榜是空的清單也會呼叫）
        self.assertEqual(translate.call_count, 2)
        first, second = (c.args[1] for c in translate.call_args_list)
        self.assertIs(first, second)
        # 共用同一個物件的另一個證據：兩榜的譯文最後都落在它裡面
        self.assertEqual(set(first), {"a/toponly", "a/hotonly"})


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
        # 同時埋兩個 key：守衛若被拿掉，查詢鍵會是 full_name（owner/repo）
        # 或 `name = repo.get("full_name") or ""` 退化後的空字串，兩者都會命中，
        # desc_zh 就會被舊譯文蓋掉而失敗——此測試因此真的能辨識守衛。
        translations = {"owner/repo": {"source": "", "zh": "不該被重用的譯文"},
                        "": {"source": "", "zh": "不該被重用的譯文"}}
        before = {k: dict(v) for k, v in translations.items()}
        with mock.patch("github_rank.google_translate",
                        side_effect=AssertionError("不該呼叫翻譯")) as m:
            out = gh.translate_repos([self.repo(desc="")], translations)
        self.assertEqual(out[0]["desc_zh"], "")
        self.assertEqual(m.call_count, 0)
        # 空描述不該動到快取（既不重用也不寫回）
        self.assertEqual(translations, before)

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

    def test_whitespace_translation_counts_as_failure(self):
        # google_translate 沒有 strip()，Google 可能回傳純空白。
        # 這是真值，若當成功寫進快取，下次 source 未變就會一直重用它，
        # 卡片主文字變成永久空白列且不會自癒，因此必須視為失敗。
        translations = {}
        with mock.patch("github_rank.google_translate", return_value="   "):
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(out[0]["desc_zh"], "")
        self.assertEqual(translations, {})

    def test_whitespace_cached_translation_is_retranslated(self):
        # 既有快取若已含空白譯文，不得直接重用，必須重翻並覆蓋掉壞的條目。
        translations = {"owner/repo": {"source": "An agent that grows with you",
                                       "zh": "   "}}
        with mock.patch("github_rank.google_translate", return_value="一個會跟你成長的代理") as m:
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(m.call_count, 1)
        self.assertEqual(out[0]["desc_zh"], "一個會跟你成長的代理")
        self.assertEqual(translations["owner/repo"],
                         {"source": "An agent that grows with you",
                          "zh": "一個會跟你成長的代理"})

    def test_budget_exhaustion_stops_calling_translate(self):
        # Google 故障時最多 2 client × 15 秒 × 10 筆 ≈ 300 秒，
        # 每天都要重付；預算用完後不得再呼叫翻譯端點。
        repos = [self.repo() for _ in range(5)]
        for i, r in enumerate(repos):
            r["full_name"] = f"owner/repo{i}"
        buf = io.StringIO()
        with mock.patch("github_rank.time.monotonic",
                        side_effect=[0] + [1000] * 6), \
                mock.patch("github_rank.google_translate",
                           side_effect=AssertionError("預算用完後不應再翻譯")), \
                contextlib.redirect_stdout(buf):
            out = gh.translate_repos(repos, {}, budget=90)
        self.assertEqual([r["desc_zh"] for r in out], [""] * 5)
        self.assertIn("預算", buf.getvalue())

    def test_cached_translation_still_reused_after_budget_exhausted(self):
        # 預算用完只擋新翻譯，不能連零網路請求的快取重用一起擋掉，
        # 否則 Google 故障當天連原本譯好的專案都會退回英文。
        uncached = self.repo()
        uncached["full_name"] = "owner/new"
        cached_repo = self.repo()
        cached_repo["full_name"] = "owner/old"
        good = {"source": "An agent that grows with you", "zh": "譯文"}
        translations = {"owner/old": good}
        # 第一筆觸發預算用完，第二筆必須仍然重用快取。
        with mock.patch("github_rank.time.monotonic", side_effect=[0, 1000]), \
                mock.patch("github_rank.google_translate",
                           side_effect=AssertionError("預算用完後不應再翻譯")):
            out = gh.translate_repos([uncached, cached_repo], translations, budget=90)
        self.assertEqual(out[0]["desc_zh"], "")
        self.assertEqual(out[1]["desc_zh"], "譯文")
        self.assertEqual(translations["owner/old"], good)

    def test_budget_exhaustion_warns_only_once(self):
        repos = [self.repo() for _ in range(4)]
        for i, r in enumerate(repos):
            r["full_name"] = f"owner/repo{i}"
        buf = io.StringIO()
        with mock.patch("github_rank.time.monotonic",
                        side_effect=[0, 0] + [1000] * 8), \
                mock.patch("github_rank.google_translate", return_value="譯文"), \
                contextlib.redirect_stdout(buf):
            gh.translate_repos(repos, {}, budget=90)
        self.assertEqual(buf.getvalue().count("預算"), 1)

    def test_budget_zero_disables_the_limit(self):
        repos = [self.repo() for _ in range(3)]
        for i, r in enumerate(repos):
            r["full_name"] = f"owner/repo{i}"
        with mock.patch("github_rank.google_translate", return_value="譯文") as m:
            out = gh.translate_repos(repos, {}, budget=0)
        self.assertEqual(m.call_count, 3)
        self.assertEqual([r["desc_zh"] for r in out], ["譯文"] * 3)

    def test_malformed_cache_entry_is_ignored(self):
        translations = {"owner/repo": "bad"}
        with mock.patch("github_rank.google_translate", return_value="譯文"):
            out = gh.translate_repos([self.repo()], translations)
        self.assertEqual(out[0]["desc_zh"], "譯文")
        self.assertEqual(translations["owner/repo"],
                         {"source": "An agent that grows with you", "zh": "譯文"})

    def test_non_dict_translations_still_translates(self):
        # 容器非 dict（手改壞的快取）→ 當作空 dict，仍須正常翻譯且不丟例外。
        # 若拿掉 isinstance 守衛，list 會被 .get() 打中 AttributeError。
        with mock.patch("github_rank.google_translate", return_value="譯文") as m:
            out = gh.translate_repos([self.repo()], [])
        self.assertEqual(out[0]["desc_zh"], "譯文")
        self.assertEqual(m.call_count, 1)

    def test_non_dict_translations_warns_about_lost_writes(self):
        # 非 dict 無法原地更新，譯文不會寫回——這是靜默資料損失，必須有提示行，
        # 否則看起來像翻譯成功卻永遠不被快取。
        buf = io.StringIO()
        with mock.patch("github_rank.google_translate", return_value="譯文"), \
                contextlib.redirect_stdout(buf):
            gh.translate_repos([self.repo()], [])
        self.assertIn("[GitHub]", buf.getvalue())
        self.assertIn("translations", buf.getvalue())

    def test_dict_translations_emits_no_warning(self):
        buf = io.StringIO()
        with mock.patch("github_rank.google_translate", return_value="譯文"), \
                contextlib.redirect_stdout(buf):
            gh.translate_repos([self.repo()], {})
        self.assertEqual(buf.getvalue(), "")

    def test_repo_without_name_or_description_is_safe(self):
        # parse_repo 會擋掉沒有 full_name 的 repo，但 translate_repos 仍不該拋例外。
        repo = self.repo(desc="")
        del repo["full_name"]
        with mock.patch("github_rank.google_translate",
                        side_effect=AssertionError("不該呼叫翻譯")) as m:
            out = gh.translate_repos([repo], {})
        self.assertEqual(out[0]["desc_zh"], "")
        self.assertEqual(m.call_count, 0)

    def test_missing_full_name_never_writes_none_cache_key(self):
        # `or ""` 是防止 None 快取鍵的唯一防線：cache_is_valid 要求 key 為 str，
        # None 鍵會讓整份快取被判無效而每次全清。
        repo = self.repo()
        del repo["full_name"]
        translations = {}
        with mock.patch("github_rank.google_translate", return_value="譯文"):
            out = gh.translate_repos([repo], translations)
        self.assertEqual(out[0]["desc_zh"], "譯文")
        self.assertEqual(list(translations.keys()), [""])

    def test_does_not_mutate_input_repo(self):
        repo = self.repo()
        with mock.patch("github_rank.google_translate", return_value="譯文"):
            gh.translate_repos([repo], {})
        self.assertNotIn("desc_zh", repo)

    def test_empty_repos_returns_empty_list(self):
        # 單看回傳值分辨不了 `[] or []` 與 `[]`，所以另外釘住「零網路請求」。
        with mock.patch("github_rank.google_translate",
                        side_effect=AssertionError("不該呼叫翻譯")) as m:
            self.assertEqual(gh.translate_repos([], {}), [])
        self.assertEqual(m.call_count, 0)

    def test_none_repos_returns_empty_list(self):
        self.assertEqual(gh.translate_repos(None, {}), [])

    def test_duplicate_repo_translated_once(self):
        translations = {}
        with mock.patch("github_rank.google_translate", return_value="譯文") as m:
            gh.translate_repos([self.repo(), self.repo()], translations)
        self.assertEqual(m.call_count, 1)


class TestBuildGithubHtml(unittest.TestCase):
    def data(self, top=None, hot=None, hot_days=30, stale=False, updated_at=None):
        return {"top": top or [], "hot": hot or [], "hot_days": hot_days,
                "stale": stale, "updated_at": updated_at}

    def repo(self, name="owner/repo", stars=45231, forks=3204, language="Python",
             desc="An agent that grows with you", move=""):
        return {"full_name": name, "html_url": f"https://github.com/{name}",
                "description": desc, "language": language, "stars": stars,
                "forks": forks, "created_at": "2026-08-30T00:00:00Z", "move": move}

    def test_none_data_shows_failure_message(self):
        self.assertIn("今天抓不到 GitHub 資料，請稍後再試。", gh.build_github_html(None))

    def test_both_empty_shows_failure_message(self):
        self.assertIn("今天抓不到 GitHub 資料，請稍後再試。",
                      gh.build_github_html(self.data()))

    def test_top_section_heading(self):
        html = gh.build_github_html(self.data(top=[self.repo()]))
        self.assertIn("AI 應用星數 Top 1", html)
        self.assertIn("topic:ai / llm / agent", html)

    def test_hot_section_heading_shows_actual_days(self):
        html = gh.build_github_html(self.data(hot=[self.repo()], hot_days=60))
        self.assertIn("近 60 天爆款 Top 1", html)

    def test_stars_and_forks_formatted(self):
        html = gh.build_github_html(self.data(top=[self.repo()]))
        self.assertIn("45,231", html)
        self.assertIn("fork 3,204", html)

    def test_card_renders_repo_name_stars_and_forks(self):
        html = gh.gh_card_html(1, self.repo())
        self.assertIn("owner/repo", html)
        self.assertIn("★ 45,231", html)
        self.assertIn("fork 3,204", html)

    def test_card_default_omits_created_date(self):
        html = gh.gh_card_html(1, self.repo())
        self.assertNotIn("建立於", html)

    def test_card_show_date_includes_created_date(self):
        html = gh.gh_card_html(1, self.repo(), show_date=True)
        self.assertIn("建立於 2026-08-30", html)

    def test_rank_number_rendered(self):
        html = gh.build_github_html(self.data(top=[self.repo(), self.repo("b/two", 10)]))
        first_rank = "<div class='gh-rank'>1</div>"
        second_rank = "<div class='gh-rank'>2</div>"
        self.assertIn(first_rank, html)
        self.assertIn(second_rank, html)
        self.assertLess(html.index(first_rank), html.index(second_rank))

    def test_language_badge(self):
        html = gh.build_github_html(self.data(top=[self.repo()]))
        self.assertIn("<span class='badge'>Python</span>", html)

    def test_missing_language_renders_no_extra_badge(self):
        html = gh.build_github_html(self.data(top=[self.repo(language="")]))
        self.assertEqual(html.count("class='badge'"), 1)

    def test_description_rendered(self):
        html = gh.build_github_html(self.data(top=[self.repo()]))
        self.assertIn("An agent that grows with you", html)

    def test_empty_description_renders_no_summary_div(self):
        html = gh.build_github_html(self.data(top=[self.repo(desc="")]))
        self.assertNotIn("class='summary'", html)

    def test_created_date_only_in_hot_section(self):
        html = gh.build_github_html(self.data(top=[self.repo()], hot=[self.repo("b/two")]))
        top_part, hot_part = html.split("近 30 天爆款")
        self.assertNotIn("建立於", top_part)
        self.assertIn("建立於 2026-08-30", hot_part)

    def test_move_arrow_rendered(self):
        html = gh.build_github_html(self.data(top=[self.repo(move="↑2")]))
        self.assertIn("gh-move", html)
        self.assertIn("↑2", html)

    def test_double_arrow_rendered(self):
        html = gh.build_github_html(self.data(top=[self.repo(move="↑↑")]))
        self.assertIn("<span class='gh-move'>↑↑</span>", html)

    def test_down_arrow_rendered(self):
        html = gh.build_github_html(self.data(top=[self.repo(move="↓")]))
        self.assertIn("<span class='gh-move'>↓</span>", html)

    def test_missing_move_key_renders_no_move_element(self):
        repo = self.repo()
        del repo["move"]
        html = gh.build_github_html(self.data(top=[repo]))
        self.assertNotIn("gh-move", html)

    def test_none_move_renders_no_move_element(self):
        html = gh.build_github_html(self.data(top=[self.repo(move=None)]))
        self.assertNotIn("gh-move", html)

    def test_no_move_field_renders_no_move_div(self):
        repo = self.repo()
        repo["move"] = ""
        html = gh.build_github_html(self.data(top=[repo]))
        self.assertNotIn("gh-move", html)

    def test_stale_warning_shown(self):
        html = gh.build_github_html(self.data(top=[self.repo()], stale=True,
                                              updated_at="2026-09-24 07:00"))
        self.assertIn("今天更新失敗", html)
        self.assertIn("2026-09-24 07:00", html)

    def test_stale_warning_without_updated_at_uses_fallback(self):
        html = gh.build_github_html(self.data(top=[self.repo()], stale=True,
                                              updated_at=None))
        self.assertIn("今天更新失敗", html)
        self.assertIn("無記錄", html)

    def test_no_stale_warning_when_fresh(self):
        html = gh.build_github_html(self.data(top=[self.repo()], updated_at="2026-09-25 07:00"))
        self.assertNotIn("gh-warn", html)

    def test_top_empty_but_hot_present(self):
        html = gh.build_github_html(self.data(hot=[self.repo()]))
        self.assertIn("目前查不到符合條件的 AI 應用專案。", html)
        self.assertNotIn("今天抓不到 GitHub 資料", html)

    def test_hot_empty_but_top_present(self):
        html = gh.build_github_html(self.data(top=[self.repo()]))
        self.assertIn("目前查不到近期的 AI 專案。", html)

    def test_escapes_html_in_description(self):
        html = gh.build_github_html(self.data(top=[self.repo(desc="<script>alert(1)</script>")]))
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_escapes_html_in_repo_name(self):
        html = gh.build_github_html(self.data(top=[self.repo(name="<img src=x onerror=1>")]))
        self.assertNotIn("<img", html)

    def test_single_quote_in_url_cannot_break_attribute(self):
        hostile_url = "https://github.com/x' onmouseover='alert(1)"
        repo = self.repo()
        repo["html_url"] = hostile_url
        html = gh.build_github_html(self.data(top=[repo]))
        self.assertNotIn(hostile_url, html)
        self.assertNotIn("onmouseover='", html)
        self.assertIn("&#x27;", html)

    def test_single_quote_in_description_is_escaped(self):
        hostile_desc = "safe' onmouseover='alert(1)"
        html = gh.build_github_html(self.data(top=[self.repo(desc=hostile_desc)]))
        self.assertNotIn(hostile_desc, html)
        self.assertIn("safe&#x27; onmouseover=&#x27;alert(1)", html)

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
        self.assertIn("<div class='summary'>An agent that grows with you</div>", html)
        self.assertNotIn("class='orig'", html)

    def test_card_with_none_desc_zh_shows_english_only(self):
        repo = self.repo()
        repo["desc_zh"] = None
        html = gh.gh_card_html(1, repo)
        self.assertIn("<div class='summary'>An agent that grows with you</div>", html)
        self.assertNotIn("class='orig'", html)

    def test_card_escapes_html_in_chinese_translation(self):
        html = self.card_with_zh(zh="<script>alert(1)</script>譯文")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_card_escapes_single_quote_in_chinese_translation(self):
        html = self.card_with_zh(zh="safe' onmouseover='alert(1)")
        self.assertNotIn("onmouseover='", html)
        self.assertIn("&#x27;", html)

    def test_desc_zh_is_not_truncated(self):
        # 譯文不做長度截斷：機器翻譯常比原文長，截斷屬後續可延伸項目
        long_zh = "很長的譯文" * 40
        html = self.card_with_zh(zh=long_zh)
        self.assertIn(f"<div class='summary'>{long_zh}</div>", html)

    def test_build_html_renders_both_languages(self):
        repo = self.repo()
        repo["desc_zh"] = "一個會跟你成長的代理"
        html = gh.build_github_html(self.data(top=[repo]))
        self.assertIn("一個會跟你成長的代理", html)
        self.assertIn("class='orig'", html)

    def test_build_html_without_desc_zh_has_no_orig(self):
        html = gh.build_github_html(self.data(top=[self.repo()]))
        self.assertNotIn("class='orig'", html)


class TestGhCss(unittest.TestCase):
    def test_defines_card_classes(self):
        for cls in (".gh-card", ".gh-rank", ".gh-main", ".gh-move", ".gh-warn"):
            self.assertIn(cls, gh.GH_CSS)


class TestPageWithGithubTab(unittest.TestCase):
    def gh_data(self):
        return {"top": [{"full_name": "owner/repo", "html_url": "https://github.com/owner/repo",
                         "description": "d", "language": "Python", "stars": 100,
                         "forks": 1, "created_at": "2026-08-30T00:00:00Z", "move": ""}],
                "hot": [], "hot_days": 30, "updated_at": "2026-09-25 07:00", "stale": False}

    def test_tab_button_present(self):
        html = fn.build_page_html({}, [], "2026-09-25 07:00", github_data=self.gh_data())
        self.assertIn('data-tab="github"', html)
        self.assertIn("switchTab('github')", html)
        self.assertIn("GitHub 熱門", html)

    def test_panel_present_and_hidden_by_default(self):
        html = fn.build_page_html({}, [], "2026-09-25 07:00", github_data=self.gh_data())
        self.assertIn('id="github" class="panel"', html)

    def test_panel_active_only_for_ai_news(self):
        html = fn.build_page_html({}, [], "2026-09-25 07:00", github_data=self.gh_data())
        self.assertIn('class="panel active"', html)
        self.assertNotIn('id="github" class="panel active"', html)

    def test_repo_rendered_in_page(self):
        html = fn.build_page_html({}, [], "2026-09-25 07:00", github_data=self.gh_data())
        self.assertIn("https://github.com/owner/repo", html)
        self.assertIn("owner/repo", html)
        self.assertIn("gh-rank", html)

    def test_github_css_injected(self):
        html = fn.build_page_html({}, [], "2026-09-25 07:00", github_data=self.gh_data())
        self.assertIn(".gh-rank", html)

    def test_none_github_data_shows_empty_state(self):
        html = fn.build_page_html({}, [], "2026-09-25 07:00")
        self.assertIn("今天抓不到 GitHub 資料，請稍後再試。", html)

    def test_source_note_in_header_and_footer(self):
        html = fn.build_page_html({}, [], "2026-09-25 07:00", github_data=self.gh_data())
        self.assertEqual(html.count("GitHub 欄來源：GitHub Search API"), 2)

    def test_existing_tabs_untouched(self):
        html = fn.build_page_html({}, [], "2026-09-25 07:00", github_data=self.gh_data())
        for tab in ('data-tab="ai-news"', 'data-tab="ai-agent"', 'data-tab="health"'):
            self.assertIn(tab, html)

    def test_github_render_error_does_not_break_existing_tabs(self):
        with mock.patch("fetch_news.github_rank.build_github_html",
                        side_effect=RuntimeError("render failed")):
            html = fn.build_page_html({}, [], "2026-09-25 07:00", github_data=self.gh_data())
        self.assertIn('data-tab="ai-news"', html)
        self.assertIn('data-tab="ai-agent"', html)
        self.assertIn('data-tab="health"', html)
        self.assertIn("今天抓不到 GitHub 資料，請稍後再試。", html)

    def test_main_fetch_error_still_renders_existing_sections(self):
        with mock.patch.object(fn, "fetch_feed", return_value=[]), \
                mock.patch.object(fn, "fetch_google_news", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_latest", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_theme", return_value=(None, None, [])), \
                mock.patch.object(fn, "fetch_security", return_value={"tw": [], "intl": []}), \
                mock.patch.object(fn.github_rank, "fetch_github_rank",
                                  side_effect=RuntimeError("network down")), \
                mock.patch.object(fn, "render_html") as render, \
                mock.patch("builtins.open", mock.mock_open()):
            fn.main()
        self.assertEqual(len(render.call_args.args), 6)
        self.assertEqual(render.call_args.args[4], {})
        self.assertEqual(render.call_args.args[5], {"tw": [], "intl": []})

    def _run_main_with_github(self, gh_data):
        """跑一次 main()，回傳寫進 run_log.txt 的內容。"""
        buf = io.StringIO()
        with mock.patch.object(fn, "fetch_feed", return_value=[]), \
                mock.patch.object(fn, "fetch_google_news", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_latest", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_theme", return_value=(None, None, [])), \
                mock.patch.object(fn, "fetch_security", return_value={"tw": [], "intl": []}), \
                mock.patch.object(fn.github_rank, "fetch_github_rank",
                                  return_value=gh_data), \
                mock.patch.object(fn, "render_html"), \
                mock.patch("builtins.open", mock.mock_open()) as m:
            fn.main()
        return m().write.call_args_list[-1][0][0]

    def test_github_diagnostics_reach_run_log(self):
        # 排程用 WshShell.Run(..., 0) 隱藏主控台，stdout 被丟棄，
        # 沒有寫進 run_log.txt 的 [GitHub] 診斷在正式環境等於沒有。
        def noisy():
            print("  [GitHub] 描述翻譯失敗（dict-chrome-ex）: timeout")
            return {"top": [], "hot": []}

        with mock.patch.object(fn, "fetch_feed", return_value=[]), \
                mock.patch.object(fn, "fetch_google_news", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_latest", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_theme", return_value=(None, None, [])), \
                mock.patch.object(fn, "fetch_security", return_value={"tw": [], "intl": []}), \
                mock.patch.object(fn.github_rank, "fetch_github_rank", side_effect=noisy), \
                mock.patch.object(fn, "render_html"), \
                mock.patch("builtins.open", mock.mock_open()) as m:
            fn.main()
        written = m().write.call_args_list[-1][0][0]
        self.assertIn("描述翻譯失敗", written)

    def test_run_log_reports_translation_success_count(self):
        gh = {"top": [{"desc_zh": "譯文"}, {"desc_zh": ""}],
              "hot": [{"desc_zh": "譯文"}]}
        written = self._run_main_with_github(gh)
        self.assertIn("描述中文翻譯 2/3 成功", written)

    def test_github_failure_message_reaches_run_log(self):
        with mock.patch.object(fn, "fetch_feed", return_value=[]), \
                mock.patch.object(fn, "fetch_google_news", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_latest", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_theme", return_value=(None, None, [])), \
                mock.patch.object(fn, "fetch_security", return_value={"tw": [], "intl": []}), \
                mock.patch.object(fn.github_rank, "fetch_github_rank",
                                  side_effect=RuntimeError("network down")), \
                mock.patch.object(fn, "render_html"), \
                mock.patch("builtins.open", mock.mock_open()) as m:
            fn.main()
        written = m().write.call_args_list[-1][0][0]
        self.assertIn("抓取失敗（不影響新聞輸出）", written)


class TestMergeSecurityItems(unittest.TestCase):
    def item(self, title, link, time, source="S", orig=None):
        it = {"title": title, "link": link, "summary": "", "time": time,
              "source": source, "brands": []}
        if orig:
            it["orig"] = orig
        return it

    def test_dedupe_by_link(self):
        a = self.item("A", "https://x/1", None)
        b = self.item("B", "https://x/1", None)
        self.assertEqual(len(fn.merge_security_items([a, b])), 1)

    def test_dedupe_by_title_ignoring_whitespace(self):
        a = self.item("同一 則新聞", "https://x/1", None)
        b = self.item("同一則新聞", "https://x/2", None)
        self.assertEqual(len(fn.merge_security_items([a, b])), 1)

    def test_sort_by_time_desc(self):
        old = self.item("old", "https://x/1", datetime(2026, 11, 26, 10, 0, tzinfo=TW))
        new = self.item("new", "https://x/2", datetime(2026, 11, 27, 10, 0, tzinfo=TW))
        self.assertEqual([i["title"] for i in fn.merge_security_items([old, new])],
                         ["new", "old"])

    def test_caps_at_limit(self):
        items = [self.item(f"T{i}", f"https://x/{i}", None) for i in range(12)]
        self.assertEqual(len(fn.merge_security_items(items, limit=8)), 8)

    def test_keeps_items_without_brands(self):
        self.assertEqual(len(fn.merge_security_items([self.item("純資安", "https://x/1", None)])), 1)

    def test_none_time_sorted_last(self):
        timed = self.item("timed", "https://x/1", datetime(2026, 11, 27, 10, 0, tzinfo=TW))
        untimed = self.item("untimed", "https://x/2", None)
        self.assertEqual([i["title"] for i in fn.merge_security_items([untimed, timed])],
                         ["timed", "untimed"])


class TestBuildSecurityHtml(unittest.TestCase):
    def items(self, n=1, source="iThome 資安", orig=None):
        return [{"title": f"資安新聞{i}", "link": f"https://x/{i}", "summary": "摘要",
                 "time": datetime(2026, 11, 27, 9, 0, tzinfo=TW), "source": source,
                 "brands": [], "orig": orig} for i in range(n)]

    def test_tw_section(self):
        html = fn.build_security_html({"tw": self.items(2), "intl": []})
        self.assertIn("台灣資安新聞", html)
        self.assertIn("(2 則)", html)
        self.assertNotIn("國際資安新聞", html)

    def test_intl_section(self):
        html = fn.build_security_html({"tw": [], "intl": self.items(1, source="The Hacker News")})
        self.assertIn("國際資安新聞", html)
        self.assertIn("The Hacker News", html)
        self.assertNotIn("台灣資安新聞", html)

    def test_both_regions(self):
        html = fn.build_security_html({"tw": self.items(1), "intl": self.items(1, "Dark Reading")})
        self.assertIn("台灣資安新聞", html)
        self.assertIn("國際資安新聞", html)

    def test_empty_and_none_show_message(self):
        msg = "今天沒有抓到資安新聞，請稍後再試。"
        self.assertIn(msg, fn.build_security_html({}))
        self.assertIn(msg, fn.build_security_html(None))
        self.assertIn(msg, fn.build_security_html({"tw": [], "intl": []}))

    def test_translated_item_shows_orig_and_badge(self):
        items = self.items(1, source="SecurityWeek", orig={"title": "Original title"})
        html = fn.build_security_html({"tw": [], "intl": items})
        self.assertIn("翻譯", html)
        self.assertIn("Original title", html)
        self.assertIn("class='orig'", html)

    def test_untranslated_item_has_no_translate_badge(self):
        html = fn.build_security_html({"tw": self.items(1), "intl": []})
        self.assertNotIn(">翻譯<", html)

    def test_escapes_html(self):
        items = self.items(1)
        items[0]["title"] = "<script>alert(1)</script>"
        html = fn.build_security_html({"tw": items, "intl": []})
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)


class TestSecurityPageTab(unittest.TestCase):
    def test_tab_button_present(self):
        html = fn.build_page_html({}, [], "2026-11-27 07:00")
        self.assertIn('data-tab="security"', html)
        self.assertIn("switchTab('security')", html)
        self.assertIn(">資安<", html)

    def test_panel_hidden_by_default(self):
        html = fn.build_page_html({}, [], "2026-11-27 07:00")
        self.assertIn('id="security" class="panel"', html)

    def test_empty_state(self):
        html = fn.build_page_html({}, [], "2026-11-27 07:00")
        self.assertIn("今天沒有抓到資安新聞，請稍後再試。", html)

    def test_items_rendered(self):
        security = {"tw": [{"title": "台灣資安大事件", "link": "https://x/1", "summary": "s",
                            "time": datetime(2026, 11, 27, 9, 0, tzinfo=TW),
                            "source": "iThome 資安", "brands": []}], "intl": []}
        html = fn.build_page_html({}, [], "2026-11-27 07:00", security=security)
        self.assertIn("台灣資安大事件", html)
        self.assertIn("https://x/1", html)

    def test_source_note_in_header_and_footer(self):
        html = fn.build_page_html({}, [], "2026-11-27 07:00")
        self.assertEqual(html.count("資安欄來源"), 2)


class TestFetchSecurity(unittest.TestCase):
    def test_groups_by_region_and_dedupes(self):
        def fake_feed(feed, max_items=None):
            return [{"title": "同一標題", "link": "https://x/1", "summary": "",
                     "time": None, "source": feed["name"], "brands": []}]

        with mock.patch.object(fn, "fetch_feed", side_effect=fake_feed), \
                mock.patch.object(fn, "fetch_security_google_news", return_value=[]):
            sec = fn.fetch_security()
        self.assertEqual(len(sec["tw"]), 1)
        self.assertEqual(len(sec["intl"]), 1)
        self.assertEqual(sec["tw"][0]["source"], "iThome 資安")

    def test_passes_per_feed_cap(self):
        with mock.patch.object(fn, "fetch_feed", return_value=[]) as feed, \
                mock.patch.object(fn, "fetch_security_google_news", return_value=[]):
            fn.fetch_security()
        self.assertEqual(len(feed.call_args_list), len(fn.SECURITY_FEEDS))
        for call in feed.call_args_list:
            self.assertEqual(call.kwargs.get("max_items"), fn.MAX_PER_SECURITY_FEED)

    def test_google_items_go_to_tw(self):
        g = [{"title": "台灣新聞", "link": "https://g/1", "summary": "",
              "time": None, "source": "Google News", "brands": []}]
        with mock.patch.object(fn, "fetch_feed", return_value=[]), \
                mock.patch.object(fn, "fetch_security_google_news", return_value=g):
            sec = fn.fetch_security()
        self.assertEqual([i["title"] for i in sec["tw"]], ["台灣新聞"])
        self.assertEqual(sec["intl"], [])


class TestFetchSecurityGoogleNews(unittest.TestCase):
    def entry(self, title, hours_ago=1, link="https://x/1"):
        t = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
        return {"title": title, "link": link, "summary": "s", "published_parsed": t.timetuple()}

    def test_parses_entries_without_brand_filter(self):
        with mock.patch.object(fn.feedparser, "parse",
                               return_value=mock.Mock(entries=[self.entry("純資安新聞")])):
            items = fn.fetch_security_google_news()
        self.assertEqual([i["title"] for i in items], ["純資安新聞"])
        self.assertEqual(items[0]["source"], "Google News")

    def test_filters_old_entries(self):
        entries = [self.entry("舊聞", hours_ago=fn.HOURS_WINDOW + 5),
                   self.entry("新訊", hours_ago=1, link="https://x/2")]
        with mock.patch.object(fn.feedparser, "parse", return_value=mock.Mock(entries=entries)):
            items = fn.fetch_security_google_news()
        self.assertEqual([i["title"] for i in items], ["新訊"])

    def test_caps_at_limit(self):
        entries = [self.entry(f"T{i}", link=f"https://x/{i}") for i in range(10)]
        with mock.patch.object(fn.feedparser, "parse", return_value=mock.Mock(entries=entries)):
            items = fn.fetch_security_google_news(limit=4)
        self.assertEqual(len(items), 4)

    def test_empty_entries_returns_empty(self):
        with mock.patch.object(fn.feedparser, "parse", return_value=mock.Mock(entries=[])):
            self.assertEqual(fn.fetch_security_google_news(), [])


class TestRunLogSecurityCounts(unittest.TestCase):
    def test_run_log_reports_security_counts(self):
        security = {"tw": [{"title": "A", "link": "https://x/1", "summary": "",
                            "time": None, "source": "iThome 資安", "brands": []}],
                    "intl": []}
        with mock.patch.object(fn, "fetch_feed", return_value=[]), \
                mock.patch.object(fn, "fetch_google_news", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_latest", return_value=[]), \
                mock.patch.object(fn, "fetch_ch_theme", return_value=(None, None, [])), \
                mock.patch.object(fn, "fetch_security", return_value=security), \
                mock.patch.object(fn.github_rank, "fetch_github_rank", return_value={}), \
                mock.patch.object(fn, "render_html"), \
                mock.patch("builtins.open", mock.mock_open()) as m:
            fn.main()
        written = m().write.call_args_list[-1][0][0]
        self.assertIn("資安欄：台灣 1 則、國際 0 則", written)


if __name__ == "__main__":
    unittest.main()
