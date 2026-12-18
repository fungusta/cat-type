import unittest

from scripts import release_notes as rn


def pr_body(section: str) -> str:
    return (
        "## Summary\nDid a thing.\n\n"
        "## Release note\n"
        "<!-- fix: one sentence.\n     Write \"none\" if nothing changes. -->\n"
        f"{section}\n\n"
        "## Test plan\n- ran it\n"
    )


class CommitBumpTests(unittest.TestCase):
    def test_types_map_to_bumps(self):
        cases = {
            "feat: add a hat": "minor",
            "feat(macos): native settings": "minor",
            "fix: update checks": "patch",
            "fix(update): verify downloads": "patch",
            "perf: faster paging": "patch",
            "feat!: drop old settings": "major",
            "fix(update)!: new update channel": "major",
            "docs: spec": None,
            "ci: cache pip": None,
            "style(macos): restyle settings": None,
            "release: prepare v1.0.68": None,
            "chore(release): v1.0.69 [skip ci]": None,
            "Merge branch 'main' into feature": None,
            "": None,
        }
        for message, bump in cases.items():
            with self.subTest(message=message):
                self.assertEqual(rn.commit_bump(message), bump)

    def test_breaking_change_footer_is_major(self):
        message = "feat: new wardrobe\n\nBody text.\n\nBREAKING CHANGE: old outfits reset"
        self.assertEqual(rn.commit_bump(message), "major")
        self.assertEqual(rn.commit_bump("fix: x\n\nBREAKING-CHANGE: y"), "major")

    def test_breaking_footer_on_a_non_release_type_is_still_major(self):
        self.assertEqual(rn.commit_bump("refactor: x\n\nBREAKING CHANGE: y"), "major")

    def test_highest_bump(self):
        self.assertEqual(rn.highest_bump(["docs: a", "fix: b", "feat: c"]), "minor")
        self.assertIsNone(rn.highest_bump(["docs: a", "ci: b"]))
        self.assertIsNone(rn.highest_bump([]))


class SectionParsingTests(unittest.TestCase):
    def test_reads_the_section_and_ignores_the_comment(self):
        note = rn.pr_section(pr_body("Update checks work again on every Mac."))
        self.assertEqual(note, rn.ReleaseNote(("Update checks work again on every Mac.",), ()))

    def test_points_are_lines_starting_with_a_dash(self):
        note = rn.pr_section(pr_body("Christmas outfits\n- A Santa hat for any December day.\n- Reindeer antlers after 12 days."))
        self.assertEqual(note.lines, ("Christmas outfits",))
        self.assertEqual(note.points, ("A Santa hat for any December day.", "Reindeer antlers after 12 days."))

    def test_star_bullets_and_windows_newlines_work(self):
        note = rn.pr_section("## Release note\r\nHeadline\r\n* One point\r\n")
        self.assertEqual(note, rn.ReleaseNote(("Headline",), ("One point",)))

    def test_none_is_explicit(self):
        for text in ("none", "None", "None.", "NONE", "_None_"):
            with self.subTest(text=text):
                self.assertIs(rn.pr_section(pr_body(text)), rn.NONE)

    def test_missing_or_empty_section_is_none(self):
        self.assertIsNone(rn.pr_section("## Summary\nNo section here."))
        self.assertIsNone(rn.pr_section(pr_body("")))
        self.assertIsNone(rn.pr_section(""))
        self.assertIsNone(rn.pr_section(None))

    def test_heading_is_case_insensitive_and_may_be_level_three(self):
        self.assertEqual(rn.pr_section("### Release Note\nFixed.").lines, ("Fixed.",))

    def test_section_stops_at_the_next_heading(self):
        note = rn.pr_section(pr_body("Fixed."))
        self.assertEqual(note.lines, ("Fixed.",))
        self.assertEqual(note.points, ())


