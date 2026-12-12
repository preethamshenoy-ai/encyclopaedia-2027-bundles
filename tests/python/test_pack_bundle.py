"""Unit tests for tools/pack_bundle.py. Standard library only.

Run from the repository root:
    python -m unittest discover -s tests/python
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pack_bundle", REPO / "tools" / "pack_bundle.py")
pack_bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pack_bundle)


def article(aid, levels=None):
    return {
        "id": aid,
        "title": aid.title(),
        "category": "animals",
        "levels": levels if levels is not None else {"4-6": {"body": [{"type": "paragraph", "text": "Hi."}]}},
    }


def manifest(bid, *aids, **extra):
    m = {
        "format_version": 1,
        "id": bid,
        "title": bid,
        "version": "1.2.3",
        "min_app_version": "1.0.0",
        "age_bands": ["4-6"],
        "languages": ["en"],
        "articles": [{"id": a, "title": a, "path": f"articles/{a}.json"} for a in aids],
    }
    m.update(extra)
    return m


class PackBundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._repo = pack_bundle.REPO
        pack_bundle.REPO = self.tmp
        (self.tmp / "catalog.json").write_text(json.dumps({"catalog_version": 1, "updated": "2026-01-01", "bundles": []}), encoding="utf-8")

    def tearDown(self):
        pack_bundle.REPO = self._repo
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, m, *articles):
        d = self.tmp / "bundles" / m["id"]
        (d / "articles").mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
        for a in articles:
            (d / "articles" / f"{a['id']}.json").write_text(json.dumps(a), encoding="utf-8")
        return d

    def run_main(self, folder):
        argv = sys.argv
        sys.argv = ["pack_bundle.py", str(folder)]
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                pack_bundle.main()
        finally:
            sys.argv = argv
        return out.getvalue()

    def test_packs_and_updates_the_catalog(self):
        d = self.write(manifest("zoo", "lion"), article("lion"))
        self.run_main(d)
        built = self.tmp / "dist" / "zoo-1.2.3.e27b"
        catalog = json.loads((self.tmp / "catalog.json").read_text(encoding="utf-8"))
        entry = catalog["bundles"][0]
        self.assertEqual(entry["sha256"], hashlib.sha256(built.read_bytes()).hexdigest())
        self.assertEqual(entry["size_bytes"], built.stat().st_size)
        self.assertTrue(entry["download_url"].endswith("/releases/download/zoo-v1.2.3/zoo-1.2.3.e27b"))

    def test_rejects_a_bad_activity_before_writing_anything(self):
        bad = article("lion", levels=para({"type": "question", "title": "Q", "choices": CHOICES, "correct_choice": 5}))
        d = self.write(manifest("zoo", "lion"), bad)
        with self.assertRaises(SystemExit) as ctx:
            self.run_main(d)
        self.assertIn("correct_choice", str(ctx.exception))
        self.assertFalse((self.tmp / "dist").exists())

    def test_upper_case_name_leaves_no_half_written_bundle(self):
        d = self.write(manifest("zoo", "lion"), article("lion"))
        (d / "media").mkdir()
        (d / "media" / "Lion.png").write_bytes(b"x")
        with self.assertRaises(SystemExit) as ctx:
            self.run_main(d)
        self.assertIn("lower case", str(ctx.exception))
        self.assertFalse((self.tmp / "dist" / "zoo-1.2.3.e27b").exists())

    def test_wrong_argument_count_prints_usage(self):
        argv = sys.argv
        sys.argv = ["pack_bundle.py"]
        try:
            with self.assertRaises(SystemExit) as ctx:
                pack_bundle.main()
        finally:
            sys.argv = argv
        self.assertIn("usage: python tools/pack_bundle.py bundles/<bundle-id>", str(ctx.exception))

def para(interaction, block_type="paragraph", text="The Earth turns."):
    return {"4-6": {"body": [{"type": block_type, "text": text, "interaction": interaction}]}}


CHOICES = [{"label": "Day", "feedback": "Light."}, {"label": "Night", "feedback": "Dark."}]


class InteractionCheckTests(unittest.TestCase):
    """tools/pack_bundle.py must refuse the same activities the app refuses."""

    def check(self, levels):
        pack_bundle.check_interactions({"levels": levels}, "articles/x.json")

    def assert_rejected(self, levels, text):
        with self.assertRaises(SystemExit) as ctx:
            self.check(levels)
        self.assertIn(text, str(ctx.exception))

    def test_accepts_valid_activities(self):
        self.check(para({"type": "day_night", "title": "Spin"}))
        self.check(para({"type": "explore", "title": "Look", "choices": CHOICES}))
        self.check(para({"type": "question", "title": "Quiz", "choices": CHOICES, "correct_choice": 1}))
        self.check(para(None))

    def test_accepts_every_published_article(self):
        for path in (REPO / "bundles").glob("*/articles/*.json"):
            with self.subTest(path=path.name):
                pack_bundle.check_interactions(json.loads(path.read_text(encoding="utf-8")), path.name)

    def test_rejects_unknown_type(self):
        self.assert_rejected(para({"type": "sort", "title": "T"}), "unknown interaction type")

    def test_rejects_activity_on_a_heading_or_without_text(self):
        self.assert_rejected(para({"type": "day_night", "title": "T"}, block_type="heading"), "fallback text")
        self.assert_rejected(para({"type": "day_night", "title": "T"}, text="  "), "fallback text")

    def test_rejects_missing_title(self):
        self.assert_rejected(para({"type": "day_night", "title": " "}), "needs a title")

    def test_rejects_day_night_with_choices(self):
        self.assert_rejected(para({"type": "day_night", "title": "T", "choices": CHOICES}), "day_night")

    def test_rejects_too_few_choices(self):
        self.assert_rejected(para({"type": "explore", "title": "T", "choices": CHOICES[:1]}), "two to six")

    def test_rejects_duplicate_labels_ignoring_case_and_spaces(self):
        dup = [{"label": "Day", "feedback": "a"}, {"label": " day ", "feedback": "b"}]
        self.assert_rejected(para({"type": "explore", "title": "T", "choices": dup}), "distinct")

    def test_rejects_blank_feedback(self):
        bad = [{"label": "Day", "feedback": " "}, {"label": "Night", "feedback": "b"}]
        self.assert_rejected(para({"type": "explore", "title": "T", "choices": bad}), "label and feedback")

    def test_rejects_bad_correct_choice(self):
        for correct in (None, -1, 2, True, "1"):
            with self.subTest(correct=correct):
                self.assert_rejected(para({"type": "question", "title": "T", "choices": CHOICES, "correct_choice": correct}), "correct_choice")

    def test_rejects_explore_with_an_answer(self):
        self.assert_rejected(para({"type": "explore", "title": "T", "choices": CHOICES, "correct_choice": 0}), "explore")


if __name__ == "__main__":
    unittest.main()
