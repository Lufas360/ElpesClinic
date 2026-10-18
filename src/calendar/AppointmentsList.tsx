// Tem de ter a palavra "export" aqui!
export interface Appointment {
  date: string;
  time: string;
  name: string;
  service: string;
  status: string;
}
// Define as props que o componente vai receber
interface AppointmentsListProps {
  appointments: Appointment[];
}

export function AppointmentsList({ appointments }: AppointmentsListProps) {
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
                <button>{appt.name} ↗</button>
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
