import type { Schemas } from '../api/client';
import type { LeadSource } from '../api/queries';
import { stateLabels } from '../calendar/agendaView';
import { words } from '../ui/words';

/** Where a contact came from. */
export const { options: sourceOptions, label: sourceLabel } = words<LeadSource>({
  WHATSAPP: 'WhatsApp',
  INSTAGRAM: 'Instagram',
  MESSENGER: 'Messenger',
  LANDING_PAGE: 'Landing page',
  WEBSITE_FORM: 'Formulário do site',
  META_LEAD_FORM: 'Formulário Meta',
  MANUAL: 'Manual',
  GT_IMPORT: 'Importação GT',
}, 'Origem desconhecida');

/** Where a contact is in the journey (RF-06), in the order of the board. */
export const { options: stageOptions, label: stageLabel } = words<Schemas['JourneyStageEnum']>({
  NOVO_CONTACTO: 'Novo contacto',
  PENDENCIA: 'Pendência',
  ACOMPANHAMENTO: 'Acompanhamento',
  PRIMEIRA_CONSULTA_MARCADA: '1ª consulta marcada',
  FALTOU: 'Faltou',
  REALIZADA: 'Realizada',
  DESISTIU: 'Desistiu',
}, 'Etapa desconhecida');

/** How an appointment stands, in the words of the Agenda. */
export const { label: appointmentStateLabel } = words<Schemas['AppointmentStateEnum']>(stateLabels, 'Estado desconhecido');

/** What moved a contact in the journey. */
export const { label: stepSourceLabel } = words<Schemas['StageChangeSourceEnum']>({
  MANUAL: 'Manual',
  LEAD_INTAKE: 'Entrada de lead',
  ATTENDANCE: 'Presença na consulta',
  IMPORT: 'Importação',
  MERGE: 'Fusão de contactos',
}, 'Origem desconhecida');
