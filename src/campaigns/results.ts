import type { Schemas } from '../api/client';

type Row = Schemas['CampaignSummary'];
type Numbers = Schemas['AdCampaignMetrics'];

/** Meta's id of an ad campaign. */
export const metaId = (row: Row) => row.source_system === 'META' ? row.external_campaign_id : null;

/** The rows of each campaign, one for each source that its people came from. */
export function byCampaign(rows: Row[]) {
  const campaigns = new Map<string | null, Row[]>();
  for (const row of rows) {
    const key = row.campaign ?? metaId(row);
    campaigns.set(key, [...campaigns.get(key) ?? [], row]);
  }
  return [...campaigns.values()];
}

/** The same with the ad campaigns that were shown to people and brought nobody. They come last, the
 * one that spent most first. */
export function withAds(rows: Row[], ads: Numbers[] = []): Row[] {
  const listed = new Set(rows.map(metaId));
  const others = ads.filter((ad) => !listed.has(ad.external_campaign_id) && ad.spend_cents + ad.reach + ad.clicks > 0);
  return [...rows, ...others.sort((a, b) => b.spend_cents - a.spend_cents).map((ad) => ({
    campaign: null, label: ad.name, source_system: 'META' as const, external_campaign_id: ad.external_campaign_id, source: null, leads: 0, booked: 0, attended: 0,
  }))];
}
