import { useQueryClient } from '@tanstack/react-query';
import type { Schemas } from '../api/client';
import { queryKeys } from '../api/queries';

/** For the forms of a contact record: puts what a save answered on screen at once, and reads the
 * record again to find out what is saved. */
export function useRecordRefresh(contactId: string) {
  const client = useQueryClient();
  const queryKey = queryKeys.contactRecord(contactId);
  type Record = Schemas['ContactRecord'];
  return {
    show: (changes: Partial<Record>) => client.setQueryData<Record>(queryKey, (record) => record && { ...record, ...changes }),
    /** The record as it is now, or undefined if it can't be read. */
    async readAgain() {
      await client.refetchQueries({ queryKey, exact: true });
      const state = client.getQueryState<Record>(queryKey);
      return state?.status === 'success' ? state.data : undefined;
    },
  };
}
