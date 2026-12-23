#!/usr/bin/env python3
"""Offline tests for the day each app joined the list."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import catalog_dates
from catalog_dates import app_identities, carry_dates, dates_from_versions, join_dates


def app(name: str, source: str, *packages: str) -> list:
    return app_identities(name, f"https://github.com/{source}", list(packages))


VERSIONS = [
    ("2018-01-01", """
- [**Old Name**](https://github.com/first/app) <sup>**[[F-Droid](https://f-droid.org/repository/browse/?fdid=org.first.app)]**</sup>
- [**Gone**](https://github.com/gone/app)
- [**Mail**](https://github.com/shared/repo) <sup>**[[F-Droid](https://f-droid.org/app/org.shared.mail)]**</sup>
"""),
    ("2020-02-02", """
* [**New Name**](https://codeberg.org/first/app) <sup>**[[F-Droid](https://f-droid.org/packages/org.first.app)]**</sup>
* [**Mail**](https://github.com/shared/repo/) <sup>**[[F-Droid](https://f-droid.org/packages/org.shared.mail)]**</sup>
"""),
    ("2022-03-03", """
* [**New Name**](https://codeberg.org/first/app)
* [**Gone**](https://github.com/gone/app)
* [**Mail**](https://github.com/shared/repo) <sup>**[[F-Droid](https://f-droid.org/packages/org.shared.mail)]**</sup>
    * [**Mail Beta**](https://github.com/shared/repo) <sup>**[[IzzyOnDroid](https://apt.izzysoft.de/packages/org.shared.beta)]**</sup>
"""),
]


class CatalogDatesTests(unittest.TestCase):
    def test_dates_survive_renames_moves_and_old_formats(self) -> None:
        dates = carry_dates([
            [("name", "new name")],
            [("name", "gone")],
            [("package", "org.shared.mail")],
            [("package", "org.shared.beta")],
        ], dates_from_versions(VERSIONS), None)

        self.assertEqual(["2018-01-01", "2022-03-03", "2018-01-01", "2022-03-03"], dates)

    def test_new_app_from_a_listed_repository_gets_its_own_date(self) -> None:
        known = dates_from_versions(VERSIONS[:1])
        apps = [app("Mail", "shared/repo", "org.shared.mail"), app("Calendar", "shared/repo", "org.shared.calendar")]

        self.assertEqual(["2018-01-01", None], carry_dates(apps, known, None))

    def test_app_listed_twice_keeps_its_date(self) -> None:
        known = dates_from_versions(VERSIONS[:1])

        self.assertEqual(["2018-01-01"] * 2, carry_dates([app("Gone", "gone/app")] * 2, known, None))

    def test_history_is_read_only_for_unknown_apps(self) -> None:
        listed, committed, fresh = app("Mail", "shared/repo"), app("Gone", "gone/app"), app("Fresh", "fresh/app")
        known = {("name", "mail"): "2017-07-07"}
        with patch.object(catalog_dates, "readme_versions", return_value=VERSIONS) as history:
            self.assertEqual(["2017-07-07"], join_dates([listed], known))
            history.assert_not_called()
            with patch.object(catalog_dates, "date") as clock:
                clock.today.return_value.isoformat.return_value = "2026-12-23"
                self.assertEqual(["2017-07-07", "2022-03-03", "2026-12-23"], join_dates([listed, committed, fresh], known))


if __name__ == "__main__":
    unittest.main()
