# TEE-8: Contact records and channel identities

Linear: https://linear.app/sumcap/issue/TEE-8 · Owner: unassigned · Status: approved

## References

- UI: `frontend-preview/#contactos`, `frontend-preview/#mensagens`,
  [design.md](../../design.md), and [components](../../docs/design/components.md).
- Behavior: CRM-01 in [linear-tasks.md](../../docs/internal/linear-tasks.md) and the
  [messaging integration plan](../../docs/integrations/messaging-plan.md).
- Dependencies: SEC-01 for permissions and DES-01 for production UI behavior.

## Acceptance criteria

- [ ] Store the minimum contact profile: internal ID, display name, source, and timestamps.
- [ ] Keep a person separate from their opportunities and interests.
- [ ] Represent each external participant as a namespaced channel identity.
- [ ] Expose `unlinked`, `linked`, and `needs_review` identity states.
- [ ] Never merge contacts automatically because a name, phone number, or other address matches.
- [ ] Allow an authorized link, unlink, or relink without moving or deleting conversation history.
- [ ] Reject conflicting concurrent links and keep an audit record of accepted changes.
- [ ] Keep email as contact data or a future identity type; do not implement an email inbox.

## Domain boundary

### Contact

The canonical person record contains `id`, `displayName`, `source`, `createdAt`, and `updatedAt`.
Optional profile fields can be added by the project database contract, but provider payloads do not
overwrite approved contact data automatically.

### Opportunity

An opportunity owns an `interest` and references one contact. A contact can therefore have more than
one interest without duplicating the person.

### Channel identity

A channel identity contains `id`, `provider`, `channel`, `connectionId`,
`externalParticipantId`, optional provider display data, optional `contactId`, `linkState`, and
timestamps. Its uniqueness boundary is:

```text
(provider, channel, connectionId, externalParticipantId)
```

All external IDs are opaque strings. Equal values in different provider, channel, connection, or
clinic-asset namespaces are unrelated.

The state invariant is:

| State | Contact reference |
| --- | --- |
| `unlinked` | absent |
| `linked` | present and explicitly approved |
| `needs_review` | absent until an authorized decision |

The state belongs to the channel identity, not to the contact itself.

## Test cases

| # | Given | When | Then | Checkpoint |
| --- | --- | --- | --- | --- |
| 1 | Valid minimum contact input | A contact is created | It receives an internal ID and UTC timestamps | 1 |
| 2 | One contact with two interests | Two opportunities are created | Both reference one person and remain separate records | 1 |
| 3 | Two people share a display name or address | Both are created | Neither contact is merged automatically | 1 |
| 4 | Equal external IDs in different connections | Identities are created | Both identities exist without collision | 1 |
| 5 | The same namespaced external identity already exists | It is created again | The duplicate is rejected deterministically | 1 |
| 6 | A new external participant | Its identity is stored | It is `unlinked` and has no contact reference | 2 |
| 7 | No, one, or multiple suggested contacts | Candidates are evaluated | State remains `unlinked`, becomes explicitly `linked`, or becomes `needs_review` as applicable; no candidate causes an automatic merge | 2 |
| 8 | An unlinked or review identity and an authorized contact choice | Staff links it | It becomes `linked` and existing conversation references remain unchanged | 2 |
| 9 | A linked identity | Authorized staff unlinks it | It becomes `unlinked` without deleting history | 2 |
| 10 | Two staff members edit the same link version | The second write arrives | It returns a conflict and preserves the accepted link | 2 |
| 11 | Signed-out, revoked, or insufficient staff | A link mutation is requested | Access is denied without revealing contact or conversation existence | 3 |
| 12 | An accepted link mutation | The operation completes | The audit record contains actor ID, identity ID, prior/new state, UTC time, and no message body | 3 |

## Checkpoints

1. `tee-8/1-contact-identity-model` — contact, opportunity, identity contracts and namespace
   invariants (logic)
2. `tee-8/2-identity-linking` — explicit link states, concurrency, and history preservation (logic)
3. `tee-8/3-linking-authorization` — staff permission checks and audit records (logic)

## Out of scope and open questions

- No contact-management UI is added by these logic checkpoints.
- No messaging provider, webhook, conversation, or message persistence is implemented here.
- No email inbox, automatic contact merge, patient record, billing, AI, or Newsoft integration.
- This checkpoint may add framework-neutral Java domain classes. HTTP integration and persistence
  adapters wait for the backend/database foundation from TEE-43.
- Checkpoint 3 waits for the staff authorization contract from SEC-01.
- Any later UI waits for the approved DES-01 production states.
