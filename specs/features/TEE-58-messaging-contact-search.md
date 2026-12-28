# TEE-58 Contact lookup for messaging integration

Linear: https://linear.app/elpesclinic/issue/TEE-58
Status: scoped implementation approved by the user on 3 December 2026.

## References

- RF-04; existing `ContactListView`, `ContactSearchSerializer` and `ContactSummarySerializer`.
- User-approved boundary: implement only missing contracts necessary for messaging integration.
- ADR 0001 and `docs/engineering/data-model.md`: encrypted contact details and blind indexes.

## Acceptance criteria

- Signed-in staff can use existing `GET /api/v1/contacts?q=...` with normal pagination.
- A blank query lists eligible contacts. Name search is case-insensitive substring matching,
  with literal SQL wildcard characters, not fuzzy ranking or a new search endpoint.
- Full phone/email queries additionally match canonical exact blind indexes. Phone/email
  substrings are not searched in encrypted values. Return stable name/UUID ordering.
- Exclude merged and anonymized records in every search. Exclude archived records by default;
  preserve the selector's existing internal `include_archived` flag without adding an API option.
- Return the existing summary only, never citizen-card/address/index fields. Reuse authentication.
- No schema changes, contact editing, duplicate resolution or non-messaging frontend changes.

## Test cases

| Given | When | Then |
| --- | --- | --- |
| Eligible and unavailable contacts | Staff list/search | Only eligible rows, deterministic order |
| Archived, merged and anonymized records | Internal archived flag enabled | Only archived eligible rows restored |
| A fictional contact name | Query contains different case or surrounding spaces | Name matches |
| Canonical phone/email details | Full formatted query | Exact match through blind index |
| Unmatched or SQL-like input | Search submitted | No expanded results or injection |
| Two eligible names | Page size is one | Existing count/next/results pagination |
| Sensitive detail fields | Search result returned | Existing summary excludes those fields |
| Signed-out user | List requested | 401 |

## Checkpoints

1. `tee-58/1-messaging-contact-search`: existing selector and API regression coverage (logic).
   Parent: `tee-57/8-classification-appointment-access` in the applied local stack.

## Scope and next integration

This checkpoint enables contact lookup only. The messaging contact-picker UI, follow-up services
and notification orchestration remain separate checkpoints. Existing project drafts are preserved.
