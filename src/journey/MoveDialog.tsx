import { useState, type FormEvent } from 'react';
import type { Schemas } from '../api/client';
import { moveCard } from '../api/journey';
import { useSave } from '../api/useSave';
import { stageLabel, stageOptions } from '../contacts/labels';
import Dialog from '../ui/Dialog';
import Field from '../ui/Field';

type Card = Schemas['Card'];
type Stage = Card['stage'];

/** Moves a card without dragging it, and asks why when someone gives up. `card` is the one the board
 * has now, so after a conflict this shows where it is. */
export default function MoveDialog({ card, stage: asked, readAgain, onClose, onMoved }: {
  card: Card;
  stage?: Stage;
  readAgain: () => Promise<Card[] | undefined>;
  onClose: () => void;
  onMoved: (stage: Stage) => void;
}) {
  const [chosen, setChosen] = useState<Stage | ''>(asked ?? '');
  const [reason, setReason] = useState('');
  const [wrong, setWrong] = useState<{ stage?: string; reason?: string }>({});
  const { form, save, pending, errors, failure } = useSave();
  const stage = chosen === card.stage ? '' : chosen;
  const givingUp = stage === 'DESISTIU';

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found = !stage ? { stage: 'Escolha a nova etapa.' } : givingUp && !reason.trim() ? { reason: 'Indique o motivo.' } : {};
    setWrong(found);
    const [first] = Object.keys(found);
    if (!stage || first) { form.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus(); return; }
    const moved = await save(() => moveCard(card.id, { version: card.version, to_stage: stage, reason: givingUp ? reason.trim() : '' }), async () => {
      const now = (await readAgain())?.find(({ id }) => id === card.id);
      return now?.stage === stage && (!givingUp || now.withdrawal_reason === reason.trim());
    });
    if (moved) onMoved(stage);
  }

  return <Dialog eyebrow="ELPES CLINIC / JORNADA" title="Mover contacto" onClose={onClose} busy={pending} dirty={Boolean(reason.trim())}>{(leave) => <>
    <p><strong>{card.contact_name}</strong> está em {stageLabel(card.stage)}. Mover não altera as consultas marcadas.</p>
    <form ref={form} className="booking-form" noValidate onSubmit={submit}>
      <Field label="Nova etapa" error={wrong.stage ?? errors.get('to_stage')}>{(control) =>
        <select {...control} name="stage" data-autofocus={asked ? undefined : true} aria-required value={stage} onChange={(event) => setChosen(event.target.value as Stage)}>
          <option value="">Escolher…</option>
          {stageOptions.filter(([code]) => code !== card.stage).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
        </select>}</Field>
      {givingUp && <Field label="Motivo" error={wrong.reason ?? errors.get('reason')}>{(control) =>
        <textarea {...control} name="reason" data-autofocus rows={2} maxLength={500} aria-required value={reason} onChange={(event) => setReason(event.target.value)} />}</Field>}
      {failure && <p className="booking-error" role="alert">{failure}</p>}
      <div className="booking-actions">
        <button className="secondary-button" type="button" aria-disabled={pending} onClick={() => leave()}><span>Cancelar</span></button>
        <button className="primary-button" type="submit" aria-disabled={pending}><span>{pending ? 'A mover…' : 'Mover'}</span></button>
      </div>
    </form>
  </>}</Dialog>;
}
