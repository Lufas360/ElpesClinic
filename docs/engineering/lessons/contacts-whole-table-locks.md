---
id: L-contacts-whole-table-locks
area: contacts
applies_to: ["backend/apps/**"]
source: "TEE-58 checkpoint 4 G3 · 24 December 2026"
---

**Rule:** A merge locks the whole tables of Google connections and calendars, in that order. A
transaction that adds an Appointment must lock the user's own connection before any calendar, even
if they have none, and needs a test in which a merge starts halfway.

**Why:** PostgreSQL opens every table that a new row can refer to, also when the column is empty.
An import that held its calendar then waited for the connections, which the merge had, while the
merge waited for the calendar, and one of the two ended in a 500.
