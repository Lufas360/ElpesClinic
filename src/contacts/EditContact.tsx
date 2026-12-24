import { useRef, useState, type FormEvent } from 'react';
import type { Schemas } from '../api/client';
import { updateContact } from '../api/contacts';
import { useMe } from '../api/queries';
import { useSave } from '../api/useSave';
import type { Leave } from '../ui/Dialog';
import Field from '../ui/Field';
import { useDraft } from '../ui/useDraft';
import { useUnsaved } from '../ui/useUnsaved';
import { useRecordRefresh } from './useRecordRefresh';

type Contact = Schemas['ContactDetail'];
type Text = 'display_name' | 'phone' | 'email' | 'address';

const values = (contact: Contact): Record<Text, string> => ({
  display_name: contact.display_name, phone: contact.phone ?? '', email: contact.email ?? '', address: contact.address ?? '',
});

/** Whether the server has what was typed: it keeps phones with their country code, and e-mails in
 * small letters. */
function isSaved(field: Text, typed: string, saved: string) {
  const digits = (phone: string) => phone.replace(/\D/g, '');
  if (field === 'phone' && typed && saved) return digits(saved).endsWith(digits(typed));
  return (field === 'email' ? typed.toLowerCase() : typed) === saved;
}

/** Corrects a contact's details. Only the administration changes the address and the citizen card,
 * whose number is never shown here (docs/engineering/rgpd-tecnico.md, 2). */
export default function EditContact({ contact, recordId, leave, onDone }: {
  contact: Contact; recordId: string; leave: Leave; onDone: (saved: boolean) => void;
}) {
  const isAdmin = useMe().data?.role === 'ADMIN';
  const record = useRecordRefresh(recordId);
  const draft = useDraft(values(contact));
  const [number, setNumber] = useState('');
  const [erase, setErase] = useState(false);
  const [nameless, setNameless] = useState(false);
  const name = useRef<HTMLInputElement>(null);
  const { form, save, pending, errors, failure } = useSave();
  const dirty = draft.dirty || erase || Boolean(number.trim());
  useUnsaved({ dirty, busy: pending });

  async function submit(event: FormEvent) {
    event.preventDefault();
    const missing = !draft.value('display_name').trim();
    setNameless(missing);
    if (missing) { name.current?.focus(); return; }
    const texts = draft.changes.map(([field, value]) => [field, value.trim()] as const);
    const card = erase ? null : number.trim() || undefined;
    if (!dirty) { onDone(false); return; }
    const saved = await save(async () => record.show({ contact: await updateContact(contact.id, {
      version: contact.version,
      ...Object.fromEntries(texts.map(([field, value]) => [field, value || null])),
      ...(card !== undefined && { citizen_card: card }),
    }) }), async () => {
      const now = await record.readAgain();
      // Nobody can compare a card number, so a lost answer about one is asked for again.
      return Boolean(now) && card === undefined && texts.every(([field, value]) => isSaved(field, value, values(now!.contact)[field]));
    });
    if (saved) onDone(true);
  }

  const text = (field: Text, label: string, type: 'text' | 'tel' | 'email' = 'text', more: object = {}) => {
    const saved = values(contact)[field];
    const other = draft.changedElsewhere(field) && !isSaved(field, draft.value(field).trim(), saved);
    return <Field label={label} error={field === 'display_name' && nameless ? 'Indique o nome.' : errors.get(field)}
      note={other ? `Alterado entretanto para: ${saved || 'nada'}` : undefined}>{(control) =>
        <input {...control} type={type} autoComplete="off" value={draft.value(field)} onChange={(event) => draft.set(field, event.target.value)} {...more} />}</Field>;
  };

  return <form ref={form} className="booking-form" aria-label="Dados do contacto" noValidate onSubmit={submit}>
    <fieldset className="connected-booking-fields" disabled={pending}>
      {text('display_name', 'Nome', 'text', { ref: name, autoFocus: true, 'aria-required': true, maxLength: 200 })}
      {text('phone', 'Telefone', 'tel')}
      {text('email', 'E-mail', 'email')}
      {isAdmin && <>
        {text('address', 'Morada', 'text', { maxLength: 500 })}
        <Field label="Cartão de cidadão" error={errors.get('citizen_card')}
          note={contact.has_citizen_card ? 'Já há um número guardado. Escreva outro para o substituir.' : undefined}>{(control) =>
            <input {...control} autoComplete="off" maxLength={30} disabled={erase} value={erase ? '' : number} onChange={(event) => setNumber(event.target.value)} />}</Field>
        {contact.has_citizen_card && <label className="record-check">
          <input type="checkbox" checked={erase} onChange={(event) => setErase(event.target.checked)} />Apagar o número guardado</label>}
      </>}
    </fieldset>
    {failure && <p className="booking-error" role="alert">{failure}</p>}
    <div className="booking-actions">
      <button className="secondary-button" type="button" aria-disabled={pending} onClick={() => leave(() => onDone(false), dirty)}><span>Cancelar</span></button>
      <button className="primary-button" type="submit" aria-disabled={pending}><span>{pending ? 'A guardar…' : 'Guardar dados'}</span></button>
    </div>
  </form>;
}
