import { useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type FormEvent } from 'react';
import type { Schemas } from '../api/client';
import { createContactForConversation } from '../api/contacts';
import { useSave } from '../api/useSave';
import Dialog from '../ui/Dialog';
import Field from '../ui/Field';
import { channelLabel } from './labels';

type Conversation = Schemas['Conversation'];

/** Creates the person behind a conversation, already linked to it. The server takes the source, and a
 * WhatsApp number, from the channel. */
export default function NewContactForConversation({ conversation: opened, onClose, onCreated }: {
  conversation: Conversation;
  onClose: () => void;
  onCreated: (contactId: string) => void;
}) {
  const [conversation, setConversation] = useState(opened);
  const [name, setName] = useState(opened.display_name);
  const [nameless, setNameless] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const client = useQueryClient();
  const { form, save, pending, errors, failure } = useSave();
  const channel = channelLabel(conversation.provider);

  /** The conversation as the inbox behind this dialog shows it after reading again. */
  async function readAgain() {
    const inbox = { queryKey: ['conversations'], type: 'active' } as const;
    await client.refetchQueries(inbox);
    const pages = client.getQueryCache().findAll(inbox).map((query) => query.state.data as Partial<Schemas['PaginatedConversationList']> | undefined);
    return pages.flatMap((page) => page?.results ?? []).find(({ id }) => id === conversation.id);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setNameless(!name.trim());
    if (!name.trim()) { field.current?.focus(); return; }
    let contactId: string | null = null;
    const exists = await save(async () => {
      contactId = (await createContactForConversation(conversation.channel_identity, { display_name: name.trim(), version: conversation.identity_version })).contact;
    }, async () => {
      // It has a contact when only the answer was lost, or when a colleague was faster.
      const now = await readAgain();
      if (now) setConversation(now);
      contactId = now?.contact ?? null;
      return Boolean(contactId);
    });
    if (exists && contactId) onCreated(contactId);
  }

  return <Dialog eyebrow="ELPES CLINIC / MENSAGENS" title="Criar contacto" onClose={onClose} busy={pending} dirty={name !== opened.display_name}>{(leave) => <>
    <p>A origem fica {channel}{conversation.provider === 'WHATSAPP' && ' e o telefone é o número desta conversa'}. Pode completar o resto a seguir.</p>
    <form ref={form} className="booking-form" noValidate onSubmit={submit}>
      <Field label="Nome" error={nameless ? 'Indique o nome.' : errors.get('display_name')}>{(control) =>
        <input {...control} ref={field} data-autofocus aria-required maxLength={200} autoComplete="off" readOnly={pending} value={name} onChange={(event) => setName(event.target.value)} />}</Field>
      {failure && <p className="booking-error" role="alert">{failure}</p>}
      <div className="booking-actions">
        <button className="secondary-button" type="button" aria-disabled={pending} onClick={() => leave()}><span>Cancelar</span></button>
        <button className="primary-button" type="submit" aria-disabled={pending}><span>{pending ? 'A guardar…' : 'Criar contacto'}</span></button>
      </div>
    </form>
  </>}</Dialog>;
}
