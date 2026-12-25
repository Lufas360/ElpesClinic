import { useState, type FormEvent } from 'react';
import { createAdCampaign } from '../api/ads';
import type { Schemas } from '../api/client';
import { useSendOnce } from '../api/useSendOnce';
import Dialog from '../ui/Dialog';
import Field from '../ui/Field';
import { useDraft } from '../ui/useDraft';
import { useAdChange, useShowAdCampaign } from './adChanges';
import { objectiveOptions, weeklyMaximum } from './labels';
import { centsOf, money, written } from './money';

type Account = Schemas['AdAccount'];
type AdCampaign = Schemas['AdCampaign'];
type Wrong = { name?: string; budget?: string };

/** What the page can tell without asking Meta, which checks the rest. */
function check(name: string, budget: string | undefined, account: Account): Wrong {
  const cents = centsOf(budget ?? '');
  return {
    ...(!name.trim() && { name: 'Indique o nome.' }),
    ...(budget !== undefined && (!budget.trim() ? { budget: 'Indique o orçamento.' }
      : cents === undefined ? { budget: 'Escreva um valor como 10 ou 10,50.' }
        : cents < account.min_daily_budget_cents && { budget: `O mínimo é ${money(account.min_daily_budget_cents, account.currency)}.` })),
  };
}

const NameField = ({ value, error, note, onChange }: { value: string; error?: string; note?: string; onChange: (name: string) => void }) =>
  <Field label="Nome" error={error} note={note}>{(control) =>
    <input {...control} name="name" data-autofocus aria-required maxLength={200} autoComplete="off" value={value} onChange={(event) => onChange(event.target.value)} />}</Field>;

function BudgetField({ daily = true, value, account, error, note, onChange }: {
  daily?: boolean; value: string; account: Account; error?: string; note?: string; onChange: (budget: string) => void;
}) {
  const cents = centsOf(value);
  const most = !daily ? 'Para toda a campanha.'
    : cents ? `Em média por dia, ${weeklyMaximum(cents, account.currency)}.` : `No mínimo ${money(account.min_daily_budget_cents, account.currency)}.`;
  return <Field label={daily ? 'Orçamento por dia' : 'Orçamento total'} error={error} note={[note, most].filter(Boolean).join(' ')}>{(control) =>
    <input {...control} name="budget" inputMode="decimal" aria-required autoComplete="off" value={value} onChange={(event) => onChange(event.target.value)} />}</Field>;
}

