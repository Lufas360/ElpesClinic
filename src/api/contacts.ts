import { api, unwrap, type Schemas } from './client';

/** Adds one person. The page chooses the id: see `useSendOnce`. */
export const createContact = (body: Schemas['ContactCreateRequest'] & { id: string }) =>
  unwrap(api.POST('/api/v1/contacts', { body }));

/** Adds the person behind a conversation and links them, in one step. */
export const createContactForConversation = (identityId: string, body: Schemas['IdentityContactRequest']) =>
  unwrap(api.POST('/api/v1/channel-identities/{identity_id}/contact', { params: { path: { identity_id: identityId } }, body }));

/** Changes only the given fields; null empties one. */
export const updateContact = (id: string, body: Schemas['PatchedContactUpdateRequest']) =>
  unwrap(api.PATCH('/api/v1/contacts/{contact_id}', { params: { path: { contact_id: id } }, body }));

/** The citizen card number. The server records who saw it, so ask only when staff want to see it. */
export const revealCitizenCard = (id: string) =>
  unwrap(api.POST('/api/v1/contacts/{contact_id}/citizen-card', { params: { path: { contact_id: id } } }));

/** Says whether two contacts are one person. With MERGED, everything goes to the one in `keep`. The
 * same answer again changes nothing. */
export const resolveDuplicate = (id: string, body: Schemas['DuplicateResolveRequest']) =>
  unwrap(api.POST('/api/v1/duplicates/{duplicate_id}/resolve', { params: { path: { duplicate_id: id } }, body }));

/** Adds a note to a contact. The page chooses the note's id: see `useSendOnce`. */
export const addNote = (contactId: string, body: Schemas['NoteCreateRequest'] & { id: string }) =>
  unwrap(api.POST('/api/v1/contacts/{contact_id}/notes', { params: { path: { contact_id: contactId } }, body }));
