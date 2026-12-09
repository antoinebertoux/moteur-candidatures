from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import pytest

from moteur.selection import NO_CHOICE, source_searched
from moteur.sources.base import SourceError
from moteur.sources.wttj import (
    API,
    KEY_PAGE,
    SourceWttj,
    ad_wttj,
    search_filters,
    search_settings,
)
from tests.conftest import FakeClient, parsed

KEY_HTML = (
    '<script>window.env = {"ALGOLIA_API_KEY_CLIENT":"CLE42","ALGOLIA_APPLICATION_ID":'
    '"CSEKHVMS53","ALGOLIA_JOBS_INDEX_PREFIX":"wttj_jobs_production"};</script>'
)
SEARCH = "https://csekhvms53-dsn.algolia.net/1/indexes/wttj_jobs_production_fr/query"


def _hit(number: int, **fields: Any) -> dict[str, Any]:
    hit: dict[str, Any] = {
        "objectID": str(number),
        "name": f"Lead AI {number}",
        "slug": f"lead-ai-{number}_paris",
        "published_at": "2026-12-01T10:00:00Z",
        "remote": "partial",
        "offices": [{"city": "Paris"}, {"city": "Lyon"}, {"city": "Paris"}],
        "organization": {"name": "Été Labs", "slug": "ete-labs"},
        "experience_level_minimum": 5,
    }
    hit.update(fields)
    return hit


class AlgoliaClient(FakeClient):
    """Serves the key page and Algolia answers by keyword and page."""

    def __init__(self, pages: Mapping[str, list[dict[str, Any]]], **answers: Any) -> None:
        super().__init__({KEY_PAGE: KEY_HTML, **answers})
        self.pages = pages
        self.headers: list[Mapping[str, str]] = []

    def post_json(
        self, url: str, *, body: Mapping[str, Any], headers: Mapping[str, str] | None = None
    ) -> Any:
        self.calls.append((url, dict(body)))
        self.headers.append(dict(headers or {}))
        params = parse_qs(body["params"])
        answers = self.pages.get(params["query"][0], [])
        page = int(params["page"][0])
        return answers[page] if page < len(answers) else None


def _source(
    client: FakeClient,
    searches: tuple[str, ...] = ("lead ai",),
    pages: int = 3,
    employees_max: int = 0,
) -> SourceWttj:
    return SourceWttj(
        client,
        searches,
        ("fr", "gb"),
        pages,
        21,
        ("consulting-audit",),
        employees_max,
        today=lambda: date(2026, 12, 9),
    )


@pytest.mark.spec("SRC-133")
def test_the_key_and_index_are_read_from_the_page() -> None:
    assert search_settings(KEY_HTML) == ("CLE42", "wttj_jobs_production_fr")
    client = AlgoliaClient({"lead ai": [{"hits": [_hit(1)], "nbPages": 1}]})
    assert len(_source(client).collect()) == 1
    assert client.calls[0][0] == KEY_PAGE
    assert client.calls[1][0] == SEARCH
    assert client.headers[0] == {
        "X-Algolia-Application-Id": "CSEKHVMS53",
        "X-Algolia-API-Key": "CLE42",
    }


@pytest.mark.spec("SRC-133")
def test_a_page_without_key_is_a_source_error() -> None:
    client = AlgoliaClient({}, **{KEY_PAGE: "<html></html>"})
    with pytest.raises(SourceError):
        _source(client).collect()


@pytest.mark.spec("SRC-133", "CAT-15")
def test_the_source_is_off_by_default_and_belongs_to_the_size_startup(tmp_path: Path) -> None:
    config = parsed({}, tmp_path)
    assert not config.wttj.enabled
    assert config.wttj.excluded_sectors == ("consulting-audit",)
    assert (config.wttj.pages_max, config.wttj.employees_max) == (4, 0)
    on = parsed({"welcome_to_the_jungle": {"actif": True, "effectif_max": 2000}}, tmp_path)
    assert on.wttj.employees_max == 2000
    assert source_searched(on, NO_CHOICE, "welcome_to_the_jungle")