/** A new campaign on Meta. It starts paused and still needs an ad, which is made in Ads Manager. */
export function NewAdCampaign({ account, onClose, onCreated }: { account: Account; onClose: () => void; onCreated: (made: AdCampaign) => void }) {
  const show = useShowAdCampaign();
  const { form, submit, pending, unconfirmed, errors, failure } = useSendOnce(createAdCampaign);
  const [name, setName] = useState('');
  const [objective, setObjective] = useState(objectiveOptions[0][0]);
  const [budget, setBudget] = useState('');
  const [wrong, setWrong] = useState<Wrong>({});

  async function create(event: FormEvent) {
    event.preventDefault();
    const found = check(name, budget, account);
    setWrong(found);
    const [first] = Object.keys(found);
    if (first) { form.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus(); return; }
    const made = await submit({ name: name.trim(), objective, daily_budget_cents: centsOf(budget)! });
    if (made) { show(made); onCreated(made); }
  }

  return <Dialog eyebrow="ELPES CLINIC / CAMPANHAS" title="Nova campanha" onClose={onClose} busy={pending} dirty={Boolean(name.trim() || budget.trim())}
    warning={unconfirmed ? 'A campanha pode já ter sido criada, em pausa. Se sair, veja a lista antes de a criar outra vez.' : undefined}>{(leave) => <>
    <p>Fica em pausa e não gasta nada. Falta depois o anúncio, com público, local e imagem, que se faz no Gestor de anúncios da Meta.</p>
    <form ref={form} className="booking-form" noValidate onSubmit={create}>
      <fieldset className="connected-booking-fields" disabled={pending || unconfirmed}>
        <NameField value={name} error={wrong.name ?? errors.get('name')} onChange={setName} />
        <Field label="Objetivo" error={errors.get('objective')}>{(control) =>
          <select {...control} value={objective} onChange={(event) => setObjective(event.target.value as typeof objective)}>
            {objectiveOptions.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
          </select>}</Field>
        <BudgetField value={budget} account={account} error={wrong.budget ?? errors.get('daily_budget_cents')} onChange={setBudget} />
      </fieldset>
      {failure && <p className="booking-error" role="alert">{failure}</p>}
      <div className="booking-actions">
        <button className="secondary-button" type="button" disabled={pending} onClick={() => leave()}><span>Cancelar</span></button>
        <button className="primary-button" type="submit" disabled={pending}>
          <span>{pending ? 'A criar…' : unconfirmed ? 'Confirmar o mesmo pedido' : 'Criar campanha'}</span></button>
      </div>
    </form>
  </>}</Dialog>;
}

const kindOf = ({ daily_budget_cents: daily, lifetime_budget_cents: total }: AdCampaign) =>
  daily !== null ? 'daily_budget_cents' as const : total !== null ? 'lifetime_budget_cents' as const : undefined;

/** Changes the name or the budget. A campaign keeps the kind of budget it has. `campaign` is what
 * Meta has now, so what someone changed meanwhile shows beside the field. */
export function EditAdCampaign({ campaign, account, onClose, onSaved }: { campaign: AdCampaign; account: Account; onClose: () => void; onSaved: () => void }) {
  const kind = kindOf(campaign), daily = kind === 'daily_budget_cents';
  const draft = useDraft({ name: campaign.name, budget: kind ? written(campaign[kind]!) : '' });
  const { form, change, pending, errors, failure } = useAdChange(campaign);
  const [wrong, setWrong] = useState<Wrong>({});
  const elsewhere = (field: 'name' | 'budget', now: string) => draft.changedElsewhere(field) ? `Alterado entretanto para: ${now}.` : undefined;

  async function save(event: FormEvent) {
    event.preventDefault();
    const name = draft.value('name').trim(), budget = draft.value('budget');
    const found = check(name, kind && budget, account);
    setWrong(found);
    const [first] = Object.keys(found);
    if (first) { form.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus(); return; }
    const cents = centsOf(budget);
    const changes = { ...(name !== campaign.name && { name }), ...(kind && cents !== campaign[kind] && { [kind]: cents }) };
    if (!Object.keys(changes).length) { onClose(); return; }
    if (await change(changes)) onSaved();
  }

  return <Dialog eyebrow="ELPES CLINIC / CAMPANHAS" title="Editar campanha" onClose={onClose} busy={pending} dirty={draft.dirty}>{(leave) =>
    <form ref={form} className="booking-form" noValidate onSubmit={save}>
      <fieldset className="connected-booking-fields" disabled={pending}>
        <NameField value={draft.value('name')} error={wrong.name ?? errors.get('name')} note={elsewhere('name', campaign.name)} onChange={(name) => draft.set('name', name)} />
        {kind ? <BudgetField daily={daily} value={draft.value('budget')} account={account} error={wrong.budget ?? errors.get(kind)}
          note={elsewhere('budget', money(campaign[kind]!, account.currency))} onChange={(budget) => draft.set('budget', budget)} />
          : <p className="booking-note">O orçamento está nos conjuntos de anúncios. Altere-o no Gestor de anúncios da Meta.</p>}
      </fieldset>
      {failure && <p className="booking-error" role="alert">{failure}</p>}
      <div className="booking-actions">
        <button className="secondary-button" type="button" aria-disabled={pending} onClick={() => leave()}><span>Cancelar</span></button>
        <button className="primary-button" type="submit" aria-disabled={pending}><span>{pending ? 'A guardar…' : 'Guardar'}</span></button>
      </div>
    </form>}
  </Dialog>;
}
