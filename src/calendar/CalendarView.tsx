import React, { useState } from 'react';
import { AppointmentsList } from './AppointmentsList';
import type { Appointment } from './AppointmentsList';

// Dados de demonstração estáticos para preencher a lista (iguais aos da sua imagem)
const mockAppointments: Appointment[] = [
  { date: '01/09/2026', time: '09:00', name: 'Mariana Costa', service: 'Consulta de avaliação', status: 'COMPARECEU' },
  { date: '03/09/2026', time: '09:00', name: 'João Mendes', service: 'Pedido de informação', status: 'CONFIRMADO' },
  { date: '03/09/2026', time: '11:00', name: 'Sofia Almeida', service: 'Consulta de avaliação', status: 'CONFIRMADO' },
  { date: '07/09/2026', time: '09:00', name: 'Sofia Almeida', service: 'Consulta de avaliação', status: 'CONFIRMADO' },
  { date: '07/09/2026', time: '11:00', name: 'Pedro Santos', service: 'Primeira consulta', status: 'CONFIRMADO' },
  { date: '07/09/2026', time: '13:00', name: 'Beatriz Sousa', service: 'Consulta de seguimento', status: 'CONFIRMADO' },
  { date: '09/09/2026', time: '09:00', name: 'Pedro Santos', service: 'Primeira consulta', status: 'CONFIRMADO' },
  { date: '10/09/2026', time: '09:00', name: 'Beatriz Sousa', service: 'Consulta de seguimento', status: 'CONFIRMADO' },
  { date: '10/09/2026', time: '11:00', name: 'Tiago Ferreira', service: 'Consulta de avaliação', status: 'CONFIRMADO' },
  { date: '14/09/2026', time: '09:00', name: 'Tiago Ferreira', service: 'Consulta de avaliação', status: 'CONFIRMADO' }
];

export default function CalendarView() {
  // Estado para controlar que aba está selecionada
  const [agendaView, setAgendaView] = useState<'Mês' | 'Lista'>('Lista');

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Calendários</h1>
          <p className="description">Consultas, disponibilidade e acompanhamento da equipa.</p>
        </div>
        <button className="primary-button" type="button">
          <span>＋ Nova consulta</span>
        </button>
      </div>

      {/* Abas superiores */}
      <div className="workspace-tabs">
        <button
          className={agendaView === 'Mês' ? 'active' : ''}
          onClick={() => setAgendaView('Mês')}
        >
          Vista de calendário
        </button>
        <button
          className={agendaView === 'Lista' ? 'active' : ''}
          onClick={() => setAgendaView('Lista')}
        >
          Lista de compromissos
        </button>
      </div>

      <div className="calendar-layout">
        <section className="calendar-workspace">
          
          {/* Barra de Ferramentas (Toolbar) */}
          <div className="work-toolbar">
            <div className="toolbar-group">
              <button className="control">Hoje</button>
              <button className="control" aria-label="Mês anterior">‹</button>
              <strong className="month-label">Setembro de 2026</strong>
              <button className="control" aria-label="Mês seguinte">›</button>
            </div>
            <label className="toolbar-group">
              <span className="sr-only">Vista da agenda</span>
              <select 
                className="control" 
                value={agendaView} 
                onChange={(e) => setAgendaView(e.target.value as 'Mês' | 'Lista')}
              >
                <option value="Mês">Mês</option>
                <option value="Lista">Lista</option>
              </select>
            </label>
            <span className="calendar-key">
              <i className="dot"></i> Consultas <span className="muted">· Europe/Lisbon</span>
            </span>
          </div>

          {/* Renderização Condicional */}
          {agendaView === 'Mês' ? (
            <div className="month-scroll">
              {/* O SEU CÓDIGO DA GRELHA MENSAL ENTRA AQUI */}
              <div style={{ padding: '20px', textAlign: 'center', color: 'var(--muted)' }}>
                [ Componente original da Vista de Calendário Mensal ]
              </div>
            </div>
          ) : (
            <AppointmentsList appointments={mockAppointments} />
          )}

        </section>
      </div>
    </>
  );
}
