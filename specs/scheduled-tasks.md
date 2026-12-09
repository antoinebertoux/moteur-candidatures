# Engine A: scheduled tasks in Claude

Claude scheduled tasks search the web for job ads and write directly to the page's
database. Their full prompt is in each task's settings, with an anonymised template in
[`taches/`](../taches/README.md); these rules state the contract.
Checked by hand.

## Tasks

| Task | When | Role |
| --- | --- | --- |
| Emploi 2 – Grands groupes et administration | Tuesday 19:44 | public sector and large companies |
| Emploi 4 – Start-ups offres publiées | Monday 19:53 | start-ups and scale-ups |
| Emploi 3 – Relances candidatures | Friday 19:38 | replies received and follow-ups |
| Emploi 5 – Boîte mail | Wednesday and Sunday 19:44 | sorts the emails received |
| Emploi 6 – Contacts | Thursday 19:41 | finds people to contact ([networking.md](networking.md)) |

## Job search (Emploi 2 and 4)

- **TACHE-01** · Before searching, the task reads the whole database. It never proposes
  an ad already present (same link, or same company and same title), nor an ad from a
  rejected company, unless the role is clearly better, which the summary points out.
- **TACHE-02** · Ads published less than 3 weeks ago, still open, checked on the original
  ad (never an aggregator).
- **TACHE-03** · Sources. Emploi 2: Choisir le service public, the organisations' own
  sites, beta.gouv, large companies' career sites, Welcome to the Jungle, LinkedIn alerts
  received in Gmail. Emploi 4: Welcome to the Jungle, career pages on ATSs,
  Licorne Society, Cyberjobs, LinkedIn alerts, and a light look at LinkedIn Jobs in the
  PC's browser when reachable (no clicking around, no applying, no messages).
- **TACHE-04** · Calibration: keep senior applied-AI or GenAI roles, lead, head, technical
  project manager, architect, AI expert in a government service; reject consulting firms
  and IT services companies, research or pure ML, junior roles, more than 5 years of
  required experience, displayed salary above €250k, group-level executive roles, 100 %
  on-site, internships. Floor €65k gross (€70k ideally) for the private sector, none for
  French public administration; it is never written to the database. Better 3 excellent
  proposals than 10 average ones, or none.
- **TACHE-07** · Calibration from refusals: the task reads `motif_refus` and `motif_detail`
  of `refusee` documents (except `doublon`) and avoids proposing ads that would be refused
  for the same reason.
- **TACHE-05** · Each ad is written as a new document `candidatures/<identifier ID-02>`
  with `moteur` = `A`, `statut` = `a_traiter`, a score from 0 to 100, a 3–5 sentence
  summary and `lettre_demandee`, and `site_entreprise` / `linkedin_entreprise` when the
  task found them on official pages (left out otherwise, never guessed), and `texte_offre`:
  the full text of the ad as read on the original page (at most 20,000 characters,
  copied, not summarised), so that it stays readable if the ad is taken down. **An existing
  document is never changed nor deleted.**
- **TACHE-06** · The summary starts with "Attention : déjà N candidatures récentes."
  when the organisation has already received, within 6 months, 3 or more applications
  (large company, ministry, scale-up) or 2 or more (start-up).

## Follow-ups (Emploi 3)

- **TACHE-10** · For each Postulée application waiting or followed up, the task looks in
  Gmail for a reply from the company since the sent date. Reply found → `suite` =
  interview (`entretien` for a first interview, `entretien_technique` for a later step,
  as TACHE-15), rejection or offer (a mere acknowledgement changes nothing) and a dated line
  appended to the notes.
- **TACHE-11** · No reply after 10 days: a short follow-up draft is prepared (Gmail draft
  if an address is known) and appended to the notes. Nothing is ever sent; User sets
  the follow-up to "Relancée" himself.
- **TACHE-12** · Already followed up and no news for 14 days: flagged as a candidate for
  dropping, without a new follow-up.
