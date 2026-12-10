"""Career sites read by a reader of their own: BPCE, RTE, La Banque Postale, SFR, LVMH
(SRC-145 to SRC-158), and SuccessFactors tiles and newer site (SRC-143, SRC-144)."""

import json
from collections.abc import Mapping
from typing import Any

import pytest

from moteur.config import TargetCompany
from moteur.models import JobAd
from moteur.own_companies import source_for
from moteur.sources.base import SourceError
from moteur.sources.bpce import SourceBpce, ads_bpce, bpce_body, complete_bpce
from moteur.sources.carrefour import SourceCarrefour, ads_carrefour, carrefour_body
from moteur.sources.labanquepostale import SourceLaBanquePostale, ads_lbp, complete_lbp, list_url
from moteur.sources.lvmh import SourceLvmh, ads_lvmh, lvmh_body
from moteur.sources.rte import SourceRte, ads_rte, rte_body
from moteur.sources.sfr import SourceSfr, ads_sfr, complete_sfr
from moteur.sources.slb import SourceSlb, ads_slb, slb_body, token_organization
from moteur.sources.successfactors import (
    SourceSuccessFactors,
    ads_new_site,
    ads_search_page,
    announced_total,
    is_new_site,
    new_site_body,
)
from moteur.sources.talentry import SourceTalentry
from tests.conftest import FakeClient


class BodyClient(FakeClient):
    """Answers POSTs by URL and body, so that pages can differ."""

    def __init__(self, answers: dict[tuple[str, str], Any]) -> None:
        super().__init__({})
        self.by_body = answers
        self.bodies: list[dict[str, Any]] = []

    def post_json(self, url, *, body, headers=None):  # type: ignore[no-untyped-def]
        self.bodies.append(dict(body))
        return self.by_body.get((url, json.dumps(dict(body), sort_keys=True)))


def _key(url: str, body: dict[str, Any]) -> tuple[str, str]:
    return url, json.dumps(body, sort_keys=True)


# --- SuccessFactors tiles and newer site ------------------------------------------


def _tile(n: int) -> str:
    link = (
        f'<a class="jobTitle-link fontcolor1" data-focus-tile=".job-id-{n}" '
        f'href="/job/Suresnes-Data-Scientist-{n}/{n}/"> Data Scientist {n} </a>'
    )
    location = (
        f'<div id="job-{n}-desktop-section-location-value">Suresnes, FR, 92150 </div>'
        if n % 2
        else ""
    )
    return (
        f'<li class="job-tile job-id-{n}"><div class="sub-section-desktop">{link}{location}'
        f'</div><div class="sub-section-mobile">{link}</div></li>'
    )


def _tiles(ids: range, total: int) -> str:
    label = f'<span id="tile-search-results-label">Affichage de 1 sur 3 parmi {total} offres</span>'
    return f"<html>{label}<ul>{''.join(_tile(n) for n in ids)}</ul></html>"


@pytest.mark.spec("SRC-143")
def test_successfactors_tiles_become_ads() -> None:
    ads = ads_search_page("Servier", "jobs.servier.com", _tiles(range(1, 3), 2))
    assert [(a.title, a.location) for a in ads] == [
        ("Data Scientist 1", "Suresnes, FR, 92150"),
        ("Data Scientist 2", ""),
    ]
    assert ads[0].url == "https://jobs.servier.com/job/Suresnes-Data-Scientist-1/1/"
    assert announced_total(_tiles(range(1, 3), 95)) == 95


