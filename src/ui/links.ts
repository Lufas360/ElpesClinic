import { lisbonDay } from './time';

/** The address of one thing in the app: it can be followed, reloaded, or opened in another tab. */
export type Link = { page: 'agenda' | 'mensagens'; id: string; month?: string };

/** With its month in Lisbon, because the agenda shows one at a time. */
export const appointmentLink = ({ id, starts_at }: { id: string; starts_at: string }) => `#agenda/${lisbonDay(Date.parse(starts_at)).slice(0, 7)}/${id}`;
export const conversationLink = (id: string) => `#mensagens/${id}`;

const shape = /^#(?:agenda\/(?<month>20\d\d-(?:0[1-9]|1[0-2]))|mensagens)\/(?<id>[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/;

export function readLink(address: string): Link | undefined {
  const { id, month } = shape.exec(address)?.groups ?? {};
  if (id) return month ? { page: 'agenda', id, month } : { page: 'mensagens', id };
}
