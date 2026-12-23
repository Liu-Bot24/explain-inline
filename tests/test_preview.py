"""Preview regression tests with no installed browser or plugin required."""

import asyncio
import io
import os
import runpy
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

path = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "explain-inline"
    / "scripts"
    / "check_visual.py"
)
api = runpy.run_path(str(path))
parse_args = api["parse_args"]
launch_browser = api["launch_browser"]


class PreviewOptions(unittest.TestCase):
    def test_deadline_includes_setup(self):
        with patch("time.monotonic", return_value=102.0):
            self.assertEqual(api["remaining"](104.5), 2.5)
            with self.assertRaises(asyncio.TimeoutError):
                api["remaining"](101)

    def test_defaults_env_and_cli_precedence(self):
        with patch.dict(os.environ, {}, clear=True):
            opts = parse_args(["x.html"])
            self.assertEqual(
                (opts.timeout, opts.launch_timeout, opts.action_timeout), (6, 2.8, 2)
            )
            self.assertIsNone(opts.out)
            os.environ.update(
                EXPLAIN_INLINE_TIMEOUT="13",
                EXPLAIN_INLINE_LAUNCH_TIMEOUT="4.8",
                EXPLAIN_INLINE_ACTION_TIMEOUT="2.5",
            )
            opts = parse_args(["x.html", "--timeout", "18", "--out", "scratch"])
            self.assertEqual(
                (opts.timeout, opts.launch_timeout, opts.action_timeout), (18, 4.8, 2.5)
            )
            self.assertEqual(opts.out, Path("scratch"))
            self.assertEqual(parse_args(["x.html"]).timeout, 13)

    def test_reject_bad_durations(self):
        for opt in ("--timeout", "--launch-timeout", "--action-timeout"):
            for value in ("0", "-1", "inf", "nan", "1e310", "no"):
                with (
                    self.subTest(opt=opt, value=value),
                    redirect_stderr(io.StringIO()),
                    self.assertRaises(SystemExit) as caught,
                ):
                    parse_args(["x.html", opt, value])
                self.assertEqual(caught.exception.code, 2)

    def test_screenshots_in_unique_temp_dirs_by_default(self):
        output = api["output_path"]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(tempfile, "tempdir", folder),
        ):
            a, b = output(None, "target.html"), output(None, "target.html")
            self.assertNotEqual(a, b)
            self.assertEqual(a.parent.parent, Path(folder).resolve())
            self.assertEqual(
                output(Path(folder), "target.html").parent, Path(folder).resolve()
            )


class BrowserBehavior(unittest.IsolatedAsyncioTestCase):
    async def test_channel_and_timeout(self):
        for name in ("chromium", "auto", "chrome"):
            launch = AsyncMock()
            await launch_browser(
                SimpleNamespace(launch=launch), name, 4.75, RuntimeError
            )
            kwargs = launch.await_args.kwargs
            self.assertEqual(
                kwargs.get("channel"), "chrome" if name == "chrome" else None
            )
            self.assertEqual(kwargs["timeout"], 4750)

    async def test_fallback_only_for_missing_auto_browser(self):
        launch = AsyncMock(side_effect=[RuntimeError("Executable doesn't exist"), "ok"])
        browser = SimpleNamespace(launch=launch)
        self.assertEqual(await launch_browser(browser, "auto", 1, RuntimeError), "ok")
        self.assertEqual(launch.await_args.kwargs["channel"], "chrome")
        for name in ("chromium", "auto", "chrome"):
            browser.launch = AsyncMock(side_effect=RuntimeError("startup failed"))
            with self.assertRaises(RuntimeError):
                await launch_browser(browser, name, 1, RuntimeError)
            browser.launch.assert_awaited_once()

    async def test_independent_view_problems(self):
        page = SimpleNamespace(screenshot=AsyncMock())
        selector = Mock()
        selector.count = AsyncMock(return_value=2)
        selector.nth.return_value.click = AsyncMock()
        selector.nth.return_value.get_attribute = AsyncMock(return_value="false")
        selected = Mock()
        selected.count = AsyncMock(return_value=1)
        frame = Mock()
        frame.locator.side_effect = lambda s: (
            selected if "aria-hidden" in s else selector
        )
        frame.evaluate = AsyncMock(
            side_effect=[
                {"height": 220, "problems": ["first"]},
                {"height": 50, "problems": []},
            ]
        )
        results = await api["inspect_views"](
            page,
            frame,
            {"x": 0, "y": 0, "height": 150},
            Path("sample.html"),
            320,
            ["first load error"],
        )
        self.assertIn("first load error", results[0][1])
        self.assertIn("first", results[0][1])
        self.assertIn("very tall; check the full view", results[0][1])
        self.assertEqual(results[1][1], [])
        self.assertEqual(page.screenshot.await_count, 2)


if __name__ == "__main__":
    unittest.main()
