import { expect, it } from 'vitest';
import { appointmentLink, conversationLink, readLink } from './links';

const id = '00000000-0000-4000-8000-000000000001';

it('leads to a conversation, and to an appointment with its month in Lisbon', () => {
  const appointment = appointmentLink({ id, starts_at: '2026-09-30T23:30:00Z' }); // 1 October there

  expect(appointment).toBe(`#agenda/2026-10/${id}`);
  expect(readLink(appointment)).toEqual({ page: 'agenda', month: '2026-10', id });
  expect(readLink(conversationLink(id))).toEqual({ page: 'mensagens', id });
});

it.each([
  '', '#agenda', '#mensagens', `#agenda/${id}`, `#agenda/2026-13/${id}`, `#agenda/0026-09/${id}`, '#agenda/2026-09/ana', `#agenda/2026-09/${id}/x`,
  `#mensagens/2026-09/${id}`, `#mensagens/${id.slice(1)}`, `#contactos/${id}`, `x#mensagens/${id}`,
])('takes "%s" for no link', (address) => expect(readLink(address)).toBeUndefined());
