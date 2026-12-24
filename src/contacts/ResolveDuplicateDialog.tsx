import { useState } from 'react';
import { ApiError, type Schemas } from '../api/client';
import { resolveDuplicate } from '../api/contacts';
import { useSave } from '../api/useSave';
import Dialog from '../ui/Dialog';
import { sourceLabel } from './labels';

type Pair = Schemas['Duplicate'];
type Contact = Pair['contact_a'];

const named = ({ display_name, source }: Contact) => <><strong>{display_name}</strong> ({sourceLabel(source)})</>;

/** Asks before deciding on a possible duplicate: one person, whose contact `keep` stays, or two.
 * Neither can be undone, so it says what happens, and staff decide on what they see: when a colleague
 * changed something, it shows that first. */
export default function ResolveDuplicateDialog({ pair: opened, keep, readAgain, onClose, onDone }: {
  pair: Pair;
  keep?: string;
  readAgain: () => Promise<Pair[] | undefined>;
  onClose: () => void;
  /** The pair is decided: here, with what to say about it, or by a colleague. */
  onDone: (notice?: string) => void;
}) {
  const [pair, setPair] = useState(opened);
  const [decided, setDecided] = useState(false);
  const { save, pending, failure } = useSave();
  const { contact_a, contact_b } = pair;
  const [stays, leaves] = keep === contact_b.id ? [contact_b, contact_a] : [contact_a, contact_b];
  const lost = ([['phone', 'telefone'], ['email', 'e-mail']] as const)
    .filter(([field]) => leaves[field] && stays[field] && leaves[field] !== stays[field])
    .map(([field, name]) => `${name} ${leaves[field]}`);

  async function decide() {
    const done = await save(() => resolveDuplicate(pair.id, {
      version: pair.version, ...(keep ? { decision: 'MERGED', keep } : { decision: 'NOT_DUPLICATE' }),
    }), async (error) => {
      // Only a conflict says that the pair changed. After a lost answer the same request is safe.
      const pairs = error instanceof ApiError && error.status === 409 ? await readAgain() : undefined;
      const now = pairs?.find(({ id }) => id === pair.id);
      if (now) setPair(now);
      setDecided(Boolean(pairs) && !now);
      return false;
    });
    if (done) onDone(keep ? 'Contactos juntados.' : 'Ficam como duas pessoas.');
  }

  const action = keep ? 'Juntar contactos' : 'São pessoas diferentes';
  return <Dialog eyebrow="ELPES CLINIC / CONTACTOS" title={keep ? action : 'Pessoas diferentes'} onClose={decided ? () => onDone() : onClose} busy={pending}>{(leave) => <>
    {!decided && (keep ? <>
      <p>{named(stays)} fica e recebe as consultas, conversas, tarefas, notas e o histórico de {named(leaves)}, que deixa de aparecer na lista.</p>
      {lost.length > 0 && <p>{lost.length > 1 ? 'Não passam' : 'Não passa'}: {lost.join(' e ')}, porque {stays.display_name} já tem {lost.length > 1 ? 'outros' : 'outro'}.</p>}
      <p>A etapa será a mais avançada dos dois, e a origem a de quem chegou primeiro. A morada e o cartão de cidadão só passam se {stays.display_name} não os tiver.</p>
      <p><strong>Não é possível desfazer.</strong></p>
    </> : <p>{named(contact_a)} e {named(contact_b)} ficam como dois contactos, e este par deixa de aparecer aqui.</p>)}
    {failure && <p className="booking-error" role="alert">{decided ? 'Este par já não está por decidir.' : failure}</p>}
    <div className="booking-actions">
      <button className="secondary-button" type="button" aria-disabled={pending} onClick={() => leave()}><span>{decided ? 'Fechar' : 'Cancelar'}</span></button>
      {!decided && <button className="secondary-button message-discard-action" type="button" aria-disabled={pending} onClick={() => { void decide(); }}>
        <span>{!pending ? action : keep ? 'A juntar…' : 'A guardar…'}</span></button>}
    </div>
  </>}</Dialog>;
}
