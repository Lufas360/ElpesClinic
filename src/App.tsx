import { useEffect, useState, type ReactNode } from 'react';
import { mayNotSee, type Schemas } from './api/client';
import { useMe, useUnreadConversations } from './api/queries';
import ConnectedAgenda from './calendar/ConnectedAgenda';
import CampaignsPage from './campaigns/CampaignsPage';
import ContactsPage from './contacts/ContactsPage';
import Dashboard from './dashboard/Dashboard';
import JourneyPage from './journey/JourneyPage';
import HeaderSearch from './header/HeaderSearch';
import ThemeToggle from './header/ThemeToggle';
import { ConversationList } from './messaging/ConversationList';
import NotificationAttention from './messaging/NotificationAttention';
import { wentBack } from './ui/back';
import { initials } from './ui/initials';
import { readLink, type Link } from './ui/links';
import { longDay } from './ui/time';

const pages = [
  ['dashboard', 'Dashboard'],
  ['agenda', 'Agenda'],
  ['mensagens', 'Mensagens'],
  ['jornada', 'Jornada'],
  ['contactos', 'Contactos'],
  ['campanhas', 'Campanhas'],
] as const;

type Page = (typeof pages)[number][0];

const iconPaths = {
  dashboard: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  agenda: 'M4 5h16v16H4zM4 10h16M8 3v4M16 3v4',
  mensagens: 'M3 4h18v13H8l-5 4zM7 8h10M7 12h7',
  jornada: 'M3 4h5v16H3zM10 4h5v11h-5zM17 4h4v14h-4z',
  contactos: 'M16 21v-3a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v3M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8M17 3a4 4 0 0 1 0 7M22 21v-3a4 4 0 0 0-3-4',
  campanhas: 'M3 8h5l12-5v18L8 16H3zM8 16l2 5M8 8v8',
} satisfies Record<Page, string>;

function Icon({ page }: { page: Page }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      <path d={iconPaths[page]} />
    </svg>
  );
}

/** Where the address leads: a page, or one thing on it. */
function readRoute() {
  const address = window.location.hash, link = readLink(address);
  const page: Page = link?.page ?? pages.find(([key]) => `#${key}` === address)?.[0] ?? 'dashboard';
  return { address, page, link };
}

/** What the header's search looks for on the pages that have a list. */
const searches: Partial<Record<Page, string>> = {
  agenda: 'Pesquisar consultas por contacto ou serviço.',
  jornada: 'Pesquisar oportunidades por nome ou interesse.',
  contactos: 'Pesquisar contactos por nome, telefone ou e-mail.',
};

function Messages({ opens }: { opens?: Link }) {
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">CAIXA DE ENTRADA PARTILHADA</p>
          <h1>Mensagens</h1>
          <p className="description">WhatsApp, Instagram e Messenger · Todas as conversas num só lugar.</p>
        </div>
      </div>
      <NotificationAttention />
      <ConversationList opens={opens} />
    </>
  );
}

const roleLabels: Record<Schemas['RoleEnum'], string> = {
  STAFF: 'Equipa',
  ADMIN: 'Administração',
};

/** The signed-in staff member, or the preview identity while loading or without the API. */
function useStaffIdentity() {
  const { data, error } = useMe();
  if (mayNotSee(error)) return { name: 'Sem sessão', detail: 'Inicie sessão', initials: '—' };
  if (!data) return { name: 'Equipa Elpes', detail: 'Pré-visualização', initials: 'EC' };
  const name = data.display_name || data.username;
  return { name, detail: roleLabels[data.role], initials: initials(name) };
}

