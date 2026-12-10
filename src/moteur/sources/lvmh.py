"""The job offers of the LVMH group, ``www.lvmh.com`` (SRC-157 and SRC-158).

The page asks a public search address of the same host, keyword by keyword; the
answer holds each ad's full text.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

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
from moteur.sources.talentsoft import host_of

PAGE_SIZE = 50
PAGES_MAX = 5
INDEX = "PRD-fr-fr-timestamp-desc"


def lvmh_body(keyword: str, page: int) -> dict[str, object]:
    params = {"filters": "category:job", "hitsPerPage": PAGE_SIZE, "page": page, "query": keyword}
    return {"queries": [{"indexName": INDEX, "params": params}]}


def _result(answer: object) -> dict[str, object]:
    return table(next(iter(items(table(answer).get("results"))), {}))


def _day(timestamp: object) -> str:
    if isinstance(timestamp, bool) or not isinstance(timestamp, int | float) or timestamp <= 0:
        return ""
    return datetime.fromtimestamp(timestamp, tz=UTC).date().isoformat()


def ads_lvmh(company: str, host: str, answer: object) -> list[JobAd]:
    """The ads of a search answer (SRC-158)."""
    ads = []
    for hit in items(_result(answer).get("hits")):
        job = table(hit)
        title = plain_text(string(job.get("name")))
        object_id = string(job.get("objectID"))
        if not title or not object_id:
            continue
        place = ", ".join(p for p in (string(job.get("city")), string(job.get("country"))) if p)
        parts = (string(job.get(k)) for k in ("description", "jobResponsabilities", "profile"))
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=place,
                url=f"https://{host}/fr/nous-rejoindre/nos-offres/{object_id}",
                source="lvmh",
                description="\n\n".join(t for t in (plain_text(p) for p in parts) if t),
                published_on=_day(job.get("publicationTimestamp")),
            )
        )
    return ads


class SourceLvmh:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._host = host_of(company.identifier)
        self._searches: Sequence[str] = company.searches

    @property
    def name(self) -> str:
        return f"lvmh:{self._company.name}"

    def _search(self, keyword: str) -> list[JobAd]:
        url = f"https://{self._host}/api/search"
        found: list[JobAd] = []
        for page in range(PAGES_MAX):
            answer = self._client.post_json(url, body=lvmh_body(keyword, page))
            found.extend(ads_lvmh(self._company.name, self._host, answer))
            pages = _result(answer).get("nbPages")
            if not isinstance(pages, int) or page + 1 >= pages:
                break
        return found

    def collect(self) -> list[JobAd]:
        seen: dict[str, JobAd] = {}
        for ads in in_parallel(self._search, self._searches, SEARCHES_IN_PARALLEL):
            for ad in ads:
                seen.setdefault(ad.url, ad)
        return list(seen.values())
