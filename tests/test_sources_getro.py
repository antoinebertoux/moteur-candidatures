import json
from collections.abc import Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from moteur.selection import NO_CHOICE, source_searched
from moteur.sources.base import SourceError
from moteur.sources.getro import SEARCH_URL, SourceGetro, ad_getro, collection_number
from tests.conftest import FakeClient, parsed

DAPHNI = "talent.daphni.com"
PARTECH = "portfoliojobs.partechpartners.com"
NOW = datetime(2026, 12, 1, 10, tzinfo=UTC).timestamp()


def _board(number: str) -> str:
    data = {"props": {"pageProps": {"network": {"id": number, "label": "x"}}}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'


def _job(number: int, **fields: Any) -> dict[str, Any]:
    job: dict[str, Any] = {
        "id": number,
        "title": f"Lead AI {number}",
        "slug": f"{number}-lead-ai",
        "url": f"https://jobs.ashbyhq.com/acme/{number}",
        "created_at": NOW,
        "seniority": "mid_senior",
        "locations": ["Paris", "Île-de-France, France"],
        "work_mode": "hybrid",
        "organization": {"name": "Acme", "slug": "acme"},
    }
    job.update(fields)
    return job


class GetroClient(FakeClient):
    """Serves the board pages and the search answers by board, keyword and page."""

    def __init__(
        self, pages: Mapping[tuple[str, str], list[list[dict[str, Any]]]], **answers: Any
    ) -> None:
        super().__init__(
            {f"https://{DAPHNI}/jobs": _board("3359"), f"https://{PARTECH}/jobs": _board("10421")}
            | answers
        )
        self.pages = pages
        self.headers: list[Mapping[str, str]] = []

    def post_json(
        self, url: str, *, body: Mapping[str, Any], headers: Mapping[str, str] | None = None
    ) -> Any:
        self.calls.append((url, dict(body)))
        self.headers.append(dict(headers or {}))
        number = url.split("/collections/")[1].split("/")[0]
        answers = self.pages.get((number, body["query"]), [])
        page = body["page"]
        jobs = answers[page] if page < len(answers) else []
        return {"results": {"jobs": jobs, "count": sum(len(p) for p in answers)}}


def _source(
    client: FakeClient,
    boards: tuple[str, ...] = (DAPHNI,),
    searches: tuple[str, ...] = ("lead ai",),
    countries: tuple[str, ...] = ("fr", "gb", "en"),
    pages: int = 3,
) -> SourceGetro:
    return SourceGetro(
        client,
        boards,
        searches,
        countries,
        pages,
        21,
        today=lambda: date(2026, 12, 9),
        sleep=lambda _: None,
    )


@pytest.mark.spec("SRC-128")
def test_the_collection_number_is_read_from_the_board_page() -> None:
    assert collection_number(_board("3359")) == "3359"
    assert collection_number("<html></html>") == ""
    client = GetroClient({("3359", "lead ai"): [[_job(1)]]})
    assert len(_source(client).collect()) == 1
    assert client.calls[0][0] == f"https://{DAPHNI}/jobs"
    assert client.calls[1][0] == SEARCH_URL.format(number="3359")


@pytest.mark.spec("SRC-128")
def test_an_unreadable_board_is_skipped_and_none_readable_is_an_error() -> None:
    client = GetroClient(
        {("10421", "lead ai"): [[_job(1)]]}, **{f"https://{DAPHNI}/jobs": "<html></html>"}
    )
    assert len(_source(client, boards=(DAPHNI, PARTECH)).collect()) == 1
    with pytest.raises(SourceError):
        _source(client, boards=(DAPHNI,)).collect()


@pytest.mark.spec("SRC-128", "CAT-15")
def test_the_source_is_off_by_default_and_belongs_to_the_size_startup(tmp_path: Path) -> None:
    config = parsed({"getro": {"tableaux": [f"https://{DAPHNI}/"]}}, tmp_path)
    assert not config.getro.enabled
    assert config.getro.boards == (DAPHNI,)
    on = parsed({"getro": {"actif": True}}, tmp_path)
    assert source_searched(on, NO_CHOICE, "getro")


@pytest.mark.spec("SRC-129", "SRC-05")
def test_pages_countries_and_duplicates() -> None:
    full = [_job(n) for n in range(1, 21)]
    client = GetroClient(
        {
            ("3359", "lead ai"): [full, [_job(21)]],
            ("10421", "lead ai"): [[_job(21), _job(22)]],
        }
    )
    ads = _source(client, boards=(DAPHNI, PARTECH)).collect()
    assert len(ads) == 22
    searches = [body for url, body in client.calls if url.startswith("https://api.getro.com")]
    assert [body["page"] for body in searches] == [0, 1, 0]
    assert searches[0]["hitsPerPage"] == 20
    assert searches[0]["filters"] == {"searchable_locations": ["France", "United Kingdom"]}
    assert client.headers[0] == {"Accept": "application/json"}


@pytest.mark.spec("SRC-129")
def test_no_known_country_means_no_filter() -> None:
    client = GetroClient({("3359", "lead ai"): [[_job(1)]]})
    _source(client, countries=("en",)).collect()
    assert "filters" not in client.calls[1][1]


@pytest.mark.spec("SRC-129")
def test_a_search_stops_at_the_last_page() -> None:
    client = GetroClient({("3359", "lead ai"): [[_job(n) for n in range(1, 21)]]})
    _source(client, pages=5).collect()
    assert len([1 for url, _ in client.calls if url.startswith("https://api")]) == 1


@pytest.mark.spec("SRC-130")
def test_old_ads_and_internships_are_left_out() -> None:
    old = datetime(2026, 11, 1, tzinfo=UTC).timestamp()
    client = GetroClient(
        {
            ("3359", "lead ai"): [
                [
                    _job(1),
                    _job(2, created_at=old),
                    _job(3, seniority="internship"),
                    _job(4, created_at=None),
                ]
            ]
        }
    )
    assert [ad.title for ad in _source(client).collect()] == ["Lead AI 1", "Lead AI 4"]


@pytest.mark.spec("SRC-131", "SRC-01")
def test_fields_of_a_result() -> None:
    ad = ad_getro(
        DAPHNI,
        _job(
            7,
            compensation_period="year",
            compensation_currency="EUR",
            compensation_amount_min_cents=7000000,
            compensation_amount_max_cents=8500000,
        ),
    )
    assert ad is not None
    assert (ad.company, ad.title, ad.source) == ("Acme", "Lead AI 7", "getro")
    assert ad.location == "Paris, Île-de-France, France, télétravail partiel"
    assert ad.url == "https://jobs.ashbyhq.com/acme/7"
    assert ad.published_on == "2026-12-01"
    assert ad.salary == "Annuel de 70000 Euros à 85000 Euros"
    assert ad.description == ""
    without_url = ad_getro(DAPHNI, _job(8, url="", work_mode="remote"))
    assert without_url is not None
    assert without_url.url == f"https://{DAPHNI}/companies/acme/jobs/8-lead-ai"
    assert without_url.location.endswith("télétravail total")
    assert ad_getro(DAPHNI, _job(9, title="")) is None
    assert ad_getro(DAPHNI, _job(9, id=None)) is None


@pytest.mark.spec("SRC-132", "SRC-02")
def test_the_board_page_gives_the_text() -> None:
    page_data = {
        "props": {
            "pageProps": {
                "initialState": {"jobs": {"currentJob": {"description": "<p>Python &amp; LLM</p>"}}}
            }
        }
    }
    page = f'<script id="__NEXT_DATA__">{json.dumps(page_data)}</script>'
    board_page = f"https://{DAPHNI}/companies/acme/jobs/1-lead-ai"
    client = GetroClient({("3359", "lead ai"): [[_job(1)]]}, **{board_page: page})
    waits: list[float] = []
    source = SourceGetro(
        client,
        (DAPHNI,),
        ("lead ai",),
        ("fr",),
        3,
        21,
        today=lambda: date(2026, 12, 9),
        sleep=waits.append,
    )
    [ad] = source.collect()
    assert source.add_details(ad).description == "Python & LLM"
    assert waits == [1.0]
    empty = _source(GetroClient({("3359", "lead ai"): [[_job(2)]]}))
    [other] = empty.collect()
    assert empty.add_details(other) == other
