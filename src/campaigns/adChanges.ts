import { useQueryClient } from '@tanstack/react-query';
import { changeAdCampaign } from '../api/ads';
import type { Schemas } from '../api/client';
import { queryKeys } from '../api/queries';
import { useSave } from '../api/useSave';

type AdCampaign = Schemas['AdCampaign'];
type List = Schemas['AdCampaignList'];

/** Puts a campaign in the list as Meta just confirmed it, instead of asking Meta for all of them.
 * Its numbers are asked for again when somebody looks at them. */
export function useShowAdCampaign() {
  const client = useQueryClient();
  return (changed: AdCampaign) => {
    client.setQueryData<List>(queryKeys.ads, (list) => {
      const at = list?.campaigns.findIndex(({ external_campaign_id: id }) => id === changed.external_campaign_id);
      return list && { ...list, campaigns: at === -1 ? [changed, ...list.campaigns] : list.campaigns.map((row, index) => index === at ? changed : row) };
    });
    void client.invalidateQueries({ queryKey: ['ad-metrics'] });
  };
}

/** Changes one campaign on Meta. When the answer is lost or someone was faster, it looks at what
 * Meta has now, so that staff see that before they try again. */
export function useAdChange(campaign: AdCampaign) {
  const client = useQueryClient();
  const show = useShowAdCampaign();
  const { save, ...state } = useSave();
  const id = campaign.external_campaign_id;

  /** Answers whether Meta has it now. */
  const change = (changes: Omit<Schemas['PatchedAdCampaignChangeRequest'], 'version'>) =>
    save(async () => show(await changeAdCampaign(id, { version: campaign.version, ...changes })), async () => {
      await client.refetchQueries({ queryKey: queryKeys.ads });
      void client.invalidateQueries({ queryKey: ['ad-metrics'] });
      const now = client.getQueryData<List>(queryKeys.ads)?.campaigns.find(({ external_campaign_id }) => external_campaign_id === id);
      return now !== undefined && Object.entries(changes).every(([field, value]) => now[field as keyof AdCampaign] === value);
    });
  return { ...state, change };
}
