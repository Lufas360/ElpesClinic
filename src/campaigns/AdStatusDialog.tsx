import { useState } from 'react';
import type { Schemas } from '../api/client';
import Dialog from '../ui/Dialog';
import { useAdChange } from './adChanges';
import { spending } from './labels';

/** Asks before a campaign stops or starts again, and says what that does to the spending. `campaign`
 * is what Meta has now, so after a conflict staff decide on that. */
export default function AdStatusDialog({ campaign, currency, onClose, onDone }: {
  campaign: Schemas['AdCampaign'];
  currency: string;
  onClose: () => void;
  onDone: (notice: string) => void;
}) {
  const [resuming] = useState(campaign.status === 'PAUSED');
  const { change, pending, errors, failure } = useAdChange(campaign);
  const refused = failure || errors.get('status'); // which has no field here
  const action = resuming ? 'Retomar campanha' : 'Pausar campanha';

  async function decide() {
    if (await change({ status: resuming ? 'ACTIVE' : 'PAUSED' })) onDone(`${campaign.name} está ${resuming ? 'ativa' : 'em pausa'}.`);
  }

  return <Dialog eyebrow="ELPES CLINIC / CAMPANHAS" title={action} onClose={onClose} busy={pending}>{(leave) => <>
    {resuming ? <p>Se <strong>{campaign.name}</strong> já tiver um anúncio, volta a aparecer e {spending(campaign, currency)}.</p>
      : <p>Os anúncios de <strong>{campaign.name}</strong> deixam de aparecer e de gastar, até alguém a retomar.</p>}
    {refused && <p className="booking-error" role="alert">{refused}</p>}
    <div className="booking-actions">
      <button className="secondary-button" type="button" aria-disabled={pending} onClick={() => leave()}><span>Cancelar</span></button>
      <button className="primary-button" type="button" aria-disabled={pending} onClick={() => { void decide(); }}>
        <span>{!pending ? action : resuming ? 'A retomar…' : 'A pausar…'}</span></button>
    </div>
  </>}</Dialog>;
}
