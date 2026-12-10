"""The career site of RTE, ``www.rte-france.com/carrieres/recrutement`` (SRC-148 to 150).

Its page asks a public address of the same host for the whole list of ads; each ad's
page carries `JobPosting` data.
"""

from __future__ import annotations

from datetime import UTC, datetime

from moteur.config import TargetCompany
from moteur.models import JobAd
from moteur.sources.base import HttpClient, items, plain_text, string, table
from moteur.sources.radancy import complete_radancy
from moteur.sources.talentsoft import host_of

PAGE_SIZE = 100
PAGES_MAX = 5


def rte_body(page: int) -> dict[str, object]:
    return {"page": page, "ieg": False, "length": PAGE_SIZE, "sort": "date"}


def _day(value: object) -> str:
    """The day of a time in seconds since 1970 (given as text or number)."""
    text = string(value) if not isinstance(value, int | float) else str(int(value))
    if not text.isdigit() or int(text) <= 0:
        return ""
    return datetime.fromtimestamp(int(text), tz=UTC).date().isoformat()


def ads_rte(company: str, answer: object) -> list[JobAd]:
    """The ads of an answer (SRC-149); promotional tiles have no `url`."""
    ads = []
    for item in items(table(table(answer).get("offres")).get("items")):
        job = table(item)
        title = plain_text(string(job.get("title")))
        url = string(job.get("url"))
        if not title or not url:
            continue
        place = ", ".join(
            p for p in (string(job.get("departement")), string(job.get("region"))) if p
        )
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=place,
                url=url,
                source="rte",
                published_on=_day(job.get("date")),
            )
        )
    return ads


class SourceRte:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._host = host_of(company.identifier)

    @property
    def name(self) -> str:
        return f"rte:{self._company.name}"

    def collect(self) -> list[JobAd]:
        url = f"https://{self._host}/espace-carriere/filter"
        seen: dict[str, JobAd] = {}
        for page in range(1, PAGES_MAX + 1):
            answer = self._client.post_json(url, body=rte_body(page))
            offers = table(table(answer).get("offres"))
            count = len(items(offers.get("items")))
            for ad in ads_rte(self._company.name, answer):
                seen.setdefault(ad.url, ad)
            total = offers.get("count")
            if count < PAGE_SIZE or (isinstance(total, int) and page * PAGE_SIZE >= total):
                break
        return list(seen.values())

    def add_details(self, ad: JobAd) -> JobAd:
        return complete_radancy(ad, self._client.get_text(ad.url))