class CommitBlockTests(unittest.TestCase):
    def test_block_stops_at_trailers(self):
        message = (
            "fix(update): verify downloads\n\nLonger explanation.\n\n"
            "Release-Note:\nUpdate checks work again on every Mac.\n\n"
            "Co-Authored-By: Claude <noreply@anthropic.com>\n"
        )
        self.assertEqual(rn.commit_block(message), rn.ReleaseNote(("Update checks work again on every Mac.",), ()))

    def test_text_may_follow_the_marker_on_the_same_line(self):
        message = "feat: hats\n\nRelease-Note: Five Christmas outfits\n- A Santa hat.\nSigned-off-by: Someone <a@b.c>"
        self.assertEqual(rn.commit_block(message), rn.ReleaseNote(("Five Christmas outfits",), ("A Santa hat.",)))

    def test_prose_with_a_colon_is_not_a_trailer(self):
        message = "fix: x\n\nRelease-Note:\nHeads up: the cat naps less."
        self.assertEqual(rn.commit_block(message).lines, ("Heads up: the cat naps less.",))

    def test_no_block(self):
        self.assertIsNone(rn.commit_block("fix: x\n\nJust a body."))

    def test_none_block(self):
        self.assertIs(rn.commit_block("fix: x\n\nRelease-Note: none"), rn.NONE)


class NoteLimitTests(unittest.TestCase):
    def note(self, lines, points=()):
        return rn.ReleaseNote(tuple(lines), tuple(points))

    def test_valid_notes_have_no_errors(self):
        self.assertEqual(rn.note_errors(self.note(["Fixed."]), "patch"), [])
        self.assertEqual(rn.note_errors(self.note(["Hats"], ["A hat."]), "minor"), [])
        self.assertEqual(rn.note_errors(self.note(["New look", "It changed."], ["One.", "Two."]), "major"), [])

    def test_patch_limits(self):
        errors = rn.note_errors(self.note(["x" * 101]), "patch")
        self.assertEqual(errors, ["summary is 101 characters; keep it to 100 or fewer"])
        self.assertTrue(rn.note_errors(self.note(["Fixed.", "Another line."]), "patch"))
        self.assertIn("a fix note is one sentence with no points; remove the 1 \"- \" point",
                      rn.note_errors(self.note(["Fixed."], ["A point."]), "patch"))

    def test_minor_limits(self):
        self.assertIn("headline is 61 characters; keep it to 60 or fewer",
                      rn.note_errors(self.note(["h" * 61], ["A point."]), "minor"))
        self.assertIn("point 1 is 91 characters; keep it to 90 or fewer",
                      rn.note_errors(self.note(["Hats"], ["p" * 91]), "minor"))
        self.assertIn("a feature note needs 1 to 3 \"- \" points; it has 0",
                      rn.note_errors(self.note(["Hats"]), "minor"))
        self.assertIn("a feature note needs 1 to 3 \"- \" points; it has 4",
                      rn.note_errors(self.note(["Hats"], ["a", "b", "c", "d"]), "minor"))
        self.assertTrue(rn.note_errors(self.note(["Hats", "Extra summary"], ["a"]), "minor"))

    def test_major_limits(self):
        self.assertIn("summary is 241 characters; keep it to 240 or fewer",
                      rn.note_errors(self.note(["New", "s" * 241], ["a", "b"]), "major"))
        self.assertIn("a breaking-change note needs 2 to 5 \"- \" points; it has 1",
                      rn.note_errors(self.note(["New", "Summary."], ["a"]), "major"))
        errors = rn.note_errors(self.note(["New"], ["a", "b"]), "major")
        self.assertTrue(any("needs a headline line, then one summary line" in error for error in errors))

    def test_empty_points_are_reported(self):
        self.assertIn("point 1 is empty", rn.note_errors(self.note(["Hats"], [""]), "minor"))


