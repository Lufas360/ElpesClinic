import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import App from './App';

const destinations = [
  ['dashboard', 'Dashboard', 'Uma visão de cada cuidado.'],
  ['agenda', 'Agenda', 'Agenda'],
  ['mensagens', 'Mensagens', 'Mensagens'],
  ['jornada', 'Jornada', 'Jornada'],
  ['contactos', 'Contactos', 'Contactos'],
  ['campanhas', 'Campanhas', 'Campanhas'],
] as const;

describe('application shell', () => {
  beforeEach(() => window.history.replaceState(null, '', '/'));
  afterEach(cleanup);

  it('renders the dashboard as the main page', () => {
    render(<App />);

    expect(screen.getByRole('main')).toBeInTheDocument();
    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Uma visão de cada cuidado.',
      }),
    ).toBeInTheDocument();
  });

  describe.each(['Navegação principal', 'Navegação móvel'])('%s', (navigationName) => {
    it.each(destinations)('opens #%s with the correct active link', async (route, label, heading) => {
      window.history.replaceState(null, '', route === 'dashboard' ? '/#agenda' : '/#dashboard');
      render(<App />);
      const navigation = screen.getByRole('navigation', { name: navigationName });
      const link = within(navigation).getByRole('link', { name: new RegExp(`^${label}`) });
      fireEvent.click(link);
      await waitFor(() => {
        expect(screen.getByRole('heading', { level: 1, name: heading })).toBeInTheDocument();
        expect(window.location.hash).toBe(`#${route}`);
        expect(link).toHaveAttribute('aria-current', 'page');
      });
      expect(navigation.querySelectorAll('[aria-current="page"]')).toHaveLength(1);
    });
  });

  it('opens a destination from a direct hash', () => {
    window.history.replaceState(null, '', '/#contactos');
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: 'Contactos' })).toBeInTheDocument();
  });

  it('updates the visible page on hash changes, including browser history navigation', () => {
    render(<App />);
    window.history.replaceState(null, '', '/#jornada');
    fireEvent(window, new HashChangeEvent('hashchange'));
    expect(screen.getByRole('heading', { level: 1, name: 'Jornada' })).toBeInTheDocument();
    window.history.replaceState(null, '', '/#dashboard');
    fireEvent(window, new HashChangeEvent('hashchange'));
    expect(screen.getByRole('heading', { level: 1, name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
  });

  it.each(['#unknown', '#AGENDA', '#agenda/extra'])('falls back to Dashboard for unsupported route %s', (hash) => {
    window.history.replaceState(null, '', `/${hash}`);
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
    for (const nav of screen.getAllByRole('navigation')) {
      expect(within(nav).getByRole('link', { name: /^Dashboard/ })).toHaveAttribute('aria-current', 'page');
    }
  });

  it('offers an honest agenda destination instead of an inert booking action', async () => {
    render(<App />);
    const action = within(screen.getByRole('main')).getByRole('link', { name: 'Ver agenda demonstrativa' });
    expect(action).toHaveAttribute('href', '#agenda');
    fireEvent.click(action);
    await waitFor(() => expect(screen.getByRole('heading', { level: 1, name: 'Agenda' })).toBeInTheDocument());
    expect(screen.getByText('Demonstração: ainda não é possível marcar consultas.')).toBeInTheDocument();
  });
});
