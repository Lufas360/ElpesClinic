import { useRef, useState, type FormEvent } from 'react';
import type { Schemas } from '../api/client';
import { createContact } from '../api/contacts';
import { useServices, type LeadSource } from '../api/queries';
import { useSendOnce } from '../api/useSendOnce';
import Dialog from '../ui/Dialog';
import Field from '../ui/Field';
import Options from '../ui/Options';
import { sourceOptions } from './labels';

const empty = { display_name: '', phone: '', email: '', service_of_interest: '', source: 'MANUAL' as LeadSource };

/** Adds one person. A phone or email someone else has is saved and flagged by the server; staff
 * decide later whether they are the same person. */
export default function NewContactDialog({ onClose, onCreated }: { onClose: () => void; onCreated: (contact: Schemas['ContactDetail']) => void }) {
  const services = useServices();
  const { form, submit, pending, unconfirmed, errors, failure } = useSendOnce(createContact);
  const [fields, setFields] = useState(empty);
  const [nameless, setNameless] = useState(false);
  const name = useRef<HTMLInputElement>(null);
  const dirty = Object.entries(fields).some(([field, value]) => value !== empty[field as keyof typeof empty]);

  async function save(event: FormEvent) {
    event.preventDefault();
    const missing = !fields.display_name.trim();
    setNameless(missing);
    if (missing) { name.current?.focus(); return; }
    const filled = Object.entries(fields).map(([field, value]) => [field, value.trim()]).filter(([, value]) => value);
    const made = await submit(Object.fromEntries(filled) as Schemas['ContactCreateRequest']);
    if (made) onCreated(made);
  }

  const control = (field: keyof typeof empty) => ({
    value: fields[field],
    onChange: (event: { target: { value: string } }) => setFields((current) => ({ ...current, [field]: event.target.value })),
  });

  return <Dialog eyebrow="ELPES CLINIC / CONTACTOS" title="Novo contacto" onClose={onClose} busy={pending} dirty={dirty}
    warning={unconfirmed ? 'O contacto pode já ter sido guardado. Se sair, procure-o na lista antes de o voltar a adicionar.' : undefined}>
    {(leave) => <><p>Só o nome é obrigatório.</p><form ref={form} className="booking-form" noValidate onSubmit={save}>
      <fieldset className="connected-booking-fields" disabled={pending || unconfirmed}>
        <Field label="Nome" error={nameless ? 'Indique o nome.' : errors.get('display_name')}>{(field) =>
          <input {...field} {...control('display_name')} ref={name} data-autofocus aria-required maxLength={200} autoComplete="off" />}</Field>
        <Field label="Telefone" error={errors.get('phone')}>{(field) => <input {...field} {...control('phone')} type="tel" autoComplete="off" />}</Field>
        <Field label="E-mail" error={errors.get('email')}>{(field) => <input {...field} {...control('email')} type="email" autoComplete="off" />}</Field>
        <Field label="Interesse" error={errors.get('service_of_interest')}>{(field) => <select {...field} {...control('service_of_interest')}>
          <Options chosen={fields.service_of_interest} fixed={[['', 'Sem interesse indicado']]} offered={services.data?.map(({ id, label }) => [id, label])} />
        </select>}</Field>
        {services.isError && <p className="booking-note" role="alert">Não foi possível carregar os serviços.{' '}
          <button className="text-action" type="button" onClick={() => { void services.refetch(); }}>Tentar novamente</button></p>}
        <Field label="Origem" error={errors.get('source')}>{(field) => <select {...field} {...control('source')}>
          {sourceOptions.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
        </select>}</Field>
      </fieldset>
      {failure && <p className="booking-error" role="alert">{failure}</p>}
      <div className="booking-actions">
        <button className="secondary-button" type="button" disabled={pending} onClick={() => leave()}><span>Cancelar</span></button>
        <button className="primary-button" type="submit" disabled={pending}>
          <span>{pending ? 'A guardar…' : unconfirmed ? 'Confirmar o mesmo pedido' : 'Guardar contacto'}</span>
        </button>
      </div>
    </form></>}
  </Dialog>;
}
