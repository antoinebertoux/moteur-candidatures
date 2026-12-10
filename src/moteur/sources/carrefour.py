"""The Carrefour group's job offers, ``recrute.carrefour.fr`` (SRC-160 and SRC-161).

The page's search widget asks a search address hosted on AWS, with the access key written
in the widget's own code (public: every visitor's browser sends it). User agreed to the
engine using it (10/12/2026). The answer holds each ad's full text.
"""

from __future__ import annotations

from collections.abc import Sequence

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

SEARCH_URL = "https://3jkxsjmlvj.execute-api.eu-west-1.amazonaws.com/prod/offres"
# The widget's key (carrefour.intconv.kmblabs.com/app.js, `searchApiToken`).
WIDGET_KEY = "dbbFFCktHj2K8Za6HpZ4hsQy8hMm6H"
PAGE_SIZE = 100
PAGES_MAX = 5


def carrefour_body(keyword: str, page: int) -> dict[str, object]:
    return {"mots_cles": keyword, "taille": PAGE_SIZE, "debut": page * PAGE_SIZE}


def ads_carrefour(company: str, host: str, answer: object) -> list[JobAd]:
    """The ads of a search answer (SRC-161)."""
    ads = []
    for result in items(table(answer).get("results")):
        job = table(result)
        title = plain_text(string(job.get("display_title")) or string(job.get("exacttitle")))
        slug = string(job.get("slug"))
        if not title or not slug or job.get("is_extern") is not True:
            continue
        url = string(job.get("slugified_url")) or f"https://{host}/offres/{slug}"
        place = ", ".join(
            p for p in (string(job.get("nom_ville")), string(job.get("nom_dep"))) if p
        )
        text = string(job.get("competences_html")) or string(job.get("competences"))
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=place,
                url=url,
                source="carrefour",
                description=plain_text(text),
                published_on=string(job.get("post_date_extern"))[:10],
            )
        )
    return ads


class SourceCarrefour:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._host = host_of(company.identifier)
        self._searches: Sequence[str] = company.searches

    @property
    def name(self) -> str:
        return f"carrefour:{self._company.name}"

    def _search(self, keyword: str) -> list[JobAd]:
        found: list[JobAd] = []
        headers = {"x-api-key": WIDGET_KEY}
        for page in range(PAGES_MAX):
            answer = self._client.post_json(
                SEARCH_URL, body=carrefour_body(keyword, page), headers=headers
            )
            results = items(table(answer).get("results"))
            found.extend(ads_carrefour(self._company.name, self._host, answer))
            total = table(answer).get("total")
            seen = (page + 1) * PAGE_SIZE
            if len(results) < PAGE_SIZE or not isinstance(total, int) or seen >= total:
                break
        return found

    def collect(self) -> list[JobAd]:
        seen: dict[str, JobAd] = {}
        for ads in in_parallel(self._search, self._searches, SEARCHES_IN_PARALLEL):
            for ad in ads:
                seen.setdefault(ad.url, ad)
        return list(seen.values())