@pytest.mark.spec("SRC-134")
def test_the_filter_of_the_searches() -> None:
    assert search_filters(["fr", "gb"], date(2026, 11, 18), ["consulting-audit"], 2000) == (
        "(offices.country_code:FR OR offices.country_code:GB)"
        " AND NOT contract_type:internship AND NOT contract_type:apprenticeship"
        " AND published_at_timestamp >= 1794960000"
        " AND NOT sectors.parent_reference:consulting-audit"
        " AND organization.nb_employees <= 2000"
    )
    assert search_filters([], date(2026, 11, 18), [], 0) == (
        "NOT contract_type:internship AND NOT contract_type:apprenticeship"
        " AND published_at_timestamp >= 1794960000"
    )


@pytest.mark.spec("SRC-134", "SRC-05")
def test_pages_are_read_until_the_last_one_and_duplicates_dropped() -> None:
    client = AlgoliaClient(
        {
            "lead ai": [
                {"hits": [_hit(1), _hit(2)], "nbPages": 2},
                {"hits": [_hit(3)], "nbPages": 2},
            ],
            "ml": [{"hits": [_hit(2), _hit(4)], "nbPages": 1}],
        }
    )
    ads = _source(client, searches=("lead ai", "ml")).collect()
    assert [ad.title for ad in ads] == ["Lead AI 1", "Lead AI 2", "Lead AI 3", "Lead AI 4"]
    params = parse_qs(client.calls[1][1]["params"])
    assert params["hitsPerPage"] == ["50"]
    assert "NOT sectors.parent_reference:consulting-audit" in params["filters"][0]


@pytest.mark.spec("SRC-134")
def test_pages_max_is_respected() -> None:
    client = AlgoliaClient({"lead ai": [{"hits": [_hit(n)], "nbPages": 9} for n in range(9)]})
    assert len(_source(client, pages=2).collect()) == 2


@pytest.mark.spec("SRC-135", "SRC-01", "SRC-73")
def test_fields_of_a_result() -> None:
    ad = ad_wttj(_hit(7, salary_period="yearly", salary_minimum=60000, salary_maximum=75000))
    assert ad is not None
    assert (ad.company, ad.title, ad.source) == ("Été Labs", "Lead AI 7", "welcome_to_the_jungle")
    assert ad.location == "Paris, Lyon, télétravail partiel"
    assert ad.url == "https://www.welcometothejungle.com/fr/companies/ete-labs/jobs/lead-ai-7_paris"
    assert ad.published_on == "2026-12-01"
    assert ad.salary == "Annuel de 60000 Euros à 75000 Euros"
    assert ad.description == ""
    unknown = ad_wttj(_hit(8, remote="unknown"))
    assert unknown is not None and unknown.location == "Paris, Lyon"
    assert ad_wttj(_hit(9, name="")) is None
    assert ad_wttj(_hit(9, slug="")) is None
    assert ad_wttj(_hit(9, organization={"name": "X"})) is None


@pytest.mark.spec("SRC-136", "SRC-02")
def test_the_public_data_gives_the_text() -> None:
    api = API.format(organisation="ete-labs", slug="lead-ai-1_paris")
    client = AlgoliaClient(
        {"lead ai": [{"hits": [_hit(1)], "nbPages": 1}]},
        **{api: {"job": {"description": "<p>Python &amp; LLM</p>", "profile": "<p>5 ans</p>"}}},
    )
    source = _source(client)
    [ad] = source.collect()
    assert source.add_details(ad).description == ("Expérience demandée : 5 ans. Python & LLM 5 ans")


@pytest.mark.spec("SRC-136")
def test_unreadable_data_leaves_the_ad_without_text() -> None:
    client = AlgoliaClient({"lead ai": [{"hits": [_hit(1)], "nbPages": 1}]})
    source = _source(client)
    [ad] = source.collect()
    assert source.add_details(ad) == ad
