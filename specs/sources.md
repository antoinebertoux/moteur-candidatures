# Sources

Each source returns a list of job ads (company, title, location, link, source, text,
salary, publication date), without calling Claude. A field the source does not provide
stays empty.

## General

- **SRC-01** · An unexpected response from a site (missing field, wrong type, unreadable
  feed) does not crash the source: unusable entries are skipped, and an ad without a
  title is never kept.
- **SRC-02** · HTML in ad texts is turned into plain text, HTML entities (even
  double-escaped) decoded, whitespace collapsed.
- **SRC-03** · HTTP calls identify themselves as `moteur-candidatures/0.1 (usage
  personnel)`, follow redirects and give up after 20 s. An HTTP error becomes a source
  error quoting the status code and the start of the response. *(untested)*
- **SRC-109** · When the response of an HTTP error is an HTML page (a site's error page),
  the source error quotes only the address and the status code, not the page.
- **SRC-04** · "Too many requests" (HTTP 429) is retried at most twice, after waiting
  the delay given by the site (`Retry-After`, capped at 30 s) or 5 s otherwise. Still
  429 after that: source error (SRC-03).
- **SRC-06** · A server error (HTTP 500 to 599) is retried once, after 2 s. Still an
  error after that: source error (SRC-03).
- **SRC-05** · A source running several searches (Choisir le service public: one per
  keyword and pass; Workday, Oracle, SuccessFactors, Phenom, Avature, McKinsey, Cornerstone: one per
  keyword)
  runs them in parallel, at most 4 at a time.
  The pages of one search are read in order. The result does not depend on which search
  answers first: ads are merged in the order of the searches, then deduplicated.

## France Travail

- **SRC-10** · Active only if turned on (CAT-15: User's choice, otherwise
  `[france_travail] actif = true`) **and** `FRANCE_TRAVAIL_ID` and
  `FRANCE_TRAVAIL_SECRET` are set; otherwise it is skipped with a
  warning. *(untested)*
- **SRC-11** · Gets an OAuth token, then runs one search per keyword (CONF-11) and per département
  (or one per keyword if no département), limited to ads published in the last
  `publiee_depuis` days, at most 150 results per search. Without a token in the
  response, the source fails.
- **SRC-12** · Missing company → "Entreprise non précisée". Link: the original ad if the
  API provides it, otherwise the ad page on France Travail. The salary label is kept as
  is for the filter.

## Choisir le service public

- **SRC-20** · No credentials. Each keyword (CONF-11) is searched on the whole site, then again
  among the tracked employers only (the general search is sorted by relevance and could
  miss them). Domains, if any, filter both passes.
- **SRC-21** · The search address follows the order imposed by the site:
  `mot-cles/…/domaine/…/organisme/…/page/n/`.
- **SRC-22** · Pagination: 20 ads per page; stops as soon as a page is incomplete, the
  announced total is reached or `pages_max` pages are read.
- **SRC-23** · From a result card: employer ("Fonction publique" if missing), location,
  date "En ligne depuis le 16 novembre 2026" converted to `2026-11-16`. The same ad
  (same link) is kept only once.
- **SRC-24** · Results do not include the ad text: the page of each **retained** ad is
  opened to fetch the missions and profile, one paragraph per line.

## Career pages (ATS)

- **SRC-30** · Address queried for each tool, from the identifier:

  | ATS | Address |
  | --- | --- |
  | greenhouse | `boards-api.greenhouse.io/v1/boards/<id>/jobs?content=true` |
  | lever | `api.lever.co/v0/postings/<id>?mode=json` |
  | ashby | `api.ashbyhq.com/posting-api/job-board/<id>` |
  | smartrecruiters | `api.smartrecruiters.com/v1/companies/<id>/postings?limit=100` |
  | recruitee | `<id>.recruitee.com/api/offers/` |
  | teamtailor | `<id>.teamtailor.com/jobs.rss` (RSS feed) |
  | workable | `apply.workable.com/api/v1/widget/accounts/<id>?details=true` |

  Workday, Radancy, Welcome Kit, Talentsoft, Oracle, SuccessFactors, Phenom, Avature,
  Magnet, Gestmax, Taleez, WeRecruit, Eightfold, Jibe, BPCE, RTE, La Banque Postale, SFR, LVMH, the sitemap of offers, McKinsey and SNCF have
  sections of their own below. A company without a supported ATS cannot become a
  source.
- **SRC-33** · Greenhouse boards hosted in Europe (`job-boards.eu.greenhouse.io/<id>`):
  an identifier written `eu:<id>` is queried at the same address as any other board,
  `boards-api.greenhouse.io/v1/boards/<id>/jobs?content=true`, without the prefix.
  Greenhouse has no separate EU host for its public API: `boards-api.eu.greenhouse.io`
  does not exist, while the main API serves the EU boards.
- **SRC-34** · Teamtailor career sites on the company's own domain: an identifier that
  contains a dot is the site's host (`careers.example.com`), and its feed is read at
  `<host>/jobs.rss`.
- **SRC-35** · SmartRecruiters searches: the plain address of SRC-30 gives only a
  company's 100 most recent ads, worldwide, which misses most of a large group's board.
  Two settings narrow the request: the terms of `[criteres] recherches` (CONF-11,
  `q=<keyword>`, full-text: the site matches it in titles and texts) and the countries
  of `[criteres] pays` (`country=<code>`; the site accepts one country per request).
  One search is run per keyword and per country (per keyword only when `pays` is
  empty), 100 ads per page (`offset`), at
  most 5 pages; a search stops when a page is incomplete or the announced total
  (`totalFound`) is reached. Searches run as in SRC-05. An ad found by several searches
  (same SmartRecruiters id) is kept once.
  The location filter (`lieux`) still applies to the ads found; an ad of another country
  is not requested at all, even if it allows remote work.
- **SRC-31** · Each ATS provides title, location, link and, when available, the text and
  publication date (YYYY-MM-DD). SmartRecruiters gives no text; its link is rebuilt as
  `jobs.smartrecruiters.com/<id>/<ad>` and its location as "City, COUNTRY".
- **SRC-32** · Workable: the location is "City, Country" (the first non-empty of the
  ad's fields and of its first listed location), followed by "Remote" when the ad allows
  remote work; the date is `published_on`.

## Workday

- **SRC-40** · The identifier is the career page address as shown in the browser
  (`https://<tenant>.wdN.myworkdayjobs.com/[fr-FR/]<site>`); the language segment is
  ignored. An address outside `myworkdayjobs.com` is rejected.
- **SRC-41** · Workday does not list everything: each term of `[criteres] recherches`
  (CONF-11) is searched,
  20 ads per page, at most 5 pages. An ad found by several keywords is kept only once.
  Search results give no ad text (see SRC-42).
- **SRC-42** · The page of each **retained** ad is opened (as in SRC-24) through the site's
  public detail address (`/wday/cxs/<tenant>/<site>/job/<path>`): its description
  (plain, SRC-02) becomes the ad text. An unreadable detail leaves the ad without text.
- **SRC-43** · Workday sites answer "too many requests" (HTTP 429) to bursts, for a few
  seconds, which SRC-04's short waits do not always cover. A search page still refused
  with 429 after SRC-04 is asked again after a 30 s pause, at most twice; only then does
  the source fail (SRC-03).
- ~~**SRC-44**~~ · *Removed: pacing did not help. The lasting 429s come from the sites'
  protection against automated clients, not from bursts.*
- **SRC-110** · Every request to a Workday site (search page and detail page) goes
  through Python's standard HTTP client (`urllib`) instead of the usual one: since
  November 2026, Workday's protection refuses the usual client but accepts this one.
  Everything else stays as for the other sources: same identification and 20 s limit
  (SRC-03), same retries (SRC-04, SRC-06, SRC-43), same error messages (SRC-109). The
  engine never imitates a browser: if Workday refuses this client too, its sites are
  reported as refused (COL-10).

## Radancy (TalentBrew)

Career sites built on Radancy (for instance Moody's). Their search is forbidden to
robots by `robots.txt`; the sitemap and the ad pages are allowed.

- **SRC-50** · The identifier is the career site host (`careers.example.com`). The source
  reads `https://<host>/sitemap.xml` and keeps the addresses of the form
  `…/job/<city>/<title>/<organisation>/<number>`: the title and the location come from
  those two segments (hyphens become spaces, each word capitalised). Any other address
  is ignored; an unreadable sitemap gives no ad.
- **SRC-51** · The page of each **retained** ad is opened (as in SRC-24): its
  `JobPosting` data gives the exact title, the text (plain, SRC-02) and the publication
  date. A page without that data leaves the ad unchanged.
- **SRC-137** · Some Radancy sites write the ad segment of SRC-50 in their own language
  (AXA France, `recrutement.axa.fr/emploi/<city>/<title>/<organisation>/<number>`). The
  segments `job`, `emploi` and `empleo` are all read as SRC-50's `job`; anything else is
  still ignored.

## Sitemap of offers

In-house career sites that list each offer in their sitemap and describe it with
`JobPosting` data in its page (for instance Société Générale, Dassault Systèmes).

- **SRC-52** · The identifier is the address under which the site publishes its offers
  (`careers.societegenerale.com/offres-d-emploi/`). The source reads the `Sitemap:`
  lines of `https://<host>/robots.txt` (`https://<host>/sitemap.xml` when there are
  none), follows the sitemap indexes they list (one level), and keeps the addresses that
  start with the identifier and go further. An unreadable sitemap is skipped; the same
  address is kept once.
- **SRC-53** · The provisional title comes from the last segment of the address: leading
  words made only of digits (an offer number placed first) are dropped, then the words
  before the first word that holds a digit (the offer's reference), hyphens
  becoming spaces and each word capitalised (`algo-developer-260002H8-en` → « Algo
  Developer »). An address whose title would be empty is ignored. No location nor text
  yet.
- **SRC-54** · The page of each **retained** ad is opened and read as in SRC-51 (title,
  text, date; the data may sit in an `@graph` list), plus the location: city and
  country of its first `jobLocation` (« Montréal, Canada »). A date written
  `2026/02/20` becomes `2026-02-20`. A page without `JobPosting` data leaves the ad
  unchanged.

## McKinsey

The McKinsey career site (QuantumBlack included) queries a public search address,
`gateway.mckinsey.com/apigw-x0cceuow60/v1/api/jobs/search`, without any key.

- **SRC-62** · The identifier is not used (the catalogue gives `www.mckinsey.com`, since
  CAT-08 requires one). Each term of `[criteres] recherches` (CONF-11)
  is searched (`q=<term>`), 100 ads per page (`start` = page number, from 1), at most 5
  pages; a search stops at an incomplete page or once the announced total
  (`numFound`) is reached. Searches run as in SRC-05. An ad found by several keywords
  (same `jobID`) is kept once.
- **SRC-63** · From each result: title; location = its cities, separated by commas;
  text = its « who you will work with », « what you will do » and « your background »
  parts (plain, SRC-02), one after the other; date = `postedToLinkedInDate`; link =
  `https://www.mckinsey.com/careers/search-jobs/jobs/<friendlyURL>`.

## Welcome Kit

Career sites that Welcome to the Jungle hosts for a company (for instance
`jobs.zama.org`). `robots.txt` allows everything. The Welcome to the Jungle site itself
refuses automated requests (HTTP 403) and is not used.

- **SRC-60** · The identifier is the career site host. The source reads its home page
  and keeps each job link (`/jobs/<slug>` with its listed title); the spontaneous
  application link is ignored, and an ad listed twice is kept once. The provisional
  location is the part of the slug after the last `_` (hyphens become spaces, each word
  capitalised). An unreadable page gives no ad.
- **SRC-61** · The page of each **retained** ad is opened (as in SRC-24): its main
  title, its location and the text of its "about", "description", "profile" and "more"
  blocks (plain, SRC-02) replace the provisional values. A page without those blocks
  leaves the ad unchanged.

## Station F

The Station F job board (`jobs.stationf.co`) gathers the ads of the start-ups hosted at
Station F. It is a Welcome Kit site: its search page queries Algolia with a public
search key that the page itself publishes, restricted to the board's ads. `robots.txt`
allows everything.

- **SRC-70** · Active only if turned on (CAT-15: User's choice, otherwise
  `[station_f] actif = true`). No credentials: at each run the
  source reads the search key from `https://jobs.stationf.co/search` (hidden field
  `algolia_api_key`), since it may change. A page without that key: source error.
- **SRC-71** · One search per keyword (CONF-11) on the index
  `wk_cms_jobs_production_careers` (application `CSEKHVMS53`), 50 ads per page, at most
  `pages_max` pages; it stops after the last page announced by the site. Searches run as
  in SRC-05. An ad found by several keywords (same Algolia identifier) is kept once.
- **SRC-72** · Kept only: ads published in the last `publiee_depuis` days, and whose
  contract is neither an internship (`INTERNSHIP`) nor an apprenticeship
  (`APPRENTICESHIP`). An ad without a readable publication date is kept.
- **SRC-73** · From each result: company = the organisation's name; title = the ad's
  name; location = the office city, followed by « télétravail total », « télétravail
  partiel » or « télétravail ponctuel » (`remote` = `fulltime`, `partial`, `punctual`);
  link = `https://jobs.stationf.co/companies/<organisation slug>/jobs/<ad slug>`; date =
  the day of `published_at` (YYYY-MM-DD); salary, from the yearly bounds, written like
  France Travail's so that the salary floor applies: « Annuel de <min> Euros à <max>
  Euros », « Annuel jusqu'à <max> Euros », or « À partir de <min> Euros par an » (a lower
  bound alone never rejects an ad); provisional text = the profile (plain, SRC-02), preceded by
  « Expérience demandée : N ans. » when the site gives a minimum.
- **SRC-74** · The page of each **retained** ad is opened and read as in SRC-61; its text
  replaces the provisional one, preceded by the same experience sentence. A page without
  text blocks leaves the ad unchanged.

## Magnet by Hellowork

Career sites built on Magnet by Hellowork (formerly CVCatcher, for instance
`jobs.fivesgroup.com`). The page reads its ads from `api.magnet.work` with a short-lived
anonymous token: every visitor's browser gets one by sending the site's public key,
published in the page itself, and the current time. No account is involved.
`robots.txt` allows everything.

- **SRC-75** · The identifier is the career site host. The source reads
  `https://<host>/` and takes its public key (`"publicKey": "…"`); a page without one
  is a source error. It then asks `https://api.magnet.work/v2/security/login` for a
  token, sending the key and the current UTC time (ISO 8601), each in base64, as the
  page does; an answer without a token is a source error.
- **SRC-76** · With that token, the source reads every ad of the site from
  `/v2/job-offers` (no filter: the site lists all its ads with their text), 100 per
  page, at most 20 pages; it stops at an incomplete page or once the announced total
  (`total`) is reached.
- **SRC-77** · From each ad: title; location = city and country of its first place
  (« Yvetot, France »); text = its description (plain, SRC-02); date = the day of
  `publication_date`; link = `https://<host>/<language>/offer/<id>` (language of the ad,
  `fr` when missing). An ad without a title or an id is skipped (SRC-01).

## Talentsoft (Cegid)

Career sites built on Talentsoft (for instance `casa-cacib-recrute.talent-soft.com` for
Crédit Agricole CIB, or `carriere.dassault-aviation.com`). Each one publishes all its ads,
with their full text, in one public RSS feed.

- **SRC-80** · The identifier is the career site host. The source reads
  `https://<host>/handlers/offerRss.ashx?LCID=1036&top=1000` (the feed holds only 20
  ads without `top`). An unreadable feed gives no ad.
- **SRC-81** · From each item: title = the item's title without its reference prefix
  (`2026-110801 - Originateur H/F` → `Originateur H/F`); link = the item's link; text =
  its description (plain, SRC-02); date = the day of `pubDate` (YYYY-MM-DD); location =
  the item's third `category` (the first two are the job family and the contract), empty
  when there are fewer than three.

## Gestmax

Career sites built on Gestmax (for instance `groupe-beaumanoir.gestmax.fr`,
`mbda.gestmax.fr`). Their search lists are plain pages of 10 or 20 ads; their RSS feed
holds only the 20 newest ads.

- **SRC-82** · The identifier is the address of a search list
  (`groupe-beaumanoir.gestmax.fr/search/index/frontsearchtab_id/7`, the list of every
  ad). The source reads `<list>/page/1`, `/page/2`… at most 40 pages, and stops at the
  first page without ads or at the last page the list links to. The same ad (same link)
  is kept once.
- **SRC-83** · From each entry: title and link (`https://<host>/<number>/1/<slug>`); date
  « 20/11/2026 » → `2026-11-20`; location = the city followed by the country
  (« ROUFFIAC TOLOSAN, France »). An entry without a title is skipped (SRC-01).
- **SRC-99** · Some sites show their list as a table (MBDA, `mbda.gestmax.fr/search/index`):
  one row per ad, with a title, date, sector and location column. From each row: title
  and link as in SRC-83, without what follows `?` in the link (`?backlink=search`); date
  as in SRC-83; location = the location column as shown (« Bourges (18) »). Both layouts
  are looked for on every page.
- **SRC-84** · The page of each **retained** ad is opened (as in SRC-24): its content,
  from the first text block (the page's content area, or else its first text section)
  to the « Postuler » button (plain, SRC-02), becomes the ad text. A page without that
  content leaves the ad unchanged.

## Oracle Recruiting Cloud

Career sites of Oracle's recruiting tool (for instance Technip Energies,
`hcxg.fa.em2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1`). The page itself
queries a public search address of the same host.

- **SRC-85** · The identifier is the career page address as shown in the browser
  (`https://<host>/hcmUI/CandidateExperience/<language>/sites/<site>`, anything after the
  site ignored). An address without `/sites/<site>` is rejected.
- **SRC-86** · Each term of `[criteres] recherches` (CONF-11) is searched at
  `https://<host>/hcmRestApi/resources/latest/recruitingCEJobRequisitions`, 25 ads per
  page, at most 5 pages; a search stops when a page is incomplete or the announced total
  (`TotalJobsCount`) is reached. Searches run as in SRC-05. An ad found by several
  keywords (same `Id`) is kept once.
- **SRC-87** · From each result: title = `Title`, location = `PrimaryLocation`, date =
  `PostedDate`, no text (see SRC-88), link =
  `https://<host>/hcmUI/CandidateExperience/<language>/sites/<site>/job/<Id>`.
- **SRC-88** · The details of each **retained** ad are read (as in SRC-24) from
  `recruitingCEJobRequisitionDetails` on the same host: its description,
  responsibilities and qualifications (plain, SRC-02), one after the other, become the
  ad text. Unreadable details leave the ad without text.

## SAP SuccessFactors

Career sites built with SuccessFactors' site builder (for instance
`jobsearch.alstom.com`, `careers.idemia.com`). Their search page is allowed to robots;
their RSS feeds (`/services/`) are not.

- **SRC-90** · The identifier is the career site host. Each term of `[criteres]
  recherches` (CONF-11) is searched at `https://<host>/search/?q=<term>&startrow=<n>`,
  and, when `[criteres] pays` is set, once per country with
  `optionsFacetsDD_country=<CODE>` (upper case), as in SRC-35. 25 ads per page, at most 5
  pages; a search stops when a page has fewer than 25 ads or the announced total
  (« Results 1 – 25 of N ») is reached. Searches run as in SRC-05. An ad found by several
  searches (same link) is kept once.
- **SRC-91** · From each result row: title and link (`https://<host>/job/…`) from the
  title link, location from the location column ("City, FR, 92400"); the date is left
  empty, since its format depends on the site's language.
- **SRC-92** · The page of each **retained** ad is opened (as in SRC-24): its
  `jobdescription` block (plain, SRC-02) becomes the ad text. A page without that block
  leaves the ad unchanged.

- **SRC-143** · Some SuccessFactors sites show their results as tiles instead of a
  table (Servier, Bouygues Telecom): one `job-tile` per ad, its title link of class
  `jobTitle-link` (other classes and attributes around it), its location in the field
  `job-<id>-desktop-section-location-value` when there is one. Both layouts are looked
  for on every page; an ad shown twice (desktop and mobile copies) is kept once. The
  announced total of a tile page is the last number of its results label (« Affichage
  de 1 sur 30 parmi 95 offres » → 95). Tile pages may hold more or fewer than 25 ads: a
  search stops when a page holds fewer ads than the first one, or when the total is
  reached.
- **SRC-144** · Sites on SAP's newer career site (Worldline) show neither rows nor tiles:
  their search page only loads a script, `reactWidgetLoader`. When the first search page
  of a collection has no row nor tile and loads that script, the source reads the site's
  public search address instead, `https://<host>/services/recruiting/v1/jobs`, with a
  POST of `{"locale": "en_US", "pageNumber": <n>, "keywords": <term>, "sortBy": "",
  "location": "", "facetFilters": {}, "brand": "", "skills": [], "categoryId": 0,
  "alertId": "", "rcmCandidateId": ""}`, pages counted from 0, 10 ads per page, at most
  10 pages per term, stopping on an incomplete page or at `totalJobs`. The country filter
  of SRC-90 is not sent (the location filter `lieux` still applies). From each result's
  `response`: title = `unifiedStandardTitle`; location = its `jobLocationShort` entries
  joined with « ; »; date = `unifiedStandardStart` (« 10/14/26 » → `2026-10-14`); link =
  `https://<host>/<brandUrl>/job/<urlTitle>/<id>-<locale>/` (`default` when `brandUrl`
  is empty, the first of `supportedLocales`, else `en_US`); no text (their pages build
  it in the browser). A result without title or id is skipped (SRC-01).

## Phenom

Career sites built on Phenom (for instance `careers.bcg.com/global/en`). The page
queries a public search address of the same host, `/widgets`, which `robots.txt` allows.

- **SRC-94** · The identifier is the career site address with its country and language
  (`careers.bcg.com/global/en`): these two path segments give the search's `country`
  (`global`) and `lang` (`en_global`). An address without them is rejected.
- **SRC-95** · Each term of `[criteres] recherches` (CONF-11) is searched with a POST to
  `https://<host>/widgets` (`ddoKey` = `refineSearch`), 50 ads per page, at most 5 pages;
  a search stops when a page is incomplete or the announced total (`totalHits`) is
  reached. Searches run as in SRC-05. An ad found by several keywords (same `jobId`) is
  kept once. From each result: title, location (`location`, otherwise `city`), date (the
  day of `postedDate`), link = `https://<host>/<country>/<language>/job/<jobId>`.
- **SRC-96** · The page of each **retained** ad is opened and read as in SRC-51
  (`JobPosting` data: title, text, date). A page without that data leaves the ad
  unchanged.

## Avature

Career sites built on Avature (for instance `jobs.orano.group/fr_FR/jobs`). Their search page shows 6 ads at a time; their
RSS feed gives the first 20 ads of a search.

- **SRC-97** · The identifier is the career portal address (`<host>/<locale>/<portal>`).
  Each term of `[criteres] recherches` (CONF-11) is searched once through the feed
  `https://<host>/<locale>/<portal>/SearchJobs/feed/?search=<term>`, so at most 20 ads
  per term. Searches run as in SRC-05. An ad found by several keywords (same link) is
  kept once. From each item: title, link, date (the day of `pubDate`); no location nor
  text.
- **SRC-98** · The page of each **retained** ad is opened (as in SRC-24). Its fields
  (label, value) give the location, « City, Country » (fields `City` and `Country`), and
  the text: the values of 100 characters or more (plain, SRC-02), one after the other. A
  page without fields leaves the ad unchanged.

## SNCF

The SNCF group's career site, `emploi.sncf.com`, holds the ads of every company of the
group (SNCF Réseau, SNCF Voyageurs, Gares & Connexions, Hexafret…). Its page queries a
public search address, `emploi.sncf.com/internal-gw/search`, without any key; the
`?page=` of the page's own address is ignored by the site.

- **SRC-100** · The identifier is the number of a group company in the site's
  « company » filter (`6684` SNCF Réseau, `6685` SNCF Voyageurs). Every ad of that
  company is read, without search terms: the source sends
  `{"facets": {"company": ["<number>"]}, "currentPage": <n>, "loadOffers": true}`, `n`
  from 1, 20 ads per page, at most 40 pages; it stops at an incomplete page or once the
  announced total (`totalCount`) is reached. The same ad (same `id`) is kept once.
- **SRC-101** · From each offer: title; location as shown (« Lille, Nord (59) »);
  date = the day of `publicationDate`; link = `https://emploi.sncf.com/nos-offres/<id>`.
  An offer marked `inactive` is skipped.
- **SRC-102** · The page of each **retained** ad is opened (as in SRC-24): the
  `description` of its job posting (the page's structured data, plain SRC-02) becomes
  the ad text. A page without it leaves the ad unchanged.

## Taleez

Career sites built on Taleez (for instance `tehtris.taleez.com`,
`bertintechnologies.taleez.com`). The site is a JavaScript page that reads every listed
job from a public address, `https://<host>/api/careez`, without any key; each ad's page,
`taleez.com/apply/<slug>`, describes it with `JobPosting` data.

- **SRC-103** · The identifier is the career site host (`tehtris.taleez.com`). The
  source reads `https://<host>/api/careez` once, without search terms: each entry of its
  `jobs` list is an ad. An unreadable answer gives no ad. The same ad (same `slug`) is
  kept once.
- **SRC-104** · From each job: title = `label`; link =
  `https://taleez.com/apply/<slug>`; location = its city followed by its country code
  (« Bordeaux, FR »), empty when the job has no location; date = the day of
  `publishDate` (milliseconds since 1970). A job without a `label` or a `slug` is
  skipped (SRC-01).
- **SRC-105** · The page of each **retained** ad is opened and read as in SRC-51 (title,
  text, date); its `qualifications` (the profile sought), when present, follow the
  description in the text. A page without `JobPosting` data leaves the ad unchanged.

## WeRecruit

Career sites built on WeRecruit (`careers.werecruit.io/<language>/<company>`, for
instance `careers.werecruit.io/fr/glimps`, `careers.werecruit.io/en/unseenlabs`). The
home page holds the full list of the company's offers in its code (`window.allOffers`),
even though it shows only 6 of them at first; each offer's page describes it with
`JobPosting` data. Some sites answer in one language only, so the language segment is
part of the identifier.

- **SRC-106** · The identifier is the career site address with its language, as shown in
  the browser (`careers.werecruit.io/en/unseenlabs`). The source reads that page once,
  without search terms, and keeps each offer of its embedded list. A page without that
  list, or an unreadable one, gives no ad. The same ad (same `Id`) is kept once.
- **SRC-107** · From each offer: title = `TitleTranslated` (the first value of `Title`
  when empty); link = `Url`; location = `Address_City` followed by `Address_State`, the
  country code (« Cesson-Sévigné, FR »); date = the day of `PublicationStartDate`. An
  offer without a title or a link is skipped (SRC-01).
- **SRC-108** · The page of each **retained** ad is opened and read as in SRC-51 (title,
  text, date); its data block is found even when its type is written escaped
  (`application/ld&#x2B;json`). A page without `JobPosting` data leaves the ad unchanged.

## Cornerstone (Cornerstone OnDemand career sites)

Career sites hosted by Cornerstone (`hris-suez.csod.com`, `mxns.csod.com`): the page
`https://<host>/ux/ats/careersite/<site number>/home?c=<tenant>` is a JavaScript page.
Its code holds a short-lived access token and the address of the site's search service
(`csod.context`); the page uses them to ask for the offers, and the answer already holds
each offer's description.

- **SRC-111** · The identifier is the career page address as shown in the browser
  (`hris-suez.csod.com/ux/ats/careersite/10/home?c=hris-suez`). The source reads that
  page once per run and takes from its `csod.context` the token, the language number and
  the search service address (`endpoints.cloud`). A page without them, or an unreadable
  one, is a source error (SRC-03).
- **SRC-112** · One search per term `[criteres] recherches` (CONF-11, SRC-05) sent to
  `<search service>rec-job-search/external/jobs` with the token as bearer: 25 offers per
  page, pages read in order until an incomplete page, the announced total
  (`data.totalCount`) or 40 pages. The same offer (same `requisitionId`) is kept once.
- **SRC-113** · From each offer: title = `displayJobTitle`; location = the city and
  country code of its first location (« Le-Pecq, FR »); date = `postingEffectiveDate`
  (`14/09/2026` becomes `2026-09-14`); text = `externalDescription` (plain, SRC-02); link =
  `https://<host>/ux/ats/careersite/<site number>/home/requisition/<requisitionId>?c=<tenant>`.
  An offer without a title or a `requisitionId` is skipped (SRC-01). No detail page is
  opened.
- **SRC-114** · The token is used only for the requests of the run, in memory, and is
  never written to the database, the logs or the exchange files.

## Rippling

Career sites hosted by Rippling (`ats.rippling.com/<board>/jobs`, for instance
`ats.rippling.com/jus-mundi-careers/jobs`). The list page holds every offer in the data
its own code embeds (`__NEXT_DATA__`); each offer's page holds its description there too.

- **SRC-116** · The identifier is the board address (`ats.rippling.com/jus-mundi-careers/jobs`).
  The source reads that page once, without search terms, and keeps each offer of the list
  embedded in it (the entries having a `name` and a `url`). A page without that list, or an
  unreadable one, gives no ad. The same ad (same `url`) is kept once.
- **SRC-117** · From each offer: title = `name`; link = `url`; location = the `name` of its
  first location (« Paris, France »). An offer without a title or a link is skipped
  (SRC-01).
- **SRC-118** · The page of each **retained** ad is opened (as in SRC-24): the company and
  role descriptions of its `jobPost` (plain, SRC-02) become the ad text. A page without
  them leaves the ad unchanged.

## Talentry

Career sites built on Talentry (`fr.jobs.cerbahealthcare.com`; the SNCF group's site, which
has its own rules above, uses the same service). The site's page reads its offers from a
public search address of the same host, `https://<host>/api/search`, without any key.

- **SRC-119** · The identifier is the career site host (`fr.jobs.cerbahealthcare.com`).
  Every offer is read, without search terms: the source sends
  `{"facets": {}, "currentPage": <n>, "loadOffers": true}`, `n` from 1, 20 offers per
  page, at most 40 pages; it stops at an incomplete page or once the announced total
  (`jobs.totalCount`) is reached. The same offer (same `id`) is kept once.
- **SRC-120** · From each offer (`jobs.offers`): title; location as shown; date = the day
  of `publicationDate`; link = `https://<host>/our-offers/<id>`. An offer marked `inactive`
  is skipped, and an offer without a title or an `id` is skipped (SRC-01).
- **SRC-121** · The page of each **retained** ad is opened (as in SRC-24): the
  `description` of its job posting (the page's structured data, plain SRC-02) becomes the
  ad text. A page without it leaves the ad unchanged.
- **SRC-159** · Newer Talentry sites (`recrute.leroymerlin.fr`) answer
  `https://<host>/api/search` with HTTP 404 and serve the same answer at
  `https://<host>/internal-gw/search`. When the first page answers HTTP 404, the source asks
  that address instead, with the same body and rules (SRC-119, SRC-120), and the link of
  each offer is `https://<host>/jobs/<id>`; its page is read as in SRC-121.

## JOIN

Career pages hosted by JOIN (`join.com/companies/<company>`, for instance
`join.com/companies/lettria`). The page holds the offers of its current page in the data
its own code embeds (`__NEXT_DATA__`, `pageData.jobs`), 5 offers per page, `?page=<n>`
giving the others; each offer's page describes it with `JobPosting` data.

- **SRC-122** · The identifier is the company page (`join.com/companies/lettria`). The
  source reads `https://join.com/companies/<company>` then `?page=2`, `?page=3`… without
  search terms, until the page count announced by `pageData.jobs.pagination.pageCount`
  is reached or 40 pages are read. A page without that data, or an unreadable one, ends
  the reading. The same offer (same `idParam`) is kept once. A company without offers
  gives no ad.
- **SRC-123** · From each offer: title; location = its city name followed by its country
  name (« New Delhi, India »); date = the day of `createdAt`; link =
  `https://join.com/companies/<company>/<idParam>`. An offer without a title or an
  `idParam` is skipped (SRC-01).
- **SRC-124** · The page of each **retained** ad is opened and read as in SRC-51 (title,
  text, date). A page without `JobPosting` data leaves the ad unchanged.

## Eightfold

Career sites built on Eightfold (for instance DSM-Firmenich,
`jobs.dsm-firmenich.com/careers?domain=dsm.com`). The page queries a public search
address of the same host, `/api/pcsx`, which `robots.txt` allows; every request needs the
site's `domain`, shown in the page's own address.

- **SRC-125** · The identifier is the career page address as shown in the browser, with
  its `domain` (`https://jobs.dsm-firmenich.com/careers?domain=dsm.com`); only the host
  and the `domain` are used. An address without `domain` is rejected.
- **SRC-126** · Each term of `[criteres] recherches` (CONF-11) is searched at
  `https://<host>/api/pcsx/search?domain=<domain>&query=<term>&start=<n>`, 10 ads per
  page (the site's size, which cannot be changed), at most 10 pages; a search stops when
  a page is incomplete or the announced total (`count`) is reached. Searches run as in
  SRC-05. An ad found by several keywords (same `id`) is kept once. From each position:
  title = `name`; location = its first `locations` entry (« Princeton (NJ), United
  States »); date = the day of `postedTs` (seconds since 1970); link =
  `https://<host>/careers/job/<id>`; no text (see SRC-127). A position without a name or
  an `id` is skipped (SRC-01).
- **SRC-127** · The details of each **retained** ad are read (as in SRC-24) from
  `https://<host>/api/pcsx/position_details?position_id=<id>&domain=<domain>`: its
  `jobDescription` (plain, SRC-02) becomes the ad text. Unreadable details leave the ad
  without text.

- **SRC-138** · Some Eightfold sites have not opened `/api/pcsx` (Forvia,
  `jobs.faurecia.com/careers?domain=faurecia.com`): it answers HTTP 403 « PCSX is not
  enabled ». When the first search page of a collection gets that answer, the source uses
  the site's older public search address for the whole collection instead:
  `https://<host>/api/apply/v2/jobs?domain=<domain>&query=<term>&start=<n>&num=10`, with
  the same pages, limits and stops as SRC-126 (total = `count`). Any other error is a
  source error as usual (SRC-03).
- **SRC-139** · From each position of that older address: title = `name`; location =
  `location`, otherwise its first `locations` entry; date = the day of `t_create`
  (seconds since 1970); link = `canonicalPositionUrl`, otherwise
  `https://<host>/careers/job/<id>`; text = its `job_description` (plain, SRC-02) when
  the search gives it. The text of a **retained** ad still without one is read from
  `https://<host>/api/apply/v2/jobs/<id>?domain=<domain>` (`job_description`); an
  unreadable answer leaves the ad without text.

## Jibe (iCIMS career sites)

Career sites built on Jibe (for instance Schneider Electric, `careers.se.com`). The page
queries a public search address of the same host, `/api/jobs`, which returns each ad
with its full text.

- **SRC-140** · The identifier is the career site host (`careers.se.com`; an address is
  reduced to its host).
- **SRC-141** · Each term of `[criteres] recherches` (CONF-11) is searched at
  `https://<host>/api/jobs?keywords=<term>&page=<n>&limit=100`, pages counted from 1, at
  most 5 pages; a search stops when a page has fewer than 100 ads or the announced total
  (`totalCount`) is reached. Searches run as in SRC-05. An ad found by several keywords
  (same `slug`) is kept once.
- **SRC-142** · From each job's `data`: title = `title`; location = `full_location`,
  otherwise « city, country »; date = the day of `posted_date`; text = `description`
  (plain, SRC-02); link = `https://<host>/jobs/<slug>`. A job without a title or a
  `slug` is skipped (SRC-01). No page is opened afterwards: the search gives the text.

## Groupe BPCE

The group's career site, `recrutement.bpce.fr` (Natixis, Banque Populaire, Caisse
d'Epargne…). Its page queries a public search address of the same host.

- **SRC-145** · The identifier is the site host (`recrutement.bpce.fr`). Each term of
  `[criteres] recherches` (CONF-11) is searched with a POST to
  `https://<host>/app/wp-json/bpce/v1/search/jobs` of `{"lang": "fr", "keyword": <term>,
  "from": <offset>, "size": 50}`, at most 5 pages per term; a search stops when a page is
  incomplete or the announced total (`data.total`) is reached. Searches run as in SRC-05.
  An ad found by several keywords (same `post_id`) is kept once.
- **SRC-146** · From each of `data.items`: title; location = `localisation`; link =
  `https://<host><link.url>?id=<post_id>` (the page ignores the `id`, which SRC-147 needs).
  An item without title, link or `post_id` is skipped (SRC-01).
- **SRC-147** · The details of each **retained** ad are read from
  `https://<host>/app/wp-json/bpce/v1/posts/?lang=fr&_uid=job-<post_id>`: text =
  `content.main.text` (plain, SRC-02); date = `content.microdatas.datePosted`. Unreadable
  details leave the ad unchanged.

## RTE

The career site of RTE, `www.rte-france.com/carrieres/recrutement`. Its page asks a
public address of the same host for the whole list.

- **SRC-148** · The identifier is the site host (`www.rte-france.com`). The source sends
  a POST to `https://<host>/espace-carriere/filter` of `{"page": <n>, "ieg": false,
  "length": 100, "sort": "date"}`, pages counted from 1, at most 5 pages, stopping on an
  incomplete page or at `offres.count`. No keyword: the list is short (about a hundred
  ads).
- **SRC-149** · From each of `offres.items` that has a `url` (the others are promotional
  tiles): title; link = `url`; location = « `departement`, `region` »; date = the day of
  `date` (seconds since 1970).
- **SRC-150** · The page of each **retained** ad is opened and read as in SRC-51
  (`JobPosting` data: title, text, date).

## La Banque Postale

The bank's own career pages, `www.labanquepostale.com/candidats/offres-d-emploi/`, a
list of a few hundred ads, four per page.

- **SRC-151** · The identifier is the site host (`www.labanquepostale.com`). The source
  reads `https://<host>/candidats/offres-d-emploi/nos-offres-d-emploi.html`, then
  `…/nos-offres-d-emploi.p-<n>.html` for n = 2, 3…, at most 100 pages, and stops at the
  first page without an ad. No keyword.
- **SRC-152** · Each ad is a block `m-jobOffer__push`: title = its `h3`; location = the
  first `span` of its `m-jobOffer__push__infos`; link = its address containing `.job-`.
  A block without title or link is skipped (SRC-01); the same link is kept once.
- **SRC-153** · The page of each **retained** ad is opened (as in SRC-24): its blocks
  `o-jobOffer-details__content` (plain, SRC-02), one after the other, become the ad
  text. A page without them leaves the ad unchanged.

## SFR

The career site of SFR (Altice France), `recrutement.sfr.com`, a list of 20 ads per
page.

- **SRC-154** · The identifier is the site host (`recrutement.sfr.com`). The source reads
  `https://<host>/offer/page/<n>` for n = 1, 2…, at most 60 pages, and stops at the first
  page without an ad or whose ads were all seen already. No keyword: the site's search
  keeps its state in a session.
- **SRC-155** · Each ad is a table cell `th` (the page writes no `tr` around its cells):
  title = the `h4` of its link `/offer/view/<id>`;
  link = `https://<host>/offer/view/<id>`; date = « Date de publication » (« 08/12/2026 »
  → `2026-12-08`); location = « Département / ville » as shown (« Isère / ECHIROLLES »).
  A cell without title is skipped (SRC-01).
- **SRC-156** · The page of each **retained** ad is opened (as in SRC-24): its `main`
  block (plain, SRC-02) becomes the ad text. A page without it leaves the ad unchanged.

## LVMH

The group's job offers, `www.lvmh.com/fr/nous-rejoindre/nos-offres` (every Maison). The
page queries a public search address of the same host.

- **SRC-157** · The identifier is the site host (`www.lvmh.com`). Each term of
  `[criteres] recherches` (CONF-11) is searched with a POST to `https://<host>/api/search`
  of `{"queries": [{"indexName": "PRD-fr-fr-timestamp-desc", "params": {"filters":
  "category:job", "hitsPerPage": 50, "page": <n>, "query": <term>}}]}`, pages counted from
  0, at most 5 pages, stopping at the announced number of pages (`nbPages`). Searches run
  as in SRC-05. An ad found by several keywords (same `objectID`) is kept once.
- **SRC-158** · From each of `results[0].hits`: title = `name`; location = « `city`, `country` »; date = the day
  of `publicationTimestamp` (seconds since 1970); link =
  `https://<host>/fr/nous-rejoindre/nos-offres/<objectID>`; text = `description`,
  `jobResponsabilities` and `profile` (plain, SRC-02), one after the other. A hit without
  name or `objectID` is skipped (SRC-01). No page is opened afterwards.

## Carrefour

The group's job offers, `recrute.carrefour.fr/offres/`. The page's search widget asks a
search address hosted on AWS, `3jkxsjmlvj.execute-api.eu-west-1.amazonaws.com/prod/offres`,
with an access key written in the widget's own code, which every visitor's browser sends.
User agreed to the engine using that key (10/12/2026).

- **SRC-160** · The identifier is the site host (`recrute.carrefour.fr`). Each term of
  `[criteres] recherches` (CONF-11) is searched with a POST to that address of
  `{"mots_cles": <term>, "taille": 100, "debut": <offset>}`, header `x-api-key` = the
  widget's key, at most 5 pages per term; a search stops when a page is incomplete or the
  announced `total` is reached. Searches run as in SRC-05. An ad found by several
  keywords (same link) is kept once.
- **SRC-161** · From each of `results` open to outside candidates (`is_extern` true; the
  others are internal moves): title = `display_title`; link = `slugified_url`, otherwise
  `https://<host>/offres/<slug>`; location = « `nom_ville`, `nom_dep` »; date = the day of
  `post_date_extern`; text = `competences_html`, otherwise `competences` (plain, SRC-02).
  A result without title or `slug` is skipped (SRC-01). No page is opened afterwards.

## SLB

The group's job offers, `careers.slb.com/job-listing`, a Coveo search. The site hands
every visitor an anonymous search token from a public address of the same host. User
agreed to the engine using it (10/12/2026). The index holds no ad text, and the ad pages
show none either: SLB ads have a title, a place and a date only.

- **SRC-162** · The identifier is the site host (`careers.slb.com`). The source reads the
  token from `https://<host>/coveo/rest/token` (`token`) and the Coveo organization from
  the token's payload (`organization`); without them the source fails with a source
  error. Each term of `[criteres] recherches` (CONF-11) is searched with a POST to
  `https://platform.cloud.coveo.com/rest/search/v2?organizationId=<organization>`
  (header `Authorization: Bearer <token>`) of `q` = the term, `searchHub` =
  `CoveoJobsHub`, `numberOfResults` = 100, `firstResult` = the offset and `cq` limiting
  the search to the job source (`@source==$"ATS_Jobs_Source - Prod"`), at most 5 pages per
  term, stopping on an incomplete page or at `totalCount`. Searches run as in SRC-05. The same link is kept once.
- **SRC-163** · From each of `results`: title; link = `clickUri` up to its first space
  (the index appends « 1 »); location = « `raw.city`, first of `raw.country` », the city
  left out when it is « Multi-Location »; date = the day of `raw.jobposteddate`
  (milliseconds since 1970). A result without title or link is skipped (SRC-01). No page
  is opened afterwards.

## Getro (job boards of venture capital portfolios)

Many venture capital firms publish the ads of all their portfolio companies on one board
hosted by Getro (for instance `talent.daphni.com`, `portfoliojobs.partechpartners.com`,
`careers.speedinvest.com`). The board's page reads them from a public search address,
`api.getro.com`, that needs no account; the board's `robots.txt` allows everything, with
a crawl delay of one second. One source reads every board listed in `config.toml`.

- **SRC-128** · Active only if turned on (CAT-15: User's choice, otherwise
  `[getro] actif = true`). The boards are the hosts of `[getro] tableaux`. For each board
  the source reads `https://<host>/jobs` and takes the board's collection number from the
  page data (`network.id` in `__NEXT_DATA__`). A board whose page cannot be read or has no
  number is skipped with a warning; the other boards are still read. No board readable:
  source error.
- **SRC-129** · On each board, one search per keyword (CONF-11): a POST to
  `https://api.getro.com/api/v2/collections/<number>/search/jobs` (header
  `Accept: application/json`) with `query`, `page` (from 0), `hitsPerPage` = 20 (the
  site's maximum) and, when `[criteres] pays` holds known countries, the filter
  `{"searchable_locations": [<country names>]}` (`fr` France, `gb` United Kingdom, `be`
  Belgium, `de` Germany, `es` Spain, `it` Italy, `nl` Netherlands, `ch` Switzerland,
  `lu` Luxembourg, `ie` Ireland, `pt` Portugal, `us` United States; other codes are
  ignored; none known: no filter). At most `pages_max` pages; a search stops at an
  incomplete page or once the announced total (`count`) is reached. Searches run as in
  SRC-05. An ad found several times (same `id`, on any board) is kept once.
- **SRC-130** · Kept only: ads created in the last `publiee_depuis` days (`created_at`,
  seconds since 1970) whose `seniority` is not `internship`. An ad without a readable
  date is kept.
- **SRC-131** · From each ad: company = the organisation's `name`; title; location = its
  `locations` joined with « , », followed by « télétravail total » (`work_mode` =
  `remote`) or « télétravail partiel » (`hybrid`); link = its `url` (the company's own
  ad), otherwise the board page `https://<host>/companies/<organisation slug>/jobs/<ad
  slug>`; date = the day of `created_at` (UTC); salary, when the period is `year` and
  the currency `EUR`, from the bounds in cents, written as in SRC-73; no text (see
  SRC-132); source = `getro`. An ad without a title or an `id` is skipped (SRC-01).
- **SRC-132** · The text of each **retained** ad is read from its board page
  `https://<host>/companies/<organisation slug>/jobs/<ad slug>`: the job's `description`
  in the page data (`initialState.jobs.currentJob`, plain, SRC-02). A page without it
  leaves the ad without text. The source waits one second before each page of a board
  (crawl delay).

Consider boards (for instance `careers.serena.vc`, XAnge) are not read: their search
address requires an anti-forgery token, so their portfolio companies are followed one
by one instead (CAT-20).
