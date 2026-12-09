"""Job boards of venture capital portfolios hosted by Getro (SRC-128 to SRC-132).

A board (``talent.daphni.com``…) reads its ads from ``api.getro.com`` with the board's
collection number, found in the data of the board's own page. One source reads every
board of ``[getro] tableaux``.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from functools import partial
from typing import Any

from moteur.models import JobAd
from moteur.sources.base import (
    SEARCHES_IN_PARALLEL,
    HttpClient,
    SourceError,
    in_parallel,
    items,
    plain_text,
    string,
    table,
)
from moteur.sources.station_f import salary_label

log = logging.getLogger(__name__)

SEARCH_URL = "https://api.getro.com/api/v2/collections/{number}/search/jobs"
PAGE_SIZE = 20
HEADERS = {"Accept": "application/json"}
CRAWL_DELAY = 1.0
COUNTRIES = {
    "fr": "France",
    "gb": "United Kingdom",
    "be": "Belgium",
    "de": "Germany",
    "es": "Spain",
    "it": "Italy",
    "nl": "Netherlands",
    "ch": "Switzerland",
    "lu": "Luxembourg",
    "ie": "Ireland",
    "pt": "Portugal",
    "us": "United States",
}
REMOTE = {"remote": "télétravail total", "hybrid": "télétravail partiel"}
_NEXT_DATA = re.compile(
    r"<script[^>]*id=[\"']__NEXT_DATA__[\"'][^>]*>(.*?)</script>", re.IGNORECASE | re.DOTALL
)


def page_data(page: str) -> dict[str, Any]:
    """The `__NEXT_DATA__` of a board page; empty when missing or unreadable."""
    found = _NEXT_DATA.search(page)
    if not found:
        return {}
    try:
        return table(json.loads(found.group(1)))
    except ValueError:
        return {}


def collection_number(page: str) -> str:
    """The board's collection number, `network.id` of the page data (SRC-128)."""
    props = table(table(page_data(page).get("props")).get("pageProps"))
    number = props.get("network")
    value = table(number).get("id")
    return str(value).strip() if isinstance(value, str | int) and str(value).strip() else ""


def country_names(codes: Sequence[str]) -> list[str]:
    """Known countries of `[criteres] pays`, as the board names them (SRC-129)."""
    names: list[str] = []
    for code in codes:
        name = COUNTRIES.get(code.strip().lower())
        if name and name not in names:
            names.append(name)
    return names


def board_page(host: str, job: dict[str, Any]) -> str:
    organisation = string(table(job.get("organization")).get("slug"))
    slug = string(job.get("slug"))
    if not organisation or not slug:
        return ""
    return f"https://{host}/companies/{organisation}/jobs/{slug}"


def _created(job: dict[str, Any]) -> date | None:
    value = job.get("created_at")
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        return None
    return datetime.fromtimestamp(value, tz=UTC).date()


def _salary(job: dict[str, Any]) -> str:
    if string(job.get("compensation_period")) != "year":
        return ""
    if string(job.get("compensation_currency")) != "EUR":
        return ""

    def euros(key: str) -> float | None:
        cents = job.get(key)
        if isinstance(cents, bool) or not isinstance(cents, int | float) or cents <= 0:
            return None
        return cents / 100

    return salary_label(
        {
            "salary_period": "yearly",
            "salary_minimum": euros("compensation_amount_min_cents"),
            "salary_maximum": euros("compensation_amount_max_cents"),
        }
    )


def ad_getro(host: str, job: dict[str, Any]) -> JobAd | None:
    """One search result as an ad; `None` without a title or an id (SRC-131)."""
    title = string(job.get("title"))
    if not title or job.get("id") in (None, ""):
        return None
    places = ", ".join(string(place) for place in items(job.get("locations")) if string(place))
    remote = REMOTE.get(string(job.get("work_mode")), "")
    created = _created(job)
    return JobAd(
        company=string(table(job.get("organization")).get("name")) or "Entreprise non précisée",
        title=title,
        location=", ".join(part for part in (places, remote) if part),
        url=string(job.get("url")) or board_page(host, job),
        source="getro",
        description="",
        salary=_salary(job),
        published_on=created.isoformat() if created else "",
    )


def is_kept(job: dict[str, Any], oldest: date) -> bool:
    """Recent enough and not an internship (SRC-130)."""
    if string(job.get("seniority")) == "internship":
        return False
    created = _created(job)
    return created is None or created >= oldest


def description(page: str) -> str:
    """The job's text in the data of its board page (SRC-132)."""
    props = table(table(page_data(page).get("props")).get("pageProps"))
    job = table(table(table(props.get("initialState")).get("jobs")).get("currentJob"))
    return plain_text(string(job.get("description")))


class SourceGetro:
    def __init__(
        self,
        client: HttpClient,
        boards: Sequence[str],
        searches: Sequence[str],
        countries: Sequence[str],
        pages_max: int,
        published_since: int,
        *,
        today: Callable[[], date] = date.today,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._boards = boards
        self._searches = searches
        self._countries = country_names(countries)
        self._pages_max = pages_max
        self._published_since = published_since
        self._today = today
        self._sleep = sleep
        # Board page of each kept ad, by its link (SRC-132).
        self._pages: dict[str, str] = {}

    @property
    def name(self) -> str:
        return "getro"

    def _search(self, number: str, search: str) -> list[dict[str, Any]]:
        """The results of one keyword on one board, page after page (SRC-129)."""
        url = SEARCH_URL.format(number=number)
        jobs: list[dict[str, Any]] = []
        for page in range(self._pages_max):
            body: dict[str, Any] = {"query": search, "page": page, "hitsPerPage": PAGE_SIZE}
            if self._countries:
                body["filters"] = {"searchable_locations": self._countries}
            results = table(
                table(self._client.post_json(url, body=body, headers=HEADERS)).get("results")
            )
            found = [table(job) for job in items(results.get("jobs"))]
            jobs.extend(found)
            total = results.get("count")
            if len(found) < PAGE_SIZE or (isinstance(total, int) and len(jobs) >= total):
                break
        return jobs

    def _number(self, host: str) -> str:
        try:
            number = collection_number(self._client.get_text(f"https://{host}/jobs"))
        except SourceError as error:
            log.warning("Getro board %s skipped: %s", host, error)
            return ""
        if not number:
            log.warning("Getro board %s skipped: no collection number in its page", host)
        return number

    def collect(self) -> list[JobAd]:
        oldest = self._today() - timedelta(days=self._published_since)
        boards = [(host, self._number(host)) for host in self._boards]
        readable = [(host, number) for host, number in boards if number]
        if self._boards and not readable:
            raise SourceError("no Getro board could be read")
        seen: dict[str, JobAd] = {}
        for host, number in readable:
            for jobs in in_parallel(
                partial(self._search, number), self._searches, SEARCHES_IN_PARALLEL
            ):
                for job in jobs:
                    ad = ad_getro(host, job) if is_kept(job, oldest) else None
                    identifier = str(job.get("id"))
                    if ad is None or identifier in seen:
                        continue
                    seen[identifier] = ad
                    self._pages[ad.url] = board_page(host, job)
        return list(seen.values())

    def add_details(self, ad: JobAd) -> JobAd:
        """The text of the ad's board page (SRC-132)."""
        page = self._pages.get(ad.url, "")
        if not page:
            return ad
        self._sleep(CRAWL_DELAY)
        text = description(self._client.get_text(page))
        return replace(ad, description=text) if text else ad
