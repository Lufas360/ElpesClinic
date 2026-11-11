---
id: L-calendar-shared-event-identity
area: calendar
applies_to: ["backend/apps/scheduling/**"]
source: "PR #60 · maintainer review · 11 November 2026"
---

**Rule:** Ownership does not make a shared Google calendar/event a different physical event. Apply private-link exclusion consistently to inventory and import, and serialize competing imports across clinic and personal ownership before checking for an existing link.

**Why:** Independent owner locks and connection-specific uniqueness allowed simultaneous imports of one event to create two appointments, while a less restrictive inventory disclosed a colleague's private appointment.
