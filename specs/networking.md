# Networking: contacting people

Besides applying, User contacts people directly: headhunters, future managers and
employees of the target companies, mostly on LinkedIn. This part of the tool finds those
people, drafts the messages, sends them with User's approval and follows the replies.

It lives entirely on the Claude side: the page's database (collection `contacts`), the
tracking page (PAGE-80 to PAGE-92), one scheduled task and the mailbox task
(TACHE-30 to TACHE-41), and the skill `contacter`. Engine B is not involved in this
first version. Every rule here guides Claude or a browser, so none can be checked by a
test.

```text
 Emploi 6 (weekly) / skill on demand ── web search, never LinkedIn search ──▶ Proposed
 User sorts in the page ──▶ To contact ── skill drafts ──▶ User edits and validates
 skill sends (batch recap, User says yes) ──▶ Invited / Messaged
 Emploi 5 reads LinkedIn notification e-mails ──▶ Connected / Replied
```

## Why this shape

LinkedIn forbids automated use and restricts accounts that behave like robots. A free
account can add a personal note to only about 5 invitations a month, and sends about
100 to 200 invitations a week; searching profiles is capped every month. So LinkedIn is
opened **only to act** (send one invitation or one message to a known profile), never
to search or to check: people are found with web search, replies are read in Gmail.

## Contact documents

- **NET-01** · One document per person in the collection `contacts` of the page's
  database, identifier `<organisation>--<name>`, each part normalised as ID-01, the
  organisation being the company for an employee and the firm for a headhunter
  ("Harmattan AI", "Jeanne Dupont" → `harmattan-ai--jeanne-dupont`). *(untested:
  shared with the page, which computes it)*
- **NET-02** · Fields: `nom`, `role`, `organisation`, `entreprise_cible` (for a
  headhunter: the company of the role, if any), `type` (`headhunter`, `manager`,
  `equipe`, `rh`, `autre`), `linkedin` (profile address
  `https://www.linkedin.com/in/<slug>/`), `email` (only a professional address
  published by the person or the organisation, never guessed), `source` (address of the
  page where the person was found), `angle` (one sentence: why this person and what to
  start the conversation with), `priorite` (`haute`, `normale`), `candidatures` (list of
  application identifiers, ID-02), `canal` (`linkedin`, `email`), `entrant` (true when
  the person contacted User first), `moteur` (`A`, `manuel`), `statut`, `issue`,
  `note_demandee` (true when User wants a note on the invitation, PAGE-84),
  `note_invitation`, `message`, `relance`, `brouillon_valide_le`, `historique` (dated
  lines, appended only), `date_ajout`, `date_invitation`, `avec_note` (true when the
  invitation carried a note), `date_connexion`, `date_message`, `date_relance`,
  `date_reponse`, `date_maj`. *(untested: data contract)*
- **NET-03** · Only professional, public facts are stored: name, role, organisation,
  public profile, professional address, the public page that gave the angle. Never a
  private address, a phone number, family or health details, nor anything read in a
  private group. *(untested: behaviour of Claude)*
- **NET-04** · Contacts are third parties' data: they stay in the page's database. They
  are never written to the repository, to engine B, or to the `taches/` templates
  (INV-02). *(untested: behaviour of Claude)*

## Statuses

- **NET-05** · Statuses (`statut`) and the step shown *(untested: data contract)*:

  | `statut` | Step | Meaning |
  | --- | --- | --- |
  | `propose` | Proposed | found by Claude, waiting for User's choice |
  | `a_contacter` | To contact | kept by User; drafts to write, then to validate |
  | `invite` | Invited | invitation sent, not accepted yet |
  | `contacte` | Messaged | message or e-mail sent, waiting for a reply |
  | `en_discussion` | In discussion | the person replied |
  | `clos` | Closed | finished, with an `issue` |

  `issue`: `appel` (call or meeting held), `candidature` (led to an application or a
  referral), `pas_interesse`, `sans_reponse`, `ecarte` (User did not keep the
  proposal).
