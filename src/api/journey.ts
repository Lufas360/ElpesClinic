import { api, unwrap, type Schemas } from './client';

/** Moves a card on the board. Giving up (DESISTIU) needs a reason. */
export const moveCard = (id: string, body: Schemas['MoveCardRequest']) =>
  unwrap(api.POST('/api/v1/journey/cards/{card_id}/move', { params: { path: { card_id: id } }, body }));

/** Changes who looks after a contact, or what they are interested in: one of them at a time. */
export const updateCard = (id: string, body: Schemas['PatchedCardUpdateRequest']) =>
  unwrap(api.PATCH('/api/v1/journey/cards/{card_id}', { params: { path: { card_id: id } }, body }));

/** Adds a task. The page chooses its id: see `useSendOnce`. */
export const createFollowUp = (body: Schemas['FollowUpCreateRequest'] & { id: string }) =>
  unwrap(api.POST('/api/v1/follow-ups', { body }));

export const completeFollowUp = (id: string, version: number) =>
  unwrap(api.POST('/api/v1/follow-ups/{follow_up_id}/complete', { params: { path: { follow_up_id: id } }, body: { version } }));
