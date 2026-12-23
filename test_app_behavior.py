#!/usr/bin/env python3
"""Runs the real page in a headless browser. Needs Playwright with Chromium: pip install playwright, playwright install chromium."""

from __future__ import annotations

from collections import Counter
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import Thread
import unittest
from urllib.parse import quote

from trust_metadata import SENSITIVE_PERMISSIONS

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError as error:
    raise unittest.SkipTest("Playwright isn't installed, so the page wasn't run") from error


ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))["entries"]
TRUST = json.loads((ROOT / "catalog-trust.json").read_text(encoding="utf-8"))["entries"]
ALTERNATIVES = json.loads((ROOT / "alternatives.json").read_text(encoding="utf-8"))
POPULARITY = json.loads((ROOT / "catalog-popularity.json").read_text(encoding="utf-8"))["sources"]
PACKAGES = {(item["store"], item["packageId"]): item for entry in TRUST.values() for item in entry["packages"]}
BLOCK_STORAGE = """
for (const name of ['getItem', 'setItem']) {
	Storage.prototype[name] = () => { throw new DOMException('Access is denied', 'SecurityError'); };
}
"""


class PagesHandler(SimpleHTTPRequestHandler):
    """Lets browsers keep files for ten minutes, as GitHub Pages does, and notes what they ask for."""

    asked: list[str] = []

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "max-age=600")
        super().end_headers()

    def log_message(self, *_: object) -> None:
        self.asked.append(self.path)


def packages_of(entry: dict) -> list[dict]:
    found = (PACKAGES.get((link["store"], link["packageId"])) for link in entry["storeLinks"])
    return [item for item in found if item]


def names_where(test) -> list[str]:
    return [entry["name"] for entry in CATALOG if test(entry, packages_of(entry))]


def anti_features(packages: list[dict]) -> set[str]:
    return {name for item in packages for name in item["antiFeatures"]}


