"""Local regression tests. No user material or third-party packages required."""

import base64
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1] / "skills" / "explain-inline"
build = runpy.run_path(str(SKILL / "scripts/guide.py"))["build"]
host = runpy.run_path(str(SKILL / "scripts/check_visual.py"))["host"]
# A one-pixel PNG, never taken from a real application.
PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class GuideTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "local"
        self.directory.mkdir()
        self.source = self.directory / "sample.png"
        self.source.write_bytes(PIXEL)
        self.manifest = self.directory / "screens.json"
        self.output = self.directory / "test-guide.html"
        self.item = {"file": self.source.name, "label": "入口"}

    def write(self, config):
        self.manifest.write_text(json.dumps(config), encoding="utf-8")
        build(self.manifest, self.output)
        return self.output.read_text(encoding="utf-8")

    def test_anchor_is_relative_and_label_cannot_inject_markup(self):
        html = self.write(
            [{**self.item, "label": "<script>", "rect": [0.1, 0.2, 0.3, 0.4]}]
        )
        self.assertIn(
            "left:10.000000%;top:20.000000%;width:30.000000%;height:40.000000%", html
        )
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertIn(base64.b64encode(PIXEL).decode(), html)
        self.assertNotIn(str(self.directory), html)

    def test_independent_narrow_target(self):
        html = self.write(
            [{**self.item, "narrow": {**self.item, "rect": [0, 0, 1, 1]}}]
        )
        self.assertEqual(html.count("data:image/png;base64,"), 2)
        self.assertEqual(html.count('class="guide-mark"'), 1)

    def test_multiple_states_start_on_requested_object(self):
        html = self.write(
            {
                "initial": "乙",
                "views": [{"label": k, "frames": [self.item]} for k in "甲乙丙"],
            }
        )
        self.assertIn('aria-pressed="true">乙', html)
        self.assertEqual(html.count('class="guide-view" aria-hidden="false"'), 1)
        self.assertNotIn("__KEY__", html)

    def test_missing_ambiguous_or_empty_view(self):
        v = {"label": "A", "frames": [self.item]}
        for invalid in [
            [],
            {"views": [v, v]},
            {"views": [v, dict(v, label="B")], "initial": "C"},
            {"views": [v, dict(v, label="B", frames=[])]},
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.write(invalid)
            self.assertFalse(self.output.exists())

    def test_invalid_rect(self):
        for box in [[0, 0, 0, 1], [0.5, 0, 0.6, 1], [0, -0.01, 1, 1], [False, 0, 1, 1]]:
            with self.subTest(box=box), self.assertRaises(ValueError):
                self.write([dict(self.item, rect=box)])

    def test_reject_outside_file(self):
        (self.directory.parent / "outside.png").write_bytes(PIXEL)
        with self.assertRaises(ValueError):
            self.write([dict(self.item, file="../outside.png")])

    def test_reject_unrecognized_format_and_oversize(self):
        for data in [b"<svg></svg>", PIXEL + b" " * 400_000]:
            self.source.write_bytes(data)
            with self.assertRaises(ValueError):
                self.write([self.item, self.item])
            self.assertFalse(self.output.exists())

    def test_no_overwrite(self):
        self.output.write_text("keep", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.write([self.item])
        self.assertEqual(self.output.read_text(encoding="utf-8"), "keep")

    def test_optional_null_means_absent(self):
        frame = dict(self.item, width=None, rect=None, narrow=None)
        html = self.write(
            {
                "initial": None,
                "views": [{"label": k, "frames": [frame]} for k in "甲乙"],
            }
        )
        self.assertIn('aria-pressed="true">甲', html)
        self.assertNotIn('class="guide-mark"', html)

    def test_reject_invalid_filename_or_narrow_type(self):
        for name in [
            "示意图.html",
            "view_2.html",
            "Test.html",
            "x.svg",
            "tool--guide.html",
        ]:
            self.output = self.directory / name
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.write([self.item])
            self.assertFalse(self.output.exists())
        self.output = self.directory / "valid-view.html"
        with self.assertRaises(TypeError):
            self.write([dict(self.item, narrow="bad.png")])

    def test_renderer_path_selection(self):
        inner = Path("scripts/render.py")
        with patch.dict(
            "os.environ", {"CODEX_HOME": str(self.directory), "VISUALIZE_SKILL_DIR": ""}
        ):
            with self.assertRaises(ValueError):
                host(None)
            dirs = [
                self.directory
                / "plugins"
                / "cache"
                / "openai-bundled"
                / "visualize"
                / v
                / "skills"
                / "visualize"
                for v in ("a", "b")
            ]
            for d in dirs:
                (d / inner).parent.mkdir(parents=True)
                (d / inner).touch()
                if d == dirs[0]:
                    self.assertEqual(host(None), d / inner)
            with self.assertRaises(ValueError):
                host(None)
            with patch.dict("os.environ", {"VISUALIZE_SKILL_DIR": str(dirs[0])}):
                self.assertEqual(host(None), dirs[0] / inner)
                self.assertEqual(host(dirs[1]), dirs[1] / inner)


if __name__ == "__main__":
    unittest.main()
