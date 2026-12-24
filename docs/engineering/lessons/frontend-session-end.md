---
id: L-frontend-session-end
area: frontend
applies_to: ["src/**"]
source: "TEE-58 checkpoint 5 G3 · 25 December 2026"
---

**Rule:** One answer that says the session ended counts for everything on screen, whoever asked:
`endSession` hides it at once, open dialogs included, and stops the reads under way. Only a read that
succeeds afterwards brings it back. What shows contacts looks at `mayNotSee` or `Refused`, never only
at whether there is data. The Agenda, Mensagens and their older dialogs don't yet: they follow in
TEE-34 (test case 13).

**Why:** A booking form learned that the session was over while the list behind it kept showing
everyone until its own next read. A late answer from before then showed them again.
