"""The career pages of La Banque Postale (SRC-151 to SRC-153).

A plain list of ads, four per page: `nos-offres-d-emploi.html`, then
`nos-offres-d-emploi.p-<n>.html`.
"""

from __future__ import annotations

import re
from dataclasses import replace

from moteur.config import TargetCompany
from moteur.models import JobAd
from moteur.sources.base import HttpClient, plain_text
from moteur.sources.talentsoft import host_of

PAGES_MAX = 100
LIST_PATH = "/candidats/offres-d-emploi/nos-offres-d-emploi"
_BLOCK = re.compile(r'<div class="m-jobOffer__push\b')
_TITLE = re.compile(r"<h3\b[^>]*>(.*?)</h3>", re.DOTALL)
_INFOS = re.compile(r'class="m-jobOffer__push__infos"[^>]*>(.*?)</p>', re.DOTALL)
_SPAN = re.compile(r"<span\b[^>]*>(.*?)</span>", re.DOTALL)
_LINK = re.compile(r'href="([^"]*\.job-[^"]+)"')
_CONTENT = re.compile(r'<div class="o-jobOffer-details__content\b[^"]*"[^>]*>')
_DIV = re.compile(r"<(/?)div\b", re.IGNORECASE)


def list_url(host: str, page: int) -> str:
    suffix = ".html" if page == 1 else f".p-{page}.html"
    return f"https://{host}{LIST_PATH}{suffix}"


def ads_lbp(company: str, host: str, page: str) -> list[JobAd]:
    """The ads of a list page (SRC-152)."""
    ads: dict[str, JobAd] = {}
    for block in _BLOCK.split(page)[1:]:
        title = _TITLE.search(block)
        link = _LINK.search(block)
        if not title or not link or not plain_text(title.group(1)):
            continue
        infos = _INFOS.search(block)
        first = _SPAN.search(infos.group(1)) if infos else None
        href = link.group(1)
        url = href if href.startswith("http") else f"https://{host}{href}"
        ads.setdefault(
            url,
            JobAd(
                company=company,
                title=plain_text(title.group(1)),
                location=plain_text(first.group(1)) if first else "",
                url=url,
                source="labanquepostale",
            ),
        )
    return list(ads.values())


def _blocks(page: str) -> list[str]:
    """The contents of every `o-jobOffer-details__content` block."""
    found = []
    for start in _CONTENT.finditer(page):
        depth, end = 1, len(page)
        for tag in _DIV.finditer(page, start.end()):
            depth += -1 if tag.group(1) else 1
            if depth == 0:
                end = tag.start()
                break
        found.append(page[start.end() : end])
    return found


def complete_lbp(ad: JobAd, page: str) -> JobAd:
    """The ad with the text of its page's content blocks (SRC-153)."""
    text = "\n\n".join(t for t in (plain_text(b) for b in _blocks(page)) if t)
    return replace(ad, description=text) if text else ad


class SourceLaBanquePostale:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._host = host_of(company.identifier)

    @property
    def name(self) -> str:
        return f"labanquepostale:{self._company.name}"

    def collect(self) -> list[JobAd]:
        seen: dict[str, JobAd] = {}
        for page in range(1, PAGES_MAX + 1):
            ads = ads_lbp(
                self._company.name, self._host, self._client.get_text(list_url(self._host, page))
            )
            if not ads:
                break
            for ad in ads:
                seen.setdefault(ad.url, ad)
        return list(seen.values())

    def add_details(self, ad: JobAd) -> JobAd:
        return complete_lbp(ad, self._client.get_text(ad.url))
