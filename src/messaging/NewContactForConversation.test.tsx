import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, pageOf } from '../test/fakeApi';
import { ConversationList } from './ConversationList';

const conversation = (changes: object = {}) => ({
  id: 'conversation-1', channel_identity: 'identity-1', identity_version: 3, provider: 'WHATSAPP', handle: 'Ana WA', display_name: 'Ana WA', contact: null, contact_name: null,
  link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 0, unread_revision: 0, assignment_version: 1, last_message_at: '2026-09-24T08:55:00Z', last_inbound_at: null,
  assigned_to: null, last_message: { preview: 'Bom dia.', direction: 'INBOUND', state: 'RECEIVED' }, ...changes,
});
const linked = (changes: object = {}) => conversation({ contact: 'contact-1', contact_name: 'Ana Nova', display_name: 'Ana Nova', link_state: 'LINKED', identity_version: 4, ...changes });
const record = {
  contact: { id: 'contact-1', display_name: 'Ana Nova', phone: '+351910000001', email: null, address: null, has_citizen_card: false, source: 'WHATSAPP', campaign: null,
    entered_at: '2026-09-24T09:00:00Z', last_activity_at: '2026-09-24T09:00:00Z', archived_at: null, version: 1 },
  card: { id: 'card-1', contact: 'contact-1', contact_name: 'Ana Nova', contact_source: 'WHATSAPP', last_activity_at: '2026-09-24T09:00:00Z', stage: 'NOVO_CONTACTO',
    stage_entered_at: '2026-09-24T09:00:00Z', service_of_interest: null, owner: null, owner_name: null, withdrawal_reason: '', version: 1 },
  conversations: [], appointments: [],
};
const LIST = 'GET /conversations', CREATE = 'POST /channel-identities/identity-1/contact';

async function open(answers: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' }, 'GET /staff': [], 'GET /services': [],
    [LIST]: pageOf([conversation()]), 'GET /conversations/conversation-1/messages': pageOf([]), 'GET /contacts/contact-1/record': record, ...answers,
  });
  render(<ApiProvider client={createQueryClient()}><ConversationList /></ApiProvider>);
  await screen.findByRole('heading', { name: 'Ana WA' });
  return api;
}
async function ask() {
  const button = await screen.findByRole('button', { name: 'Criar contacto' });
  button.focus();
  fireEvent.click(button);
  return screen.getByRole('dialog', { name: 'Criar contacto' });
}
const send = (dialog: HTMLElement) => fireEvent.click(within(dialog).getByRole('button', { name: 'Criar contacto' }));

beforeEach(() => { fakeDialogs(); vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('creating the contact of a conversation', () => {
  it('is only offered while the conversation has none', async () => {
    const api = await open();
    expect(await screen.findByRole('button', { name: 'Criar contacto' })).toBeInTheDocument();
    cleanup();

    api.answers[LIST] = pageOf([linked({ display_name: 'Ana WA' })]);
    render(<ApiProvider client={createQueryClient()}><ConversationList /></ApiProvider>);
    expect(await screen.findByRole('button', { name: 'Ver contacto' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Criar contacto' })).not.toBeInTheDocument();
  });

  it('starts from the name of the profile, says what else is saved, and then shows the new contact', async () => {
    const api = await open({ [CREATE]: { id: 'identity-1', contact: 'contact-1', link_state: 'LINKED', version: 4 } });
    const dialog = await ask();
    expect(within(dialog).getByLabelText('Nome')).toHaveValue('Ana WA');
    expect(dialog).toHaveTextContent('A origem fica WhatsApp e o telefone é o número desta conversa.');
    fireEvent.change(within(dialog).getByLabelText('Nome'), { target: { value: ' Ana Nova ' } });
    api.answers[LIST] = pageOf([linked()]);
    send(dialog);

    expect(await screen.findByRole('dialog', { name: 'Ana Nova' })).toBeInTheDocument();
    expect(screen.getAllByRole('dialog')).toHaveLength(1);
    expect(api.to(CREATE).map((call) => call.body)).toEqual([{ display_name: 'Ana Nova', version: 3 }]);
    fireEvent.click(screen.getByRole('button', { name: 'Fechar janela' }));
    expect(await screen.findByRole('button', { name: 'Ver contacto' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Ana Nova' })).toHaveFocus();
  });

  it('promises no phone where the channel gives none', async () => {
    await open({ [LIST]: pageOf([conversation({ provider: 'INSTAGRAM' })]) });

    expect(await ask()).toHaveTextContent('A origem fica Instagram.');
    expect(screen.getByRole('dialog')).not.toHaveTextContent('telefone');
  });

  it('needs a name, and asks before losing the one that was typed', async () => {
    const api = await open();
    const dialog = await ask();
    fireEvent.change(within(dialog).getByLabelText('Nome'), { target: { value: '  ' } });
    send(dialog);
    expect(within(dialog).getByLabelText('Nome')).toHaveAccessibleDescription('Indique o nome.');
    expect(within(dialog).getByLabelText('Nome')).toHaveFocus();
    expect(api.to(CREATE)).toHaveLength(0);

    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    expect(within(dialog).getByText('Existem alterações por guardar.')).toBeInTheDocument();
  });

  it('finds the contact when only the answer was lost', async () => {
    const api = await open({ [CREATE]: () => { throw new TypeError('Resposta perdida'); } });
    const dialog = await ask();
    api.answers[LIST] = pageOf([linked()]);
    send(dialog);

    expect(await screen.findByRole('dialog', { name: 'Ana Nova' })).toBeInTheDocument();
    expect(api.to(CREATE)).toHaveLength(1);
  });

  it('says so when it is not saved, and tries again', async () => {
    const api = await open({ [CREATE]: () => { throw new TypeError('Pedido perdido'); } });
    const dialog = await ask();
    send(dialog);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Não foi possível confirmar se ficou guardado. Tente novamente.');

    api.answers[CREATE] = { id: 'identity-1', contact: 'contact-1', link_state: 'LINKED', version: 4 };
    send(dialog);
    expect(await screen.findByRole('dialog', { name: 'Ana Nova' })).toBeInTheDocument();
  });

  it('uses the conversation as it is now when a colleague changed it meanwhile', async () => {
    const api = await open({ [CREATE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    const dialog = await ask();
    fireEvent.change(within(dialog).getByLabelText('Nome'), { target: { value: 'Ana Nova' } });
    api.answers[LIST] = pageOf([conversation({ identity_version: 5 })]);
    send(dialog);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto.');
    expect(within(dialog).getByLabelText('Nome')).toHaveValue('Ana Nova');

    api.answers[CREATE] = { id: 'identity-1', contact: 'contact-1', link_state: 'LINKED', version: 6 };
    send(dialog);
    await waitFor(() => expect(api.to(CREATE)).toHaveLength(2));
    expect(api.to(CREATE)[1].body).toEqual({ display_name: 'Ana Nova', version: 5 });
  });

  it('shows the contact that a colleague gave it meanwhile', async () => {
    const api = await open({ [CREATE]: failure(400, 'already_linked', 'Esta conversa já tem contacto.') });
    const dialog = await ask();
    api.answers[LIST] = pageOf([linked()]);
    send(dialog);

    expect(await screen.findByRole('dialog', { name: 'Ana Nova' })).toBeInTheDocument();
  });
});
