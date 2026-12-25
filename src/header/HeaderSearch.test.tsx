import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../test/TestApp';

// These names and services belong to the existing synthetic demonstration fixtures.
const filteredEmpty = /(?:nenhuma|sem).*(?:pesquisa|resultado|correspond)/i;

function searchInput() {
  return screen.getByLabelText('Pesquisar contactos e consultas');
}

function searchFor(query: string) {
  fireEvent.change(searchInput(), { target: { value: query } });
}

function cards() {
  return within(screen.getByRole('table')).queryAllByRole('article');
}

describe('header search and calendar filtering', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-09-24T11:00:00Z'));
    window.history.replaceState(null, '', '/#agenda');
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    window.history.replaceState(null, '', '/');
  });

  it('offers a named, focusable search in the application header', () => {
    render(<App />);
    const search = within(screen.getByRole('banner')).getByLabelText('Pesquisar contactos e consultas');
    expect(search.tagName).toBe('INPUT');
    search.focus();
    expect(search).toHaveFocus();
  });

  it('focuses search and consumes slash when the focus is outside editable fields', () => {
    render(<App />);
    const nextMonth = screen.getByRole('button', { name: 'Mês seguinte' });
    nextMonth.focus();
    expect(fireEvent.keyDown(nextMonth, { key: '/', code: 'Slash' })).toBe(false);
    expect(searchInput()).toHaveFocus();
    expect(searchInput()).toHaveValue('');
  });

  it.each(['ctrlKey', 'metaKey', 'altKey', 'shiftKey'] as const)(
    'leaves modified slash (%s) available to the user', (modifier) => {
      render(<App />);
      const nextMonth = screen.getByRole('button', { name: 'Mês seguinte' });
      nextMonth.focus();
      expect(fireEvent.keyDown(nextMonth, { key: '/', code: 'Slash', [modifier]: true })).toBe(true);
      expect(nextMonth).toHaveFocus();
      expect(searchInput()).not.toHaveFocus();
    },
  );

  it.each(['input', 'textarea', 'select', 'contenteditable', 'contenteditable-child'])(
    'preserves slash typing inside %s', (editableType) => {
      render(<App />);
      const host = document.createElement('div');
      document.body.append(host);
      let target: HTMLElement;
      if (editableType.startsWith('contenteditable')) {
        const editor = document.createElement('div');
        editor.setAttribute('contenteditable', 'true');
        editor.tabIndex = 0;
        host.append(editor);
        if (editableType === 'contenteditable-child') {
          target = document.createElement('span');
          target.tabIndex = 0;
          editor.append(target);
        } else {
          target = editor;
        }
      } else {
        target = document.createElement(editableType);
        host.append(target);
      }
      try {
        target.focus();
        expect(fireEvent.keyDown(target, { key: '/', code: 'Slash' })).toBe(true);
        expect(searchInput()).not.toHaveFocus();
        expect(target).toHaveFocus();
      } finally {
        host.remove();
      }
    },
  );

  it('leaves slash in the focused search field as normal typing', () => {
    render(<App />);
    const search = searchInput();
    search.focus();
    expect(fireEvent.keyDown(search, { key: '/', code: 'Slash' })).toBe(true);
    fireEvent.change(search, { target: { value: '/' } });
    expect(search).toHaveValue('/');
    expect(cards()).toHaveLength(0);
    expect(screen.getByText(filteredEmpty)).toBeInTheDocument();
  });

  it.each([
    ['  Joao  ', /João Mendes$/, 3],
    [' MARIANA ', /Mariana Costa$/, 4],
    ['  AVALIACAO  ', /Consulta de avaliação/, 12],
    ['seguimento', /Consulta de seguimento/, 5],
  ] as const)('filters live for %s by contact or service without case, accents or surrounding spaces', (query, name, count) => {
    render(<App />);
    searchFor(query);
    expect(cards()).toHaveLength(count);
    cards().forEach((card) => expect(card).toHaveAccessibleName(name));
    expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
    expect(screen.queryByText(filteredEmpty)).not.toBeInTheDocument();
  });

  it('distinguishes no matching appointments from a month with no appointments', () => {
    render(<App />);
    searchFor('zzzz-no-match');
    expect(cards()).toHaveLength(0);
    expect(screen.getByText(filteredEmpty)).toBeInTheDocument();
    expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    expect(screen.getByRole('table', { name: 'Outubro de 2026' })).toBeInTheDocument();
    expect(cards()).toHaveLength(0);
    expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
    expect(screen.queryByText(filteredEmpty)).not.toBeInTheDocument();
    expect(searchInput()).toHaveValue('zzzz-no-match');
  });

  it('restores all 28 appointments when a no-match query is cleared or contains only spaces', () => {
    render(<App />);
    searchFor('zzzz-no-match');
    expect(cards()).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: 'Limpar pesquisa' }));
    expect(cards()).toHaveLength(28);
    expect(screen.queryByText(filteredEmpty)).not.toBeInTheDocument();
    searchFor('   ');
    expect(cards()).toHaveLength(28);
    expect(screen.queryByText(filteredEmpty)).not.toBeInTheDocument();
  });

  it('retains the query through month navigation and restores matching cards on return', () => {
    render(<App />);
    searchFor('Joao');
    expect(cards()).toHaveLength(3);
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    expect(searchInput()).toHaveValue('Joao');
    expect(cards()).toHaveLength(0);
    expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Mês anterior' }));
    expect(searchInput()).toHaveValue('Joao');
    expect(cards()).toHaveLength(3);
    cards().forEach((card) => expect(card).toHaveAccessibleName(/João Mendes$/));
  });

  it.each(['dashboard', 'mensagens', 'campanhas'])('looks for people from #%s, which has no list of them: Enter opens Contactos', async (page) => {
    window.history.replaceState(null, '', `/#${page}`);
    render(<App />);
    searchFor('  Joao  ');
    expect(searchInput()).toHaveAttribute('title', 'Pesquisar contactos por nome, telefone ou e-mail. Enter abre os Contactos.');
    fireEvent.submit(screen.getByRole('search', { name: 'Pesquisa de contactos' }));

    expect(await screen.findByRole('heading', { level: 1, name: 'Contactos' })).toBeInTheDocument();
    expect(window.location.hash).toBe('#contactos');
    expect(searchInput()).toHaveValue('  Joao  ');
  });

  it.each([
    ['agenda', 'Pesquisa de consultas', 'Pesquisar consultas por contacto ou serviço.'],
    ['jornada', 'Pesquisa de contactos', 'Pesquisar oportunidades por nome ou interesse.'],
    ['contactos', 'Pesquisa de contactos', 'Pesquisar contactos por nome, telefone ou e-mail.'],
  ])('filters what is on #%s, and says by what', async (page, name, title) => {
    window.history.replaceState(null, '', `/#${page}`);
    render(<App />);
    searchFor('Joao');
    expect(searchInput()).toHaveAttribute('title', title);
    fireEvent.submit(screen.getByRole('search', { name }));

    await new Promise((resolve) => { setTimeout(resolve, 20); }); // it would leave the page now
    expect(window.location.hash).toBe(`#${page}`);
  });
});
