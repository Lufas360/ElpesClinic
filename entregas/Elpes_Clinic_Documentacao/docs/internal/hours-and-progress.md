# Hours, budget and progress

As of 22 October 2026 (week 6 of ~19). Sources: Linear comments, minutes 1–5, git history of every branch, GitHub PRs, and the PM's Claude/Codex session logs. Update weekly (see [How to update](#how-to-update)).

## Summary

The team has used about **128 h of its 900 h budget (14%)**, but only **20.5 h** of that is logged in Linear. About 26% of the schedule has passed (17 Sep 2026 to end of Jan 2027), so spending is below pace, and most of the gap is hours nobody has logged rather than hours left over.

- **Logging is the main gap.** 20.5 h are logged as comments on 8 Linear issues. Isaque, António and Yel have logged nothing.
- **Classes and meetings: 72 h**, counted from the attendance in minutes 1–5 (lab class 2 h, weekly meeting 1 h). None of it is logged in Linear.
- **About 35 h of work is visible but unlogged**: Gonçalo's 18-branch agenda stack, David's agenda branches, Yel's first messaging stacks (in Java) and Luís's Claude/Codex sessions.
- **Linear is behind the code.** TEE-8, 17, 18 and 19 were merged on 14 Oct but are still In Progress. The agenda issues TEE-11 to TEE-16 sit in Backlog although branches for them exist.
- **Phase 1 is blocked.** ACC-01 (Meta/Google accounts) and OPS-01 (hosting) are still Todo, and WhatsApp/Instagram go-live and staging depend on them.
- **Left: about 772 h**, or about 77 h per person on an even split.

## Hours per person

The budget is the SoW's ~900 h (§3.1), split evenly at 90 h each (§5.4, R1). Pace today is 26% of 90 h = **23.4 h per person**.

```
█ logged in Linear   ▓ classes and meetings   ▒ seen but not logged (estimate)   ░ left

Team      900 h  █▓▓▒░░░░░░░░░░░░░░░░░░░░░░░░░░  127.7 h used · 772.3 h left   (1 char = 30 h)

Person     90 h                                   used · left                   (1 char = 3 h)
Luís       PM    ▓▓▓▒▒▒▒░░░░░░░░░░░░░░░░░░░░░░░   20.2 h · 69.8 h
Daniel     Dev   ███▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░   18.5 h · 71.5 h
David      Test  █▓▓▒▒░░░░░░░░░░░░░░░░░░░░░░░░░   15.9 h · 74.1 h
Gonçalo    Test  █▓▓▒▒░░░░░░░░░░░░░░░░░░░░░░░░░   15.4 h · 74.6 h
Ashira     PMA   █▓▓▓▒░░░░░░░░░░░░░░░░░░░░░░░░░   14.2 h · 75.8 h
António    DPO   ▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░   10.0 h · 80.0 h
Gladys     BM    ▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░    9.5 h · 80.5 h
João       Dev   █▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░    9.5 h · 80.5 h
Yel        Dev   ▓▒▒░░░░░░░░░░░░░░░░░░░░░░░░░░░    9.5 h · 80.5 h
Isaque     QA    ▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░░    5.0 h · 85.0 h
                 |        |         |         |
                 0       30 h      60 h      90 h
```

| Person | Role | Logged (h) | Classes and meetings (h) | Seen, not logged (h) | Used (h) | Left of 90 h |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Luís | PM | 1 | 9 | 10.2 | 20.2 | 69.8 |
| Daniel | Dev | 9.5 | 9 | 0 | 18.5 | 71.5 |
| David | Tester | 2 | 6 | 7.9 | 15.9 | 74.1 |
| Gonçalo | Tester | 2 | 6 | 7.4 | 15.4 | 74.6 |
| Ashira | PMA | 4 | 9 | 1.2 | 14.2 | 75.8 |
| António | DPO | 0 | 9 | 1.0 | 10.0 | 80.0 |
| Gladys | BM | 0.5 | 9 | 0 | 9.5 | 80.5 |
| João | Dev | 1.5 | 8 | 0 | 9.5 | 80.5 |
| Yel | Dev | 0 | 2 | 7.5 | 9.5 | 80.5 |
| Isaque | QA lead | 0 | 5 | 0 | 5.0 | 85.0 |
| **Team** | | **20.5** | **72** | **35.2** | **127.7** | **772.3** |

Where each number comes from, and what to ask each person to log:

