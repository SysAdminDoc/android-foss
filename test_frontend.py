import json
import re
import struct
import unittest
from html.parser import HTMLParser
from pathlib import Path

from catalog_export import build_files


ROOT = Path(__file__).resolve().parent
VERSION = "0.0.16"


class AssetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.stylesheets = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "script" and values.get("src"):
            self.scripts.append(values["src"])
        if tag == "link" and values.get("rel") == "stylesheet":
            self.stylesheets.append(values.get("href"))


def png_size(path):
    with path.open("rb") as image:
        header = image.read(24)
    if header[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError(f"{path} is not a PNG")
    return struct.unpack(">II", header[16:24])


def luminance(color):
    channels = [int(color[at : at + 2], 16) / 255 for at in (1, 3, 5)]
    channels = [value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(first, second):
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class FrontendTests(unittest.TestCase):
    def test_catalog_coverage_matches_marketing_copy(self):
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        entries = catalog["entries"]
        index = (ROOT / "index.html").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        totals = {
            "stat-apps": len(entries),
            "stat-categories": len({entry["category"] for entry in entries}),
            "stat-links": sum(len(entry["storeLinks"]) for entry in entries),
            "result-count": len(entries),
        }
        for element, total in totals.items():
            self.assertIn(f'id="{element}">{total}<', index)
        self.assertIn(f"Search {len(entries)} open-source", index)
        self.assertIn(f"Browse {len(entries)} free", readme)
        self.assertEqual(5, sum(entry["category"] == "Calendar" for entry in entries))

    def test_exported_files_match_the_readme(self):
        for name, text in build_files().items():
            with self.subTest(file=name):
                current = (ROOT / name).read_text(encoding="utf-8")
                self.assertTrue(text == current, f"{name} is out of date, run python catalog_export.py")

    def test_frontend_uses_local_runtime_assets(self):
        parser = AssetParser()
        parser.feed((ROOT / "index.html").read_text(encoding="utf-8"))
        # The version after "?v=" keeps a new page from running with an older script the browser kept.
        paths = [address.partition("?v=")[0] for address in parser.scripts + parser.stylesheets if "?v=" in address]
        self.assertEqual(["assets/i18n.js", "assets/app.js", "assets/styles.css"], paths)
        for relative_path in paths:
            self.assertTrue((ROOT / relative_path).is_file(), relative_path)

    def test_text_colors_are_readable_in_both_themes(self):
        styles = (ROOT / "assets/styles.css").read_text(encoding="utf-8")
        dark, light = re.findall(r"^:root[^{]*\{(.*?)^\}", styles, re.MULTILINE | re.DOTALL)
        for theme, block in (("dark", dark), ("light", light)):
            colors = dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{6});", block))
            pairs = [("accent-text", "accent"), ("accent-text", "accent-strong"), ("cyan-text", "cyan")]
            for text in ("text", "muted", "subtle", "accent-strong", "cyan", "warning", "danger"):
                pairs += [(text, surface) for surface in ("bg", "bg-soft", "surface", "surface-strong", "surface-hover")]
            for text, surface in pairs:
                with self.subTest(theme=theme, text=text, surface=surface):
                    self.assertGreaterEqual(contrast(colors[text], colors[surface]), 4.5)

    def test_manifest_and_icons_are_installable(self):
        manifest = json.loads((ROOT / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual("Android FOSS", manifest["name"])
        self.assertEqual("standalone", manifest["display"])
        icon_sizes = {icon["sizes"]: ROOT / icon["src"] for icon in manifest["icons"]}
        self.assertEqual((192, 192), png_size(icon_sizes["192x192"]))
        self.assertEqual((512, 512), png_size(icon_sizes["512x512"]))
        self.assertEqual((1024, 1024), png_size(ROOT / "assets/brand/android-foss-mark.png"))

    def test_header_logo_is_small_and_sharp(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        image = re.search(r'<img src="([^"]+)" alt="" width="(\d+)"', page)
        logo = ROOT / image.group(1)
        self.assertLess(logo.stat().st_size, 15_000)
        self.assertGreaterEqual(png_size(logo)[0], 3 * int(image.group(2)))
        self.assertIn(f'<link rel="preload" href="{image.group(1)}"', page)

    def test_brand_archive_preserves_selected_direction(self):
        concepts = ROOT / "assets" / "brand" / "concepts"
        selection = json.loads((concepts / "selection.json").read_text(encoding="utf-8"))
        selected = concepts / selection["selectedConcepts"][0]
        master = ROOT / "assets" / "brand" / "android-foss-selected-master.png"
        supporting = concepts / selection["selectedSupportingConcepts"][0]
        self.assertEqual(selected.read_bytes(), master.read_bytes())
        self.assertTrue(supporting.is_file())
        self.assertGreaterEqual(len(list(concepts.glob("direction-*.png"))), 4)

    def test_marketing_screenshots_are_full_resolution_pngs(self):
        screenshots = ROOT / "assets" / "screenshots"
        for name in ("catalog-home.png", "catalog-search.png", "catalog-light.png"):
            path = screenshots / name
            self.assertEqual((1265, 712), png_size(path))

    def test_social_preview_is_full_resolution(self):
        self.assertEqual((1280, 640), png_size(ROOT / "assets" / "social-preview.png"))

    def test_version_strings_match(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        index = (ROOT / "index.html").read_text(encoding="utf-8")
        script = (ROOT / "assets/app.js").read_text(encoding="utf-8")
        service_worker = (ROOT / "sw.js").read_text(encoding="utf-8")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"version-{VERSION}-", readme)
        self.assertIn(f"Android FOSS v{VERSION}", index)
        self.assertIn(f"APP_VERSION = '{VERSION}'", script)
        self.assertIn(f"android-foss-v{VERSION}", service_worker)
        self.assertIn(f"Android FOSS v{VERSION}", changelog)

    def test_public_copy_uses_plain_punctuation(self):
        for name in ("README.md", "CHANGELOG.md", "index.html", "assets/i18n.js"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, "[—–]", name)
            self.assertNotIn(" - ", text, name)


if __name__ == "__main__":
    unittest.main()
