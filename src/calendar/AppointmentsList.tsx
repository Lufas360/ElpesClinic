import type { DemoAppointment } from './demoAppointments';

// Adapted from TEE-56/doctor-appointment's five-column appointment table.
export function AppointmentsList({ appointments, month }: {
  appointments: readonly (DemoAppointment & { date: string; time: string })[];
  month: string;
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
              <td>{appointment.contact}</td>
              <td>{appointment.service}</td>
              <td><span className="appointment-state">{appointment.status}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
