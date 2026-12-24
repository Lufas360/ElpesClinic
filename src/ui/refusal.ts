import type { UseQueryResult } from '@tanstack/react-query';
import { createContext } from 'react';
import { mayNotSee } from '../api/client';

/** Why staff may not see, for now, what the dialogs of a page are about, and how to try again. */
export type Refusal = { reason: string; reading: boolean; onRetry: () => void };
/** While there is one, those dialogs show it instead of what is in them (`NoAccess`). */
export const Refused = createContext<Refusal | undefined>(undefined);

export function refusalOf({ error, isFetching, refetch }: Pick<UseQueryResult, 'error' | 'isFetching' | 'refetch'>): Refusal | undefined {
  return mayNotSee(error) ? { reason: error.message, reading: isFetching, onRetry: () => { void refetch(); } } : undefined;
}
