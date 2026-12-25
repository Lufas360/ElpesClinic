import { api, unwrap, type Schemas } from './client';

/** Makes a campaign on Meta, paused. The page chooses the id: see `useSendOnce`. */
export const createAdCampaign = (body: Schemas['NewAdCampaignRequest']) =>
  unwrap(api.POST('/api/v1/campaigns/ads', { body }));

/** Changes only the given values. The same change again confirms one whose answer was lost. */
export const changeAdCampaign = (id: string, body: Schemas['PatchedAdCampaignChangeRequest']) =>
  unwrap(api.PATCH('/api/v1/campaigns/ads/{campaign_id}', { params: { path: { campaign_id: id } }, body }));
