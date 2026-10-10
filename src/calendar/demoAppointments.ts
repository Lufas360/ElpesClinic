// Synthetic contacts and slots from frontend-preview/app.js; no provider data.
export interface DemoAppointment {
  id: string;
  contact: string;
  service: string;
  startsAt: string;
  status: 'Confirmado' | 'Compareceu';
}

const contacts = [
  ['Mariana Costa', 'Consulta de avaliação'], ['João Mendes', 'Pedido de informação'],
  ['Sofia Almeida', 'Consulta de avaliação'], ['Pedro Santos', 'Primeira consulta'],
  ['Beatriz Sousa', 'Consulta de seguimento'], ['Tiago Ferreira', 'Consulta de avaliação'],
  ['Inês Martins', 'Consulta de avaliação'], ['Miguel Oliveira', 'Primeira consulta'],
  ['Leonor Silva', 'Consulta de seguimento'], ['Duarte Reis', 'Pedido de informação'],
  ['Clara Ramos', 'Primeira consulta'],
] as const;

function appointment(day: number, utcHour: number, contactIndex: number,
  status: DemoAppointment['status'] = 'Confirmado', minute = 0, service?: string): DemoAppointment {
  const startsAt = new Date(Date.UTC(2026, 8, day, utcHour, minute)).toISOString().replace('.000Z', 'Z');
  return { id: `demo-${startsAt}`, startsAt, contact: contacts[contactIndex][0],
    service: service ?? contacts[contactIndex][1], status };
}

// These September fixtures use UTC instants; Lisbon's display offset is handled by Intl.
export const demoAppointments: readonly DemoAppointment[] = [
  appointment(24, 8, 0), appointment(24, 9, 1, 'Confirmado', 0, 'Primeira consulta'),
  appointment(24, 10, 2, 'Confirmado', 30), appointment(24, 13, 4),
  ...[1, 3, 7, 9, 10, 14, 16, 17, 21, 23, 28, 30].flatMap((day, index) =>
    Array.from({ length: index % 3 + 1 }, (_, slot) =>
      appointment(day, 8 + slot * 2, (index + slot) % contacts.length,
        index === 0 ? 'Compareceu' : 'Confirmado'))),
].sort((a, b) => a.startsAt.localeCompare(b.startsAt));
