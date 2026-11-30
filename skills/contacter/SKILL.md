---
name: contacter
description: Draft and send messages to the people User wants to contact for his job search (headhunters, managers, employees), from the Contacts view of the tracking page, on LinkedIn or as Gmail drafts. Use when User asks to write to or contact people, send LinkedIn invitations or messages, draft follow-ups, or find contacts for a company ("rédige les messages pour mes contacts", "envoie les invitations validées", "trouve des contacts chez Harmattan", "relance les contacts").
---

# Contacting people

User contacts people directly besides applying. This skill finds them on demand, drafts
the invitation note, the message and the follow-up, and sends what User validated.
Rules: [`specs/networking.md`](../../specs/networking.md), NET-01 to NET-41 (cited below).

Talk to User in their language (French, usually).

## 1. Where the contacts are

The **only** source is the database of the tracking page, the claude.ai artifact titled
"Application tracker" (its slug is in `specs/tracking-page.md`; otherwise find it with
`list_artifacts`). Collection `contacts`, one document per person (NET-01, NET-02);
applications in `candidatures`; the LinkedIn pause in document `reglages/linkedin`.
Use `db_list` / `db_get` to read and `db_write` with the version just read to write.
Engine B knows nothing of contacts (NET-04).

Start every run by reading `reglages/linkedin`: if `pause_jusqu_au` is in the future,
**nothing is sent on LinkedIn**, even if User asks; say until when. E-mail drafts are
still allowed (NET-33).

## 2. What User may ask

- **Find contacts** for a company or an application (now, instead of waiting for the
  Emploi 6 task): section 3.
- **Write the drafts** of the contacts in To contact (`a_contacter`) without a validated
  draft: section 4.
- **Send** what is ready: section 5.
- **Follow up**: contacts the page shows "Follow-up due" or "Connected — message to
  send" (PAGE-86): section 5 with the `relance` or `message` text.

## 3. Finding people (NET-10 to NET-13)

- **Web search only** (WebSearch / WebFetch): profiles indexed by search engines
  (`"Head of AI" "<company>" site:linkedin.com/in`), team pages, talks, articles, GitHub.
  Never LinkedIn's own search, never browse lists of profiles, never open a profile to
  find people.
- At most 3 people per company: likely manager of the role, a senior member of the AI or
  data team, the tech recruiter. Never someone already in `contacts` (same identifier or
  same `linkedin`).
- Each person needs a `source` you actually read and an `angle` taken from it. Only
  professional, public facts (NET-03); an e-mail only when published as professional,
  never guessed.
- Write each one as a new document `contacts/<organisation>--<name>` (each part: lowercase,
  no accents, every run of other characters → `-`, trimmed; 150 characters at most), with
  `statut` `propose`, `moteur` `A`, `candidatures` (NET-40), a first `historique` line
  `YYYY-MM-DD · proposé (<why>)`, `date_ajout` and `date_maj` today. Never overwrite an
  existing document. User then sorts them in the page.

## 4. Drafting (NET-20 to NET-22)

User's facts: the work folder (the one holding `latex/`, `Candidatures/` and `moteur/`;
for the original user `~/Téléchargements/Recherche emploi/`): the most recent CV, the
LaTeX blocks, `latex/commun/infos-candidature.md` and its rules. If the folder is not
connected, ask for it with `device_request_folder_access`. For a linked application,
also read its `texte_offre`, `resume` and `cv_ref`.

For each contact in To contact without `brouillon_valide_le`, in the person's language
(French by default, English for an English-speaking profile or company):

- `note_invitation` — **only when `note_demandee` is true** (User ticks it in the page;
  never choose or count the notes yourself): at most 200 characters, one reason to
  connect, no CV, no request.
- `message` — 600 to 1,000 characters: who User is in one sentence; why this person
  (the `angle`); one clear ask (a 15-minute call, advice, the right person to talk to,
  or the role of the linked application); "CV en pièce jointe". For an e-mail
  (`canal` `email`), the first line is `Objet : …`.
- `relance` — two sentences, polite, no pressure.

Never: a salary or a salary expectation; criticism of the current employer; a shared
contact, a previous exchange or a fact absent from the sources and from `historique`;
words like "Claude" or "IA générative au quotidien" about User's tools (the rules of
`infos-candidature.md` apply).

Write the three fields with `db_write` `update` (only those fields and `date_maj`), then
tell User the drafts are in the page, to edit and **validate** there ("Valider les
brouillons", PAGE-84). Do not send anything in the same run unless User asks after
validating.

## 5. Sending (NET-30 to NET-36)

**What can be sent**

- To contact (`a_contacter`) with `brouillon_valide_le` set, and the text unchanged
  since: the invitation (LinkedIn) or the message (e-mail, or LinkedIn when the person is
  already in User's network).
- Invited (`invite`) with `date_connexion` set: the validated `message`.
- Messaged (`contacte`) with a follow-up due and a validated `relance`.

A draft edited after validation (`brouillon_valide_le` empty) is not sent: ask User to
validate it in the page.

**Limits** (NET-31), counted from the dates of **all** documents of `contacts`:
at most 15 invitations a day (`date_invitation` = today), 60 over the last 7 days,
20 LinkedIn messages a day (`date_message` and `date_relance` = today, `canal`
`linkedin`). Cut the batch at the limit; the rest waits for the next day.

**Batch recap, then User's yes**: list each person, channel, "avec note" or "sans note",
and the exact text. Send only after User says yes in the conversation; the text sent is
the validated text, unchanged.

**LinkedIn, in the browser** (User's preferred one; read its skill first):

- Open only the address stored in `linkedin`. If it is empty, stop for that contact and
  say so: never search LinkedIn to find the profile.
- Invitation: "Se connecter" / "Connect" (it may be under "Plus" / "More"). With
  `note_demandee` and a note: "Ajouter une note", paste `note_invitation`, send.
  Otherwise "Envoyer sans note". If LinkedIn says the note allowance is used up, send
  nothing for that contact and tell User (they chose the note).
- Message: "Message" on the profile, paste the text, attach the CV (NET-34: `cv_ref` of
  the linked application, otherwise the most recent general CV), send. Never attach a
  file to an invitation.
- Wait a few seconds between actions and between people. Click nothing else: no like,
  no follow, no endorsement, no "people also viewed", no other profile (NET-32).
- **Any warning** — restriction notice, "unusual activity", CAPTCHA, sign-in page,
  "weekly invitation limit": stop at once, send nothing more, and write
  `reglages/linkedin` with `pause_jusqu_au` = now + 7 days (ISO) and `message` = the
  text read (`db_write` `set` on `reglages/linkedin`). Tell User; do not retry (NET-33).

**E-mail** (NET-35): never send. Create a Gmail draft (to `email`, subject from the first
line of `message`, the CV attached when the connector allows it, otherwise say which file
to attach) and tell User to send it. The page or Emploi 5 marks it Messaged afterwards.

**After each send** (NET-36): `db_write` `update` with the version just read:
- invitation: `statut` `invite`, `date_invitation` today, `avec_note`;
- message: `statut` `contacte`, `date_message` today;
- follow-up: `date_relance` today;
- always `date_maj` today and one line appended to `historique`
  (`YYYY-MM-DD · invitation avec note` / `invitation sans note` / `message envoyé` /
  `relancé`).

Never change an application from here (NET-41).

## 6. Report

At the end: what was sent (person, channel), what waits (limit reached, pause, draft to
validate, profile missing) and what failed, with the reason.