class PullRequestCheckTests(unittest.TestCase):
    def test_docs_only_pr_needs_no_note(self):
        self.assertEqual(rn.check_pull_request("No section.", ["docs: spec", "ci: x"]), [])

    def test_docs_only_pr_may_say_none(self):
        self.assertEqual(rn.check_pull_request(pr_body("none"), ["docs: spec"]), [])

    def test_releasing_pr_without_a_section_fails(self):
        errors = rn.check_pull_request("No section.", ["fix: update checks"])
        self.assertEqual(len(errors), 1)
        self.assertIn("## Release note", errors[0])
        self.assertIn("patch", errors[0])

    def test_releasing_pr_cannot_say_none(self):
        errors = rn.check_pull_request(pr_body("none"), ["feat: hats"])
        self.assertTrue(errors)
        self.assertIn("none", errors[0])

    def test_squash_title_counts_as_a_commit(self):
        errors = rn.check_pull_request("No section.", ["chore: tidy", "chore: more"], title="feat: Christmas outfits")
        self.assertTrue(errors)

    def test_valid_note_for_the_bump_passes(self):
        self.assertEqual(rn.check_pull_request(pr_body("Update checks work again."), ["fix: x"]), [])
        self.assertEqual(rn.check_pull_request(pr_body("Hats\n- A hat."), ["fix: x", "feat: y"]), [])

    def test_note_is_checked_against_the_pr_bump(self):
        errors = rn.check_pull_request(pr_body("Update checks work again."), ["feat: x"])
        self.assertTrue(any("feature note" in error for error in errors))


def source(bump, note=None, messages=(), label="abc1234"):
    return rn.NoteSource(bump=bump, note=note, messages=tuple(messages), label=label)


def note(lines, points=()):
    return rn.ReleaseNote(tuple(lines), tuple(points))


class BuildEntryTests(unittest.TestCase):
    def build(self, bump, sources, version="1.1.0"):
        entry, warnings = rn.build_entry(version, bump, "2027-01-05", sources)
        self.assertEqual(rn.entry_errors(entry), [], entry)
        return entry, warnings

    def test_patch_keeps_the_newest_summary(self):
        entry, warnings = self.build("patch", [
            source("patch", note(["Newest fix."]), ["fix: b"]),
            source("patch", note(["Older fix."]), ["fix: a"]),
        ], version="1.0.69")
        self.assertEqual(entry, {"version": "1.0.69", "date": "2027-01-05", "size": "patch", "summary": "Newest fix."})
        self.assertEqual(warnings, [])

    def test_minor_takes_the_feature_note_then_other_notes_as_points(self):
        entry, _ = self.build("minor", [
            source("patch", note(["Update checks work again."]), ["fix: x"], "PR #3"),
            source("minor", note(["Christmas outfits"], ["A Santa hat.", "Reindeer antlers."]), ["feat: y"], "PR #2"),
            source("patch", note(["The cat stays on top."]), ["fix: z"], "PR #1"),
        ])
        self.assertEqual(entry["headline"], "Christmas outfits")
        self.assertEqual(entry["points"], ["A Santa hat.", "Reindeer antlers.", "Update checks work again."])
        self.assertNotIn("summary", entry)

    def test_minor_with_only_a_fix_note_uses_the_fallback_headline(self):
        entry, warnings = self.build("minor", [
            source("minor", None, ["feat(wardrobe): five Christmas outfits"], "def5678"),
            source("patch", note(["Update checks work again."]), ["fix: x"], "PR #4"),
        ])
        self.assertEqual(entry["headline"], "New in v1.1.0")
        self.assertEqual(entry["points"], ["Update checks work again.", "Five Christmas outfits"])
        self.assertEqual(len(warnings), 1)
        self.assertIn("def5678", warnings[0])

    def test_no_notes_falls_back(self):
        entry, warnings = self.build("patch", [source("patch", None, ["fix: a"], "aaa1111")], version="1.0.69")
        self.assertEqual(entry["summary"], "Bug fixes and small improvements.")
        self.assertIn("aaa1111", warnings[0])
        entry, _ = self.build("minor", [source("minor", None, [
            "feat: one", "feat(macos): two", "feat: three", "feat: four"])])
        self.assertEqual(entry["points"], ["One", "Two", "Three"])

    def test_explicit_none_is_skipped_without_a_warning(self):
        entry, warnings = self.build("patch", [source("patch", rn.NONE, ["fix: a"])], version="1.0.69")
        self.assertEqual(entry["summary"], "Bug fixes and small improvements.")
        self.assertEqual(warnings, [])

    def test_major_fallback_summary_comes_from_the_breaking_commit(self):
        entry, _ = self.build("major", [source("major", None, ["fix(update)!: updates come from a new address"])],
                              version="2.0.0")
        self.assertEqual(entry["headline"], "New in v2.0.0")
        self.assertEqual(entry["summary"], "Updates come from a new address")
        self.assertGreaterEqual(len(entry["points"]), 2)

    def test_major_note_is_used_whole(self):
        entry, _ = self.build("major", [source("major", note(["A new cat", "Everything changed."], ["One.", "Two."]),
                                               ["feat!: x"])], version="2.0.0")
        self.assertEqual((entry["headline"], entry["summary"], entry["points"]),
                         ("A new cat", "Everything changed.", ["One.", "Two."]))

    def test_over_long_text_never_breaks_the_limits(self):
        long_subject = "feat: " + "a very long feature subject " * 6
        entry, _ = self.build("minor", [source("minor", None, [long_subject])])
        self.assertTrue(entry["points"][0].endswith("…"))
        self.assertLessEqual(len(entry["points"][0]), 90)
        entry, warnings = self.build("patch", [source("patch", note(["x" * 150]), ["fix: a"], "PR #9")],
                                     version="1.0.69")
        self.assertEqual(entry["summary"], "Bug fixes and small improvements.")
        self.assertIn("PR #9", warnings[0])

    def test_duplicate_points_are_dropped(self):
        entry, _ = self.build("minor", [
            source("minor", note(["Hats"], ["A hat."]), ["feat: a"]),
            source("patch", note(["A hat."]), ["fix: b"]),
        ])
        self.assertEqual(entry["points"], ["A hat."])


