import { useState, type ReactNode } from 'react';
import { ApiError, type Schemas } from '../api/client';
import { useAds } from '../api/queries';
import Loaded from '../ui/Loaded';
import { Refused, refusalOf } from '../ui/refusal';
import { EditAdCampaign, NewAdCampaign } from './AdCampaignForms';
import AdStatusDialog from './AdStatusDialog';
import { adState, adStateLabel, budgetLabel, objectiveLabel } from './labels';

type AdCampaign = Schemas['AdCampaign'];
type Asking = { what: 'new' } | { what: 'edit' | 'status'; campaign: AdCampaign };

const managerLink = (account: string, campaign?: AdCampaign) =>
  `https://adsmanager.facebook.com/adsmanager/manage/campaigns?${new URLSearchParams({ act: account, ...(campaign && { selected_campaign_ids: campaign.external_campaign_id }) })}`;
const outside = { target: '_blank', rel: 'noreferrer' } as const;

/** The clinic's campaigns on Meta (RF-28). Meta keeps them, so what is shown is what it answered. */
export default function AdCampaigns() {
  const ads = useAds();
  const [notice, setNotice] = useState<ReactNode>();
  const [asking, setAsking] = useState<Asking>();
  const account = ads.data?.account;
  // After a conflict the open question shows what Meta has now.
  const asked = asking && asking.what !== 'new' ? ads.data?.campaigns.find(({ external_campaign_id: id }) => id === asking.campaign.external_campaign_id) ?? asking.campaign : undefined;
  const ask = (next: Asking) => { setNotice(undefined); setAsking(next); };
  const done = (said: ReactNode) => { setAsking(undefined); setNotice(said); };

  return <>
    <Loaded query={ads} loading="A carregar as campanhas da Meta…"
      // Why the connection doesn't work is for the administration, and trying again changes nothing.
      failed={ads.error instanceof ApiError && ads.error.status === 400 ? ads.error.message : 'Não foi possível carregar as campanhas da Meta.'}>{({ account, campaigns }) => <>
      <div className="work-toolbar">
        <div className="toolbar-count"><strong role="status">{campaigns.length} {campaigns.length === 1 ? 'campanha' : 'campanhas'}</strong></div>
        <button className="primary-button" type="button" onClick={() => ask({ what: 'new' })}>
          <span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M12 3v18M3 12h18" /></svg>Nova campanha</span>
        </button>
      </div>
      <div className="page-notice" role="status">{notice && <p className="booking-notice">{notice}</p>}</div>
      {!account.active && <p className="booking-notice">A conta de anúncios está desativada na Meta: nenhuma campanha aparece a ninguém. Veja porquê no Gestor de anúncios.</p>}
      <div className="records frame" role="region" aria-label="Campanhas na Meta, deslocável na horizontal" tabIndex={0}>
        <table aria-label="Campanhas na Meta">
          <thead><tr>{['Campanha', 'Objetivo', 'Estado', 'Orçamento', 'Ações'].map((heading) => <th scope="col" key={heading}>{heading}</th>)}</tr></thead>
          <tbody>{campaigns.map((campaign) => {
            const change = campaign.status === 'ACTIVE' ? 'Pausar' : campaign.status === 'PAUSED' && 'Retomar', state = adState(campaign);
            return <tr key={campaign.external_campaign_id}>
              <td><strong>{campaign.name}</strong></td>
              <td>{objectiveLabel(campaign.objective)}</td>
              <td><span className="badge"><i className="ad-dot" data-state={state} aria-hidden="true" />{adStateLabel(state)}</span></td>
              <td>{budgetLabel(campaign, account.currency)}</td>
              <td>
                <button className="text-action" type="button" aria-label={`Editar ${campaign.name}`} onClick={() => ask({ what: 'edit', campaign })}>Editar</button>
                {change && <button className="text-action" type="button" aria-label={`${change} ${campaign.name}`} onClick={() => ask({ what: 'status', campaign })}>{change}</button>}
                <a className="text-action" href={managerLink(account.account_id, campaign)} aria-label={`Abrir ${campaign.name} no Gestor de anúncios`} {...outside}>Gestor ↗</a>
              </td>
            </tr>;
          })}</tbody>
        </table>
        {!campaigns.length && <p className="empty">Ainda não há campanhas na Meta.</p>}
      </div>
      <p className="campaign-note">Uma campanha só aparece a alguém quando está ativa e tem um conjunto de anúncios e um anúncio, com público, local e imagem. Esses fazem-se no Gestor de anúncios.</p>
      <a className="text-action ad-manager" href={managerLink(account.account_id)} {...outside}>Abrir o Gestor de anúncios ↗</a>
      <details className="ad-link">
        <summary>Saber de que campanha veio cada contacto</summary>
        <p>Em cada anúncio que abre a nossa página, ponha isto nos parâmetros de URL. É igual em todas as campanhas.</p>
        <code>{'utm_source=meta&utm_medium=paid&utm_campaign={{campaign.id}}'}</code>
      </details>
    </>}</Loaded>
    <Refused.Provider value={refusalOf(ads)}>{account && asking?.what === 'new' && <NewAdCampaign account={account} onClose={() => setAsking(undefined)} onCreated={(made) =>
      done(<>Campanha criada, em pausa. <a href={managerLink(account.account_id, made)} {...outside}>Criar o anúncio no Gestor de anúncios ↗</a></>)} />}
    {account && asked && asking?.what === 'edit' && <EditAdCampaign campaign={asked} account={account} onClose={() => setAsking(undefined)} onSaved={() => done('Campanha guardada.')} />}
    {account && asked && asking?.what === 'status' && <AdStatusDialog campaign={asked} currency={account.currency} onClose={() => setAsking(undefined)} onDone={done} />}</Refused.Provider>
  </>;
}
