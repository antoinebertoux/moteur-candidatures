"""Jibe (iCIMS) career sites, for example Schneider Electric (`careers.se.com`).

The page queries a public search address of the same host, `/api/jobs`, which returns
each ad with its full text, keyword by keyword (SRC-140 to SRC-142).
"""

from __future__ import annotations

from collections.abc import Sequence
from urllib.parse import urlencode, urlsplit

from moteur.config import TargetCompany
from moteur.models import JobAd
from moteur.sources.base import (
    SEARCHES_IN_PARALLEL,
    HttpClient,
    in_parallel,
    items,
    plain_text,
    string,
    table,
)

PAGE_SIZE = 100
PAGES_MAX = 5


def jibe_host(identifier: str) -> str:
    """The career site host; an address is reduced to its host (SRC-140)."""
    text = identifier.strip()
    host = urlsplit(text if "://" in text else f"https://{text}").netloc
    if not host:
        raise ValueError(f"unexpected Jibe identifier: {identifier}")
    return host


def jibe_search_url(host: str, keyword: str, page: int) -> str:
    query = urlencode({"keywords": keyword, "page": page, "limit": PAGE_SIZE})
    return f"https://{host}/api/jobs?{query}"


def _jobs(answer: object) -> tuple[list[dict[str, object]], int]:
    """The jobs' `data` of a search answer and the announced total (0 if unknown)."""
    total = table(answer).get("totalCount")
    jobs = [table(table(job).get("data")) for job in items(table(answer).get("jobs"))]
    return jobs, (total if isinstance(total, int) else 0)


def ads_jibe(company: str, host: str, answer: object) -> list[JobAd]:
    """The ads of a search answer (SRC-142); jobs without title or slug are skipped."""
    jobs, _ = _jobs(answer)
    ads = []
    for job in jobs:
        title = string(job.get("title"))
        raw_slug = job.get("slug")
        slug = str(raw_slug) if isinstance(raw_slug, int | str) else ""
        if not title or not slug:
            continue
        place = ", ".join(p for p in (string(job.get("city")), string(job.get("country"))) if p)
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=string(job.get("full_location")) or place,
                url=f"https://{host}/jobs/{slug}",
                source="jibe",
                description=plain_text(string(job.get("description"))),
                published_on=string(job.get("posted_date"))[:10],
            )
        )
    return ads


class SourceJibe:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._host = jibe_host(company.identifier)
        self._searches: Sequence[str] = company.searches

    @property
    def name(self) -> str:
        return f"jibe:{self._company.name}"

    def _search(self, keyword: str) -> list[JobAd]:
        found: list[JobAd] = []
        for page in range(1, PAGES_MAX + 1):
            answer = self._client.get_json(jibe_search_url(self._host, keyword, page))
            jobs, total = _jobs(answer)
            found.extend(ads_jibe(self._company.name, self._host, answer))
            if len(jobs) < PAGE_SIZE or (total and page * PAGE_SIZE >= total):
                break
        return found

    def collect(self) -> list[JobAd]:
        seen: dict[str, JobAd] = {}
        for ads in in_parallel(self._search, self._searches, SEARCHES_IN_PARALLEL):
            for ad in ads:
                seen.setdefault(ad.url, ad)
        return list(seen.values())
