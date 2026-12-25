"""Run with: python -m unittest discover tests
Uses made-up reports and a temporary folder. Reads no real account and sends nothing."""
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import ai_limits as a  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.before = a.FOLDER
        a.FOLDER = Path(self.temp.name) / "ai"
        self.addCleanup(lambda: setattr(a, "FOLDER", self.before))
        a.save_config({"address": "", "services": [], "hide": list(a.BUILT_IN)})   # no real account is read

    def quiet(self, job, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = job(*args)
        return result, out.getvalue()

    def fake_tool(self, printed):
        path = Path(self.temp.name) / "tool.py"
        path.write_text("print(%r)" % printed, encoding="utf-8")
        return [sys.executable, str(path)]


class Reports(Case):
    def test_claude(self):
        rows = [{"kind": "session", "percent": 18, "resets_at": "2026-01-01T05:00:00+00:00"},
                {"kind": "weekly_all", "percent": 44.4, "resets_at": None}, {"kind": "weekly_scoped", "percent": 9}]
        self.assertEqual(a.claude_windows(rows), [{"minutes": 300, "left": 82, "reset": 1767243600000}, {"minutes": 10080, "left": 56, "reset": None}])

    def test_codex_with_only_a_week(self):
        report = {"rateLimits": {"primary": {"usedPercent": 94, "windowDurationMins": 10080, "resetsAt": 1767243600}, "secondary": None}}
        self.assertEqual(a.codex_windows(report), [{"minutes": 10080, "left": 6, "reset": 1767243600000}])

    def test_banked_resets_unknown_is_not_zero(self):
        self.assertEqual(a.codex_banked({"rateLimitResetCredits": {"availableCount": 0}}), {"banked": 0})
        self.assertEqual(a.codex_banked({"rateLimitResetCredits": {"availableCount": 3}}), {"banked": 3})
        self.assertEqual(a.codex_banked({"rateLimitResetCredits": None}), {})
        self.assertEqual(a.codex_banked({}), {})

    def test_gemini_leaves_out_other_models(self):
        report = {"command": {"data": {"groups": [
            {"name": "Gemini Models", "buckets": [{"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 0.916, "reset_time": "2026-01-01T05:00:00Z"},
                                                  {"id": "gemini-5h", "window": "5h", "remaining_fraction": 1, "reset_time": "1970-01-01T00:00:00Z"}]},
            {"name": "Claude and GPT models", "buckets": [{"id": "3p-weekly", "window": "weekly", "remaining_fraction": 0.1}]}]}}}
        self.assertEqual(a.gemini_windows(report), [{"minutes": 10080, "left": 92, "reset": 1767243600000}, {"minutes": 300, "left": 100, "reset": None}])

    def test_times(self):
        for value in ("2026-01-01T05:00:00Z", "2026-01-01T05:00:00.123456789Z", 1767243600, 1767243600000):
            self.assertEqual(a.moment(value), 1767243600000)
        for value in (None, "", "soon", 0, True):
            self.assertIsNone(a.moment(value))


class OtherTools(Case):
    def test_added_tool_is_read_and_sent_with_its_name(self):
        command = self.fake_tool(json.dumps({"windows": [{"minutes": 43200, "used": 25, "reset": 1767243600}], "banked": 2}))
        self.quiet(a.add, "My AI", None, command, [])
        report, printed = self.quiet(a.collect)
        self.assertEqual(report["services"], {"my-ai": {"name": "My AI", "tool": "", "banked": 2,
                                                       "windows": [{"minutes": 43200, "left": 75, "reset": 1767243600000}]}})
        self.assertIn("30 days: 75% left, banked resets: 2", printed)

    def test_a_tool_that_fails_does_not_stop_the_others(self):
        self.quiet(a.add, "Broken", None, self.fake_tool("oops"), [])
        config = a.load_config()
        good = Path(self.temp.name) / "good.py"
        good.write_text("print('{\"windows\": [{\"minutes\": 300, \"left\": 50}]}')", encoding="utf-8")
        config["services"].append({"name": "Good", "command": [sys.executable, str(good)]})
        config["services"].append({"name": "Gone", "command": ["no-such-tool-here"]})
        a.save_config(config)
        report, _ = self.quiet(a.collect)
        self.assertEqual([(key, s.get("error")) for key, s in report["services"].items()], [("broken", "failed"), ("good", None), ("gone", "missing")])

    def test_signed_out_and_bad_rows(self):
        with self.assertRaises(a.SignedOut):
            a.command_report({"error": "signin"})
        for bad in ([], {"windows": [{"left": 5}]}, {"windows": [{"minutes": 300}]}, {"windows": [{"minutes": 300, "left": "5"}]}):
            with self.assertRaises(RuntimeError):
                a.command_report(bad)

    def test_second_account_gets_its_own_folder(self):
        seen = {}
        original = a.BUILT_IN["claude"]
        a.BUILT_IN["claude"] = original[:3] + (lambda extra=None: seen.update(extra or {}) or {"windows": [{"minutes": 300, "left": 40, "reset": None}]},)
        self.addCleanup(lambda: a.BUILT_IN.__setitem__("claude", original))
        self.quiet(a.add, "Claude work", "claude", None, ["CLAUDE_CONFIG_DIR=/work"])
        report, _ = self.quiet(a.collect)
        self.assertEqual((seen, [s["name"] for s in report["services"].values()]), ({"CLAUDE_CONFIG_DIR": "/work"}, ["Claude work"]))

    def test_names(self):
        command = self.fake_tool("{}")
        self.quiet(a.add, "One", None, command, [])
        for name in ("one", "Claude", "A name that is far too long", "!!!"):
            with self.assertRaises(SystemExit):
                self.quiet(a.add, name, None, command, [])
        self.quiet(a.remove, "ONE")
        self.assertEqual(a.load_config()["services"], [])
        with self.assertRaises(SystemExit):
            self.quiet(a.remove, "one")


class Grok(Case):
    REPORT = {"status": "ok", "plan": "Super", "period": "weekly", "usedPercent": 15.05, "resetsAt": "2026-12-08T01:11:52Z", "partialFailure": None}

    def test_weekly(self):
        self.assertEqual(a.grok_windows(self.REPORT), [{"minutes": 10080, "left": 85, "reset": 1796692312000}])

    def test_never_makes_up_a_number(self):
        for change in ({"status": "error"}, {"usedPercent": None}, {"period": "daily"}, {"partialFailure": {"code": "x"}}):
            with self.assertRaises(RuntimeError):
                a.grok_windows({**self.REPORT, **change})


class RefreshButton(Case):
    def test_only_the_word_refresh_asks_for_a_reading(self):
        self.assertTrue(a.is_refresh('{"event": "message", "message": "refresh"}'))
        for line in ('{"event": "keepalive"}', '{"event": "open"}', '{"event": "message", "message": "rm -rf"}', '{"event": "message"}', "[]", "", "oops"):
            self.assertFalse(a.is_refresh(line), line)


class SlowTool(Case):
    def test_the_quick_ones_go_first(self):
        import time as clock
        window = {"minutes": 300, "left": 50, "reset": None}
        slow = lambda: clock.sleep(0.6) or {"windows": [window]}
        asked = [{"id": "q", "name": "Q", "tool": "", "read": lambda: {"windows": [window]}}, {"id": "s", "name": "S", "tool": "", "read": slow}]
        real, a.all_services, early, wait = (a.all_services, lambda: asked, [], a.wait)
        a.wait = lambda jobs, seconds: wait(jobs, 0.2)
        try:
            last = a.collect(early.append)
        finally:
            a.all_services, a.wait = real, wait
        self.assertEqual(len(early), 1)
        self.assertEqual((early[0]["services"]["q"]["windows"], early[0]["services"]["s"]), ([window], {"name": "S", "tool": "", "windows": [], "waiting": True}))
        self.assertEqual(last["services"]["s"], {"name": "S", "tool": "", "windows": [window]})


class Private(Case):
    def test_address_is_random_kept_and_not_printed(self):
        first, printed = self.quiet(a.own_address)
        self.assertRegex(first, r"^ailimits-[0-9a-f]{32}$")
        self.assertEqual((a.own_address(), printed), (first, ""))
        a.save_config({"address": "", "services": [], "hide": []})
        self.assertNotEqual(a.own_address(), first)

    def test_own_widget_has_the_address_and_the_shared_one_does_not(self):
        _, printed = self.quiet(a.write_widget)
        code = (a.FOLDER / "my-widget" / "widget.js").read_text(encoding="utf-8")
        self.assertIn("https://ntfy.sh/%s/json" % a.own_address(), code)
        self.assertNotIn(a.own_address(), printed)
        self.assertIn("ntfy.sh/YOUR-ADDRESS/", (ROOT / "widget" / "widget.js").read_text(encoding="utf-8"))

    def test_no_real_address_in_the_repository(self):
        for path in ROOT.rglob("*"):
            if path.is_file() and ".git" not in path.parts and path.suffix in (".py", ".js", ".json", ".md", ".txt", ".svg", ""):
                self.assertIsNone(re.search(r"ailimits-[0-9a-f]{16,}", path.read_text(encoding="utf-8", errors="replace")), path.name)


if __name__ == "__main__":
    unittest.main()