- **NET-06** · Transitions: Proposed → To contact or Closed (`ecarte`); To contact →
  Invited (LinkedIn invitation) or Messaged (e-mail, or a message to someone already in
  User's network); Invited → Messaged once the invitation is accepted and the message
  sent; Messaged → In discussion when a reply comes; any step → Closed. An accepted
  invitation without a message yet stays Invited with `date_connexion` set, shown
  "Connected — message to send". *(untested: data contract)*

## Finding people

- **NET-10** · People are found with **web search only** (profiles indexed by search
  engines, e.g. `"Head of AI" "<company>" site:linkedin.com/in`, company team pages,
  conference talks, articles, GitHub). Claude never uses LinkedIn's own search, never
  browses lists of profiles and never opens a profile to find people.
  *(untested: behaviour of Claude)*
- **NET-11** · For a company, at most 3 proposals, in this order: the likely manager of
  the role (head of AI / data, CTO for a small start-up), a senior member of the AI or
  data team, the recruiter in charge of tech roles. A person already in `contacts`
  (same identifier or same `linkedin`) is never proposed again. *(untested: behaviour of
  Claude)*
- **NET-12** · Headhunters: independent recruiters and firms that place senior AI, data
  or tech leaders in France (and Brussels or London, see the locations of CONF-13), at
  most 5 new proposals a week; generalist agencies and IT services companies hiring for
  themselves are not proposed. *(untested: behaviour of Claude)*
- **NET-13** · Every proposal has a `source` that Claude actually read, and an `angle`
  taken from it. A role, an article or a shared interest that cannot be read on a source
  is never written. *(untested: behaviour of Claude)*

## Drafting

- **NET-20** · For a contact in To contact without a validated draft, Claude writes, in
  the language of the person (French by default, English for an English-speaking
  profile or company) *(untested: behaviour of Claude)*:
  - `note_invitation`: at most 200 characters, only when User asked for a note
    (`note_demandee`, PAGE-84); otherwise empty, the invitation goes without a note.
    User picks the few contacts that deserve a note himself: Claude never chooses, and
    never counts LinkedIn's monthly note allowance;
  - `message`: the message after acceptance (or the e-mail, with a subject on its first
    line), 600 to 1,000 characters: who User is in one sentence, why this person (the
    `angle`), what User asks (a 15-minute call, advice, the right person to talk to, or
    the role behind a linked application), the CV mentioned as attached;
  - `relance`: a two-sentence follow-up.
- **NET-21** · Facts about User come from the CV, the LaTeX blocks and
  `latex/commun/infos-candidature.md`, with the same limits as the applications. A
  draft never states a salary, never criticises the current employer, never claims a
  shared contact or a previous exchange that is not in `historique`. *(untested:
  behaviour of Claude)*
- **NET-22** · User edits the drafts in the page and validates them
  (`brouillon_valide_le`, PAGE-84). A draft changed after validation needs a new
  validation. *(untested: behaviour of Claude)*

## Sending

- **NET-30** · Only contacts in To contact with a validated draft, or Invited and
  connected (NET-06), or Messaged with a follow-up due (PAGE-86), are sent. Before
  sending, Claude shows the batch (person, channel, note yes / no, text) and sends only
  after User says yes in the conversation. The text sent is the validated text,
  unchanged. *(untested: behaviour of Claude)*
- **NET-31** · Volume limits against LinkedIn restrictions, counted from the dates in
  `contacts` (all contacts, whoever sent them): at most **15** invitations a day, **60**
  over a rolling week, **20** LinkedIn messages a day. A batch that would exceed a limit
  is cut, and the rest waits for the next day.
  *(untested: behaviour of Claude)*
- **NET-32** · In the browser, Claude opens only the profile address stored in
  `linkedin` and the messaging window of that person, waits a few seconds between
  actions and between people, and never clicks anything else (no likes, no follows, no
  endorsements, no "people also viewed"). *(untested: behaviour of Claude)*
- **NET-33** · LinkedIn warning, restriction notice, CAPTCHA, sign-in page or limit
  message: Claude stops at once, sends nothing more, and writes in the page's
  `reglages` document `linkedin` the field `pause_jusqu_au` (now + 7 days) with the
  message read. While a pause runs, Claude sends nothing on LinkedIn, even when asked,
  and says until when. E-mails can still be drafted. *(untested: behaviour of Claude)*
- **NET-34** · The CV attached to a message is the `cv_ref` of the linked application
  when there is one, otherwise the most recent general CV of the work folder. A file is
  attached to messages only, never to an invitation. *(untested: behaviour of Claude)*
- **NET-35** · E-mails are never sent by Claude: they are created as Gmail drafts, and
  User sends them himself; the contact moves to Messaged when User marks it
  (PAGE-85) or when Emploi 5 sees the sent e-mail (TACHE-40). *(untested: behaviour of
  Claude)*
- **NET-36** · After each send: `statut`, the matching date, `avec_note`, `date_maj`,
  and one dated line in `historique` ("2026-12-03 · invitation sans note"). Claude ends
  with what was sent, what waits (limits, pause) and what failed, with the reason.
  *(untested: behaviour of Claude)*

## Links with applications

- **NET-40** · A contact found for an application lists it in `candidatures`; a contact
  found for a company is linked to every application of that company (same
  organisation or `entreprise_cible`, normalised as ID-01). *(untested: behaviour of
  Claude)*
- **NET-41** · A contact never changes an application: its status, follow-up and notes
  stay with the application tasks (TACHE-13). *(untested: behaviour of Claude)*
