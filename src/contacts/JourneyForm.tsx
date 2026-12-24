import { useRef, useState, type FormEvent } from 'react';
import type { Schemas } from '../api/client';
import { moveCard, updateCard } from '../api/journey';
import { useServices, useStaff } from '../api/queries';
import { useSave } from '../api/useSave';
import Field from '../ui/Field';
import Options from '../ui/Options';
import { useDraft } from '../ui/useDraft';
import { useUnsaved } from '../ui/useUnsaved';
import { stageLabel, stageOptions } from './labels';
import { useRecordRefresh } from './useRecordRefresh';

type Card = Schemas['Card'];
type Option = readonly [value: string, label: string];

const values = (card: Card) => ({ stage: card.stage as string, owner: card.owner ?? '', interest: card.service_of_interest?.id ?? '' });

/** Someone who left, or a service no longer offered, stays in the list while the card has it. */
const withCurrent = (options: Option[], current: Option) => options.some(([value]) => value === current[0]) ? options : [...options, current];

/** Where a contact is in the journey, who looks after them and what they want. The server keeps each
 * change apart, so they are saved one after the other, each on the version the one before it left. */
export default function JourneyForm({ card, contactId }: { card: Card; contactId: string }) {
  const staff = useStaff(), services = useServices();
  const record = useRecordRefresh(contactId);
  const draft = useDraft(values(card));
  const [reason, setReason] = useState('');
  const [reasonless, setReasonless] = useState(false);
  const [notice, setNotice] = useState('');
  const { form, save, pending, errors, failure } = useSave();
  const reasonField = useRef<HTMLTextAreaElement>(null);
  const givingUp = draft.changed('stage') && draft.value('stage') === 'DESISTIU';
  useUnsaved({ dirty: draft.dirty, busy: pending });

  const choices: Record<'stage' | 'owner' | 'interest', Option[]> = {
    stage: withCurrent(stageOptions, [card.stage, stageLabel(card.stage)]),
    owner: withCurrent([['', 'Sem responsável'], ...(staff.data ?? []).map(({ id, display_name }) => [id, display_name] as const)],
      [card.owner ?? '', card.owner_name ?? '']),
    interest: withCurrent([['', 'Sem interesse indicado'], ...(services.data ?? []).map(({ id, label }) => [id, label] as const)],
      [card.service_of_interest?.id ?? '', card.service_of_interest?.label ?? '']),
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft.dirty) return;
    const missing = givingUp && !reason.trim();
    setReasonless(missing);
    if (missing) { reasonField.current?.focus(); return; }
    setNotice('');
    const wanted = draft.changes;
    let current = card;
    const saved = await save(async () => {
      const step = async (request: Promise<Card>) => { current = await request; record.show({ card: current }); };
      if (draft.changed('owner')) await step(updateCard(card.id, { version: current.version, owner: draft.value('owner') || null }));
      if (draft.changed('interest')) await step(updateCard(card.id, { version: current.version, service_of_interest: draft.value('interest') || null }));
      if (draft.changed('stage')) await step(moveCard(card.id, { version: current.version, to_stage: draft.value('stage') as Card['stage'], reason: givingUp ? reason.trim() : '' }));
    }, async () => {
      const now = await record.readAgain();
      return Boolean(now) && wanted.every(([field, value]) => values(now!.card)[field] === value)
        && (!givingUp || now!.card.withdrawal_reason === reason.trim());
    });
    if (saved) { setReason(''); setNotice('Alterações guardadas.'); }
  }

  const select = (field: keyof typeof choices, label: string, error?: string) => {
    const nameOf = new Map(choices[field]);
    return <Field label={label} error={error}
      note={draft.changedElsewhere(field) ? `Alterado entretanto para: ${nameOf.get(values(card)[field])}` : undefined}>{(control) =>
        <select {...control} value={draft.value(field)} onChange={(event) => { setNotice(''); draft.set(field, event.target.value); }}>
          <Options chosen={draft.value(field)} offered={choices[field]} />
        </select>}</Field>;
  };
  const retry = (what: string, query: { isError: boolean; refetch: () => unknown }) => query.isError &&
    <p className="booking-note" role="alert">Não foi possível carregar {what}.{' '}
      <button className="text-action" type="button" onClick={() => { void query.refetch(); }}>Tentar novamente</button></p>;

  return <form ref={form} className="booking-form" noValidate onSubmit={submit}>
    <fieldset className="connected-booking-fields" disabled={pending}>
      {select('stage', 'Etapa da jornada', errors.get('to_stage'))}
      {givingUp
        ? <Field label="Motivo" error={reasonless ? 'Indique o motivo.' : errors.get('reason')}>{(control) =>
          <textarea {...control} ref={reasonField} rows={2} maxLength={500} aria-required value={reason} onChange={(event) => setReason(event.target.value)} />}</Field>
        : card.stage === 'DESISTIU' && card.withdrawal_reason && <p className="booking-note">Motivo: {card.withdrawal_reason}</p>}
      {select('owner', 'Responsável', errors.get('owner'))}
      {select('interest', 'Interesse', errors.get('service_of_interest'))}
      {retry('a equipa', staff)}
      {retry('os serviços', services)}
    </fieldset>
    {failure && <p className="booking-error" role="alert">{failure}</p>}
    <div className="record-actions">
      <button className="primary-button" type="submit" aria-disabled={!draft.dirty || pending}><span>{pending ? 'A guardar…' : 'Guardar alterações'}</span></button>
      <p role="status">{notice}</p>
    </div>
  </form>;
}