def setUpModule() -> None:
    global server, playwright, browser, site
    server = ThreadingHTTPServer(("localhost", 0), partial(PagesHandler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://localhost:{server.server_port}/"
    playwright = sync_playwright().start()
    browser = playwright.chromium.launch()
    expect.set_options(timeout=30_000)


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
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_viewport_size({"width": 1280, "height": 900})
        self.errors: list[str] = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))

    def open(self, query: str = "") -> None:
        self.page.goto(site + query)
        expect(self.page.locator("#catalog-grid")).to_have_attribute("aria-busy", "false")

    def serve(self, name: str, content: object) -> None:
        self.page.route(f"**/{name}", lambda route: route.fulfill(json=content))

    def block(self, name: str) -> None:
        self.page.route(f"**/{name}", lambda route: route.fulfill(status=503, body="unavailable"))

    def count(self) -> int:
        return int(self.page.locator("#result-count").inner_text().replace(",", ""))

    def names(self) -> list[str]:
        return self.page.locator(".catalog-card h3").all_inner_texts()

    def search(self, text: str) -> None:
        self.page.locator("#catalog-search").fill(text)

    def card(self, name: str):
        self.open(f"?q={quote(name)}")
        return self.page.locator(f'.catalog-card[data-name="{name}"]')

    def chips(self) -> list[str]:
        return self.page.locator("#active-filters button > span:nth-child(2)").all_inner_texts()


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

    def test_hidden_anti_features_stay_in_the_address_without_store_details(self) -> None:
        self.block("catalog-trust.json")
        self.open("?exclude=Tracking")
        self.assertEqual(site + "?exclude=Tracking", self.page.url)
        self.assertEqual(["Hide: Tracks or reports activity"], self.chips())

        self.page.unroute("**/catalog-trust.json")
        self.page.reload()
        expect(self.page.locator("#catalog-grid")).to_have_attribute("aria-busy", "false")
        self.assertEqual(len(names_where(lambda _, packages: "Tracking" not in anti_features(packages))), self.count())

    def test_one_odd_record_keeps_the_list(self) -> None:
        entries = [{key: value for key, value in CATALOG[0].items() if key != "added"}, None, *CATALOG[1:]]
        trust = {**TRUST, "Odd": None, "Odder": {"packages": [None]}}
        self.serve("catalog.json", {"entries": entries})
        self.serve("catalog-trust.json", {"entries": trust})
        self.open("?sort=added")
        self.assertEqual(len(CATALOG), self.count())
        self.assertTrue(self.names())

    def test_numbers_in_place_of_text_never_hide_the_list(self) -> None:
        fields = ("name", "category", "sourceHost", "sourceUrl", "added")
        broken = [{**entry, field: 5} for entry, field in zip(CATALOG, fields)]
        self.serve("catalog.json", {"entries": [*broken, *CATALOG[len(fields):]]})
        dates = ({"sourcePushed": 5}, {"sourceUpdated": 5, "sourcePushed": None})
        self.serve("catalog-popularity.json", {"sources": {entry["sourceUrl"]: date for entry, date in zip(CATALOG, dates)}})
        for order in ("name", "category", "updated", "added", "stars"):
            with self.subTest(order=order):
                self.open(f"?sort={order}")
                self.assertEqual(len(CATALOG), self.count())
                self.assertTrue(self.names())

    def test_values_of_the_wrong_kind_only_cost_their_own_app(self) -> None:
        source = {"name": "Odd", "category": "Tools", "sourceHost": "example.test", "sourceUrl": "https://example.test/odd", "storeLinks": []}
        store = {"store": "F-Droid", "packageId": "org.odd", "url": "https://example.test"}
        odd = [
            {key: value for key, value in source.items() if key != "category"},
            {**source, "storeLinks": {}}, {**source, "storeLinks": [None]}, {**source, "replaces": "WhatsApp"},
            None, {**source, "name": {"toString": 1}}, {**source, "added": {"toString": 1}},
        ]
        readable = {**source, "name": "Readable", "storeLinks": [store]}
        self.serve("catalog.json", {"entries": [*odd, readable, *CATALOG]})
        package = {**store, "sensitivePermissions": [7], "permissionCount": 1}
        self.serve("catalog-trust.json", {"generatedAt": "soon", "entries": {"Odd": {"packages": [package]}, **TRUST}})
        self.serve("catalog-popularity.json", {"sources": {source["sourceUrl"]: {"latestReleaseDate": 20260101}}})
        for order in ("updated", "added"):
            self.open(f"?sort={order}")
            self.assertEqual(len(CATALOG) + 1, self.count())
        self.search("Readable")
        expect(self.page.locator('.catalog-card[data-name="Readable"]')).to_contain_text("1 less common one")

    def test_blocked_storage_still_loads_and_changes_theme(self) -> None:
        self.page.add_init_script(BLOCK_STORAGE)
        self.open()

        self.assertEqual(len(CATALOG), self.count())
        self.page.locator("#theme-select").select_option("light")
        expect(self.page.locator("html")).to_have_attribute("data-theme", "light")
        self.assertEqual([], self.errors)


