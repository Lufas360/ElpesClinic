import { useState } from 'react';
import { ApiError, mayNotSee } from '../api/client';
import { useAdMetrics, useCampaignSummary } from '../api/queries';
import Loaded, { StaleNotice } from '../ui/Loaded';
import { dayAndTime, shownDay } from '../ui/time';
import '../ui/workspace.css';
import { sourceLabel } from '../contacts/labels';
import AdCampaigns from './AdCampaigns';
import './campaigns.css';
import { money } from './money';
import { periodOf, periods, type PeriodName } from './periods';
import { byCampaign, metaId, withAds } from './results';

const amount = new Intl.NumberFormat('pt-PT');
const percent = new Intl.NumberFormat('pt-PT', { style: 'percent', maximumFractionDigits: 0 });
const share = (part: number, whole: number) => percent.format(whole ? part / whole : 0);

/** Where contacts come from, what comes of them and what that cost (RF-27, RF-29), and the clinic's
 * ads (RF-28), which are asked of Meta only when somebody wants to see them. */
export default function CampaignsPage() {
  const [view, setView] = useState<'results' | 'ads'>('results');
  const [period, setPeriod] = useState<PeriodName>('month');

  return <section className="work-page" aria-labelledby="campaigns-heading">
    <div className="page-heading">
      <div>
        <h1 id="campaigns-heading">Campanhas</h1>
        <p className="description">De onde chegam os contactos e o que acontece a seguir.</p>
      </div>
    </div>
    <div className="workspace-tabs" role="group" aria-label="Vista das campanhas">{([['results', 'Contactos por campanha'], ['ads', 'Anúncios na Meta']] as const).map(([code, label]) =>
      <button key={code} className={view === code ? 'active' : undefined} type="button" aria-pressed={view === code} onClick={() => setView(code)}>{label}</button>)}</div>
    {view === 'results' ? <Results period={period} onPeriod={setPeriod} /> : <AdCampaigns />}
  </section>;
}

