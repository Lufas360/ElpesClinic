import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../test/TestApp';

const showModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const close = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');
const states = ['Confirmado', 'Cancelado', 'Compareceu', 'Não compareceu', 'Expirado'];
const panel = () => screen.getByRole('complementary', { name: 'Detalhes da consulta' });
const card = (instant = '2026-09-24T08:00:00Z') => screen.getAllByRole('article').find((article) => article.querySelector('time')?.getAttribute('datetime') === instant)!;
const openDetails = (article = card()) => fireEvent.click(within(article).getByRole('button'));
const navigate = (route: string) => act(() => {
  window.history.replaceState(null, '', `/#${route}`);
  window.dispatchEvent(new HashChangeEvent('hashchange'));
});

describe('session detail actions', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-09-24T11:00:00Z'));
    window.history.replaceState(null, '', '/#agenda');
    // Browser verification covers native focus trapping and background inertness.
    Object.defineProperty(HTMLDialogElement.prototype, 'showModal', { configurable: true, value: function (this: HTMLDialogElement) { this.setAttribute('open', ''); } });
    Object.defineProperty(HTMLDialogElement.prototype, 'close', { configurable: true, value: function (this: HTMLDialogElement) { this.removeAttribute('open'); this.dispatchEvent(new Event('close')); } });
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    window.history.replaceState(null, '', '/');
    for (const [name, descriptor] of [['showModal', showModal], ['close', close]] as const) {
      if (descriptor) Object.defineProperty(HTMLDialogElement.prototype, name, descriptor);
      else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>)[name];
    }
  });

  it('changes only the selected ID, announces local success, and keeps state across views and routes', () => {
    render(<App />);
    navigate('jornada');
    const journey = screen.getByRole('main').textContent;
    navigate('agenda');
    openDetails();
    const select = within(panel()).getByRole('combobox', { name: 'Estado' });
    expect(select.tagName).toBe('SELECT');
    expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual(states);
    expect(select).toHaveValue('Confirmado');
    select.focus();
    for (const state of states.slice(1)) {
      fireEvent.change(select, { target: { value: state } });
      expect(select).toHaveValue(state);
      expect(select).toHaveFocus();
      expect(within(card()).getByText(state)).toBeInTheDocument();
      expect(within(card('2026-09-01T08:00:00Z')).getByText('Compareceu')).toBeInTheDocument();
      expect(screen.getAllByRole('status').some((status) => /sessão|exemplo local/i.test(status.textContent ?? ''))).toBe(true);
    }
    fireEvent.click(screen.getByRole('button', { name: 'Lista de compromissos' }));
    const row = screen.getAllByRole('row').find((item) => item.textContent?.includes('24/09/2026') && item.textContent.includes('Mariana Costa'))!;
    expect(within(row).getByText('Expirado')).toBeInTheDocument();
    navigate('jornada');
    expect(screen.getByRole('main').textContent).toBe(journey);
    navigate('agenda');
    expect(within(card()).getByText('Expirado')).toBeInTheDocument();
    openDetails();
    expect(within(panel()).getByRole('combobox', { name: 'Estado' })).toHaveValue('Expirado');
  });

  it('rejects an injected unsupported state without changing the appointment', () => {
    render(<App />);
    openDetails();
    const select = within(panel()).getByRole('combobox', { name: 'Estado' });
    const injected = document.createElement('option');
    injected.value = 'Unsupported';
    injected.textContent = 'Unsupported';
    select.append(injected);
    fireEvent.change(select, { target: { value: 'Unsupported' } });
    expect(within(card()).getByText('Confirmado')).toBeInTheDocument();
    expect(card()).not.toHaveTextContent('Unsupported');
    fireEvent.click(within(panel()).getByRole('button', { name: 'Fechar detalhes' }));
    openDetails();
    expect(within(panel()).getByRole('combobox', { name: 'Estado' })).toHaveValue('Confirmado');
  });

  it.each(['Fechar janela', 'Guardar no exemplo', 'native cancel'])('opens one contact dialog and returns to its panel through %s', (action) => {
    render(<App />);
    openDetails();
    const trigger = within(panel()).getByRole('button', { name: 'Abrir contacto' });
    trigger.focus();
    fireEvent.click(trigger);
    const dialog = screen.getByRole('dialog', { name: 'Mariana Costa' });
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    expect(screen.getAllByRole('dialog')).toHaveLength(1);
    expect(panel()).toBeInTheDocument();
    expect(dialog).toHaveTextContent('Mariana Costa');
    expect(dialog).toHaveTextContent('Consulta de avaliação · WhatsApp');
    expect(within(dialog).getByRole('combobox', { name: 'Etapa da jornada' })).toHaveValue('Novo contacto');
    expect(dialog).not.toHaveTextContent(/\+351|@|Novo lead/);
    if (action === 'native cancel') {
      const escape = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true });
      fireEvent(dialog, escape);
      expect(escape.defaultPrevented).toBe(false);
      expect(panel()).toBeInTheDocument();
      fireEvent(dialog, new Event('cancel', { cancelable: true }));
    } else fireEvent.click(within(dialog).getByRole('button', { name: action }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(panel()).toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it('lets a new session booking change state and shows only its available contact information', () => {
    render(<App />);
    fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
    const booking = within(screen.getByRole('dialog', { name: 'Nova consulta' }));
    fireEvent.change(booking.getByLabelText('Nome'), { target: { value: 'Contacto Aurora Exemplo' } });
    fireEvent.click(booking.getByRole('button', { name: 'Guardar no exemplo' }));
    const created = screen.getByRole('article', { name: '15:00 Consulta de avaliação — Contacto Aurora Exemplo' });
    openDetails(created);
    fireEvent.change(within(panel()).getByRole('combobox', { name: 'Estado' }), { target: { value: 'Cancelado' } });
    expect(within(created).getByText('Cancelado')).toBeInTheDocument();
    fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
    const dialog = screen.getByRole('dialog', { name: 'Contacto Aurora Exemplo' });
    expect(dialog).toHaveTextContent('Contacto Aurora Exemplo');
    expect(dialog).toHaveTextContent('Consulta de avaliação');
    expect(dialog).not.toHaveTextContent(/\+351|@|WhatsApp|Novo lead/);
    expect(within(dialog).getByRole('combobox', { name: 'Etapa da jornada' })).toHaveValue('Novo contacto');
  });

  it('contact regression: matches the reference popup and discards unsaved stage on close or cancel', () => {
    render(<App />);
    openDetails();
    for (const cancel of [false, true]) {
      fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
      const dialog = screen.getByRole('dialog', { name: 'Mariana Costa' });
      expect(dialog).toHaveTextContent('Consulta de avaliação · WhatsApp');
      const stage = within(dialog).getByRole('combobox', { name: 'Etapa da jornada' });
      expect(within(stage).getAllByRole('option').map((option) => option.textContent)).toEqual(['Novo contacto', 'Pendência', '1ª consulta marcada', 'Faltou à 1ª consulta', '1ª consulta realizada', 'Desistiu']);
      expect((stage as HTMLSelectElement).selectedOptions[0]).toHaveTextContent('Novo contacto');
      expect(within(dialog).getByRole('button', { name: 'Guardar no exemplo' })).toBeEnabled();
      fireEvent.change(stage, { target: { value: (within(stage).getByRole('option', { name: 'Pendência' }) as HTMLOptionElement).value } });
      if (cancel) fireEvent(dialog, new Event('cancel', { cancelable: true }));
      else fireEvent.click(within(dialog).getByRole('button', { name: 'Fechar janela' }));
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    }
    fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
    expect((screen.getByRole('combobox', { name: 'Etapa da jornada' }) as HTMLSelectElement).selectedOptions[0]).toHaveTextContent('Novo contacto');
  });

  it('contact regression: saves by contact across appointments and routes without changing attendance', () => {
    render(<App />);
    openDetails();
    fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
    const stage = screen.getByRole('combobox', { name: 'Etapa da jornada' });
    fireEvent.change(stage, { target: { value: (within(stage).getByRole('option', { name: 'Desistiu' }) as HTMLOptionElement).value } });
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Guardar no exemplo' }));
    expect(screen.getAllByRole('status').some((status) => status.textContent?.includes('Etapa Desistiu guardada nesta sessão'))).toBe(true);
    expect(within(card()).getByText('Confirmado')).toBeInTheDocument();
    expect(within(card('2026-09-01T08:00:00Z')).getByText('Compareceu')).toBeInTheDocument();
    fireEvent.change(within(panel()).getByRole('combobox', { name: 'Estado' }), { target: { value: 'Não compareceu' } });
    navigate('jornada');
    navigate('agenda');
    openDetails(card('2026-09-01T08:00:00Z'));
    fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
    expect((screen.getByRole('combobox', { name: 'Etapa da jornada' }) as HTMLSelectElement).selectedOptions[0]).toHaveTextContent('Desistiu');
    expect(within(card()).getByText('Não compareceu')).toBeInTheDocument();
  });

  it('contact regression: gives a same-name booking its own contact identity and honest unknown origin', () => {
    render(<App />);
    openDetails();
    fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
    const stage = screen.getByRole('combobox', { name: 'Etapa da jornada' });
    fireEvent.change(stage, { target: { value: (within(stage).getByRole('option', { name: 'Desistiu' }) as HTMLOptionElement).value } });
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Guardar no exemplo' }));
    fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
    const booking = within(screen.getByRole('dialog', { name: 'Nova consulta' }));
    fireEvent.change(booking.getByLabelText('Nome'), { target: { value: 'Mariana Costa' } });
    fireEvent.click(booking.getByRole('button', { name: 'Guardar no exemplo' }));
    openDetails(screen.getByRole('article', { name: '15:00 Consulta de avaliação — Mariana Costa' }));
    fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
    expect(screen.getByRole('dialog')).toHaveTextContent('Consulta de avaliação · Origem não indicada');
    expect((screen.getByRole('combobox', { name: 'Etapa da jornada' }) as HTMLSelectElement).selectedOptions[0]).toHaveTextContent('Novo contacto');
  });

  it('wraps Tab and Shift+Tab within the contact dialog', () => {
    render(<App />);
    openDetails();
    fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
    const dialog = screen.getByRole('dialog', { name: 'Mariana Costa' });
    const first = within(dialog).getByRole('button', { name: 'Fechar janela' });
    const last = within(dialog).getByRole('button', { name: 'Guardar no exemplo' });
    first.focus();
    fireEvent.keyDown(first, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();
    fireEvent.keyDown(last, { key: 'Tab' });
    expect(first).toHaveFocus();
  });
});