class OfflineTests(PageTest):
    service_workers = "allow"

    def setUp(self) -> None:
        super().setUp()
        self.blocked: list[str] = []
        self.page.expose_function("reportBlocked", lambda address: self.blocked.append(address))
        self.page.add_init_script("addEventListener('securitypolicyviolation', event => reportBlocked(event.blockedURI))")
        self.start_worker()

    def start_worker(self) -> None:
        self.open()
        self.page.evaluate("""async () => {
            await navigator.serviceWorker.ready;
            if (!navigator.serviceWorker.controller) {
                await new Promise(done => navigator.serviceWorker.addEventListener('controllerchange', done, { once: true }));
            }
        }""")

    def cached_addresses(self) -> list[str]:
        keys = self.page.evaluate("""async () => {
            const names = await caches.keys();
            const requests = await Promise.all(names.map(async name => (await caches.open(name)).keys()));
            return requests.flat().map(request => request.url);
        }""")
        return [key.removeprefix(site) for key in keys]

    def test_searches_share_one_cached_page_that_opens_offline(self) -> None:
        for number in range(10):
            self.open(f"?q=search{number}")
        self.open("index.html?q=signal")
        pages = [name for name in self.cached_addresses() if not name.startswith("assets/") and ".json" not in name]
        self.assertEqual(["", "catalog.html"], sorted(pages))

        self.context.set_offline(True)
        self.open("?q=tailscale")
        self.assertIn("Tailscale", self.names())

    def test_offline_page_never_gets_a_script_made_for_another_version(self) -> None:
        self.context.set_offline(True)
        self.page.goto(site + "catalog.html")
        self.assertTrue(self.page.evaluate("document.styleSheets[0].cssRules.length"))
        self.open()
        self.assertEqual(len(CATALOG), self.count())

        answers = "address => fetch(address).then(() => true, () => false)"
        address = self.page.locator("link[rel=stylesheet]").get_attribute("href")
        self.assertTrue(self.page.evaluate(answers, address))
        self.assertFalse(self.page.evaluate(answers, address.partition("?")[0] + "?v=newer"))

    def test_copies_stored_by_the_released_version_are_cleared(self) -> None:
        self.page.evaluate("""async () => {
            await (await caches.open('android-foss-v0.0.16')).put('?q=old', new Response('old'));
            await (await caches.open('another-site-v1')).put('?q=theirs', new Response('theirs'));
            await (await navigator.serviceWorker.ready).unregister();
        }""")
        self.start_worker()
        self.page.wait_for_timeout(200)
        self.assertNotIn("?q=old", self.cached_addresses())
        self.assertIn("?q=theirs", self.cached_addresses())

    def test_scripts_are_checked_for_updates_on_every_visit(self) -> None:
        PagesHandler.asked.clear()
        self.open("?q=signal")
        self.assertTrue([path for path in PagesHandler.asked if path.startswith("/assets/app.js")], PagesHandler.asked)

    def test_content_policy_allows_the_page_and_nothing_else(self) -> None:
        self.search("calendar")
        self.page.locator("#theme-select").select_option("light")
        self.context.set_offline(True)
        self.open("?lang=es&q=calendar")
        self.assertEqual([], self.blocked)
        self.context.set_offline(False)

        self.page.evaluate("""() => {
            document.body.append(Object.assign(document.createElement('script'), { textContent: 'window.injected = true' }));
            document.body.append(Object.assign(document.createElement('img'), { src: 'https://example.invalid/pixel.png' }));
        }""")
        self.page.wait_for_function("document.querySelector('img[src*=invalid]').complete")
        self.assertIsNone(self.page.evaluate("window.injected ?? null"))
        self.assertEqual(["https://example.invalid/pixel.png", "inline"], sorted(self.blocked))


class FullListTests(PageTest):
    def test_every_app_is_listed_by_category_without_javascript(self) -> None:
        context = browser.new_context(java_script_enabled=False)
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(site)
        page.locator("noscript a").click()
        listed = []
        for section in page.locator("#list section").all():
            category = section.locator("h2").inner_text()
            for item in section.locator("li").all():
                listed.append((category, item.locator(".list-name").inner_text(), item.locator("a").count() - 1))
        self.assertIn("Alternative to Google Maps", page.locator("#list li", has_text="CoMaps").first.inner_text())
        categories = list(dict.fromkeys(entry["category"] for entry in CATALOG))
        expected = [(entry["category"], entry["name"], len(entry["storeLinks"])) for entry in CATALOG]
        self.assertEqual(sorted(expected, key=lambda app: categories.index(app[0])), listed)
        self.assertEqual("none", page.locator("#list ul").first.evaluate("list => getComputedStyle(list).listStyleType"))

    def test_page_links_to_it_and_it_keeps_the_chosen_theme(self) -> None:
        self.open()
        self.page.locator("#theme-select").select_option("light")
        self.page.get_by_role("link", name="Read the full catalog").click()
        expect(self.page.locator("h1")).to_have_text(f"All {len(CATALOG)} apps")
        expect(self.page.locator("html")).to_have_attribute("data-theme", "light")
        targets = self.page.locator(".list-contents a").evaluate_all("links => links.map(link => link.hash.slice(1))")
        self.assertEqual(len({entry["category"] for entry in CATALOG}), len(set(targets)))
        self.assertEqual([], [target for target in targets if self.page.locator(f"#{target}").count() != 1])


