"""Eightfold career sites, e.g. DSM-Firmenich.

The identifier is the career page address with its `domain`,
"https://<host>/careers?domain=<domain>". The page queries a public search address of
the same host, keyword by keyword (SRC-125 to SRC-127). Sites that have not opened that
address are read through their older one, `/api/apply/v2/jobs` (SRC-138, SRC-139).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlencode, urlsplit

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

# The site's own page size, which a request cannot change (SRC-126).
PAGE_SIZE = 10
PAGES_MAX = 10


@dataclass(frozen=True, slots=True)
class EightfoldSite:
    host: str
    domain: str

    def search_url(self, keyword: str, page: int) -> str:
        query = urlencode({"domain": self.domain, "query": keyword, "start": page * PAGE_SIZE})
        return f"https://{self.host}/api/pcsx/search?{query}"

    def detail_url(self, position_id: str) -> str:
        query = urlencode({"position_id": position_id, "domain": self.domain})
        return f"https://{self.host}/api/pcsx/position_details?{query}"

    def posting_url(self, position_id: str) -> str:
        return f"https://{self.host}/careers/job/{position_id}"

    def legacy_search_url(self, keyword: str, page: int) -> str:
        """The older search address (SRC-138)."""
        query = urlencode(
            {
                "domain": self.domain,
                "query": keyword,
                "start": page * PAGE_SIZE,
                "num": PAGE_SIZE,
            }
        )
        return f"https://{self.host}/api/apply/v2/jobs?{query}"

    def legacy_detail_url(self, position_id: str) -> str:
        """The older detail address (SRC-139)."""
        query = urlencode({"domain": self.domain})
        return f"https://{self.host}/api/apply/v2/jobs/{position_id}?{query}"


def pcsx_disabled(error: SourceError) -> bool:
    """True for the HTTP 403 of a site that has not opened `/api/pcsx` (SRC-138)."""
    message = str(error)
    return "HTTP 403" in message and "PCSX is not enabled" in message


def split_eightfold_address(address: str) -> EightfoldSite:
    """Host and domain of an Eightfold career page address (SRC-125)."""
    text = address.strip()
    pieces = urlsplit(text if "://" in text else f"https://{text}")
    domain = next(iter(parse_qs(pieces.query).get("domain", [])), "").strip()
    if not pieces.netloc or not domain:
        raise ValueError(f"unexpected Eightfold address (no domain): {address}")
    return EightfoldSite(host=pieces.netloc, domain=domain)


def _positions(answer: object) -> tuple[list[dict[str, object]], int]:
    """The positions of a search answer and the announced total (0 if unknown)."""
    data = table(table(answer).get("data"))
    total = data.get("count")
    return [table(p) for p in items(data.get("positions"))], (
        total if isinstance(total, int) else 0
    )


def _day(timestamp: object) -> str:
    """The day of a time in seconds since 1970, empty when there is none."""
    if isinstance(timestamp, bool) or not isinstance(timestamp, int | float) or timestamp <= 0:
        return ""
    return datetime.fromtimestamp(timestamp, tz=UTC).date().isoformat()


def ads_eightfold(company: str, site: EightfoldSite, answer: object) -> list[JobAd]:
    """The ads of a search answer (SRC-126); positions without name or id are skipped."""
    positions, _ = _positions(answer)
    ads = []
    for position in positions:
        title = string(position.get("name"))
        raw_id = position.get("id")
        position_id = str(raw_id) if isinstance(raw_id, int | str) else ""
        if not title or not position_id:
            continue
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=string(next(iter(items(position.get("locations"))), "")),
                url=site.posting_url(position_id),
                source="eightfold",
                published_on=_day(position.get("postedTs")),
            )
        )
    return ads


def _legacy_positions(answer: object) -> tuple[list[dict[str, object]], int]:
    """The positions of an older search answer and its total (SRC-138)."""
    total = table(answer).get("count")
    return [table(p) for p in items(table(answer).get("positions"))], (
        total if isinstance(total, int) else 0
    )


def ads_eightfold_legacy(company: str, site: EightfoldSite, answer: object) -> list[JobAd]:
    """The ads of an older search answer (SRC-139); positions without name or id skipped."""
    positions, _ = _legacy_positions(answer)
    ads = []
    for position in positions:
        title = string(position.get("name"))
        raw_id = position.get("id")
        position_id = str(raw_id) if isinstance(raw_id, int | str) else ""
        if not title or not position_id:
            continue
        location = string(position.get("location")) or string(
            next(iter(items(position.get("locations"))), "")
        )
        ads.append(
            JobAd(
                company=company,
                title=title,
                location=location,
                url=string(position.get("canonicalPositionUrl")) or site.posting_url(position_id),
                source="eightfold",
                description=plain_text(string(position.get("job_description"))),
                published_on=_day(position.get("t_create")),
            )
        )
    return ads


def eightfold_legacy_description(answer: object) -> str:
    """The plain `job_description` of an older detail answer (SRC-139)."""
    return plain_text(string(table(answer).get("job_description")))


def eightfold_description(answer: object) -> str:
    """The plain `jobDescription` of a detail answer (SRC-127)."""
    data = table(table(answer).get("data"))
    return plain_text(string(data.get("jobDescription")))


class SourceEightfold:
    def __init__(self, client: HttpClient, company: TargetCompany) -> None:
        self._client = client
        self._company = company
        self._site = split_eightfold_address(company.identifier)
        self._searches: Sequence[str] = company.searches
        # None until the first search page tells which address the site answers (SRC-138).
        self._legacy: bool | None = None
        self._first: tuple[str, object] | None = None

    @property
    def name(self) -> str:
        return f"eightfold:{self._company.name}"

    def _choose_address(self) -> None:
        """Asks the first search page once; HTTP 403 « PCSX is not enabled » → older address."""
        if self._legacy is not None or not self._searches:
            return
        url = self._site.search_url(self._searches[0], 0)
        try:
            self._first = (url, self._client.get_json(url))
            self._legacy = False
        except SourceError as error:
            if not pcsx_disabled(error):
                raise
            self._legacy = True

    def _get(self, url: str) -> object:
        if self._first is not None and self._first[0] == url:
            return self._first[1]
        return self._client.get_json(url)

    def _search(self, keyword: str) -> list[JobAd]:
        found: list[JobAd] = []
        for page in range(PAGES_MAX):
            if self._legacy:
                answer = self._get(self._site.legacy_search_url(keyword, page))
                positions, total = _legacy_positions(answer)
                found.extend(ads_eightfold_legacy(self._company.name, self._site, answer))
            else:
                answer = self._get(self._site.search_url(keyword, page))
                positions, total = _positions(answer)
                found.extend(ads_eightfold(self._company.name, self._site, answer))
            if len(positions) < PAGE_SIZE or (total and (page + 1) * PAGE_SIZE >= total):
                break
        return found

    def collect(self) -> list[JobAd]:
        self._choose_address()
        seen: dict[str, JobAd] = {}
        for ads in in_parallel(self._search, self._searches, SEARCHES_IN_PARALLEL):
            for ad in ads:
                seen.setdefault(ad.url, ad)
        return list(seen.values())

    def add_details(self, ad: JobAd) -> JobAd:
        if ad.description:
            return ad
        position_id = ad.url.rstrip("/").rsplit("/", 1)[-1].split("?", 1)[0]
        if not self._legacy:
            try:
                answer = self._client.get_json(self._site.detail_url(position_id))
                return replace(ad, description=eightfold_description(answer))
            except SourceError as error:
                if not pcsx_disabled(error):
                    raise
                self._legacy = True
        answer = self._client.get_json(self._site.legacy_detail_url(position_id))
        return replace(ad, description=eightfold_legacy_description(answer))
