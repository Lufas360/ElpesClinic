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
          {appointments.map((appt, idx) => (
            <tr key={idx}>
              <td>{appt.date}</td>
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
        <p className="empty">A agenda real ainda não está ligada. Não há consultas para apresentar.</p>
      )}
    </div>
  );
}
