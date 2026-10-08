import { useEffect, useState } from 'react';

const pages = [
  ['dashboard', 'Dashboard', '▦'],
  ['agenda', 'Agenda', '▣'],
  ['mensagens', 'Mensagens', '▤'],
  ['jornada', 'Jornada', '◫'],
  ['contactos', 'Contactos', '♧'],
  ['campanhas', 'Campanhas', '◩'],
] as const;

type Page = (typeof pages)[number][0];

function getPage(): Page {
  const route = window.location.hash.slice(1);
  return pages.some(([key]) => key === route) ? (route as Page) : 'dashboard';
}

function Dashboard() {
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">ELPES CLINIC / ESPAÇO DA EQUIPA</p>
          <h1>Uma visão de cada cuidado.</h1>
          <p className="description">
            Acompanhe o dia, as conversas e o próximo passo de cada contacto.
          </p>
        </div>
        <button className="primary-button" type="button">
          <span aria-hidden="true">＋</span> Nova consulta
        </button>
      </div>

      <section className="stats" aria-label="Resumo demonstrativo">
        {[
          ['Consultas hoje', '12', '8 confirmadas · 4 por confirmar'],
          ['Conversas pendentes', '07', '3 canais · uma única caixa'],
          ['Novos contactos', '18', '+4 face à semana anterior'],
          ['Em acompanhamento', '24', '6 ações previstas para hoje'],
        ].map(([label, value, note]) => (
          <article className="stat frame" key={label}>
            <p className="stat-label">{label}</p>
            <p className="stat-value">{value}</p>
            <p className="stat-note">{note}</p>
          </article>
        ))}
      </section>

      <section className="dashboard-grid">
        <div>
          <div className="section-heading">
            <h2>Próxima consulta</h2>
            <a href="#agenda">Ver agenda ↗</a>
          </div>
          <article className="appointment frame">
            <div className="appointment-top">
              <span className="badge">● Confirmada</span>
              <span className="eyebrow">HOJE / 24 SET</span>
            </div>
            <div className="appointment-content">
              <p className="appointment-time">
                11:30 <small>30 MIN · CONSULTA</small>
              </p>
              <div>
                <h3>Sofia Almeida</h3>
                <p>Consulta de avaliação</p>
                <p>Equipa clínica · Gabinete 01</p>
              </div>
            </div>
            <div className="appointment-footer">
              <p>Google Calendar <small>Exemplo demonstrativo</small></p>
              <a className="secondary-button" href="#agenda">
                Ver consulta ↗
              </a>
            </div>
          </article>
        </div>

        <aside>
          <div className="section-heading">
            <h2>A acompanhar</h2>
          </div>
          <ol className="followups">
            {[
              ['Responder a Mariana', 'WhatsApp · há 5 minutos', 'mensagens'],
              ['Confirmar consulta', 'Beatriz · hoje, 14:00', 'agenda'],
              ['Novo pedido do website', 'Consulta de avaliação', 'contactos'],
              ['Retomar acompanhamento', 'João · primeira consulta', 'jornada'],
            ].map(([title, detail, page], index) => (
              <li key={title}>
                <span className="followup-number" aria-hidden="true">
                  {String(index + 1).padStart(2, '0')}
                </span>
                <div>
                  <strong>{title}</strong>
                  <p>{detail}</p>
                </div>
                <a href={`#${page}`} aria-label={`Abrir: ${title}`}>
                  ↗
                </a>
              </li>
            ))}
          </ol>
        </aside>
      </section>
    </>
  );
}

export default function App() {
  const [page, setPage] = useState<Page>(getPage);

  useEffect(() => {
    const onHashChange = () => setPage(getPage());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const currentPage = pages.find(([key]) => key === page) ?? pages[0];

  return (
    <div className="app-shell">
      <aside className="sidebar frame">
        <a className="brand" href="#dashboard" aria-label="Elpes Clinic início">
          <span className="brand-mark" aria-hidden="true">
            E
          </span>
          <span>
            ELPES <small>CLINIC</small>
          </span>
        </a>
        <nav className="navigation" aria-label="Navegação principal">
          {pages.map(([key, label, icon]) => (
            <a
              className={`nav-link${key === page ? ' active' : ''}`}
              href={`#${key}`}
              onClick={() => setPage(key)}
              aria-current={key === page ? 'page' : undefined}
              key={key}
            >
              <span className="nav-icon" aria-hidden="true">
                {icon}
              </span>
              <span>{label}</span>
              {key === 'mensagens' && <span className="nav-count">07</span>}
            </a>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <p className="eyebrow">ESPAÇO DE TRABALHO</p>
          <strong>Elpes Clinic</strong>
          <span>Equipa de receção</span>
          <div className="profile">
            <span className="avatar">EC</span>
            <span>
              Equipa Elpes <small>Pré-visualização</small>
            </span>
          </div>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <span className="topbar-title">Elpes Clinic</span>
          <span className="demo-tag">DADOS DEMONSTRATIVOS</span>
          <span className="avatar top-avatar" aria-label="Equipa Elpes">
            EC
          </span>
        </header>
        <div className="context-strip">
          <span>
            <i className="status-dot" /> ELPES CLINIC <b>/</b>{' '}
            {currentPage[1].toUpperCase()}
          </span>
          <span>QUINTA-FEIRA, 24 SET 2026 <b>·</b> LISBOA</span>
        </div>
        <main id="main">
          {page === 'dashboard' ? (
            <Dashboard />
          ) : (
            <section className="placeholder frame">
              <p className="eyebrow">ELPES CLINIC / ESPAÇO DA EQUIPA</p>
              <h1>{currentPage[1]}</h1>
              <p>Esta área será implementada num próximo checkpoint.</p>
            </section>
          )}
        </main>
        <footer className="footer">
          <span>ELPES CLINIC / TEE-40</span>
          <span>Dados fictícios · Sem ligações a serviços</span>
        </footer>
      </div>

      <nav className="mobile-nav" aria-label="Navegação móvel">
        {pages.map(([key, label, icon]) => (
          <a
            className={`mobile-nav-link${key === page ? ' active' : ''}`}
            href={`#${key}`}
            onClick={() => setPage(key)}
            aria-current={key === page ? 'page' : undefined}
            key={key}
          >
            <span aria-hidden="true">{icon}</span>
            <span>{label}</span>
          </a>
        ))}
      </nav>
    </div>
  );
}
