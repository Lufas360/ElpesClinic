import { useContext, useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { googleCalendarChoices, saveGoogleCalendarSelection, startGoogleOAuth } from '../api/googleCalendar';
import { queryKeys } from '../api/queries';
import { ApiError } from '../api/client';
import NoAccess from '../ui/NoAccess';
import { Refused } from '../ui/refusal';
import { useModal } from '../ui/useModal';
import './appointment-form.css';

export default function CalendarConnectionDialog({ onDismiss, demonstration, connected, reconnectRequired = false }: { onDismiss: () => void; demonstration: boolean; connected: boolean; reconnectRequired?: boolean }) {
  const dialog = useModal(), refusal = useContext(Refused);
  const client = useQueryClient();
  const [selected, setSelected] = useState<string[]>([]);
  const [selectionChanged, setSelectionChanged] = useState(false);
  const choices = useQuery({ queryKey: [...queryKeys.googleConnection, 'calendars'],
    queryFn: googleCalendarChoices, enabled: connected, retry: false });
  useEffect(() => {
    if (choices.data && !selectionChanged) setSelected(choices.data.calendars.filter((item) => item.selected && item.accessible).map((item) => item.id));
  }, [choices.data, selectionChanged]);
  const save = useMutation({ mutationFn: saveGoogleCalendarSelection,
    onSuccess: ({ calendars }) => {
      setSelected(calendars.filter((item) => item.selected && item.accessible).map((item) => item.id));
      setSelectionChanged(false);
      client.invalidateQueries({ queryKey: queryKeys.agenda });
      client.invalidateQueries({ queryKey: [...queryKeys.googleConnection, 'calendars'] });
    }, retry: false });
  useEffect(() => {
    if ((choices.error instanceof ApiError && choices.error.code === 'calendar_authorization_required') ||
        (save.error instanceof ApiError && save.error.code === 'calendar_authorization_required')) {
      client.invalidateQueries({ queryKey: queryKeys.googleConnection });
    }
  }, [choices.error, save.error, client]);
  const authorization = useMutation({
    mutationFn: startGoogleOAuth,
    onSuccess: ({ authorization_url }) => window.location.assign(authorization_url),
    retry: false,
  });

  return <dialog ref={dialog} className="appointment-dialog calendar-connection-dialog frame" aria-labelledby="calendar-connection-title"
    onCancel={(event) => { event.preventDefault(); onDismiss(); }}>
    {refusal && <NoAccess refusal={refusal} titleId="calendar-connection-title" busy={false} onLeave={onDismiss} />}
    <div className="booking-inner" hidden={Boolean(refusal)}>
      <div className="sheet-handle" aria-hidden="true" />
      <button type="button" className="booking-close" aria-label="Fechar janela" onClick={onDismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / GOOGLE CALENDAR</p>
      <h2 id={refusal ? undefined : 'calendar-connection-title'}>{demonstration ? 'Como ligar Google Calendar' : connected ? 'Gerir Google Calendar' : 'Ligar Google Calendar'}</h2>
      <p>Estado: {connected ? 'conta Google pessoal ligada' : reconnectRequired ? 'autorização Google expirada' : 'conta Google pessoal por ligar'}</p>
      <p>{connected ? 'A conta Google autorizou o acesso aos eventos dos seus calendários.' : 'A Google pedirá acesso aos eventos dos seus calendários.'} Esta autorização permite ler e alterar eventos. {connected ? 'Escolha abaixo quais aparecem na Agenda.' : 'Depois poderá escolher quais aparecem na Agenda.'} A sua palavra-passe Google nunca é pedida aqui.</p>
      <p className="booking-note">{demonstration ? 'A ligação real não está disponível na demonstração.' : connected ? 'Pode voltar a ligar a conta se perder o acesso.' : 'Será encaminhado para a Google para autorizar esta ligação.'}</p>
      {authorization.error && <p role="alert">Não foi possível iniciar a ligação Google. Confirme a configuração e tente novamente.</p>}
      {connected && <section aria-label="Calendários Google disponíveis">
        <p>Escolha os calendários que pretende mostrar na sua Agenda.</p>
        {choices.isPending && <p role="status">A carregar calendários…</p>}
        {choices.error && <p role="alert">Não foi possível obter os calendários Google. Tente voltar a ligar a conta.</p>}
        {choices.data?.calendars.some((item) => !item.accessible) && <p role="alert">Perdeu o acesso a um calendário selecionado. Guarde a seleção para o remover ou volte a ligar a conta.</p>}
        {choices.data?.calendars.map((item) => <label key={item.id} className="calendar-choice">
          <input type="checkbox" checked={selected.includes(item.id)} disabled={save.isPending || !item.accessible} onChange={(event) => {
            setSelectionChanged(true);
            save.reset();
            setSelected((current) => event.target.checked ? [...current, item.id] : current.filter((id) => id !== item.id));
          }} /> {item.label}{!item.accessible && ' · Sem acesso'}
        </label>)}
        {save.error && <p role="alert">Não foi possível guardar os calendários. Tente novamente.</p>}
        {save.isSuccess && <p role="status">Calendários guardados.</p>}
      </section>}
      <div className="booking-actions">
        <button type="button" className="secondary-button" onClick={onDismiss}><span>Fechar</span></button>
        {connected && <button type="button" className="primary-button" disabled={!choices.data || choices.isFetching || save.isPending} onClick={() => save.mutate(selected)}><span>{save.isPending ? 'A guardar…' : 'Guardar calendários'}</span></button>}
        <button type="button" className={connected ? 'secondary-button' : 'primary-button'} disabled={demonstration || authorization.isPending} onClick={() => authorization.mutate()}><span>{authorization.isPending ? 'A ligar…' : connected || reconnectRequired ? 'Voltar a ligar Google' : 'Continuar com Google'}</span></button>
      </div>
    </div>
  </dialog>;
}
