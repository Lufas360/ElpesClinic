import type { Schemas } from '../api/client';
import { words } from '../ui/words';

/** Where a conversation takes place. */
export const { label: channelLabel } = words<Schemas['Conversation']['provider']>({
  WHATSAPP: 'WhatsApp',
  INSTAGRAM: 'Instagram',
  MESSENGER: 'Messenger',
}, 'Canal desconhecido');

/** Who has to act next, in a conversation or a task (RF-07). */
export const { label: waitingOnLabel } = words<Schemas['Conversation']['waiting_on']>({
  CLINIC: 'Aguarda clínica',
  CONTACT: 'Aguarda contacto',
  NONE: 'Sem ação pendente',
}, 'Sem ação pendente');

/** The same where there is little room, or to choose from. */
export const { label: waitingOnShortLabel } = words<Schemas['Conversation']['waiting_on']>({
  CLINIC: 'Clínica',
  CONTACT: 'Contacto',
  NONE: 'Sem ação',
}, 'Sem ação');
