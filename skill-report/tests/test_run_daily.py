import sys
import unittest
from datetime import datetime, timezone
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_daily


def make_candidate(i, stars=10, source="github", kind="skill"):
    return {
        "id": f"owner/repo-{i}",
        "source": source,
        "kind": kind,
        "title": f"repo-{i}",
        "description": f"desc {i}",
        "url": f"https://github.com/owner/repo-{i}",
        "stars": stars,
        "created": "2026-12-16T00:00:00Z",
    }


class TestCollect(unittest.TestCase):
    def test_collect_dedupes_by_id(self):
        gh_page = {"items": [{
            "full_name": "owner/dup", "name": "dup", "description": "d",
            "html_url": "https://github.com/owner/dup",
            "stargazers_count": 5, "created_at": "2026-12-15T00:00:00Z",
        }]}
        with mock.patch.object(run_daily, "http_json", return_value=gh_page):
            result = run_daily.collect_candidates(github_token=None)
            # two github queries both return the same repo only if topic matches twice;
            # here different queries but same single item -> deduped within and across calls
        self.assertEqual(len(result), len({c["id"] for c in result}))


class TestRank(unittest.TestCase):
    def test_rank_orders_by_score_and_limits(self):
        cands = [make_candidate(i, stars=stars) for i, stars in enumerate([5, 500, 50, 1, 100])]
        ranked = run_daily.rank_candidates(cands, limit=3)
        self.assertEqual(len(ranked), 3)
        scores = [run_daily.heuristic_score(c) for c in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_skill_kind_beats_equal_stars_tool(self):
        skill = make_candidate(1, stars=100, kind="skill")
        tool = make_candidate(2, stars=100, kind="tool")
        ranked = run_daily.rank_candidates([tool, skill], limit=2)
        self.assertEqual(ranked[0]["kind"], "skill")


class TestAnalyze(unittest.TestCase):
    def test_analyze_returns_none_without_key(self):
        saved = {k: v for k, v in __import__("os").environ.items() if k != "MISTRAL_API_KEY"}
        with mock.patch.dict("os.environ", saved, clear=True):
            self.assertIsNone(run_daily.analyze_with_mistral([make_candidate(1)]))

    def test_analyze_parses_json_and_merges(self):
        payload = {"choices": [{"message": {"content": '```json\n[{"id": "owner/repo-1", "rank": 1, "summary": "s", "install": "i", "reason": "r", "score": 90, "is_skill": true, "skill_repo": "owner/repo-1"}]\n```'}}]}
        with mock.patch.dict("os.environ", {"MISTRAL_API_KEY": "test-key"}), \
             mock.patch.object(run_daily, "http_post_json", return_value=payload):
            result = run_daily.analyze_with_mistral([make_candidate(1)])
        self.assertEqual(result[0]["analysis"]["score"], 90)
        self.assertTrue(result[0]["analysis"]["is_skill"])


class TestReport(unittest.TestCase):
    def test_render_report_contains_sections(self):
        c = make_candidate(1)
        c["analysis"] = {"summary": "요약", "install": "pip install x", "reason": "인기", "score": 90, "is_skill": True, "skill_repo": "owner/repo-1"}
        text = run_daily.render_report([c], True, "2026-12-16")
        self.assertIn("유용한 AI 스킬·도구 일일 보고 (2026-12-16)", text)
        self.assertIn("1. repo-1", text)
        self.assertIn("오늘 자동 설치(수집)된 스킬", text)
        self.assertIn("owner/repo-1", text)

    def test_render_report_fallback_when_not_analyzed(self):
        c = make_candidate(1)
        text = run_daily.render_report([c], False, "2026-12-16")
        self.assertIn("규칙 기반 휴리스틱", text)
        self.assertNotIn("오늘 자동 설치", text)


if __name__ == "__main__":
    unittest.main()
