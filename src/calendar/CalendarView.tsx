import './calendar.css';

// Fixed demonstration clock, shared with the design reference and app shell.
const demoToday = '2026-09-24';
const year = 2026;
const month = 8;
const firstWeekday = new Date(Date.UTC(year, month, 1)).getUTCDay();
const daysInMonth = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
const weekCount = Math.ceil((firstWeekday + daysInMonth) / 7);
const dateLabel = new Intl.DateTimeFormat('pt-PT', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Europe/Lisbon',
});
const weeks = Array.from({ length: weekCount }, (_, week) =>
  Array.from({ length: 7 }, (_, weekday) => {
    const date = new Date(Date.UTC(year, month, week * 7 + weekday - firstWeekday + 1, 12));
    const key = date.toISOString().slice(0, 10);
    return {
      key, day: date.getUTCDate(), label: dateLabel.format(date),
      outside: date.getUTCMonth() !== month, today: key === demoToday,
    };
  }),
);

export default function CalendarView() {
  return (
    <section className="agenda-page" aria-labelledby="agenda-heading">
      <div className="page-heading">
        <div>
          <p className="eyebrow">ELPES CLINIC / ESPAÇO DA EQUIPA</p>
          <h1 id="agenda-heading">Agenda</h1>
          <p className="description">Consultas, disponibilidade e acompanhamento da equipa.</p>
        </div>
      </div>
      <div className="agenda-view-label"><span>Vista de calendário</span></div>
      <div className="agenda-toolbar">
        <h2 id="calendar-month">Setembro de 2026</h2>
        <p><i className="status-dot" aria-hidden="true" />Consultas · Europe/Lisbon</p>
      </div>
      <div className="month-scroll" role="region" aria-label="Calendário mensal, deslocável na horizontal" tabIndex={0}>
        <table className="month-calendar" aria-labelledby="calendar-month">
          <thead>
            <tr>{['Dom.', 'Seg.', 'Ter.', 'Qua.', 'Qui.', 'Sex.', 'Sáb.'].map((day) => (
              <th scope="col" key={day}>{day}</th>
            ))}</tr>
          </thead>
          <tbody>
            {weeks.map((week) => (
              <tr key={week[0].key}>
                {week.map((date) => (
                  <td key={date.key} className={`${date.outside ? 'outside' : ''}${date.today ? ' today' : ''}`}>
                    <div className="month-day">
                      <time dateTime={date.key} aria-label={date.label} aria-current={date.today ? 'date' : undefined}>
                        {date.day}
                      </time>
                    </div>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="agenda-empty">Nenhuma consulta neste mês.</p>
      <p className="description">Demonstração: ainda não é possível marcar consultas.</p>
    </section>
  );
}