@pytest.mark.spec("SRC-143")
def test_successfactors_tile_pages_follow_the_first_page_size() -> None:
    target = TargetCompany(
        name="Servier", ats="successfactors", identifier="jobs.servier.com", searches=("data",)
    )
    pages = [_tiles(range(0, 30), 65), _tiles(range(30, 60), 65), _tiles(range(60, 65), 65)]

    class Pages(FakeClient):
        def get_text(self, url, *, params=None):  # type: ignore[no-untyped-def]
            self.calls.append((url, dict(params or {})))
            return pages[int((params or {}).get("startrow", "0")) // 30]

    client = Pages({})
    assert len(SourceSuccessFactors(client, target).collect()) == 65
    assert [p["startrow"] for _, p in client.calls] == ["0", "30", "60"]


NEW_SITE_PAGE = '<html><script src="/platform/js/widgets/reactWidgetLoader.js"></script></html>'


def _new_answer(ids: range, total: int) -> dict[str, Any]:
    return {
        "totalJobs": total,
        "jobSearchResult": [
            {
                "response": {
                    "id": str(305000 + i),
                    "unifiedStandardTitle": f"Data Engineer {i}",
                    "urlTitle": "Data-Engineer",
                    "brandUrl": "default",
                    "supportedLocales": ["en_US"],
                    "jobLocationShort": ["France-Puteaux ", "Romania-Bucharest "],
                    "unifiedStandardStart": "10/14/26",
                }
            }
            for i in ids
        ],
    }


@pytest.mark.spec("SRC-144", "SRC-01")
def test_successfactors_newer_site_results() -> None:
    answer = _new_answer(range(1), 1)
    answer["jobSearchResult"].append({"response": {"id": "9"}})
    (ad,) = ads_new_site("Worldline", "jobs.worldline.com", answer)
    assert (ad.title, ad.location, ad.published_on) == (
        "Data Engineer 0",
        "France-Puteaux ; Romania-Bucharest",
        "2026-10-14",
    )
    assert ad.url == "https://jobs.worldline.com/default/job/Data-Engineer/305000-en_US/"
    assert is_new_site(NEW_SITE_PAGE)
    assert not is_new_site(_tiles(range(1), 1))


@pytest.mark.spec("SRC-144")
def test_successfactors_newer_site_is_searched_through_its_address() -> None:
    url = "https://jobs.worldline.com/services/recruiting/v1/jobs"
    client = BodyClient(
        {
            _key(url, new_site_body("data", 0)): _new_answer(range(10), 12),
            _key(url, new_site_body("data", 1)): _new_answer(range(10, 12), 12),
        }
    )
    client.get_text = lambda url, *, params=None: NEW_SITE_PAGE  # type: ignore[method-assign]
    target = TargetCompany(
        name="Worldline", ats="successfactors", identifier="jobs.worldline.com", searches=("data",)
    )
    assert len(SourceSuccessFactors(client, target, ("fr", "gb")).collect()) == 12
    assert all("country" not in json.dumps(b).lower() for b in client.bodies)


# --- BPCE -------------------------------------------------------------------------

BPCE = "recrutement.bpce.fr"
BPCE_SEARCH = f"https://{BPCE}/app/wp-json/bpce/v1/search/jobs"


def _bpce_answer(ids: range, total: int) -> dict[str, Any]:
    return {
        "data": {
            "total": total,
            "items": [
                {
                    "post_id": 160000 + i,
                    "title": f"Data Scientist {i} F/H",
                    "localisation": "Paris",
                    "link": {"url": f"/job/data-scientist-{i}"},
                }
                for i in ids
            ],
        }
    }


@pytest.mark.spec("SRC-145")
def test_bpce_searches_each_keyword_page_by_page() -> None:
    client = BodyClient(
        {
            _key(BPCE_SEARCH, bpce_body("data", 0)): _bpce_answer(range(50), 53),
            _key(BPCE_SEARCH, bpce_body("data", 1)): _bpce_answer(range(50, 53), 53),
            _key(BPCE_SEARCH, bpce_body("ia", 0)): _bpce_answer(range(2), 2),
        }
    )
    target = TargetCompany(name="BPCE", ats="bpce", identifier=BPCE, searches=("data", "ia"))
    source = source_for(target, client, ())
    assert isinstance(source, SourceBpce)
    assert len(source.collect()) == 53
    assert bpce_body("data", 1) == {"lang": "fr", "keyword": "data", "from": 50, "size": 50}


@pytest.mark.spec("SRC-146", "SRC-147", "SRC-01", "SRC-02")
def test_bpce_items_and_details() -> None:
    answer = _bpce_answer(range(1), 1)
    answer["data"]["items"].append({"title": "Sans lien", "post_id": 3})
    (ad,) = ads_bpce("BPCE", BPCE, answer)
    assert (ad.title, ad.location, ad.url) == (
        "Data Scientist 0 F/H",
        "Paris",
        "https://recrutement.bpce.fr/job/data-scientist-0?id=160000",
    )
    details = {
        "content": {
            "main": {"text": "<h2>Poste et missions</h2><p>Construire</p>"},
            "microdatas": {"datePosted": "2026-09-11"},
        }
    }
    client = FakeClient(
        {f"https://{BPCE}/app/wp-json/bpce/v1/posts/?lang=fr&_uid=job-160000": details}
    )
    target = TargetCompany(name="BPCE", ats="bpce", identifier=BPCE)
    done = SourceBpce(client, target).add_details(ad)
    assert "Construire" in done.description and done.published_on == "2026-09-11"
    assert complete_bpce(ad, None) is ad


# --- RTE --------------------------------------------------------------------------

RTE = "www.rte-france.com"


@pytest.mark.spec("SRC-148", "SRC-149", "SRC-01")
def test_rte_list() -> None:
    answer = {
        "offres": {
            "count": 2,
            "items": [
                {
                    "title": "Chargé de projet SI F/H",
                    "url": "https://www.rte-france.com/carrieres/recrutement/charge-projet-si",
                    "date": "1795446001",
                    "departement": "Rhône (69)",
                    "region": "Auvergne-Rhône-Alpes",
                },
                {"title": "Les raisons de nous rejoindre", "type": "push_communiquant"},
            ],
        }
    }
    client = BodyClient({_key(f"https://{RTE}/espace-carriere/filter", rte_body(1)): answer})
    target = TargetCompany(name="RTE", ats="rte", identifier=RTE)
    source = source_for(target, client, ())
    assert isinstance(source, SourceRte)
    (ad,) = source.collect()
    assert (ad.title, ad.location, ad.published_on) == (
        "Chargé de projet SI F/H",
        "Rhône (69), Auvergne-Rhône-Alpes",
        "2026-11-23",
    )
    assert ads_rte("RTE", None) == []


@pytest.mark.spec("SRC-150")
def test_rte_page_gives_the_text() -> None:
    data = {"@type": "JobPosting", "title": "Chargé", "description": "<p>Missions</p>"}
    page = f'<script type="application/ld+json">{json.dumps(data)}</script>'
    url = "https://www.rte-france.com/carrieres/recrutement/x"
    target = TargetCompany(name="RTE", ats="rte", identifier=RTE)
    ad = SourceRte(FakeClient({url: page}), target).add_details(JobAd("RTE", "x", url=url))
    assert ad.description == "Missions"


# --- La Banque Postale -------------------------------------------------------------

LBP = "www.labanquepostale.com"


def _lbp_page(ids: range) -> str:
    blocks = "".join(
        f'<div class="m-jobOffer__push js-has-link"><h3 class="a-body">Data Scientist {i} F/H</h3>'
        f'<p class="m-jobOffer__push__infos"><span><svg></svg> Paris </span><span>LBP</span></p>'
        f'<a href="/candidats/offres-d-emploi/nos-offres-d-emploi.job-{i}.html/ds.html">'
        f"Détails</a></div>"
        for i in ids
    )
    return f"<main>{blocks}</main>"


@pytest.mark.spec("SRC-151", "SRC-152")
def test_lbp_reads_the_pages_until_an_empty_one() -> None:
    client = FakeClient(
        {list_url(LBP, 1): _lbp_page(range(4)), list_url(LBP, 2): _lbp_page(range(4, 6))}
    )
    target = TargetCompany(name="La Banque Postale", ats="labanquepostale", identifier=LBP)
    source = source_for(target, client, ())
    assert isinstance(source, SourceLaBanquePostale)
    ads = source.collect()
    assert len(ads) == 6
    assert (ads[0].title, ads[0].location) == ("Data Scientist 0 F/H", "Paris")
    assert ads[0].url.startswith("https://www.labanquepostale.com/candidats/")
    assert list_url(LBP, 2).endswith("nos-offres-d-emploi.p-2.html")
    assert ads_lbp("LBP", LBP, "<html></html>") == []


@pytest.mark.spec("SRC-153", "SRC-02")
def test_lbp_page_text() -> None:
    page = (
        '<div class="o-jobOffer-details__content o-x"><div>Vos missions</div></div>'
        '<div class="o-jobOffer-details__content "><p>Votre profil</p></div>'
    )
    ad = complete_lbp(JobAd("LBP", "x"), page)
    assert "Vos missions" in ad.description and "Votre profil" in ad.description


# --- SFR --------------------------------------------------------------------------

SFR = "recrutement.sfr.com"


def _sfr_page(ids: range) -> str:
    rows = "".join(
        f'<th class="align-left"><a href="/offer/view/{i}" title="Détail">'
        f"<h4>Data Scientist {i}</h4></a>"
        f"<ul><li>Date de publication : <span>08/12/2026</span></li>"
        f'<li>Département / ville : <span class="bolder">Paris / PARIS</span></li></ul></th>'
        for i in ids
    )
    return f"<table>{rows}</table>"


@pytest.mark.spec("SRC-154", "SRC-155")
def test_sfr_reads_pages_until_nothing_new() -> None:
    client = FakeClient(
        {
            f"https://{SFR}/offer/page/1": _sfr_page(range(20)),
            f"https://{SFR}/offer/page/2": _sfr_page(range(20, 25)),
            f"https://{SFR}/offer/page/3": _sfr_page(range(20, 25)),
        }
    )
    target = TargetCompany(name="SFR", ats="sfr", identifier=SFR)
    source = source_for(target, client, ())
    assert isinstance(source, SourceSfr)
    ads = source.collect()
    assert len(ads) == 25 and len(client.calls) == 3
    assert (ads[0].location, ads[0].published_on, ads[0].url) == (
        "Paris / PARIS",
        "2026-12-08",
        "https://recrutement.sfr.com/offer/view/0",
    )
    assert ads_sfr("SFR", SFR, "<th>rien</th>") == []


@pytest.mark.spec("SRC-156", "SRC-02")
def test_sfr_page_text() -> None:
    ad = complete_sfr(JobAd("SFR", "x"), "<main class='x'><p>Missions</p></main>")
    assert ad.description == "Missions"
    assert complete_sfr(JobAd("SFR", "x"), "<p>rien</p>").description == ""


# --- LVMH -------------------------------------------------------------------------

LVMH = "www.lvmh.com"


def _lvmh_answer(ids: range, pages: int) -> dict[str, Any]:
    hits = [
        {
            "objectID": f"ID{i}",
            "name": f"Data Scientist {i}",
            "city": "Paris",
            "country": "France",
            "publicationTimestamp": 1793228400,
            "description": "<p>La Maison</p>",
            "jobResponsabilities": "<p>Missions</p>",
            "profile": "<p>Profil</p>",
        }
        for i in ids
    ]
    return {"results": [{"hits": hits, "nbPages": pages}]}


@pytest.mark.spec("SRC-157", "SRC-158", "SRC-01", "SRC-02")
def test_lvmh_search() -> None:
    url = f"https://{LVMH}/api/search"
    first = _lvmh_answer(range(50), 2)
    first["results"][0]["hits"].append({"name": "Sans id"})
    client = BodyClient(
        {
            _key(url, lvmh_body("data", 0)): first,
            _key(url, lvmh_body("data", 1)): _lvmh_answer(range(50, 52), 2),
        }
    )
    target = TargetCompany(name="LVMH", ats="lvmh", identifier=LVMH, searches=("data",))
    source = source_for(target, client, ())
    assert isinstance(source, SourceLvmh)
    ads = source.collect()
    assert len(ads) == 52
    ad = ads_lvmh("LVMH", LVMH, _lvmh_answer(range(1), 1))[0]
    assert (ad.location, ad.published_on, ad.url) == (
        "Paris, France",
        "2026-10-28",
        "https://www.lvmh.com/fr/nous-rejoindre/nos-offres/ID0",
    )
    assert "Missions" in ad.description and "Profil" in ad.description


# --- Carrefour ----------------------------------------------------------------------

CARREFOUR = "recrute.carrefour.fr"
CARREFOUR_URL = "https://3jkxsjmlvj.execute-api.eu-west-1.amazonaws.com/prod/offres"


def _carrefour_result(i: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": str(i),
        "display_title": f"Data Scientist {i} (F/H)",
        "slug": f"{i}-data-cdi-massy/",
        "slugified_url": f"https://{CARREFOUR}/offres/{i}-data-cdi-massy/",
        "is_extern": True,
        "nom_ville": "MASSY",
        "nom_dep": "Essonne",
        "post_date_extern": "2026-11-20T13:07:00.000Z",
        "competences_html": "<p>Missions &amp; profil</p>",
        **extra,
    }


class HeaderClient(BodyClient):
    """Also records the headers of each POST."""

    def __init__(self, answers: dict[tuple[str, str], Any]) -> None:
        super().__init__(answers)
        self.headers: list[dict[str, str]] = []

    def post_json(
        self, url: str, *, body: Mapping[str, Any], headers: Mapping[str, str] | None = None
    ) -> Any:
        self.headers.append(dict(headers or {}))
        self.bodies.append(dict(body))
        return self.by_body.get((url, json.dumps(dict(body), sort_keys=True)))


@pytest.mark.spec("SRC-160")
def test_carrefour_search_pages_with_the_widget_key() -> None:
    first = {"total": 102, "results": [_carrefour_result(i) for i in range(100)]}
    second = {"total": 102, "results": [_carrefour_result(i) for i in range(100, 102)]}
    client = HeaderClient(
        {
            _key(CARREFOUR_URL, carrefour_body("data", 0)): first,
            _key(CARREFOUR_URL, carrefour_body("data", 1)): second,
        }
    )
    target = TargetCompany(
        name="Carrefour", ats="carrefour", identifier=CARREFOUR, searches=("data",)
    )
    source = source_for(target, client, ())
    assert isinstance(source, SourceCarrefour)
    assert len(source.collect()) == 102
    assert client.bodies[1] == {"mots_cles": "data", "taille": 100, "debut": 100}
    assert all(h.get("x-api-key") for h in client.headers)


@pytest.mark.spec("SRC-161", "SRC-01", "SRC-02")
def test_carrefour_results_become_ads() -> None:
    answer = {
        "results": [
            _carrefour_result(1),
            _carrefour_result(2, is_extern=False),
            _carrefour_result(3, slug=""),
            _carrefour_result(4, display_title=""),
            _carrefour_result(5, slugified_url="", competences_html="", competences="Texte"),
        ]
    }
    first, second = ads_carrefour("Carrefour", CARREFOUR, answer)
    assert (first.title, first.location, first.published_on, first.description) == (
        "Data Scientist 1 (F/H)",
        "MASSY, Essonne",
        "2026-11-20",
        "Missions & profil",
    )
    assert first.url == f"https://{CARREFOUR}/offres/1-data-cdi-massy/"
    assert second.url == f"https://{CARREFOUR}/offres/5-data-cdi-massy/"
    assert second.description == "Texte"
    assert ads_carrefour("Carrefour", CARREFOUR, None) == []


# --- SLB ----------------------------------------------------------------------------

SLB = "careers.slb.com"
SLB_ORG = "schlumbergerproduction0cs2zrh7"
SLB_SEARCH = f"https://platform.cloud.coveo.com/rest/search/v2?organizationId={SLB_ORG}"


def _token(payload: dict[str, Any]) -> str:
    import base64

    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    return f"eyJhbGciOiJIUzI1NiJ9.{body}.signature"


def _slb_result(i: int, **raw: Any) -> dict[str, Any]:
    uri = f"https://{SLB}/jobdescription.aspx?id=EF{i}-en_US 1"
    return {
        "title": f"Data Scientist {i}",
        "clickUri": uri,
        "raw": {"city": "Clamart", "country": ["France"], "jobposteddate": 1764734340000, **raw},
    }


class TokenClient(HeaderClient):
    def __init__(self, token: object, answers: dict[tuple[str, str], Any]) -> None:
        super().__init__(answers)
        self.token = token

    def get_json(self, url, *, params=None, headers=None):  # type: ignore[no-untyped-def]
        assert url == f"https://{SLB}/coveo/rest/token"
        return self.token


@pytest.mark.spec("SRC-162")
def test_slb_search_uses_the_site_token() -> None:
    token = _token({"organization": SLB_ORG})
    first = {"totalCount": 101, "results": [_slb_result(i) for i in range(100)]}
    second = {"totalCount": 101, "results": [_slb_result(100)]}
    client = TokenClient(
        {"token": token},
        {
            _key(SLB_SEARCH, slb_body("data", 0)): first,
            _key(SLB_SEARCH, slb_body("data", 1)): second,
        },
    )
    target = TargetCompany(name="SLB", ats="slb", identifier=SLB, searches=("data",))
    source = source_for(target, client, ())
    assert isinstance(source, SourceSlb)
    assert len(source.collect()) == 101
    assert client.headers[0] == {"Authorization": f"Bearer {token}"}
    assert client.bodies[0]["cq"] == '@source==$"ATS_Jobs_Source - Prod"'
    assert token_organization("not a token") == ""
    with pytest.raises(SourceError):
        SourceSlb(TokenClient({}, {}), target).collect()


@pytest.mark.spec("SRC-163", "SRC-01")
def test_slb_results_become_ads() -> None:
    answer = {
        "results": [
            _slb_result(1),
            _slb_result(2, city="Multi-Location", country=["India"]),
            {"title": "", "clickUri": "https://x"},
        ]
    }
    first, second = ads_slb("SLB", answer)
    assert (first.title, first.location, first.published_on, first.url) == (
        "Data Scientist 1",
        "Clamart, France",
        "2025-12-03",
        f"https://{SLB}/jobdescription.aspx?id=EF1-en_US",
    )
    assert second.location == "India"
    assert ads_slb("SLB", None) == []


# --- Talentry, newer sites ----------------------------------------------------------

LEROY = "recrute.leroymerlin.fr"


class NewerTalentryClient(FakeClient):
    def post_json(self, url, *, body, headers=None):  # type: ignore[no-untyped-def]
        self.calls.append((url, dict(body)))
        if url.endswith("/api/search"):
            raise SourceError(f"{url}: HTTP 404")
        offers = [{"id": "876413", "title": "Data Scientist (H/F)", "location": "Lille (59000)"}]
        return {"jobs": {"totalCount": 1, "offers": offers}}


@pytest.mark.spec("SRC-159")
def test_newer_talentry_sites_use_the_internal_address() -> None:
    client = NewerTalentryClient({})
    target = TargetCompany(name="Leroy Merlin", ats="talentry", identifier=LEROY)
    source = source_for(target, client, ())
    assert isinstance(source, SourceTalentry)
    (ad,) = source.collect()
    assert ad.url == f"https://{LEROY}/jobs/876413"
    assert [url for url, _ in client.calls] == [
        f"https://{LEROY}/api/search",
        f"https://{LEROY}/internal-gw/search",
    ]
