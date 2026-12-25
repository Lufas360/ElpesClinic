import type { Schemas } from '../api/client';
import { words } from '../ui/words';
import { money } from './money';

/** What staff can choose for a new campaign. */
const objectives: Record<Schemas['ObjectiveEnum'], string> = {
  OUTCOME_LEADS: 'Contactos', OUTCOME_TRAFFIC: 'Tráfego', OUTCOME_ENGAGEMENT: 'Interação', OUTCOME_AWARENESS: 'Notoriedade',
};
export const { options: objectiveOptions } = words(objectives, '');
/** Those made in Ads Manager can be for something else. */
export const { label: objectiveLabel } = words<string>({
  ...objectives, OUTCOME_SALES: 'Vendas', OUTCOME_APP_PROMOTION: 'Promoção de aplicação',
}, 'Outro objetivo');

/** How a campaign is: what people chose, and what Meta makes of one that should run. */
export const adState = ({ status, delivery }: Pick<Schemas['AdCampaign'], 'status' | 'delivery'>) => status === 'ACTIVE' ? delivery : status;
export const { label: adStateLabel } = words<string>({
  ACTIVE: 'Ativa', PAUSED: 'Em pausa', IN_PROCESS: 'Em processamento', WITH_ISSUES: 'Com problemas',
}, 'Estado desconhecido');

type Budget = Pick<Schemas['AdCampaign'], 'daily_budget_cents' | 'lifetime_budget_cents'>;

export function budgetLabel({ daily_budget_cents: daily, lifetime_budget_cents: total }: Budget, currency: string) {
  if (daily !== null) return `${money(daily, currency)} por dia`;
  return total !== null ? `${money(total, currency)} no total` : 'Nos conjuntos de anúncios';
}

/** Meta spends a daily budget on average: more on some days, never over seven times it in a week. */
export const weeklyMaximum = (daily: number, currency: string) => `no máximo ${money(7 * daily, currency)} por semana`;

/** What a campaign that runs spends, to finish a sentence. */
export function spending({ daily_budget_cents: daily, lifetime_budget_cents: total }: Budget, currency: string) {
  if (daily !== null) return `gasta em média ${money(daily, currency)} por dia, ${weeklyMaximum(daily, currency)}`;
  return total !== null ? `gasta até ${money(total, currency)} no total` : 'gasta o orçamento dos conjuntos de anúncios';
}
