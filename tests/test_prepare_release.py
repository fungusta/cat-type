import shutil
import tempfile
import unittest
from pathlib import Path

from scripts import release_notes as rn
from scripts.check_release_version import PROJECT_ROOT, metadata_mismatches
from scripts.prepare_release import collect_sources, write_version


VERSION_FILES = ("app_version.py", "CatType.spec", "packaging/CatType.iss", "packaging/version_info.txt")


class WriteVersionTests(unittest.TestCase):
    def copy(self) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        for relative in VERSION_FILES:
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(PROJECT_ROOT / relative, root / relative)
        return root

    def test_every_checked_file_gets_the_new_version(self):
        root = self.copy()
        write_version("1.2.3", root)
        self.assertEqual(metadata_mismatches("1.2.3", root), [])
        write_version("10.20.30", root)
        self.assertEqual(metadata_mismatches("10.20.30", root), [])

    def test_only_version_lines_change(self):
        root = self.copy()
        before = {relative: (root / relative).read_text(encoding="utf-8") for relative in VERSION_FILES}
        write_version("1.2.3", root)
        for relative, text in before.items():
            after = (root / relative).read_text(encoding="utf-8")
            changed = [(a, b) for a, b in zip(text.splitlines(), after.splitlines()) if a != b]
            self.assertEqual(len(text.splitlines()), len(after.splitlines()), relative)
            for old, new in changed:
                self.assertTrue("1.2.3" in new or "(1, 2, 3, 0)" in new, (relative, old, new))

    def test_missing_marker_raises(self):
        root = self.copy()
        (root / "CatType.spec").write_text("no version here\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            write_version("1.2.3", root)


class CollectSourcesTests(unittest.TestCase):
    def test_commits_in_one_pr_become_one_source(self):
        commits = [
            ("c3", "fix: tidy hats"),
            ("c2", "feat: christmas outfits"),
            ("c1", "docs: notes"),
        ]
        prs = {
            "c3": {"number": 7, "title": "Christmas", "body": "## Release note\nHats\n- A Santa hat."},
            "c2": {"number": 7, "title": "Christmas", "body": "## Release note\nHats\n- A Santa hat."},
        }
        sources = collect_sources(commits, prs.get)
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0].bump, "minor")
        self.assertEqual(sources[0].label, "PR #7")
        self.assertEqual(sources[0].note, rn.ReleaseNote(("Hats",), ("A Santa hat.",)))
        self.assertEqual(sources[0].messages, ("fix: tidy hats", "feat: christmas outfits"))

    def test_direct_pushes_read_the_commit_block(self):
        commits = [
            ("1138ae790cf2", "release: prepare v1.0.68"),
            ("7bda7b7aaaaa", "fix(update): verify downloads\n\nRelease-Note:\nUpdate checks work again.\n\n"
                             "Co-Authored-By: Claude <noreply@anthropic.com>"),
            ("0000000bbbbb", "fix: no note"),
        ]
        sources = collect_sources(commits, lambda sha: None)
        self.assertEqual([s.label for s in sources], ["7bda7b7", "0000000"])
        self.assertEqual(sources[0].note, rn.ReleaseNote(("Update checks work again.",), ()))
        self.assertIsNone(sources[1].note)

    def test_only_commits_that_release_count_like_semantic_release(self):
        # semantic-release reads commit messages, not PR titles.
        commits = [("c2", "feat: Christmas outfits (#8)"), ("c1", "Christmas outfits (#7)")]
        prs = {"c2": {"number": 8, "title": "x", "body": ""}, "c1": {"number": 7, "title": "feat: y", "body": ""}}
        sources = collect_sources(commits, prs.get)
        self.assertEqual([(s.label, s.bump) for s in sources], [("PR #8", "minor")])


if __name__ == "__main__":
    unittest.main()