class FilterTests(PageTest):
    def test_search_finds_an_app_by_package(self) -> None:
        self.open()
        self.search("com.tailscale.ipn")

        self.assertEqual(["Tailscale"], self.names())

    def test_category_filter_matches_the_data(self) -> None:
        self.open()
        self.page.locator("#filter-category").select_option("Calendar")

        self.assertEqual(sorted(entry["name"] for entry in CATALOG if entry["category"] == "Calendar"), sorted(self.names()))


    def test_search_reads_summaries_and_ignores_accents(self) -> None:
        def only_in_summary(entry: dict, packages: list[dict]) -> bool:
            words = " ".join(str(value) for item in packages for value in (item.get("summary") or {}).values()).lower()
            other = json.dumps([entry["name"], entry["category"], entry["sourceUrl"], entry["storeLinks"]]).lower()
            return "shopping" in words and "shopping" not in other

        expected = names_where(only_in_summary)
        self.assertTrue(expected)
        self.open("?q=shopping")
        self.assertLessEqual(set(expected), set(self.names()))
        self.open("?lang=es&q=camaras")
        self.assertGreater(self.count(), 0)

    def test_searching_a_proprietary_app_shows_its_replacements_first(self) -> None:
        self.open()
        self.assertGreaterEqual(len(ALTERNATIVES), 50)
        for proprietary, replacements in ALTERNATIVES.items():
            with self.subTest(app=proprietary):
                self.search(proprietary)
                expected = [entry["name"] for entry in CATALOG if entry["name"] in replacements]
                cards = self.page.locator(".catalog-card").evaluate_all(
                    "cards => cards.map(card => [card.dataset.name, card.querySelector('.card-replaces')?.textContent || ''])"
                )
                self.assertCountEqual(expected, [name for name, _ in cards[: len(expected)]])
                for name, label in cards[: len(expected)]:
                    self.assertTrue(label.startswith("Alternative to "), name)
                    self.assertIn(proprietary, label.removeprefix("Alternative to ").split(", "))

    def test_address_restores_every_filter(self) -> None:
        query = "?q=a&category=Notes&store=F-Droid&trust=reproducible-verified&updated=730&host=github.com&discovery=stars100&license=gpl&android=30&exclude=NonFreeNet%2CTracking&sort=name"
        self.open(query)
        before = self.names()

        self.assertTrue(before)
        self.assertEqual(before, sorted(before, key=str.casefold))
        self.assertEqual(site + query, self.page.url)
        self.assertEqual(11, len(self.chips()))
        self.assertIn("License: GPL", self.chips())
        self.assertIn("Hide: Tracks or reports activity", self.chips())

    def test_changing_a_filter_writes_the_address(self) -> None:
        self.open("?lang=en")
        self.page.locator("#filter-store").select_option("F-Droid")
        self.page.locator("#filter-sort").select_option("stars")
        self.assertTrue(self.page.url.endswith("?lang=en&store=F-Droid&sort=stars"), self.page.url)
        self.page.locator("#clear-filters").click()
        self.assertTrue(self.page.url.endswith("?lang=en"), self.page.url)

    def test_bad_address_values_are_ignored(self) -> None:
        self.open("?category=Nope&android=abc&exclude=Nope&sort=Nope&license=")

        self.assertEqual(len(CATALOG), self.count())
        self.assertEqual("recommended", self.page.locator("#filter-sort").input_value())

    def test_each_chip_removes_only_its_filter_and_keeps_focus(self) -> None:
        self.open("?q=notes&store=F-Droid&exclude=NonFreeNet")
        self.page.get_by_role("button", name="Remove Store: F-Droid").click()

        self.assertEqual(["Search: notes", "Hide: Uses a non-free online service"], self.chips())
        self.assertEqual("", self.page.locator("#filter-store").input_value())
        self.assertIn("Hide:", self.page.evaluate("document.activeElement.textContent"))
        self.page.locator("#active-filters button").last.click()
        self.page.locator("#active-filters button").last.click()
        self.assertEqual("results-title", self.page.evaluate("document.activeElement.id"))
        self.assertEqual(len(CATALOG), self.count())

    def test_hiding_anti_features_matches_the_data(self) -> None:
        self.open()
        self.page.locator("#advanced-filters > summary").click()
        self.page.get_by_label("Uses a non-free online service").check()
        self.assertEqual(len(names_where(lambda _, packages: "NonFreeNet" not in anti_features(packages))), self.count())
        self.page.get_by_label("Tracks or reports activity").check()
        self.assertEqual(
            len(names_where(lambda _, packages: not anti_features(packages) & {"NonFreeNet", "Tracking"})), self.count()
        )

    def test_license_filter_groups_families_and_explains_them(self) -> None:
        self.open("?license=agpl")

        expected = names_where(lambda _, packages: any(str(item["license"]).startswith("AGPL-") for item in packages))
        self.assertEqual(len(expected), self.count())
        expect(self.page.locator("#license-hint")).to_contain_text("over a network")

    def test_android_filter_hides_apps_that_need_a_newer_version(self) -> None:
        self.open("?android=26")

        def fits(_: dict, packages: list[dict]) -> bool:
            levels = [item["minSdk"] for item in packages if item["minSdk"] is not None]
            return not levels or min(levels) <= 26

        self.assertEqual(len(names_where(fits)), self.count())
        self.assertLess(self.count(), len(CATALOG))

        # Every version from Android 4.0 on that a card can ask for is also one you can pick.
        needed = {item["minSdk"] for item in PACKAGES.values() if (item["minSdk"] or 0) >= 14}
        offered = self.page.locator("#filter-android option").evaluate_all("nodes => nodes.map(node => Number(node.value))")
        self.assertLessEqual(needed, set(offered))
        self.assertEqual(offered[1:], sorted(offered[1:], reverse=True))

    def test_newest_apps_come_first_with_the_day_they_joined(self) -> None:
        self.open()
        self.page.locator("#filter-sort").select_option("added")
        self.assertIn("sort=added", self.page.url)
        newest = sorted(CATALOG, key=lambda entry: entry["added"], reverse=True)[:24]
        self.assertEqual([entry["name"] for entry in newest], self.names())
        first = self.page.locator(".catalog-card").first
        expect(first.get_by_text(f"Added to the list {newest[0]['added']}")).to_be_visible()

    def test_option_counts_match_what_choosing_them_shows(self) -> None:
        self.open("?category=Notes")
        self.page.locator("#advanced-filters > summary").click()
        for control in ("#filter-store", "#filter-license", "#filter-trust"):
            options = self.page.locator(f"{control} option").evaluate_all(
                "nodes => nodes.filter(node => node.value).map(node => [node.value, node.textContent, node.disabled])"
            )
            for value, text, disabled in options:
                shown = int(text.rsplit("(", 1)[1].rstrip(")"))
                with self.subTest(control=control, value=value):
                    self.assertEqual(shown == 0, disabled)
                    if shown:
                        self.page.locator(control).select_option(value)
                        self.assertEqual(shown, self.count())
                        self.page.locator(control).select_option("")

    def test_source_dates_fill_in_for_missing_store_dates(self) -> None:
        def undated(entry: dict, packages: list[dict]) -> bool:
            source = POPULARITY.get(entry["sourceUrl"], {})
            return not any(item["lastUpdated"] for item in packages) and not source.get("latestReleaseDate") and not source.get("sourcePushed")

        self.open("?updated=unknown")
        self.assertEqual(len(names_where(undated)), self.count())


