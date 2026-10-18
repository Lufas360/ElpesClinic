# Google Calendar connection

The Agenda uses the Django scheduling API and the CalendarProvider interface (ADR 0001). Development defaults to `INTEGRATIONS=fake`; the UI must label that mode as a demonstration. Production refuses fake providers.

For live activation, the clinic administrator supplies a clinic-owned Google Cloud OAuth client and an offline grant for the calendars the clinic authorizes. Enable the Calendar API and request only `https://www.googleapis.com/auth/calendar.events` (or `calendar.events.owned` when every selected calendar is owned by that account). No contacts, Gmail, Drive or account-wide calendar-management scope is required.

Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `GOOGLE_REFRESH_TOKEN` in the server secret store, together with `INTEGRATIONS=live`. Never put their values in source, screenshots, issues, browser forms or frontend environment variables. The adapter refreshes access tokens server-side. The current setup uses an administrator-provisioned OAuth grant; an in-app OAuth account-selection flow is not implemented.

Configure the authorized calendar IDs and display labels through Django's Calendar model. Record the clinic account owner, calendar owner and approved staff elsewhere in the clinic's private operational documentation; do not invent or commit personal account details. Seeded `dev-...@example.invalid` calendars are fictional and cannot be used live. Run `POST /api/v1/calendars/sync` as signed-in staff to verify access, then use the Agenda. `CONFIGURED` means credentials exist, not that Google has accepted them; successful synchronization supplies the confirmation timestamp. Missing/revoked access returns a safe error code and the UI asks for administrator action. Reauthorization replaces the server-side refresh grant.

Reads paginate and preserve Lisbon timezone handling, including all-day events. Incremental sync recovers from HTTP 410 with a full read, including deletions. Only dashboard appointments persist; other events are read-only. Inserts derive the Google event ID from the booking UUID; updates/deletes use `If-Match`. Ambiguous writes reconcile before another side effect. Google RSVP never sets attendance.

Verification uses fictional HTTP responses and the fake provider; no clinic credentials or real calendars were available or used. Real consent/revocation and network behavior require an administrator-owned test calendar before rollout.

Primary references: [offline OAuth and refresh](https://developers.google.com/identity/protocols/oauth2/web-server), [event IDs](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert), [conditional writes](https://developers.google.com/workspace/calendar/api/guides/version-resources), [incremental synchronization](https://developers.google.com/workspace/calendar/api/guides/sync).
