import { useEffect, useRef } from 'react';
import './header.css';

interface HeaderSearchProps {
  query: string;
  onChange: (query: string) => void;
  onSubmit: () => void;
  /** The page being searched: Contactos looks for people, the others for appointments. */
  contactsOnly?: boolean;
}

export default function HeaderSearch({ query, onChange, onSubmit, contactsOnly = false }: HeaderSearchProps) {
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const focusSearch = (event: KeyboardEvent) => {
      if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.repeat || event.defaultPrevented) return;
      const target = event.target;
      if (target instanceof HTMLElement && target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])')) return;
      if (document.querySelector('dialog[open]')) return;
      event.preventDefault();
      input.current?.focus();
    };
    document.addEventListener('keydown', focusSearch);
    return () => document.removeEventListener('keydown', focusSearch);
  }, []);

  return (
    <form className="header-search" role="search" aria-label={contactsOnly ? 'Pesquisa de contactos' : 'Pesquisa de consultas'}
      onSubmit={(event) => { event.preventDefault(); onSubmit(); }}>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <path d="m21 21-6-6M17 10a7 7 0 1 0-14 0 7 7 0 0 0 14 0" />
      </svg>
      <input ref={input} type="search" aria-label="Pesquisar contactos e consultas"
        title={contactsOnly ? 'Pesquisar contactos por nome, telefone ou e-mail.' : 'Pesquisar consultas por contacto ou serviço. Enter abre a Agenda.'}
        placeholder="Pesquisar contactos, consultas…" value={query} onChange={(event) => onChange(event.target.value)} />
      {query && <button className="search-clear" type="button" aria-label="Limpar pesquisa" title="Limpar pesquisa"
        onClick={() => { onChange(''); input.current?.focus(); }}>×</button>}
      <kbd aria-hidden="true">/</kbd>
    </form>
  );
}
