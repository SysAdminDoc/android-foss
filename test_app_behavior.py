#!/usr/bin/env python3
"""Runs the real page in a headless browser. Needs Playwright with Chromium: pip install playwright, playwright install chromium."""

from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
import unittest

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError as error:
    raise unittest.SkipTest("Playwright isn't installed, so the page wasn't run") from error


ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))["entries"]
TRUST = json.loads((ROOT / "catalog-trust.json").read_text(encoding="utf-8"))["entries"]
BLOCK_STORAGE = """
for (const name of ['getItem', 'setItem']) {
	Storage.prototype[name] = () => { throw new DOMException('Access is denied', 'SecurityError'); };
}
"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass


def setUpModule() -> None:
    global server, playwright, browser, site
    server = ThreadingHTTPServer(("localhost", 0), partial(QuietHandler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://localhost:{server.server_port}/"
    playwright = sync_playwright().start()
    browser = playwright.chromium.launch()


def tearDownModule() -> None:
    browser.close()
    playwright.stop()
    server.shutdown()
    server.server_close()


class PageTest(unittest.TestCase):
    """Each test gets a clean profile. The service worker stays out unless a test asks for it."""

    service_workers = "block"

    def setUp(self) -> None:
        self.context = browser.new_context(service_workers=self.service_workers, locale="en-US")
        self.context.set_default_timeout(8000)
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.errors: list[str] = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))

    def open(self, query: str = "") -> None:
        self.page.goto(site + query)
        expect(self.page.locator("#catalog-grid")).to_have_attribute("aria-busy", "false")

    def block(self, name: str) -> None:
        self.page.route(f"**/{name}", lambda route: route.fulfill(status=503, body="unavailable"))

    def count(self) -> int:
        return int(self.page.locator("#result-count").inner_text().replace(",", ""))

    def names(self) -> list[str]:
        return self.page.locator(".catalog-card h3").all_inner_texts()

    def search(self, text: str) -> None:
        self.page.locator("#catalog-search").fill(text)


class LoadingTests(PageTest):
    def test_normal_load_lists_every_app(self) -> None:
        self.open()

        self.assertEqual(len(CATALOG), self.count())
        self.assertEqual(24, self.page.locator(".catalog-card").count())
        expect(self.page.locator("#data-notice")).to_be_hidden()
        self.assertEqual([], self.errors)

    def test_failed_optional_file_keeps_the_list(self) -> None:
        for name, words in (("catalog-trust.json", "permissions"), ("catalog-popularity.json", "stars")):
            with self.subTest(name=name):
                self.block(name)
                self.open()

                self.assertEqual(len(CATALOG), self.count())
                expect(self.page.locator("#data-notice")).to_contain_text(words)
                self.search("signal-foss")
                self.assertEqual(["Signal-Foss"], self.names())
                self.page.unroute(f"**/{name}")
        self.assertEqual([], self.errors)

    def test_failed_catalog_shows_the_error(self) -> None:
        self.block("catalog.json")
        self.open()

        expect(self.page.locator("#status")).to_be_visible()
        expect(self.page.locator("#catalog-grid")).to_be_hidden()

    def test_blocked_storage_still_loads_and_changes_theme(self) -> None:
        self.page.add_init_script(BLOCK_STORAGE)
        self.open()

        self.assertEqual(len(CATALOG), self.count())
        self.page.locator("#theme-select").select_option("light")
        expect(self.page.locator("html")).to_have_attribute("data-theme", "light")
        self.assertEqual([], self.errors)


class FilterTests(PageTest):
    def test_search_finds_an_app_by_package(self) -> None:
        self.open()
        self.search("com.tailscale.ipn")

        self.assertEqual(["Tailscale"], self.names())

    def test_category_filter_matches_the_data(self) -> None:
        self.open()
        self.page.locator("#filter-category").select_option("Calendar")

        self.assertEqual(sorted(entry["name"] for entry in CATALOG if entry["category"] == "Calendar"), sorted(self.names()))


class CardTests(PageTest):
    def test_card_links_name_their_app(self) -> None:
        self.open()

        for card in self.page.locator(".catalog-card").all():
            name = card.locator("h3").inner_text()
            for link in card.locator("a").all():
                visible = link.evaluate("node => node.firstChild.textContent")
                self.assertEqual(f"{visible} for {name}", link.evaluate("node => node.textContent"))


if __name__ == "__main__":
    unittest.main()
