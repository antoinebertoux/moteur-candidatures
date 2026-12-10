"""The career site of Groupe BPCE, ``recrutement.bpce.fr`` (SRC-145 to SRC-147).

Its page asks a public search address of the same host, keyword by keyword; the text of
an ad comes from a second address, by the ad's ``post_id``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from urllib.parse import parse_qs, urlencode, urlsplit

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


def bpce_body(keyword: str, page: int) -> dict[str, object]:
    return {"lang": "fr", "keyword": keyword, "from": page * PAGE_SIZE, "size": PAGE_SIZE}


def _post_id(value: object) -> str:
    return str(value) if isinstance(value, int | str) and str(value) else ""


def ads_bpce(company: str, host: str, answer: object) -> list[JobAd]:
    """The ads of a search answer (SRC-146)."""
    ads = []
    for item in items(table(table(answer).get("data")).get("items")):
        job = table(item)
        title = plain_text(string(job.get("title")))
        path = string(table(job.get("link")).get("url"))
        post_id = _post_id(job.get("post_id"))
        if not title or not path or not post_id:
            continue
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=plain_text(string(job.get("localisation"))),
                url=f"https://{host}{path}?{urlencode({'id': post_id})}",
                source="bpce",
            )
        )
    return ads


def _total(answer: object) -> int:
    total = table(table(answer).get("data")).get("total")
    return total if isinstance(total, int) else 0


def complete_bpce(ad: JobAd, answer: object) -> JobAd:
    """Text and date of the ad's details (SRC-147); unchanged when unreadable."""
    content = table(table(answer).get("content"))
    text = plain_text(string(table(content.get("main")).get("text")))
    if not text:
        return ad
    date = string(table(content.get("microdatas")).get("datePosted"))[:10]
    return replace(ad, description=text, published_on=date or ad.published_on)


class SourceBpce:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._host = host_of(company.identifier)
        self._searches: Sequence[str] = company.searches

    @property
    def name(self) -> str:
        return f"bpce:{self._company.name}"

    def _search(self, keyword: str) -> list[JobAd]:
        url = f"https://{self._host}/app/wp-json/bpce/v1/search/jobs"
        found: list[JobAd] = []
        for page in range(PAGES_MAX):
            answer = self._client.post_json(url, body=bpce_body(keyword, page))
            count = len(items(table(table(answer).get("data")).get("items")))
            found.extend(ads_bpce(self._company.name, self._host, answer))
            total = _total(answer)
            if count < PAGE_SIZE or (total and (page + 1) * PAGE_SIZE >= total):
                break
        return found

    def collect(self) -> list[JobAd]:
        seen: dict[str, JobAd] = {}
        for ads in in_parallel(self._search, self._searches, SEARCHES_IN_PARALLEL):
            for ad in ads:
                seen.setdefault(ad.url, ad)
        return list(seen.values())

    def add_details(self, ad: JobAd) -> JobAd:
        post_id = next(iter(parse_qs(urlsplit(ad.url).query).get("id", [])), "")
        if not post_id:
            return ad
        query = urlencode({"lang": "fr", "_uid": f"job-{post_id}"})
        answer = self._client.get_json(f"https://{self._host}/app/wp-json/bpce/v1/posts/?{query}")
        return complete_bpce(ad, answer)
