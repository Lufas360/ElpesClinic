import { useState } from 'react';
import App from '../App';
import CalendarView from '../calendar/CalendarView';
import { demoAppointments, type DemoAppointment } from '../calendar/demoAppointments';
import { demoContacts, type DemoContact } from '../calendar/demoContacts';
import { ApiProvider } from '../api/provider';

// Retain the original reference/demo interaction tests independently of connected API tests.
export default function TestApp() {
  const [appointments, setAppointments] = useState<readonly DemoAppointment[]>(demoAppointments);
  const [contacts, setContacts] = useState<readonly DemoContact[]>(demoContacts);
  return <ApiProvider><App renderAgenda={(query) => <CalendarView query={query} records={appointments} contacts={contacts}
    onCreate={(appointment) => {
      const contactId = `session-contact-${appointment.id}`;
      setContacts((records) => [...records, { id: contactId, name: appointment.contact, interest: appointment.service, stage: 'Novo contacto' }]);
      setAppointments((records) => [...records, { ...appointment, contactId }]);
    }} onStageChange={(id, stage) => setContacts((records) => records.map((contact) => contact.id === id ? { ...contact, stage } : contact))}
    onStatusChange={(id, status) => setAppointments((records) => records.map((appointment) => appointment.id === id ? { ...appointment, status } : appointment))}
  />} /></ApiProvider>;
}
