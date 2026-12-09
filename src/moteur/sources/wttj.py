"""The Welcome to the Jungle job board (SRC-133 to SRC-136).

Its pages query Algolia with a public search key published in ``window.env``. The source
reads that key, runs one search per keyword, filtered on the site's side, then reads the
public data of each retained ad.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import urlencode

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
from moteur.sources.station_f import experience_sentence, salary_label

SITE = "https://www.welcometothejungle.com"
KEY_PAGE = f"{SITE}/fr/jobs"
API = "https://api.welcometothejungle.com/api/v1/organizations/{organisation}/jobs/{slug}"
APPLICATION = "CSEKHVMS53"
SEARCH_URL = f"https://{APPLICATION.lower()}-dsn.algolia.net/1/indexes/{{index}}/query"
PAGE_SIZE = 50
REMOTE = {
    "fulltime": "télétravail total",
    "partial": "télétravail partiel",
    "punctual": "télétravail ponctuel",
}
_KEY = re.compile(r'"ALGOLIA_API_KEY_CLIENT"\s*:\s*"([\w-]+)"')
_PREFIX = re.compile(r'"ALGOLIA_JOBS_INDEX_PREFIX"\s*:\s*"([\w-]+)"')
_JOB = re.compile(r"/companies/([^/]+)/jobs/([^/?#]+)")


def search_settings(page: str) -> tuple[str, str]:
    """Search key and index of the jobs, from the page's `window.env` (SRC-133)."""
    key = _KEY.search(page)
    if not key:
        raise SourceError(f"{KEY_PAGE}: no search key in the page")
    prefix = _PREFIX.search(page)
    return key.group(1), f"{prefix.group(1) if prefix else 'wttj_jobs_production'}_fr"


def search_filters(
    countries: Sequence[str], oldest: date, excluded_sectors: Sequence[str], employees_max: int
) -> str:
    """The Algolia filter of every search (SRC-134)."""
    parts: list[str] = []
    codes = [code.strip().upper() for code in countries if code.strip()]
    if codes:
        parts.append("(" + " OR ".join(f"offices.country_code:{code}" for code in codes) + ")")
    parts += ["NOT contract_type:internship", "NOT contract_type:apprenticeship"]
    since = int(datetime.combine(oldest, time(), tzinfo=UTC).timestamp())
    parts.append(f"published_at_timestamp >= {since}")
    parts += [f"NOT sectors.parent_reference:{sector}" for sector in excluded_sectors]
    if employees_max > 0:
        parts.append(f"organization.nb_employees <= {employees_max}")
    return " AND ".join(parts)


def ad_wttj(hit: dict[str, Any]) -> JobAd | None:
    """One search result as an ad; `None` without a name or slugs (SRC-135)."""
    title = string(hit.get("name"))
    organisation = table(hit.get("organization"))
    organisation_slug = string(organisation.get("slug"))
    slug = string(hit.get("slug"))
    if not title or not organisation_slug or not slug:
        return None
    cities: list[str] = []
    for office in items(hit.get("offices")):
        city = string(table(office).get("city"))
        if city and city not in cities:
            cities.append(city)
    remote = REMOTE.get(string(hit.get("remote")), "")
    return JobAd(
        company=string(organisation.get("name")) or "Entreprise non précisée",
        title=title,
        location=", ".join([*cities, remote] if remote else cities),
        url=f"{SITE}/fr/companies/{organisation_slug}/jobs/{slug}",
        source="welcome_to_the_jungle",
        description="",
        salary=salary_label(hit),
        published_on=string(hit.get("published_at"))[:10],
    )


class SourceWttj:
    def __init__(
        self,
        client: HttpClient,
        searches: Sequence[str],
        countries: Sequence[str],
        pages_max: int,
        published_since: int,
        excluded_sectors: Sequence[str],
        employees_max: int,
        *,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._client = client
        self._searches = searches
        self._countries = countries
        self._pages_max = pages_max
        self._published_since = published_since
        self._excluded_sectors = excluded_sectors
        self._employees_max = employees_max
        self._today = today
        # Experience sentence of each ad, put in front of its text (SRC-136).
        self._experience: dict[str, str] = {}

    @property
    def name(self) -> str:
        return "welcome_to_the_jungle"

    def _search(self, key: str, index: str, filters: str, search: str) -> list[dict[str, Any]]:
        """The results of one keyword, page after page (SRC-134)."""
        headers = {"X-Algolia-Application-Id": APPLICATION, "X-Algolia-API-Key": key}
        hits: list[dict[str, Any]] = []
        for page in range(self._pages_max):
            params = urlencode(
                {"query": search, "hitsPerPage": PAGE_SIZE, "page": page, "filters": filters}
            )
            answer = table(
                self._client.post_json(
                    SEARCH_URL.format(index=index), body={"params": params}, headers=headers
                )
            )
            hits.extend(map(table, items(answer.get("hits"))))
            pages = answer.get("nbPages")
            if not isinstance(pages, int) or page + 1 >= pages:
                break
        return hits

    def collect(self) -> list[JobAd]:
        key, index = search_settings(self._client.get_text(KEY_PAGE))
        oldest = self._today() - timedelta(days=self._published_since)
        filters = search_filters(
            self._countries, oldest, self._excluded_sectors, self._employees_max
        )
        seen: dict[str, JobAd] = {}
        for hits in in_parallel(
            lambda search: self._search(key, index, filters, search),
            self._searches,
            SEARCHES_IN_PARALLEL,
        ):
            for hit in hits:
                ad = ad_wttj(hit)
                if ad is None:
                    continue
                identifier = string(hit.get("objectID")) or ad.url
                if identifier not in seen:
                    seen[identifier] = ad
                    self._experience[ad.url] = experience_sentence(hit)
        return list(seen.values())

    def add_details(self, ad: JobAd) -> JobAd:
        """Description and profile from the ad's public data (SRC-136)."""
        found = _JOB.search(ad.url)
        if not found:
            return ad
        data = table(
            self._client.get_json(API.format(organisation=found.group(1), slug=found.group(2)))
        )
        job = table(data.get("job")) or data
        text = " ".join(
            part
            for part in (
                plain_text(string(job.get("description"))),
                plain_text(string(job.get("profile"))),
            )
            if part
        )
        if not text:
            return ad
        sentence = self._experience.get(ad.url, "")
        return replace(ad, description=" ".join(part for part in (sentence, text) if part))
