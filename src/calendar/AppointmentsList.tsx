import type { DemoAppointment } from './demoAppointments';

// Adapted from TEE-56/doctor-appointment's five-column appointment table.
export function AppointmentsList({ appointments, month, selectedId, onSelect }: {
  appointments: readonly (DemoAppointment & { date: string; time: string })[];
  month: string;
  selectedId: string | null;
  onSelect: (id: string, trigger: HTMLButtonElement) => void;
}) {
  return (
    <div className="appointments-scroll" role="region" aria-label="Lista de compromissos, deslocável na horizontal" tabIndex={0}>
      <table className="appointments-table" aria-label={`Lista de compromissos — ${month}`}>
        <thead>
          <tr>{['Data', 'Hora', 'Contacto', 'Consulta', 'Estado'].map((heading) => (
            <th scope="col" key={heading}>{heading}</th>
          ))}</tr>
        </thead>
        <tbody>
          {appointments.map((appointment) => (
            <tr key={appointment.id}>
              <td><time dateTime={appointment.date}>{appointment.date.split('-').reverse().join('/')}</time></td>
              <td><time dateTime={appointment.startsAt}>{appointment.time}</time></td>
              <td><button type="button" className="appointment-link" aria-label={`${appointment.time} ${appointment.service} — ${appointment.contact}`}
                aria-expanded={selectedId === appointment.id} aria-controls={selectedId === appointment.id ? 'appointment-details' : undefined}
                onClick={(event) => onSelect(appointment.id, event.currentTarget)}>{appointment.contact}</button></td>
              <td>{appointment.service}</td>
              <td><span className="appointment-state">{appointment.syncLabel ?? appointment.status}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
