import { api, unwrap, type Schemas } from './client';

/** Adds one person. The page chooses the id: see `useSendOnce`. */
export const createContact = (body: Schemas['ContactCreateRequest'] & { id: string }) =>
  unwrap(api.POST('/api/v1/contacts', { body }));
