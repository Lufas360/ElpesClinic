import type { Schemas } from '../api/client';

type Row = Schemas['CampaignSummary'];

/** The rows of each campaign, one for each source that its people came from. */
export function byCampaign(rows: Row[]) {
  const campaigns = new Map<string | null, Row[]>();
  for (const row of rows) campaigns.set(row.campaign, [...campaigns.get(row.campaign) ?? [], row]);
  return [...campaigns.values()];
}
