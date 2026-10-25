import { useEffect, useRef } from 'react';
import { useMutation } from '@tanstack/react-query';
import { startGoogleOAuth } from '../api/googleCalendar';
import './appointment-form.css';

export default function CalendarConnectionDialog({ onDismiss, demonstration }: { onDismiss: () => void; demonstration: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const authorization = useMutation({
    mutationFn: startGoogleOAuth,
    onSuccess: ({ authorization_url }) => window.location.assign(authorization_url),
    retry: false,
  });

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    close.current?.focus();
    return () => element?.close();
  }, []);

  function dismiss() {
    dialog.current?.close();
    onDismiss();
  }

  return <dialog ref={dialog} className="appointment-dialog calendar-connection-dialog frame" aria-labelledby="calendar-connection-title"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    <div className="booking-inner">
      <div className="sheet-handle" aria-hidden="true" />
      <button ref={close} type="button" className="booking-close" aria-label="Fechar janela" onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / GOOGLE CALENDAR</p>
      <h2 id="calendar-connection-title">{demonstration ? 'Como ligar Google Calendar' : 'Ligar Google Calendar'}</h2>
      <p>Estado: conta Google pessoal por ligar</p>
      <p>A Google pedirá acesso aos eventos dos seus calendários. Esta autorização permite ler e alterar eventos. Depois poderá escolher quais aparecem na Agenda. A sua palavra-passe Google nunca é pedida aqui.</p>
      <p className="booking-note">{demonstration ? 'A ligação real não está disponível na demonstração.' : 'Será encaminhado para a Google para autorizar esta ligação.'}</p>
      {authorization.error && <p role="alert">Não foi possível iniciar a ligação Google. Confirme a configuração e tente novamente.</p>}
      <div className="booking-actions">
        <button type="button" className="secondary-button" onClick={dismiss}><span>Fechar</span></button>
        <button type="button" className="primary-button" disabled={demonstration || authorization.isPending} onClick={() => authorization.mutate()}><span>{authorization.isPending ? 'A ligar…' : 'Continuar com Google'}</span></button>
      </div>
    </div>
  </dialog>;
}
