import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app_version import APP_VERSION
from cat_accessories import ACCESSORIES, ACCESSORY_BLURBS, Accessory


HIDDEN_IDS = {item.id for item in ACCESSORIES if item.hidden}
TEXT_SUFFIXES = {".html", ".css", ".js", ".json", ".svg"}


class SiteBuildTests(unittest.TestCase):
    def module(self):
        from scripts import build_site
        return build_site

    def build(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return self.module().build_site(Path(directory.name) / "site")

    def test_starter_items_follow_the_rule(self):
        ids = {item.id for item in self.module().starter_items()}
        self.assertEqual(ids, {
            "ribbon-clip", "round-glasses", "bell-collar", "bow-tie",
            "headphones", "beanie", "daisy-clip", "sunglasses", "striped-tee",
        })

    def test_starter_rule_never_admits_hidden_items(self):
        module = self.module()
        secret = Accessory("cheap-secret", "Cheap secret", "hat", "Shh", "keystrokes", 10, hidden=True)
        with patch.object(module, "ACCESSORIES", ACCESSORIES + (secret,)):
            ids = {item.id for item in module.starter_items()}
        self.assertNotIn("cheap-secret", ids)

    def test_pretend_week_matches_spec(self):
        module = self.module()
        self.assertEqual(len(module.PRETEND_WEEK), 7)
        self.assertEqual(sum(module.PRETEND_WEEK), 10_500)
        catalog = module.catalog()
        self.assertEqual(catalog["today"], 1440)
        self.assertEqual(catalog["last7"], 10_500)
        self.assertEqual(catalog["allTime"], 10_500)
        self.assertEqual(catalog["week"], list(module.PRETEND_WEEK))

    def test_showcase_progress_agrees_with_thresholds(self):
        showcase = {item["id"]: item for item in self.module().catalog()["showcase"]}
        self.assertEqual(list(showcase), [
            "beanie", "frog-hat", "party-hat", "chef-hat", "balloon-bunch", "dragon-wings",
        ])
        self.assertEqual(showcase["beanie"]["progress"], 100)
        self.assertIs(showcase["beanie"]["equipped"], True)
        self.assertEqual(showcase["frog-hat"]["progress"], 26)
        self.assertEqual(showcase["party-hat"]["progress"], 21)
        self.assertEqual(showcase["chef-hat"]["progress"], 8)
        self.assertEqual(showcase["balloon-bunch"]["progress"], 3)
        self.assertEqual(showcase["dragon-wings"]["progress"], 2)
        for item_id in ("frog-hat", "party-hat", "chef-hat", "balloon-bunch", "dragon-wings"):
            self.assertIs(showcase[item_id]["equipped"], False)
        for item_id, item in showcase.items():
            self.assertEqual(item["blurb"], ACCESSORY_BLURBS[item_id])

    def test_build_publishes_no_hidden_or_linux_content(self):
        out = self.build()
        stems = {path.stem for path in (out / "assets" / "accessories").glob("*.svg")}
        self.assertFalse(stems & HIDDEN_IDS)
        for path in out.rglob("*"):
            if path.suffix in TEXT_SUFFIXES:
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("Linux", text, path)
                for hidden in HIDDEN_IDS:
                    self.assertNotIn(hidden, text, path)
        json.loads((out / "catalog.json").read_text(encoding="utf-8"))

    def test_without_a_goatcounter_code_pages_carry_no_analytics(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        out = self.module().build_site(Path(directory.name) / "site", goatcounter_code="")
        for page in out.glob("*.html"):
            text = page.read_text(encoding="utf-8")
            self.assertNotIn("gc.zgo.at", text, page)
            self.assertNotIn("data-goatcounter=", text, page)
            self.assertNotIn(self.module().ANALYTICS_MARKER, text, page)

    def test_goatcounter_code_adds_the_script_to_every_page(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        out = self.module().build_site(Path(directory.name) / "site", goatcounter_code="cat-type")
        pages = list(out.glob("*.html"))
        self.assertEqual({page.name for page in pages},
                         {"index.html", "privacy.html", "help.html", "releases.html"})
        for page in pages:
            self.assertIn('data-goatcounter="https://cat-type.goatcounter.com/count"',
                          page.read_text(encoding="utf-8"), page)

    def test_goatcounter_script_is_locked_to_one_exact_file(self):
        # Without the fingerprint, whoever controls the script's host could
        # change the page's download links.
        tag = self.module().analytics_tag("cat-type")
        self.assertRegex(tag, r'src="https://gc\.zgo\.at/count\.v\d+\.js"')
        self.assertRegex(tag, r'integrity="sha384-[A-Za-z0-9+/]{64}"')
        self.assertIn('crossorigin="anonymous"', tag)

    def test_rejects_a_goatcounter_code_that_could_break_the_page(self):
        with self.assertRaises(ValueError):
            self.module().analytics_tag('x"><script>')

    def test_every_download_link_is_counted_as_a_click(self):
        text = (Path(__file__).resolve().parents[1] / "site" / "index.html").read_text(encoding="utf-8")
        for name in ("download-footer-windows", "download-footer-mac-arm64", "download-footer-mac-intel"):
            self.assertIn(f'data-goatcounter-click="{name}"', text)
        self.assertEqual(text.count("releases/latest/download/"), 3)

    def test_help_page_has_the_sections_the_app_links_to(self):
        # help_links is stdlib-only; the site job does not install the app's
        # GUI dependencies such as Pillow.
        from help_links import INPUT_MONITORING_HELP_URL

        text = (Path(__file__).resolve().parents[1] / "site" / "help.html").read_text(encoding="utf-8")
        anchor = INPUT_MONITORING_HELP_URL.split("#", 1)[1]
        self.assertIn(f'id="{anchor}"', text)
        self.assertIn('id="secure-keyboard-entry"', text)
        self.assertIn("Privacy_ListenEvent", text)
        self.assertIn("com.fungusta.cat-type", text)
        index = (Path(__file__).resolve().parents[1] / "site" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="help.html"', index)

    def test_build_copies_all_six_cats_and_excludes_site_tests(self):
        out = self.build()
        self.assertEqual(len(list((out / "assets" / "cats").glob("*.svg"))), 6)
        self.assertFalse((out / "tests").exists())


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_LOG = [
    {"version": "1.0.69", "date": "2026-12-28", "size": "patch", "summary": "Update checks work <b>again</b> & faster."},
    {"version": "2.0.0", "date": "2027-01-05", "size": "major", "headline": "A whole new cat",
     "summary": "Everything about the cat changed.", "points": ["One point.", "Two point."]},
    {"version": "1.1.0", "date": "2027-01-02", "size": "minor", "headline": "Christmas outfits",
     "points": ["A Santa hat."]},
]


class ReleaseLogPageTests(unittest.TestCase):
    def module(self):
        from scripts import build_site
        return build_site

    def build(self, log=SAMPLE_LOG):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        log_path = Path(directory.name) / "log.json"
        log_path.write_text(json.dumps(log), encoding="utf-8")
        out = self.module().build_site(Path(directory.name) / "site", goatcounter_code="", release_log=log_path)
        return (out / "releases.html").read_text(encoding="utf-8")

    def test_page_is_generated_in_the_site_style(self):
        text = self.build()
        self.assertNotIn(self.module().RELEASES_MARKER, text)
        self.assertIn("<h1>Cat Type releases</h1>", text)
        self.assertIn("What changed in each version.", text)
        self.assertIn('href="styles.css"', text)
        self.assertIn('class="site-footer"', text)
        self.assertIn('href="https://github.com/fungusta/cat-type/releases"', text)
        self.assertIn("Older releases are on GitHub", text)

    def article(self, text, version):
        for chunk in text.split("<article")[1:]:
            if f'id="v{version}"' in chunk:
                return chunk.split("</article>")[0]
        self.fail(f"no article for {version}")

    def test_each_size_renders_its_component(self):
        text = self.build()
        major = self.article(text, "2.0.0")
        self.assertIn("release-major", major)
        self.assertIn(">Major<", major)
        self.assertIn("<h2>A whole new cat</h2>", major)
        self.assertIn("Everything about the cat changed.", major)
        self.assertEqual(major.count("<li>"), 2)
        minor = self.article(text, "1.1.0")
        self.assertIn("release-minor", minor)
        self.assertIn(">Feature<", minor)
        self.assertIn("<h2>Christmas outfits</h2>", minor)
        self.assertIn("<li>A Santa hat.</li>", minor)
        patch_row = self.article(text, "1.0.69")
        self.assertIn("release-patch", patch_row)
        self.assertNotIn("<h2>", patch_row)
        self.assertIn('<time datetime="2026-12-28">28 Dec 2026</time>', patch_row)
        self.assertIn('href="#v1.0.69"', patch_row)

    def test_butter_is_only_for_the_major_tag(self):
        text = self.build()
        self.assertEqual(text.count("release-tag-major"), 1)

    def test_text_is_html_escaped(self):
        text = self.build()
        self.assertIn("Update checks work &lt;b&gt;again&lt;/b&gt; &amp; faster.", text)
        self.assertNotIn("<b>again</b>", text)

    def test_entries_are_newest_first(self):
        text = self.build()
        self.assertLess(text.index('id="v2.0.0"'), text.index('id="v1.1.0"'))
        self.assertLess(text.index('id="v1.1.0"'), text.index('id="v1.0.69"'))

    def test_an_invalid_log_stops_the_build(self):
        with self.assertRaises(ValueError):
            self.build([{"version": "1.0.69", "date": "2026-12-28", "size": "patch", "summary": "x" * 101}])

    def test_site_footers_link_the_release_log(self):
        for page in ("index.html", "help.html"):
            text = (ROOT / "site" / page).read_text(encoding="utf-8")
            self.assertIn('<a class="quiet-link" href="releases.html">What\'s new</a>', text, page)

    def test_the_real_release_log_is_valid(self):
        from scripts.release_notes import entry_errors, version_key
        log = json.loads((ROOT / "releases" / "log.json").read_text(encoding="utf-8"))
        for entry in log:
            self.assertEqual(entry_errors(entry), [], entry)
        versions = [entry["version"] for entry in log]
        self.assertEqual(versions, sorted(versions, key=version_key, reverse=True))
        # The newest entry is the version being built: a release build adds
        # it together with the new APP_VERSION.
        self.assertEqual(versions[0], APP_VERSION)
        self.assertEqual(versions[-1], "1.0.36")
        sizes = {entry["version"]: entry["size"] for entry in log}
        self.assertEqual(sizes["1.0.66"], "minor")
        self.assertEqual(sizes["1.0.67"], "minor")
        self.assertEqual(sizes["1.0.68"], "patch")


if __name__ == "__main__":
    unittest.main()