class CardTests(PageTest):
    def test_card_links_name_their_app(self) -> None:
        self.open()

        for card in self.page.locator(".catalog-card").all():
            name = card.locator("h3").inner_text()
            for link in card.locator("a").all():
                visible = link.evaluate("node => node.firstChild.textContent")
                self.assertEqual(f"{visible} for {name}", link.evaluate("node => node.textContent"))

    def test_permissions_and_anti_features_are_named(self) -> None:
        card = self.card("Aurora Store")
        for name in ("Uses a non-free online service", "Tracks or reports activity"):
            expect(card.locator(".signal.warning", has_text=name)).to_be_visible()

        card = self.card("Tailscale")
        details = card.locator(".signal-details", has_text="permission").first
        details.locator("summary").focus()
        self.page.keyboard.press("Enter")
        expect(details.locator("p").first).to_be_visible()
        self.assertNotIn("android.permission", details.inner_text())

    def test_permissions_that_are_not_sensitive_are_named_without_a_warning(self) -> None:
        [name, *_] = names_where(
            lambda entry, packages: len(packages) == 1
            and "android.permission.INTERNET" in packages[0]["otherPermissions"]
            and packages[0]["permissionCount"] > len(packages[0]["otherPermissions"])
            and not packages[0]["sensitivePermissions"] and not packages[0]["antiFeatures"]
        )
        [package] = packages_of(next(entry for entry in CATALOG if entry["name"] == name))
        card = self.card(name)
        details = card.locator(".signal-details", has_text=f"{package['permissionCount']} permissions")
        details.locator("summary").click()
        expect(details).to_contain_text("Internet access")
        expect(details).to_contain_text(f"{package['permissionCount'] - len(package['otherPermissions'])} more come")
        expect(card.locator(".signal.warning")).to_have_count(0)

    def test_powerful_permissions_are_a_warning(self) -> None:
        for name, label in (("Obtainium", "Install other apps"), ("LogFox", "Read system logs"), ("De1984", "Change protected system settings")):
            with self.subTest(app=name):
                details = self.card(name).locator(".signal-details", has_text="sensitive permission")
                details.locator("summary").click()
                expect(details.locator("p", has_text="Sensitive:")).to_contain_text(label)

    def test_no_technical_permission_names_reach_the_cards(self) -> None:
        for language in ("en", "es"):
            self.open(f"?lang={language}")
            shown = self.page.evaluate("""() => {
                const { state, applyFilters } = window.__androidFossCatalog;
                state.visibleLimit = state.items.length;
                applyFilters({ resetLimit: false });
                return [...document.querySelectorAll('.signal-details p')].map(line => line.textContent);
            }""")
            self.assertGreater(len(shown), len(CATALOG) // 2)
            self.assertEqual([], [line for line in shown if re.search(r"[A-Z]+_[A-Z]|undefined", line)])

    def test_reproducible_badge_opens_the_evidence(self) -> None:
        [entry, *_] = [entry for entry in CATALOG if any(item["reproducible"] for item in packages_of(entry))]
        [package, *_] = [item["packageId"] for item in packages_of(entry) if item["reproducible"]]
        link = self.card(entry["name"]).get_by_role("link", name=f"Reproducible verified for {entry['name']}")
        self.assertEqual(f"https://verification.f-droid.org/packages/{package}/", link.get_attribute("href"))
        expect(self.card("Tailscale").locator("a.signal")).to_have_count(0)

    def test_source_date_is_labeled(self) -> None:
        for field, label in (("latestReleaseDate", "Source release"), ("sourcePushed", "Source updated")):
            [name, *_] = names_where(
                lambda entry, packages: not packages
                and POPULARITY.get(entry["sourceUrl"], {}).get(field)
                and (field == "latestReleaseDate" or not POPULARITY[entry["sourceUrl"]]["latestReleaseDate"])
            )
            with self.subTest(name=name):
                expect(self.card(name).locator(".signal.info")).to_contain_text(label)

    def test_obtainium_is_offered_only_for_apps_with_an_apk_and_no_store(self) -> None:
        link = self.card("Signal-Foss").get_by_role("link", name="Add to Obtainium for Signal-Foss")
        self.assertEqual("obtainium://add/https://github.com/tw-hx/Signal-Android", link.get_attribute("href"))
        expect(self.page.locator(".card-note")).to_contain_text("needs the Obtainium app")
        for name in ("Apktool", "Tailscale"):
            with self.subTest(name=name):
                expect(self.card(name).locator("a[href^=obtainium]")).to_have_count(0)

    def test_own_guides_open_on_github(self) -> None:
        link = self.card("Open Android Projects").locator("a.source-button")
        self.assertEqual("https://github.com/SysAdminDoc/android-foss/blob/master/doc/OpenAndroidProjects.md", link.get_attribute("href"))

    def test_page_says_how_old_its_data_is(self) -> None:
        self.open()
        expect(self.page.locator("#data-dates")).to_contain_text("Store details checked")
        expect(self.page.locator("#data-dates")).to_contain_text("Stars and source dates checked")


class LanguageTests(PageTest):
    def text(self, script: str):
        self.open("?lang=es")
        return self.page.evaluate(script)

    def test_every_text_key_has_both_languages(self) -> None:
        missing = self.text("""() => {
            const { en, es } = window.androidFossText;
            const keys = (value, path) => value && typeof value === 'object' && !Array.isArray(value)
                ? Object.entries(value).flatMap(([key, child]) => keys(child, `${path}.${key}`)) : [path];
            const { page, categories, ...shared } = es;
            const used = [...document.querySelectorAll('[data-i18n], [data-i18n-label], [data-i18n-placeholder]')]
                .flatMap(node => [node.dataset.i18n, node.dataset.i18nLabel, node.dataset.i18nPlaceholder]).filter(Boolean);
            const spanish = keys(shared, ''), english = keys(en, '');
            return {
                shared: [...english.filter(key => !spanish.includes(key)), ...spanish.filter(key => !english.includes(key))],
                unused: Object.keys(page).filter(key => !used.includes(key)),
                untranslated: used.filter(key => !page[key]),
            };
        }""")
        self.assertEqual({"shared": [], "unused": [], "untranslated": []}, missing)

    def test_every_category_permission_and_anti_feature_is_named(self) -> None:
        names = self.text("() => ({ en: window.androidFossText.en, es: window.androidFossText.es })")
        self.assertEqual({entry["category"] for entry in CATALOG}, set(names["es"]["categories"]))
        asked = Counter(name.rsplit(".", 1)[1] for item in PACKAGES.values() for name in set(item["otherPermissions"]))
        common = {name for name, apps in asked.items() if apps >= 4 and not name.startswith("FOREGROUND_SERVICE_")}
        permissions = {name.rsplit(".", 1)[1] for name in SENSITIVE_PERMISSIONS} | common
        flags = {name for item in PACKAGES.values() for name in item["antiFeatures"]}
        for language in ("en", "es"):
            self.assertLessEqual(permissions, set(names[language]["permissions"]))
            self.assertLessEqual(flags, set(names[language]["antiFeatures"]))

    def test_no_english_text_is_left_on_the_spanish_page(self) -> None:
        english = """() => {
            const words = new Set();
            const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
            while (walk.nextNode()) {
                const node = walk.currentNode;
                if (!node.parentElement.closest('script, style, noscript, [lang="en"], h3')) words.add(node.textContent.trim());
            }
            for (const node of document.querySelectorAll('[aria-label], [placeholder]')) {
                words.add(node.getAttribute('aria-label') || node.placeholder);
            }
            return [...words].filter(Boolean);
        }"""
        self.open()
        before = set(self.page.evaluate(english))
        after = set(self.text(english))
        self.assertEqual("es", self.page.locator("html").get_attribute("lang"))
        same = {text for text in before & after if not re.fullmatch(r"[\d.,×]+|Android \d.*|(A|L)?GPL.*|MPL.*|Apache.*|MIT|BSD.*|ISC", text)}
        allowed = {"Android FOSS", "F-Droid", "IzzyOnDroid", "Android FOSS v0.0.16."}
        self.assertEqual(set(), {text for text in same - allowed if "." not in text or " " in text})

    def test_english_summaries_are_marked_as_english(self) -> None:
        [name, *_] = names_where(lambda _, packages: packages and all("en" in item["summary"] and "es" not in item["summary"] for item in packages))
        self.open(f"?lang=es&q={quote(name)}")
        summary = self.page.locator(f'.catalog-card[data-name="{name}"] .card-description')
        self.assertEqual("en", summary.get_attribute("lang"))

    def test_errors_are_spanish(self) -> None:
        self.block("catalog-trust.json")
        self.open("?lang=es")
        expect(self.page.locator("#data-notice")).to_contain_text("faltan los permisos")
        self.block("catalog.json")
        self.open("?lang=es")
        expect(self.page.locator("#status")).to_contain_text("No se pudo cargar")


if __name__ == "__main__":
    unittest.main()
