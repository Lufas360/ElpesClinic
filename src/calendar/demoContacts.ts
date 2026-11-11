export const journeyStages = ['Novo contacto', 'Pendência', '1ª consulta marcada', 'Faltou à 1ª consulta', '1ª consulta realizada', 'Desistiu'] as const;
export type JourneyStage = (typeof journeyStages)[number];
export const isJourneyStage = (value: string): value is JourneyStage => journeyStages.some((stage) => stage === value);
export interface DemoContact { id: string; name: string; interest: string; channel?: string; stage: JourneyStage }

// Explicit synthetic contact records from frontend-preview/app.js; no name lookup.
const contacts = [
  ['Mariana Costa', 'Consulta de avaliação', 'WhatsApp', 0],
  ['João Mendes', 'Pedido de informação', 'Instagram', 1],
  ['Sofia Almeida', 'Consulta de avaliação', 'Website', 2],
  ['Pedro Santos', 'Primeira consulta', 'Facebook', 0],
  ['Beatriz Sousa', 'Consulta de seguimento', 'WhatsApp', 2],
  ['Tiago Ferreira', 'Consulta de avaliação', 'Landing page', 4],
  ['Inês Martins', 'Consulta de avaliação', 'Instagram', 1],
  ['Miguel Oliveira', 'Primeira consulta', 'Website', 3],
  ['Leonor Silva', 'Consulta de seguimento', 'WhatsApp', 4],
  ['Duarte Reis', 'Pedido de informação', 'Facebook', 5],
  ['Clara Ramos', 'Primeira consulta', 'Website', 1],
] as const;
export const demoContacts: readonly DemoContact[] = contacts.map(([name, interest, channel, stage], index) => ({ id: `demo-contact-${index}`, name, interest, channel, stage: journeyStages[stage] }));