function Results({ period, onPeriod }: { period: PeriodName; onPeriod: (period: PeriodName) => void }) {
  const { start, end } = periodOf(period, Date.now());
  const summary = useCampaignSummary(start, end);
  const metrics = useAdMetrics(start, end);
  const counted = mayNotSee(metrics.error) ? undefined : metrics.data;
  const unknown = metrics.isPending ? '…' : '–';
  const notSetUp = metrics.error instanceof ApiError && metrics.error.code === 'meta_not_configured';
  const spent = (cents: number) => money(cents, counted!.currency);

  return <>
    <div className="work-toolbar campaign-period">
      <div className="toolbar-count"><strong>{shownDay(start)} a {shownDay(end)}</strong></div>
      <div className="segments" role="group" aria-label="Período">{periods.map(([code, label]) =>
        <button key={code} type="button" aria-pressed={period === code} onClick={() => onPeriod(code)}>{label}</button>)}</div>
    </div>
    <Loaded query={summary} loading="A carregar as campanhas…" failed="Não foi possível carregar as campanhas.">{(people) => {
      const rows = withAds(people, counted?.campaigns);
      const total = (field: 'leads' | 'booked' | 'attended', among = rows) => among.reduce((sum, row) => sum + row[field], 0);
      const hasAds = rows.some(({ source_system: system }) => system === 'META');
      const ads = new Map(counted?.campaigns.map((ad) => [ad.external_campaign_id, ad]));
      const adOf = (row: (typeof rows)[number]) => ads.get(metaId(row) ?? '');
      const spending = counted?.campaigns.reduce((sum, ad) => sum + ad.spend_cents, 0);
      const fromAds = total('leads', rows.filter(adOf));
      return <>
        {metrics.error && (hasAds || !notSetUp) && <StaleNotice reading={metrics.isFetching} onRetry={() => { void metrics.refetch(); }}>
          {counted ? 'Os números da Meta podem estar desatualizados.' : 'Não foi possível ler os números da Meta.'}
          {metrics.error instanceof ApiError && (metrics.error.status === 400 || mayNotSee(metrics.error)) && ` ${metrics.error.message}`}
        </StaleNotice>}
        <div className={`stats campaign-totals${hasAds ? '' : ' of-three'}`} role="group" aria-label="Totais">
          <Total label="Contactos" value={total('leads')} />
          <Total label="Marcaram" value={total('booked')} note={`${share(total('booked'), total('leads'))} dos contactos`} />
          <Total label="Compareceram" value={total('attended')} note={`${share(total('attended'), total('leads'))} dos contactos`} />
          {hasAds && <Total label="Gasto em anúncios" value={spending === undefined ? unknown : spent(spending)}
            note={spending === undefined ? undefined : fromAds ? `${spent(spending / fromAds)} por contacto dos anúncios` : 'Ninguém chegou dos anúncios'} />}
        </div>
        <div className="records frame" role="region" aria-label="Campanhas e origens, deslocável na horizontal" tabIndex={0}>
          <table className="campaign-table" aria-label="Campanhas">
            <thead><tr>{['Campanha', 'Origem', ...hasAds ? ['Gasto', 'Alcance', 'Cliques'] : [], 'Contactos', 'Marcaram', 'Compareceram', ...hasAds ? ['Custo por contacto'] : []].map((heading, index) =>
              <th scope="col" className={index > 1 ? 'number' : undefined} key={heading}>{heading}</th>)}</tr></thead>
            <tbody>{byCampaign(rows).flatMap((sources) => {
              const [campaign] = sources, ad = adOf(campaign), came = total('leads', sources);
              const none = campaign.source_system === 'META' ? unknown : '–';
              // Meta counts a campaign as a whole.
              const whole = (values: string[]) => values.map((value, index) => <td key={index} className="number" rowSpan={sources.length}>{value}</td>);
              return sources.map((row, index) => <tr key={`${row.campaign ?? row.external_campaign_id} ${row.source}`}>
                {!index && <td className="campaign-name" rowSpan={sources.length}>{!row.source_system ? <span className="muted">{row.label}</span>
                  : <><strong>{row.label}</strong>{row.source_system === 'META' && <> <small>Meta</small></>}</>}</td>}
                <td>{row.source === null ? '–' : <span className="badge">{sourceLabel(row.source)}</span>}</td>
                {hasAds && !index && <>{whole(ad ? [spent(ad.spend_cents), amount.format(ad.reach), amount.format(ad.clicks)] : [none, none, none])}</>}
                <td className="number">{row.leads}</td>
                {(['booked', 'attended'] as const).map((field) => <td key={field} className="number">{row[field]}<small>{row.leads > 0 && share(row[field], row.leads)}</small></td>)}
                {hasAds && !index && <>{whole([!ad ? none : came ? spent(ad.spend_cents / came) : '–'])}</>}
              </tr>);
            })}</tbody>
          </table>
          {!rows.length && <p className="empty">Ninguém chegou neste período.</p>}
        </div>
        <p className="campaign-note">Contam-se as pessoas cujo primeiro contacto foi neste período, e as consultas que marcaram desde então. Uma consulta sem presença registada não conta como comparência.</p>
        {hasAds && (counted ? <p className="campaign-note">Gasto, alcance e cliques na ligação são da Meta, lidos em {dayAndTime(new Date(counted.readAt).toISOString())}. A Meta pode corrigi-los durante 28 dias, e de uma campanha arquivada não os dá.</p>
          : metrics.isPending && <p className="campaign-note" role="status">A ler os números da Meta…</p>)}
      </>;
    }}</Loaded>
  </>;
}

function Total({ label, value, note }: { label: string; value: number | string; note?: string }) {
  return <div className="stat frame"><p className="stat-label">{label}</p><p className="stat-value">{value}</p>{note && <p className="stat-note">{note}</p>}</div>;
}
