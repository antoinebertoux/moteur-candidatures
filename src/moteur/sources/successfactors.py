"""SAP SuccessFactors career sites, e.g. ``jobsearch.alstom.com``.

Their search page (``/search/``) is allowed to robots and lists 25 ads per page; their
RSS feeds (``/services/``) are not allowed (SRC-90 to SRC-92).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from itertools import product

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

PAGE_SIZE = 25
PAGES_MAX = 5
_ROW = re.compile(r'<tr class="data-row[^"]*">(.*?)</tr>', re.DOTALL)
_TITLE = re.compile(r'<a href="(/job/[^"]+)" class="jobTitle-link">(.*?)</a>', re.DOTALL)
_LOCATION = re.compile(
    r'<td class="colLocation[^"]*"[^>]*>\s*<span class="jobLocation">(.*?)</span>', re.DOTALL
)
_TOTAL = re.compile(r'paginationLabel"[^>]*>.*?</b>[^<]*<b>\s*([\d\s.,]+)</b>', re.DOTALL)
# Tile layout (SRC-143).
_TILE = re.compile(r'<li class="job-tile\b')
_TILE_LINK = re.compile(r'<a\b[^>]*class="jobTitle-link[^"]*"[^>]*>(.*?)</a>', re.DOTALL)
_HREF = re.compile(r'href="(/job/[^"]+)"')
_TILE_LOCATION = re.compile(
    r'id="job-\d+-desktop-section-location-value"[^>]*>(.*?)</div>', re.DOTALL
)
_TILE_TOTAL = re.compile(r'id="tile-search-results-label"[^>]*>(.*?)</', re.DOTALL)
# SAP's newer career site (SRC-144).
NEW_SITE_MARKER = "reactWidgetLoader"
NEW_PAGE_SIZE = 10
NEW_PAGES_MAX = 10
_DESCRIPTION_OPEN = re.compile(r'<span[^>]*class="jobdescription"[^>]*>', re.IGNORECASE)
_SPAN = re.compile(r"<(/?)span\b", re.IGNORECASE)


def ads_successfactors(company: str, host: str, page: str) -> list[JobAd]:
    ads: list[JobAd] = []
    for row in _ROW.findall(page):
        title = _TITLE.search(row)
        if not title or not plain_text(title.group(2)):
            continue
        location = _LOCATION.search(row)
        ads.append(
            JobAd(
                company=company,
                title=plain_text(title.group(2)),
                location=plain_text(location.group(1)) if location else "",
                url=f"https://{host}{title.group(1)}",
                source="successfactors",
            )
        )
    return ads


def ads_tiles(company: str, host: str, page: str) -> list[JobAd]:
    """The ads of a tile page (SRC-143); the desktop and mobile copies are kept once."""
    ads: dict[str, JobAd] = {}
    for block in _TILE.split(page)[1:]:
        link = _TILE_LINK.search(block)
        href = _HREF.search(link.group(0)) if link else None
        title = plain_text(link.group(1)) if link else ""
        if not link or not href or not title:
            continue
        location = _TILE_LOCATION.search(block)
        url = f"https://{host}{href.group(1)}"
        ads.setdefault(
            url,
            JobAd(
                company=company,
                title=title,
                location=plain_text(location.group(1)) if location else "",
                url=url,
                source="successfactors",
            ),
        )
    return list(ads.values())


def ads_search_page(company: str, host: str, page: str) -> list[JobAd]:
    """The ads of a search page, table or tiles (SRC-91, SRC-143)."""
    return ads_successfactors(company, host, page) or ads_tiles(company, host, page)


def announced_total(page: str) -> int:
    """N of « Results 1 – 25 of N » or of a tile label (« … parmi N »), or 0 if missing."""
    found = _TOTAL.search(page)
    digits = re.sub(r"\D", "", found.group(1)) if found else ""
    if digits:
        return int(digits)
    label = _TILE_TOTAL.search(page)
    numbers = re.findall(r"\d[\d\s.,\u202f\xa0]*", plain_text(label.group(1))) if label else []
    last = re.sub(r"\D", "", numbers[-1]) if numbers else ""
    return int(last) if last else 0


def is_new_site(page: str) -> bool:
    """A page of SAP's newer career site: no row, no tile, only its loader (SRC-144)."""
    return NEW_SITE_MARKER in page and not _ROW.search(page) and not _TILE.search(page)


def new_site_body(keyword: str, page: int) -> dict[str, object]:
    return {
        "locale": "en_US",
        "pageNumber": page,
        "keywords": keyword,
        "sortBy": "",
        "location": "",
        "facetFilters": {},
        "brand": "",
        "skills": [],
        "categoryId": 0,
        "alertId": "",
        "rcmCandidateId": "",
    }


