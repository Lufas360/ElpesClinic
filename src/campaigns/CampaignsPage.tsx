import { useState } from 'react';
import { useCampaignSummary } from '../api/queries';
import { sourceLabel } from '../contacts/labels';
import Loaded from '../ui/Loaded';
import { shownDay } from '../ui/time';
import '../ui/workspace.css';
import AdCampaigns from './AdCampaigns';
import './campaigns.css';
import { periodOf, periods, type PeriodName } from './periods';
import { byCampaign } from './results';

const percent = new Intl.NumberFormat('pt-PT', { style: 'percent', maximumFractionDigits: 0 });
const share = (part: number, whole: number) => percent.format(whole ? part / whole : 0);

/** Where contacts come from and what comes of them (RF-27), and the clinic's ads (RF-28). Those are
 * asked of Meta only when somebody wants to see them. */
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

  return <>
    <div className="work-toolbar campaign-period">
      <div className="toolbar-count"><strong>{shownDay(start)} a {shownDay(end)}</strong></div>
      <div className="segments" role="group" aria-label="Período">{periods.map(([code, label]) =>
        <button key={code} type="button" aria-pressed={period === code} onClick={() => onPeriod(code)}>{label}</button>)}</div>
    </div>
    <Loaded query={summary} loading="A carregar as campanhas…" failed="Não foi possível carregar as campanhas.">{(rows) => {
      const total = (field: 'leads' | 'booked' | 'attended') => rows.reduce((sum, row) => sum + row[field], 0);
      return <>
        <div className="stats campaign-totals" role="group" aria-label="Totais">
          <Total label="Contactos" value={total('leads')} />
          <Total label="Marcaram" value={total('booked')} note={`${share(total('booked'), total('leads'))} dos contactos`} />
          <Total label="Compareceram" value={total('attended')} note={`${share(total('attended'), total('leads'))} dos contactos`} />
        </div>
        <div className="records frame" role="region" aria-label="Campanhas e origens, deslocável na horizontal" tabIndex={0}>
          <table className="campaign-table" aria-label="Campanhas">
            <thead><tr>{['Campanha', 'Origem', 'Contactos', 'Marcaram', 'Compareceram'].map((heading, index) =>
              <th scope="col" className={index > 1 ? 'number' : undefined} key={heading}>{heading}</th>)}</tr></thead>
            <tbody>{byCampaign(rows).flatMap((sources) => sources.map((row, index) => <tr key={`${row.campaign} ${row.source}`}>
              {!index && <td className="campaign-name" rowSpan={sources.length}>{!row.source_system ? <span className="muted">{row.label}</span>
                : <><strong>{row.label}</strong>{row.source_system === 'META' && <> <small>Meta</small></>}</>}</td>}
              <td>{row.source === null ? '–' : <span className="badge">{sourceLabel(row.source)}</span>}</td>
              <td className="number">{row.leads}</td>
              {(['booked', 'attended'] as const).map((field) => <td key={field} className="number">{row[field]}<small>{row.leads > 0 && share(row[field], row.leads)}</small></td>)}
            </tr>))}</tbody>
          </table>
          {!rows.length && <p className="empty">Ninguém chegou neste período.</p>}
        </div>
        <p className="campaign-note">Contam-se as pessoas cujo primeiro contacto foi neste período, e as consultas que marcaram desde então. Uma consulta sem presença registada não conta como comparência.</p>
      </>;
    }}</Loaded>
  </>;
}

function Total({ label, value, note }: { label: string; value: number; note?: string }) {
  return <div className="stat frame"><p className="stat-label">{label}</p><p className="stat-value">{value}</p>{note && <p className="stat-note">{note}</p>}</div>;
}
