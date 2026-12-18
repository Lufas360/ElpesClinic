import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/client';
import { useContactSearch, useLinkIdentity } from '../api/queries';
import '../calendar/appointment-form.css';

type LinkIntent = { identityId: string; version: number; contactId: string };
export type ContactLinkContext = { identityId: string; version: number; displayName: string };

/** Selection is explicit; a refreshed identity never silently changes the write version. */
export default function ContactLinkDialog({ identityId, version, displayName, onDismiss }: ContactLinkContext & { onDismiss: () => void }) {
  const [context] = useState(() => ({ identityId, version, displayName }));
  const dialog = useRef<HTMLDialogElement>(null), close = useRef<HTMLButtonElement>(null), busy = useRef(false);
  const [draft, setDraft] = useState(''), [query, setQuery] = useState('');
  const [page, setPage] = useState(1), [selected, setSelected] = useState<string>();
  const [dirtySelection, setDirtySelection] = useState(false);
  const [discard, setDiscard] = useState(false), [unknown, setUnknown] = useState(false);
  const [success, setSuccess] = useState(false), [conflict, setConflict] = useState(false);
  const [intent, setIntent] = useState<LinkIntent>(), [feedback, setFeedback] = useState<string>();
  const lookup = useContactSearch(query, page), mutation = useLinkIdentity();
  const locked = mutation.isPending || unknown || success || conflict;
  const canSubmit = !locked && !lookup.isFetching && !lookup.isError &&
    Boolean(selected && lookup.data?.results.some((contact) => contact.id === selected));

  useEffect(() => {
    const element = dialog.current;
    element?.showModal(); close.current?.focus();
    return () => element?.close();
  }, []);

  function finish() {
    if (busy.current || unknown) return;
    dialog.current?.close(); onDismiss();
  }
  function dismiss() {
    if (busy.current || unknown) return;
    if (dirtySelection && !success && !conflict) { setDiscard(true); return; }
    finish();
  }
  async function save(input: LinkIntent) {
    if (busy.current || success || conflict) return;
    busy.current = true; setDiscard(false); setIntent(input); setFeedback(undefined);
    try {
      await mutation.mutateAsync(input);
      setUnknown(false); setSuccess(true); setFeedback('Contacto associado.');
    } catch (error) {
      const definitive = error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 408;
      setUnknown(!definitive);
      if (error instanceof ApiError && error.status === 409) {
        setConflict(true);
        setFeedback('A associação mudou. Feche e volte a abrir para rever a associação atual.');
      } else setFeedback(definitive ? error.message : 'Não foi possível confirmar a associação. Confirme o mesmo pedido antes de continuar.');
    } finally { busy.current = false; }
  }
  function search() {
    if (locked) return;
    const next = draft.trim();
    setSelected(undefined); setDiscard(false); setFeedback(undefined);
    if (query === next && page === 1) void lookup.refetch();
    setQuery(next); setPage(1);
  }
  function changePage(next: number) { setPage(next); setSelected(undefined); setDiscard(false); }

  return <dialog ref={dialog} className="appointment-dialog message-reply-dialog message-contact-dialog frame" aria-labelledby="contact-link-title"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    <div className="booking-inner">
      <div className="sheet-handle" aria-hidden="true" />
      <button ref={close} className="booking-close" type="button" aria-label="Fechar janela" disabled={mutation.isPending || unknown} onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / MENSAGENS</p>
      <h2 id="contact-link-title">Associar contacto</h2>
      <p>Conversa: {context.displayName}. Escolha um contacto existente. O histórico é mantido.</p>
      <div className="booking-form">
        <fieldset className="connected-booking-fields" disabled={locked}>
          <form className="message-contact-search" onSubmit={(event) => { event.preventDefault(); search(); }}>
            <label>Nome, telefone ou e-mail<input maxLength={200} value={draft} onChange={(event) => { setDraft(event.target.value); setSelected(undefined); setDiscard(false); setFeedback(undefined); }} /></label>
            <button type="submit" className="secondary-button"><span>Pesquisar</span></button>
          </form>
          {lookup.isFetching && <p role="status">A pesquisar contactos…</p>}
          {lookup.isError && <div role="alert"><p>Não foi possível pesquisar contactos.</p><button type="button" className="secondary-button" onClick={() => { void lookup.refetch(); }}><span>Tentar novamente</span></button></div>}
          {!lookup.isFetching && !lookup.isError && lookup.data?.results.length === 0 && <p>Não foram encontrados contactos.</p>}
          {!lookup.isFetching && !lookup.isError && <div className="message-contact-results" role="radiogroup" aria-label="Contactos encontrados">
            {lookup.data?.results.map((contact) => <label className="message-contact-choice" key={contact.id}>
              <input type="radio" name="message-contact" checked={selected === contact.id} onChange={() => { setSelected(contact.id); setDirtySelection(true); setDiscard(false); }} />
              <span><strong>{contact.display_name}</strong><small>{[contact.phone, contact.email].filter(Boolean).join(' · ') || 'Sem telefone ou e-mail'}</small></span>
            </label>)}
          </div>}
          <nav className="history-pagination message-contact-pagination" aria-label="Paginação dos contactos">
            <button type="button" className="secondary-button" disabled={!lookup.data?.previous || lookup.isFetching || lookup.isError} onClick={() => changePage(page - 1)}><span>Página anterior</span></button>
            <span>Página {page}</span>
            <button type="button" className="secondary-button" disabled={!lookup.data?.next || lookup.isFetching || lookup.isError} onClick={() => changePage(page + 1)}><span>Página seguinte</span></button>
          </nav>
        </fieldset>
        {feedback && <p className="booking-notice" role="status">{feedback}</p>}
        {discard && !locked && <div className="booking-notice message-discard-prompt" role="status">
          <p>Existem alterações por guardar.</p><div className="booking-actions">
            <button className="secondary-button" type="button" onClick={() => setDiscard(false)}><span>Continuar a editar</span></button>
            <button className="secondary-button message-discard-action" type="button" onClick={finish}><span>Descartar alterações</span></button>
          </div>
        </div>}
        <div className="booking-actions">
          <button type="button" className="secondary-button" disabled={mutation.isPending || unknown} onClick={dismiss}><span>Fechar</span></button>
          {unknown && intent
            ? <button className="primary-button" type="button" disabled={mutation.isPending} onClick={() => { void save(intent); }}><span>{mutation.isPending ? 'A confirmar…' : 'Confirmar o mesmo pedido'}</span></button>
            : !success && <button className="primary-button" type="button" disabled={!canSubmit} onClick={() => { if (canSubmit && selected) void save({ identityId: context.identityId, version: context.version, contactId: selected }); }}><span>{mutation.isPending ? 'A associar…' : 'Confirmar associação'}</span></button>}
        </div>
      </div>
    </div>
  </dialog>;
}
