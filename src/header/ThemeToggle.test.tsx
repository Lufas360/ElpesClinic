import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../test/TestApp';

const preferenceKey = 'elpes-clinic:theme:v1';

function expectTheme(theme: 'light' | 'dark') {
  const action = theme === 'light' ? 'Ativar modo escuro' : 'Ativar modo claro';
  const toggle = within(screen.getByRole('banner')).getByRole('button', { name: action });
  expect(document.documentElement).toHaveAttribute('data-theme', theme);
  expect(toggle).toHaveAttribute('aria-pressed', String(theme === 'dark'));
  expect(toggle).toHaveAttribute('title', action);
  return toggle;
}

describe('header theme preference', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-09-24T11:00:00Z'));
    window.history.replaceState(null, '', '/#agenda');
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
    vi.useRealTimers();
    window.history.replaceState(null, '', '/');
  });

  it.each([null, '', 'system', 'DARK', 'unknown'])(
    'defaults to light with missing or invalid saved preference %s', (preference) => {
      if (preference !== null) window.localStorage.setItem(preferenceKey, preference);
      render(<App />);
      expectTheme('light');
    },
  );

  it.each(['light', 'dark'] as const)('loads the saved %s preference', (theme) => {
    window.localStorage.setItem(preferenceKey, theme);
    render(<App />);
    expectTheme(theme);
  });

  it('offers a focusable native button and updates its action and pressed state in both directions', () => {
    render(<App />);
    const toggle = expectTheme('light');
    expect(toggle.tagName).toBe('BUTTON');
    toggle.focus();
    expect(toggle).toHaveFocus();
    // Native Enter/Space activation is verified in the browser; jsdom dispatches click.
    fireEvent.click(toggle);
    expectTheme('dark');
    expect(toggle).toHaveFocus();
    fireEvent.click(toggle);
    expectTheme('light');
    expect(toggle).toHaveFocus();
  });

  it.each(['light', 'dark'] as const)('persists the selected %s theme across an application remount', (theme) => {
    const initialTheme = theme === 'light' ? 'dark' : 'light';
    window.localStorage.setItem(preferenceKey, initialTheme);
    const app = render(<App />);
    fireEvent.click(expectTheme(initialTheme));
    expectTheme(theme);
    expect(window.localStorage.getItem(preferenceKey)).toBe(theme);
    app.unmount();
    // A reload starts with a fresh document; a stale root attribute cannot satisfy this check.
    delete document.documentElement.dataset.theme;
    render(<App />);
    expectTheme(theme);
  });

  it('renders and toggles when reading the preference throws', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new DOMException('Storage unavailable', 'SecurityError');
    });
    render(<App />);
    fireEvent.click(expectTheme('light'));
    fireEvent.click(expectTheme('dark'));
    expectTheme('light');
  });

  it('keeps toggling when saving the preference throws', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('Storage full', 'QuotaExceededError');
    });
    render(<App />);
    fireEvent.click(expectTheme('light'));
    fireEvent.click(expectTheme('dark'));
    expectTheme('light');
  });

  it('preserves the search, matching cards and navigated month while changing theme', () => {
    render(<App />);
    const search = screen.getByLabelText('Pesquisar contactos e consultas');
    fireEvent.change(search, { target: { value: 'Joao' } });
    const matchingCards = within(screen.getByRole('table', { name: 'Setembro de 2026' })).getAllByRole('article');
    expect(matchingCards).toHaveLength(3);
    matchingCards.forEach((card) => expect(card).toHaveAccessibleName(/João Mendes$/));

    fireEvent.click(expectTheme('light'));
    expectTheme('dark');
    expect(search).toHaveValue('Joao');
    const darkCards = within(screen.getByRole('table', { name: 'Setembro de 2026' })).getAllByRole('article');
    expect(darkCards).toHaveLength(3);
    darkCards.forEach((card) => expect(card).toHaveAccessibleName(/João Mendes$/));

    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    fireEvent.click(expectTheme('dark'));
    expectTheme('light');
    expect(search).toHaveValue('Joao');
    expect(screen.getByRole('table', { name: 'Outubro de 2026' })).toBeInTheDocument();
    expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Mês anterior' }));
    expect(search).toHaveValue('Joao');
    const restoredCards = within(screen.getByRole('table', { name: 'Setembro de 2026' })).getAllByRole('article');
    expect(restoredCards).toHaveLength(3);
    restoredCards.forEach((card) => expect(card).toHaveAccessibleName(/João Mendes$/));
  });
});
