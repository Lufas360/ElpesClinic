import { useRef } from 'react';
import type { BookingDraft } from './ConnectedBookingForm';

/** What was typed in the booking form of each contact, kept while the page is open: a request that
 * Google didn't confirm has to be sent again exactly as it was. */
export function useBookingDrafts() {
  const drafts = useRef(new Map<string, BookingDraft>());
  return (contactId: string) => {
    const draft = drafts.current.get(contactId) ?? { fields: null, locked: false, name: '' };
    drafts.current.set(contactId, draft);
    return draft;
  };
}
