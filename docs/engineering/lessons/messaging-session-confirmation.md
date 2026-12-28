---
id: L-messaging-session-confirmation
area: messaging
applies_to: ["src/messaging/**", "src/api/**"]
source: "TEE-25 checkpoint33 G3 · 14 December 2026"
---

**Rule:** A cached profile is not current-session confirmation for personal work.
Revalidate before exposing a prior user's attention cache, hide it during failed
or unresolved session checks, and key data by the confirmed staff ID. Test route
re-entry with populated caches followed by session expiry or staff change.

**Why:** The shell's five-minute profile cache allowed prior-session attention to
paint before a fresh authenticated read, and could cache a new user's result
under the old staff ID.

Paused offline checks are unresolved. React's next render is too late to stop
independent focus/invalidation requests: coordinate refresh through completed
session confirmations and enforce the confirmation inside the query function,
before the request and before accepting its response. Cover actual focus events
and offline mounts in addition to directly invalidating the session query.