| Person | Logged in Linear | Seen but not logged | Ask them to log |
| --- | --- | --- | --- |
| Luís | TEE-5: 1 h | 17 Claude/Codex sessions (~10 h), client meeting 23 Sep, review and merge of PRs #35–#58 on 14 Oct, SoW review | PM time per week, TEE-43 and messaging rebuild |
| Daniel | TEE-43: 8 h, TEE-49: 1.5 h | PR #15 says 2 h (probably part of the 8 h) | TEE-61 estimation (started 22 Oct) |
| David | TEE-44: 2 h | 9 commits on 4 agenda branches (9–18 Oct), "Backend 2.0/3.0" | Hours on TEE-56 |
| Gonçalo | TEE-41: 2 h | 19 commits, 18 stacked agenda branches (10–19 Oct), plans posted on TEE-12 and TEE-56 | Hours on TEE-12, TEE-13, TEE-56 |
| Ashira | TEE-47: 3 h, TEE-45: 0.5 h, TEE-46: 0.5 h | Minutes 4 and 5 (TEE-59, TEE-60) | Minutes 4 and 5, weekly minutes |
| António | none | RGPD technical document, PR #36 | TEE-48 |
| Gladys | TEE-42: 0.5 h | RGPD files commit | TEE-42 remainder, client contact work |
| João | TEE-40: 1.5 h | 5,877-line app shell (PR #17), squashed so time can't be estimated | TEE-40 real total, TEE-58 |
| Yel | none | 13 commits, 15 Java PRs #18–#32 (later closed), Meta app (TEE-50) | TEE-8, 17, 18, 19, 50 |
| Isaque | none | nothing found; TEE-39 still Todo | TEE-39 status, attendance |

Classes and meetings, from the minutes:

| Date | Type | Hours | Present |
| --- | --- | ---: | --- |
| 8 Oct | Lab class | 2 | Ashira, António, Gladys, Daniel, David, Gonçalo, João, Luís |
| 1 Oct | Lab class | 2 | Ashira, António, Daniel, Gladys, João, Luís |
| 30 Sep | Weekly meeting | 1 | Ashira, António, Daniel, Gladys, Isaque, Luís |
| 24 Sep | Lab class | 2 | everyone except Yel |
| 17 Sep | Lab class | 2 | everyone |

The 15 Oct and 22 Oct classes, and any meeting after 8 Oct, have no minutes and are not counted.

## Linear progress

Linear shows **14 of 61 issues Done**, 13 in progress or review and 34 not started. Most of what's done is Week 1 setup: docs, minutes, the backend skeleton and the app shell. No issue has an estimate.

| Milestone (SoW phase) | Done | In progress | Not started |
| --- | ---: | --- | --- |
| Week 1 — Foundations | 10 | 2 (TEE-47 SoW, TEE-50 Meta app) | 3 (TEE-2, TEE-3, TEE-39) |
| Decisions & access (Phase 1) | 1 | 1 (TEE-4) | 6 |
| Foundation & intake (Phase 2) | 1 | 3 (TEE-7, 8, 29) | 4 |
| Calendar & channels (Phase 3) | 0 | 3 (TEE-17, 18, 19) | 4 |
| Connected workflow (Phase 4) | 0 | 0 | 13 |
| Pilot (Phase 5) | 0 | 0 | 4 |
| No milestone (epics, minutes, estimation) | 2 | 4 (TEE-56, 57, 58, 61) | 0 |

How far each in-progress area really is in the code:

| Area | Owner in Linear | Real state in code | Gap |
| --- | --- | --- | --- |
| AGENDA (TEE-56, children TEE-11 to 16) | David | Not merged. Gonçalo has 12 stacked checkpoints (views, details, Google adapter, persisted booking, reschedule/cancel, attendance) and David has backend branches. No PRs opened. | Children still Backlog; needs PRs and review |
| MENSAGENS (TEE-57; TEE-17, 18, 19) | Yel | Backend merged 14 Oct: signed webhooks, inbox reads, replies within the 24 h window (PRs #55–#58, rebuilt in Django from Yel's Java draft). No inbox screen yet; live Meta client not built. | Linear still In Progress; blocked on ACC-01 for live Meta |
| JORNADA (TEE-58; TEE-8, 9, 10) | João | Channel identity to contact linking merged (TEE-8, PR #55). Journey board and follow-up tasks not started; no Contactos or Jornada screen. | Board is a Phase 2 deliverable for the intermediate presentation |
| SEC-01 sign-in (TEE-7) | nobody | Only Django sessions and a `/me` endpoint. No login screen or roles. | No owner |
| WEB-03 lead intake (TEE-29) | nobody | Backend endpoint built as the reference feature (PR #52). Landing page TEE-28 not started. | No owner |
| DES-01 UI contract (TEE-4) | nobody | Design contract and static preview merged on 24 Sep (PRs #3, #4). Waiting for client approval. | No owner |

Risk for the intermediate presentation (early Nov): Phase 2 promises contacts, WhatsApp and the journey board on synthetic data. WhatsApp exists only as a backend and the board hasn't been started.

## Unmerged branches

**54 remote branches are not on main.** They make up 5 stacks, and only one of them is live work that needs review: Gonçalo's agenda stack. It has no PR yet.

| Stack | Author | Last commit | Branches | Size (vs main) | PR | State | Suggested action |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Agenda: `calendar-view` → `tee-12/2–4` → `tee-13/1–2` → `tee-56/1–12` | Gonçalo | 19 Oct | 18, plus uppercase `TEE-56/…` duplicates of the 12 `tee-56` branches | top branch: 70 files, +6,155 / −377 | none | 12 agenda checkpoints with specs (TEE-12, TEE-13, TEE-56). Absorbs David's `ef25e55` in checkpoint 9 | Publish as a draft PR stack, log hours, move TEE-11 to 16 forward, delete the uppercase duplicates |
| `TEE-56/backend-doctor-appointment`, `TEE-56/doctor-appointment(-backend)` | David (+1 Gonçalo) | 18 Oct | 3 | +2,173 / −76 | none | "Backend 2.0/3.0" agenda API; already pulled into Gonçalo's stack | Confirm it's absorbed, then delete |
| `CAL-04`, `CAL-05`, `TEE-56_AGENDA`, `TEE-56/CAL-01` | David | 9 Oct | 4 | 1 file each, +70 to +114 | none | Early single-file prototypes | Delete once confirmed superseded |
| Messaging in Java: `tee-8/1–3`, `tee-17/1–5`, `tee-18/1–3`, `tee-19/1–2` | Yel | 11 Oct | 13 | top branch: 93 files, +8,672 | #18–#32, closed | Rebuilt in Django as PRs #55–#58 | Delete; keep the hours as Yel's work |
| `tee-40/2-dashboard-repair`, `tee-5/2–4` | Luís | 9 Oct | 4 | — | #30 closed; #9–#11 merged | Leftovers after merge | Delete |

## Unregistered work and Linear fixes

The biggest unregistered items are classes nobody minuted and work done on someone else's issue.

**Work with no hours or no issue behind it**

- **Lab classes on 15 Oct and 22 Oct have no minutes.** At 2 h each for 10 people, that's up to 40 h missing from the count above.
- **Luís rebuilt TEE-43 (17 PRs, #37–#53) and the messaging backend (#55–#58) on 14 Oct.** These are Daniel's and Yel's issues, and none of Luís's time on them is logged.
- **Gonçalo built most of David's AGENDA epic** (TEE-56), but isn't assigned to it or any of its children.
- **Discovery and design work from 23–24 Sep** (client meeting, PRs #1–#6, design preview) is only partly covered by TEE-4, which has no owner.
- **Tooling and CI** (TEE-5, TEE-6): skills, hooks and PR gates. TEE-6 is Done with no hours.
- **The team Meta test account** has no issue. It belongs under TEE-50 or ACC-01.

**Linear updates to make**

- [ ] TEE-8: Done (merged in PR #55).
- [ ] TEE-17, 18, 19: backend merged in PRs #56–#58. Close them and open follow-ups for the inbox screen and the live Meta client, or keep them open with that scope written down.
- [ ] TEE-11 to TEE-16: move to In Progress and assign them to match the agenda branches (Gonçalo / David).
- [ ] TEE-39 (Isaque, Todo): the data model was delivered in TEE-43 (`data-model.md`, `onda-model.json`). Close it or give Isaque a QA task instead.
- [ ] TEE-7, TEE-29, TEE-4: in progress with no owner. Assign them.
- [ ] TEE-47 SoW: mark Done once it's approved.
- [ ] TEE-50 Meta app (In Review): no evidence is linked. Attach it or move it back.
- [ ] TEE-2, TEE-3 (Gladys, Todo): Phase 1 blockers for hosting and Meta/Google access.
- [ ] Isaque is an assignee but not a member of the Linear workspace. Re-send the invite.
- [ ] The ELP team only has Linear's 4 onboarding placeholder issues. Archive them.
- [ ] Add estimates to open issues once TEE-61 produces them, so estimated and actual hours can be compared.

## Method and gaps

- **Budget:** 900 h from the SoW, split evenly. If roles get different allowances, change the 90 h column.
- **Logged:** every comment on all 61 TEE issues and every PR description and comment, read on 22 Oct. Daniel's 2 h in PR #15 is treated as part of his 8 h on TEE-43.
- **Classes and meetings:** attendance in minutes 1–5. A lab class counts as 2 h (SoW §3.1). A weekly meeting counts as 1 h (minutes 2).
- **Seen, not logged:** a lower bound. For teammates, it's the span of each group of commits (gaps under 3 h) plus 1 h each. For Luís, it's the time he was active in his Claude and Codex sessions on this repo. Merged PRs were squashed, so commits undercount the work, and João's time can't be estimated at all.
- **Not included:** the team WhatsApp group (reading it was blocked by a permission rule), the 15 and 22 Oct classes, time spent in Word or Google Docs, and teammates' own AI sessions.

## How to update

1. Each person logs hours as a comment on the Linear issue (`Tempo: 2h`), every week.
2. The PMA adds every class and meeting to the attendance table above, with its minutes.
3. Once a week, update the per-person table and redraw the bars (1 char = 3 h per person, 30 h for the team).
