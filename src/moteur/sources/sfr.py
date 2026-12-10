"""The career site of SFR (Altice France), ``recrutement.sfr.com`` (SRC-154 to SRC-156).

A plain list of ads, 20 per page, at `/offer/page/<n>`.
"""

from __future__ import annotations

import re
from dataclasses import replace

from moteur.config import TargetCompany
from moteur.models import JobAd
from moteur.sources.base import HttpClient, plain_text
from moteur.sources.talentsoft import host_of

PAGES_MAX = 60
# Each ad is a `th` cell; the page writes no `tr` around them (SRC-155).
_CELL = re.compile(r"<th\b")
_LINK = re.compile(r'<a href="(/offer/view/\d+)"[^>]*>\s*<h4>(.*?)</h4>', re.DOTALL)
_DATE = re.compile(r"Date de publication\s*:.*?(\d{2})/(\d{2})/(\d{4})", re.DOTALL)
_PLACE = re.compile(r"D[ée]partement\s*/\s*ville\s*:\s*<span[^>]*>(.*?)</span>", re.DOTALL)
_MAIN = re.compile(r"<main\b[^>]*>(.*?)</main>", re.DOTALL)


def ads_sfr(company: str, host: str, page: str) -> list[JobAd]:
    """The ads of a list page (SRC-155)."""
    ads = []
    for row in _CELL.split(page)[1:]:
        link = _LINK.search(row)
        if not link or not plain_text(link.group(2)):
            continue
        date = _DATE.search(row)
        place = _PLACE.search(row)
        ads.append(
            JobAd(
                company=company,
                title=plain_text(link.group(2)),
                location=plain_text(place.group(1)) if place else "",
                url=f"https://{host}{link.group(1)}",
                source="sfr",
                published_on=f"{date.group(3)}-{date.group(2)}-{date.group(1)}" if date else "",
            )
        )
    return ads


def complete_sfr(ad: JobAd, page: str) -> JobAd:
    """The ad with the text of its page's `main` block (SRC-156)."""
    main = _MAIN.search(page)
    text = plain_text(main.group(1)) if main else ""
    return replace(ad, description=text) if text else ad


class SourceSfr:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._host = host_of(company.identifier)

    @property
    def name(self) -> str:
        return f"sfr:{self._company.name}"

    def collect(self) -> list[JobAd]:
        seen: dict[str, JobAd] = {}
        for page in range(1, PAGES_MAX + 1):
            text = self._client.get_text(f"https://{self._host}/offer/page/{page}")
            ads = ads_sfr(self._company.name, self._host, text)
            new = [ad for ad in ads if ad.url not in seen]
            if not new:
                break
            for ad in new:
                seen[ad.url] = ad
        return list(seen.values())

    def add_details(self, ad: JobAd) -> JobAd:
        return complete_sfr(ad, self._client.get_text(ad.url))