- **TACHE-13** · The task only changes `suite`, `notes` (appending only, never erasing)
  and `date_maj`; it never changes the status, and never creates or deletes a document.

## Mailbox (Emploi 5)

- **TACHE-14** · Twice a week the task reads the emails received in the last 5 days
  (job alerts other than Welcome to the Jungle's, newsletters and User's own emails
  excepted) and matches them with the applications in the database.
- **TACHE-15** · A matching email updates the application: acknowledgement → notes only;
  rejection → `suite` = refus, with the reason given by the company (never guessed);
  first interview or call (recruiter, HR) → `suite` = entretien; a later step
  (interview with the manager or the team, technical test, case study, or any invitation
  while `suite` is already entretien) → `suite` = entretien_technique; offer → `suite` = offre; request for
  information → notes only. Each case appends one dated line to the notes, never twice.
- **TACHE-16** · A direct approach by a recruiter or a company for a fitting role is
  added as a new To review ad (`source` = "approche par e-mail"); replies about
  applications absent from the database are only reported.
- **TACHE-17** · The task never sends, answers, drafts, deletes or archives an email,
  never accepts an interview slot and never creates a calendar event. It does not prepare
  follow-ups (Emploi 3) nor read the other job alerts (LinkedIn, Indeed, APEC: Emploi 2
  and 4).
- **TACHE-18** · The task also reads the Welcome to the Jungle emails listing ads received
  in the last 5 days (sender on `welcometothejungle.com`): job alerts and new ads of the
  companies User follows. Each ad they list is handled like an
  ad found by Emploi 4: not proposed again if already in the database (TACHE-01), checked
  on its Welcome to the Jungle page (TACHE-02), kept only if it passes the calibration
  (TACHE-04, TACHE-07), and written as in TACHE-05 with `source` = "alerte WTTJ". The ad
  page is only read: no applying, no following the company, no change to the alerts.

## Contacts (Emploi 6)

- **TACHE-30** · Once a week the task reads `candidatures` and `contacts`, and looks for
  people (NET-10 to NET-13) for, in this order: applications with a
  `contacts_demandes_le` more recent than their last linked contact (PAGE-89); then
  start-ups and scale-ups in To prepare, To validate, To send, or Applied less than 30
  days ago, that have no contact yet; then headhunters (NET-12). At most 15 new contacts
  per run.
- **TACHE-31** · Each person is written as a new document `contacts/<identifier
  NET-01>` with `moteur` = `A`, `statut` = `propose`, `priorite` = `normale` (`haute`
  for the likely manager of a role in To send or Applied), `type`, `role`,
  `organisation`, `source`, `angle`, `linkedin` and `email` only when read on a source,
  `candidatures` (NET-40), and a first `historique` line. **An existing contact is never
  changed nor deleted**, and the task never writes to `candidatures`.
- **TACHE-32** · The task never opens LinkedIn, never drafts nor sends a message, and
  never reads Gmail.

## Mailbox and contacts (Emploi 5)

- **TACHE-40** · Emploi 5 also matches LinkedIn notification e-mails and e-mails
  exchanged with a contact's address against `contacts` (same name and organisation, or
  same profile or address): invitation accepted → `date_connexion` (status unchanged,
  PAGE-86 then says "Message to send"); a LinkedIn message or e-mail from the person →
  `en_discussion` with `date_reponse`; an e-mail User sent to the person → `contacte`
  with `date_message`, if the contact was To contact. Each case appends one dated line
  to `historique`, never twice.
- **TACHE-41** · A headhunter or employee who contacts User first about a role, and is
  not in `contacts`, is added in In discussion with `entrant` = true and `moteur` = `A`;
  when it is about a fitting role, TACHE-16 also adds the role as an ad. Emploi 5 never
  answers, never changes a draft and never closes a contact.

## Common

- **TACHE-20** · If the database is unavailable, the task says so on the first line and,
  for job ads, gives them as JSON importable with the "Import" button.
- **TACHE-21** · Each task sends User a short report (number of additions or checks,
  one line per item); approval happens in the page.