def _us_date(text: str) -> str:
    """« 10/14/26 » → 2026-10-14; empty when unreadable."""
    found = re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\s*", text)
    if not found:
        return ""
    month, day, year = (int(x) for x in found.groups())
    year += 2000 if year < 100 else 0
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return ""
    return f"{year:04d}-{month:02d}-{day:02d}"


def ads_new_site(company: str, host: str, answer: object) -> list[JobAd]:
    """The ads of an answer of the newer site's search address (SRC-144)."""
    ads = []
    for result in items(table(answer).get("jobSearchResult")):
        job = table(table(result).get("response"))
        title = plain_text(string(job.get("unifiedStandardTitle")))
        raw_id = job.get("id")
        job_id = str(raw_id) if isinstance(raw_id, int | str) else ""
        if not title or not job_id:
            continue
        brand = string(job.get("brandUrl")) or "default"
        locale = string(next(iter(items(job.get("supportedLocales"))), "")) or "en_US"
        url_title = string(job.get("urlTitle")) or "job"
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=" ; ".join(
                    string(x).strip() for x in items(job.get("jobLocationShort")) if string(x)
                ),
                url=f"https://{host}/{brand}/job/{url_title}/{job_id}-{locale}/",
                source="successfactors",
                published_on=_us_date(string(job.get("unifiedStandardStart"))),
            )
        )
    return ads


def complete_successfactors(ad: JobAd, page: str) -> JobAd:
    """The ad with the text of its `jobdescription` block; unchanged without it."""
    start = _DESCRIPTION_OPEN.search(page)
    if not start:
        return ad
    depth, end = 1, len(page)
    for tag in _SPAN.finditer(page, start.end()):
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            end = tag.start()
            break
    text = plain_text(page[start.end() : end])
    return replace(ad, description=text) if text else ad


class SourceSuccessFactors:
    def __init__(
        self, client: HttpClient, company: TargetCompany, countries: Sequence[str] = ()
    ) -> None:
        self._client = client
        self._company = company
        self._host = host_of(company.identifier)
        self._searches: Sequence[str] = company.searches
        self._countries = tuple(c.upper() for c in countries)

    @property
    def name(self) -> str:
        return f"successfactors:{self._company.name}"

    def _page(self, keyword: str, country: str, start: int) -> str:
        params = {"q": keyword, "startrow": str(start)}
        if country:
            params["optionsFacetsDD_country"] = country
        return self._client.get_text(f"https://{self._host}/search/", params=params)

    def _search(self, search: tuple[str, str]) -> tuple[list[JobAd], bool]:
        """The ads of one search, and whether the site is the newer one (SRC-144)."""
        keyword, country = search
        found: list[JobAd] = []
        size = PAGE_SIZE
        for page in range(PAGES_MAX):
            text = self._page(keyword, country, len(found) if page else 0)
            if page == 0 and is_new_site(text):
                return [], True
            ads = ads_search_page(self._company.name, self._host, text)
            if page == 0 and ads:
                size = len(ads)
            found.extend(ads)
            total = announced_total(text)
            if not ads or len(ads) < size or (total and len(found) >= total):
                break
        return found, False

    def _search_new_site(self, keyword: str) -> list[JobAd]:
        found: list[JobAd] = []
        url = f"https://{self._host}/services/recruiting/v1/jobs"
        for page in range(NEW_PAGES_MAX):
            answer = self._client.post_json(url, body=new_site_body(keyword, page))
            ads = ads_new_site(self._company.name, self._host, answer)
            found.extend(ads)
            total = table(answer).get("totalJobs")
            done = isinstance(total, int) and (page + 1) * NEW_PAGE_SIZE >= total
            if len(ads) < NEW_PAGE_SIZE or done:
                break
        return found

    def collect(self) -> list[JobAd]:
        searches = list(product(self._searches, self._countries or ("",)))
        answers = in_parallel(self._search, searches, SEARCHES_IN_PARALLEL)
        results = [ads for ads, _ in answers]
        if any(new_site for _, new_site in answers):
            results = in_parallel(self._search_new_site, self._searches, SEARCHES_IN_PARALLEL)
        seen: dict[str, JobAd] = {}
        for ads in results:
            for ad in ads:
                seen.setdefault(ad.url, ad)
        return list(seen.values())

    def add_details(self, ad: JobAd) -> JobAd:
        return complete_successfactors(ad, self._client.get_text(ad.url))
