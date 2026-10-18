// Tem de ter a palavra "export" aqui!
export interface Appointment {
  id?: string;
  contactId?: string;
  contactSource?: string;
  contactStage?: string | null;
  date: string;
  time: string;
  name: string;
  service: string;
  status: string;
  durationMinutes?: number;
  owner?: string;
  calendar?: string;
  guests?: string[];
  room?: string;
  origin?: string;
}
// Define as props que o componente vai receber
interface AppointmentsListProps {
  appointments: Appointment[];
  onSelect: (appointment: Appointment, trigger: HTMLButtonElement) => void;
}

export function AppointmentsList({ appointments, onSelect }: AppointmentsListProps) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>DATA</th>
            <th>HORA</th>
            <th>CONTACTO</th>
            <th>CONSULTA</th>
            <th>ESTADO</th>
          </tr>
        </thead>
        <tbody>
          {appointments.map((appt) => (
            <tr key={`${appt.date}-${appt.time}-${appt.name}`}>
              <td>{new Date(`${appt.date}T12:00:00`).toLocaleDateString('pt-PT')}</td>
              <td>{appt.time}</td>
              <td>
                <button type="button" onClick={(event) => onSelect(appt, event.currentTarget)}>{appt.name} ↗</button>
              </td>
              <td>{appt.service}</td>
              <td>
                <span className="chip">{appt.status}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      
      {/* Mensagem caso não existam consultas */}
      {appointments.length === 0 && (
        <p className="empty">Não existem consultas neste mês.</p>
      )}
    </div>
  );
}