export default function App({ renderAgenda }: { renderAgenda?: (query: string) => ReactNode }) {
  const staff = useStaffIdentity();
  const [{ address, page, link }, setRoute] = useState(readRoute);
  const [query, setQuery] = useState('');
  const { data: unread, isError: unreadError } = useUnreadConversations();
  const unreadCount = unreadError ? undefined : unread?.conversations;

  useEffect(() => {
    const arrive = () => {
      const route = readRoute();
      setRoute(route);
      if (!route.link) return;
      window.scrollTo(0, 0);
      if (route.page === 'agenda') setQuery(''); // it could hide the appointment
    };
    // Back leaves an open dialog first, so nobody loses what they typed or how a save ended.
    const onPopState = () => wentBack(window.location.hash === address ? undefined : address || `#${page}`);
    const onHashChange = () => { if (window.location.hash !== address) arrive(); };
    window.addEventListener('popstate', onPopState);
    window.addEventListener('hashchange', onHashChange);
    window.addEventListener('follow', arrive);
    return () => {
      window.removeEventListener('popstate', onPopState);
      window.removeEventListener('hashchange', onHashChange);
      window.removeEventListener('follow', arrive);
    };
  }, [address, page]);

  const currentPage = pages.find(([key]) => key === page) ?? pages[0];

  return (
    <div className="app-shell">
      <aside className="sidebar frame">
        <a className="brand" href="#dashboard" aria-label="Elpes Clinic início">
          <svg viewBox="0 0 48 48" aria-hidden="true">
            <path d="M6 13 15 4h27v10H18v7h19v9H18v7h24v7H6Z" fill="currentColor" />
            <path d="m6 4 8 0-8 8Z" fill="currentColor" opacity=".35" />
          </svg>
          <span className="brand-wordmark">
            ELPES <small>CLINIC</small>
          </span>
        </a>
        <nav className="navigation" aria-label="Navegação principal">
          {pages.map(([key, label]) => (
            <a
              className={`nav-link${key === page ? ' active' : ''}`}
              href={`#${key}`}
              aria-current={key === page ? 'page' : undefined}
              key={key}
            >
              <Icon page={key} />
              <span>{label}</span>
              {key === 'mensagens' && unreadCount !== undefined && unreadCount > 0 && (
                <span className="nav-count">{String(unreadCount).padStart(2, '0')}</span>
              )}
            </a>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <p className="eyebrow">ESPAÇO DE TRABALHO</p>
          <strong>Elpes Clinic</strong>
          <span>Equipa de receção</span>
          <div className="profile">
            <span className="avatar">{staff.initials}</span>
            <span>
              {staff.name} <small>{staff.detail}</small>
            </span>
          </div>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar frame">
          <HeaderSearch query={query} onChange={setQuery} name={page === 'agenda' ? 'Pesquisa de consultas' : 'Pesquisa de contactos'}
            title={searches[page] ?? `${searches.contactos} Enter abre os Contactos.`} onSubmit={() => { if (!searches[page]) window.location.hash = 'contactos'; }} />
          <span className="demo-tag">ESPAÇO DA EQUIPA</span>
          <ThemeToggle />
          <span className="avatar top-avatar" role="img" aria-label={staff.name}>
            {staff.initials}
          </span>
        </header>
        <div className="context-strip">
          <span>
            <i className="status-dot" /> ELPES CLINIC <b>/</b>{' '}
            {currentPage[1].toUpperCase()}
          </span>
          <span>
            {!renderAgenda ? longDay().toLocaleUpperCase('pt-PT') : 'QUINTA-FEIRA, 24 SET 2026'}{' '}
            <b>·</b> LISBOA
          </span>
        </div>
        <main id="main" tabIndex={-1}>
          {page === 'dashboard' ? (
            <Dashboard />
          ) : page === 'agenda' ? (
            renderAgenda ? renderAgenda(query) : <ConnectedAgenda query={query} opens={link} />
          ) : page === 'mensagens' ? (
            <Messages opens={link} />
          ) : page === 'contactos' ? (
            <ContactsPage query={query} onSearch={setQuery} />
          ) : page === 'jornada' ? (
            <JourneyPage query={query} onClearQuery={() => setQuery('')} />
          ) : (
            <CampaignsPage />
          )}
        </main>
      </div>

      <nav className="mobile-nav" aria-label="Navegação móvel">
        {pages.map(([key, label]) => (
          <a
            className={`mobile-nav-link${key === page ? ' active' : ''}`}
            href={`#${key}`}
            aria-current={key === page ? 'page' : undefined}
            key={key}
          >
            <Icon page={key} />
            <span>{label}</span>
          </a>
        ))}
      </nav>
    </div>
  );
}