class EntryTests(unittest.TestCase):
    def test_entry_errors_catch_bad_shapes(self):
        self.assertTrue(rn.entry_errors({"version": "1.0", "date": "2027-01-05", "size": "patch", "summary": "x"}))
        self.assertTrue(rn.entry_errors({"version": "1.0.1", "date": "5 Jan", "size": "patch", "summary": "x"}))
        self.assertTrue(rn.entry_errors({"version": "1.0.1", "date": "2027-01-05", "size": "huge", "summary": "x"}))
        self.assertTrue(rn.entry_errors({"version": "1.0.1", "date": "2027-01-05", "size": "patch",
                                         "summary": "x", "points": ["y"]}))
        self.assertTrue(rn.entry_errors({"version": "1.1.0", "date": "2027-01-05", "size": "minor", "headline": "x"}))

    def test_markdown(self):
        self.assertEqual(rn.entry_markdown({"version": "1.0.69", "date": "2027-01-05", "size": "patch",
                                            "summary": "Fixed."}), "Fixed.\n")
        self.assertEqual(rn.entry_markdown({"version": "1.1.0", "date": "2027-01-05", "size": "minor",
                                            "headline": "Hats", "points": ["One.", "Two."]}),
                         "**Hats**\n\n- One.\n- Two.\n")
        self.assertEqual(rn.entry_markdown({"version": "2.0.0", "date": "2027-01-05", "size": "major",
                                            "headline": "New", "summary": "Big.", "points": ["One.", "Two."]}),
                         "**New**\n\nBig.\n\n- One.\n- Two.\n")

    def test_add_entry_replaces_the_same_version_and_keeps_newest_first(self):
        log = [{"version": "1.0.68"}, {"version": "1.0.9"}]
        log = rn.add_entry(log, {"version": "1.0.69", "summary": "old"})
        log = rn.add_entry(log, {"version": "1.0.69", "summary": "new"})
        self.assertEqual([e["version"] for e in log], ["1.0.69", "1.0.68", "1.0.9"])
        self.assertEqual(log[0]["summary"], "new")


if __name__ == "__main__":
    unittest.main()
