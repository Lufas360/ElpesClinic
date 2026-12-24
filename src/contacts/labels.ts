import type { LeadSource } from '../api/queries';

// In the order staff filter by. Typed by the contract: a new source without a label fails the build.
const sources: Record<LeadSource, string> = {
  WHATSAPP: 'WhatsApp',
  INSTAGRAM: 'Instagram',
  MESSENGER: 'Messenger',
  LANDING_PAGE: 'Landing page',
  WEBSITE_FORM: 'Formulário do site',
  META_LEAD_FORM: 'Formulário Meta',
  MANUAL: 'Manual',
  GT_IMPORT: 'Importação GT',
};

export const sourceOptions = Object.entries(sources) as [LeadSource, string][];
const sourceLabels = new Map<string, string>(sourceOptions);

/** Where a contact came from. The code comes from the server, so an unknown one says so. */
export const sourceLabel = (code: string) => sourceLabels.get(code) ?? 'Origem desconhecida';
