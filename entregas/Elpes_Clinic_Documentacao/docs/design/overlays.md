# Allowed dialogs and panels

Parent contract: [design.md](../../design.md).

The user approved the preview's modal styling. Use the following shared patterns for new features. Feature-specific contents do not justify a new overlay style. Add a new pattern to this document through design review before implementing it.

! gcloud compute ssh copy-lab-core --zone asia-northeast1-b --tunnel-through-iap --project sumcap-options --quiet --command "$(cat/private/tmp/claude-501/-Users-luishenriques-options-app/0a37c5f8-8690-4632-9c4c-d945a224d115/scratchpad/skips.sh)"

## Visual primitives

### Centered form / detail dialog

Use the preview's native `dialog` shell: white/teal gradient surface, fine accent border, subtle corner ticks, labeled heading and explicit close button. Standard width is 520px with a maximum of viewport width minus 32px. Maximum height is viewport height minus 60px, with scrollable content. Backdrop is `#153b3b55` with 3px blur.

Keep form labels above fields. Use two columns only for genuinely paired fields such as date/time. Put Cancel and the primary action at the bottom. Preserve the existing button shapes. Avoid a separate decorative hero inside a dialog.

For the future extended booking form shown in the screenshot, allow a wide variant up to 760px with form on the left and contact/guest summary on the right. Use the same shell, typography and footer. Collapse into one reading column on narrow screens. This variant is documented, not yet implemented.

### Mobile bottom sheet

Below 768px or on coarse-pointer devices, the same dialog becomes a full-width bottom sheet with a maximum height of viewport minus 48px. Include a short handle, explicit close control, scrollable contents and safe-area padding. A handle must not be the only way to dismiss. Drag-to-dismiss is optional and is not implemented in the current preview.

### Appointment detail panel

Use this for inspecting or updating an appointment while keeping the calendar visible. Desktop width is 350px, reduced to 300px on smaller desktops; it sits beside the calendar. On small screens it overlays the right side, at most 360px wide, with its own vertical scrolling and close action. It is a complementary panel, not a second modal or an independent window.

Keep time and contact first, then operational fields and the state selector. Reuse the shared contact modal from its contact action. Close the modal back to this panel rather than losing the calendar context.

## Allowed purposes

| Purpose                                   | Pattern                                             | Required contents and behavior                                                                                                                   | Preview                                                             |
| ----------------------------------------- | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------- |
| Create appointment                        | Standard dialog; wide variant only when needed      | Contact, service/title, date, time, timezone; staff/calendar when configured. Save must show validation and failures.                            | Basic form implemented; demo date/time and name only, with service. |
| Edit / reschedule appointment             | Same booking form                                   | Existing values, changes, explicit save and conflict handling; no duplicate booking on retry.                                                    | Not implemented.                                                    |
| Inspect appointment / set attendance      | Detail panel                                        | Appointment context, state and related contact. Production distinguishes provider update from local attendance.                                  | Implemented in memory.                                              |
| Create contact / opportunity              | Standard dialog                                     | Minimum name/interest plus approved contact and source fields. Never silently merge by name or shared phone.                                     | Minimal demo form implemented.                                      |
| Inspect contact / change stage            | Standard dialog                                     | Name, interest, source, stage and explicit save. Production stage changes apply to a selected opportunity.                                       | Implemented in memory.                                              |
| Confirm cancellation / destructive action | Compact shared dialog                               | Name the exact action and affected record; Cancel as safe exit, explicit destructive verb. No generic “Are you sure?” as the entire explanation. | Not implemented.                                                    |
| Create follow-up / assignment             | Standard dialog                                     | Responsible staff, next action and date, tied to the relevant record.                                                                            | Not implemented.                                                    |
| Connect / reconnect channel or calendar   | Standard dialog                                     | Provider, scope and connected/disconnected/error state. Secure OAuth handoff; no raw tokens in forms or descriptions.                            | Not implemented.                                                    |
| Landing-page enquiry                      | Same form language; inline preferred on public page | Approved fields and consent/privacy copy, validation and honest success/failure feedback.                                                        | Demo dialog implemented.                                            |

## Interaction rules

- Render at most one modal at a time. Replace its content or return to a parent context instead of nesting dialogs.
- Give every dialog an accessible name. Set sensible initial focus, trap focus, support Escape when safe, and restore focus after closing.
- Close/backdrop dismissal may dismiss pristine detail views and forms. Before production, dirty forms must preserve changes or ask for discard confirmation using the same shell. The current demo permits discard.
- Keep keyboard access to filters, date controls, status selectors and stage changes. Do not make dragging mandatory.
- Announce successful changes briefly. Show validation and actionable errors inline; do not use a success toast for an unconfirmed provider write.
- Prevent repeat submission while pending. Ambiguous provider responses need reconciliation, not blind retries.
- Do not introduce browser `alert`, `confirm`, nested modals, full-screen promotional overlays, or a different rounded/glass modal system.
- Do not put real patient information in screenshots, automated test fixtures, telemetry or public design examples.

The preview currently allows local status changes without updating Google Calendar or journey stages. Production confirmation, cancellation, attendance and reminder behavior must follow DEC-01, DEC-02 and CAL-06; visual similarity to the supplied screenshots does not resolve those decisions.
