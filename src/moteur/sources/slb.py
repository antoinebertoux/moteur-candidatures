"""SLB's job offers, ``careers.slb.com`` (SRC-162 and SRC-163).

The job list is a Coveo search. The site hands every visitor an anonymous search token
from a public address of the same host; User agreed to the engine using it (10/12/2026).
The index holds no ad text, and the ad pages show none either.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from datetime import UTC, datetime

from moteur.config import TargetCompany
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
from moteur.sources.talentsoft import host_of

SEARCH_URL = "https://platform.cloud.coveo.com/rest/search/v2"
JOBS_SOURCE = "ATS_Jobs_Source - Prod"
SEARCH_HUB = "CoveoJobsHub"
PAGE_SIZE = 100
PAGES_MAX = 5


def token_organization(token: str) -> str:
    """The Coveo organization named in the token's payload, or "" (SRC-162)."""
    parts = token.split(".")
    if len(parts) != 3:
        return ""
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(payload))
    except ValueError:
        return ""
    return string(table(data).get("organization"))


def slb_body(keyword: str, page: int) -> dict[str, object]:
    return {
        "q": keyword,
        "cq": f'@source==$"{JOBS_SOURCE}"',
        "searchHub": SEARCH_HUB,
        "numberOfResults": PAGE_SIZE,
        "firstResult": page * PAGE_SIZE,
    }


def _day(milliseconds: object) -> str:
    if isinstance(milliseconds, bool) or not isinstance(milliseconds, int | float):
        return ""
    if milliseconds <= 0:
        return ""
    return datetime.fromtimestamp(milliseconds / 1000, tz=UTC).date().isoformat()


def _first(value: object) -> str:
    return string(next(iter(items(value)), "")) if isinstance(value, list) else string(value)


def ads_slb(company: str, answer: object) -> list[JobAd]:
    """The ads of a search answer (SRC-163)."""
    ads = []
    for result in items(table(answer).get("results")):
        job = table(result)
        raw = table(job.get("raw"))
        title = plain_text(string(job.get("title")))
        # The index writes the address followed by a space and a number.
        url = (string(job.get("clickUri")) or string(raw.get("clickableuri"))).split(" ")[0]
        if not title or not url:
            continue
        city = string(raw.get("city"))
        city = "" if city.lower() == "multi-location" else city
        place = ", ".join(p for p in (city, _first(raw.get("country"))) if p)
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=place,
                url=url,
                source="slb",
                published_on=_day(raw.get("jobposteddate")),
            )
        )
    return ads


class SourceSlb:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._host = host_of(company.identifier)
        self._searches: Sequence[str] = company.searches

    @property
    def name(self) -> str:
        return f"slb:{self._company.name}"

    def _search(self, keyword: str, token: str, organization: str) -> list[JobAd]:
        found: list[JobAd] = []
        url = f"{SEARCH_URL}?organizationId={organization}"
        headers = {"Authorization": f"Bearer {token}"}
        for page in range(PAGES_MAX):
            answer = self._client.post_json(url, body=slb_body(keyword, page), headers=headers)
            results = items(table(answer).get("results"))
            found.extend(ads_slb(self._company.name, answer))
            total = table(answer).get("totalCount")
            if len(results) < PAGE_SIZE or not isinstance(total, int):
                break
            if (page + 1) * PAGE_SIZE >= total:
                break
        return found

    def collect(self) -> list[JobAd]:
        token_url = f"https://{self._host}/coveo/rest/token"
        token = string(table(self._client.get_json(token_url)).get("token"))
        organization = token_organization(token)
        if not organization:
            raise SourceError(f"{token_url}: no search token")
        seen: dict[str, JobAd] = {}
        searches = in_parallel(
            lambda keyword: self._search(keyword, token, organization),
            self._searches,
            SEARCHES_IN_PARALLEL,
        )
        for ads in searches:
            for ad in ads:
                seen.setdefault(ad.url, ad)
        return list(seen.values())
