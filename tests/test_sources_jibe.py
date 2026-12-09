"""Jibe (iCIMS) career sites (SRC-140 to SRC-142)."""

from typing import Any

import pytest

from moteur.config import TargetCompany
from moteur.own_companies import source_for
from moteur.sources.jibe import SourceJibe, ads_jibe, jibe_host, jibe_search_url
from tests.conftest import FakeClient

HOST = "careers.se.com"


def _answer(ids: range, total: int) -> dict[str, Any]:
    return {
        "totalCount": total,
        "jobs": [
            {
                "data": {
                    "slug": str(109000 + i),
                    "title": f"Lead Data Scientist {i}",
                    "description": "<p>Construire des mod&egrave;les.</p>",
                    "full_location": "Puteaux, Île-de-France, France",
                    "posted_date": "2026-11-30T18:54:13+0000",
                }
            }
            for i in ids
        ],
    }


@pytest.mark.spec("SRC-140")
def test_jibe_identifier_is_the_host() -> None:
    assert jibe_host("careers.se.com") == HOST
    assert jibe_host("https://careers.se.com/jobs?lang=fr-fr") == HOST
    with pytest.raises(ValueError):
        jibe_host("")


@pytest.mark.spec("SRC-141")
def test_jibe_searches_each_keyword_page_by_page() -> None:
    pages = {
        jibe_search_url(HOST, "data", 1): _answer(range(100), 130),
        jibe_search_url(HOST, "data", 2): _answer(range(100, 130), 130),
        jibe_search_url(HOST, "ia", 1): _answer(range(3), 3),
    }
    client = FakeClient(pages)
    target = TargetCompany(name="Schneider", ats="jibe", identifier=HOST, searches=("data", "ia"))
    source = source_for(target, client, ())
    assert isinstance(source, SourceJibe)
    assert len(source.collect()) == 130  # ads found by both keywords are kept once
    assert sorted(u for u, _ in client.calls) == sorted(pages)
    url = jibe_search_url(HOST, "data", 2)
    assert url.startswith("https://careers.se.com/api/jobs?")
    assert "keywords=data" in url and "page=2" in url and "limit=100" in url


@pytest.mark.spec("SRC-141")
def test_jibe_search_stops_at_the_page_limit() -> None:
    pages = {
        jibe_search_url(HOST, "data", n): _answer(range(n * 100, n * 100 + 100), 9000)
        for n in range(1, 8)
    }
    client = FakeClient(pages)
    target = TargetCompany(name="Schneider", ats="jibe", identifier=HOST, searches=("data",))
    assert len(SourceJibe(client, target).collect()) == 500
    assert len(client.calls) == 5


@pytest.mark.spec("SRC-142", "SRC-01", "SRC-02")
def test_jibe_jobs_become_ads_with_their_text() -> None:
    answer = _answer(range(1), 1)
    answer["jobs"].append(
        {
            "data": {
                "slug": "7",
                "title": "Sans lieu complet",
                "city": "Grenoble",
                "country": "France",
            }
        }
    )
    answer["jobs"].append({"data": {"title": "Sans slug"}})
    answer["jobs"].append({"data": {"slug": "8"}})
    first, second = ads_jibe("Schneider", HOST, answer)
    assert (first.title, first.location, first.published_on, first.source) == (
        "Lead Data Scientist 0",
        "Puteaux, Île-de-France, France",
        "2026-11-30",
        "jibe",
    )
    assert first.url == "https://careers.se.com/jobs/109000"
    assert first.description == "Construire des modèles."
    assert (second.location, second.description) == ("Grenoble, France", "")
    assert ads_jibe("Schneider", HOST, "pas du json") == []
