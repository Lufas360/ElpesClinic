import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CalendarView from './CalendarView';
import type { DemoAppointment } from './demoAppointments';

const records: DemoAppointment[] = [
  { id: 'first', contact: 'Contacto Aurora Exemplo', service: 'Consulta de avaliação', startsAt: '2026-08-31T23:30:00Z', status: 'Confirmado' },
  { id: 'second', contact: 'Contacto Boreal Exemplo', service: 'Consulta de seguimento', startsAt: '2026-09-24T13:00:00Z', status: 'Compareceu' },
];
const firstName = '00:30 Consulta de avaliação — Contacto Aurora Exemplo';
const secondName = '14:00 Consulta de seguimento — Contacto Boreal Exemplo';
const panel = () => screen.getByRole('complementary', { name: 'Detalhes da consulta' });
const absentPanel = () => expect(screen.queryByRole('complementary', { name: 'Detalhes da consulta' })).not.toBeInTheDocument();
const cardTrigger = (name = firstName) => within(screen.getByRole('article', { name })).getByRole('button', { name });
const listTrigger = (name = firstName) => {
  const row = screen.getAllByRole('row').find((candidate) => within(candidate).queryByRole('button', { name }));
  expect(row).toBeDefined();
  return within(row!).getByRole('button', { name });
};
const showModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const close = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');

describe('appointment details', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-09-24T11:00:00Z'));
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    for (const [name, descriptor] of [['showModal', showModal], ['close', close]] as const) {
      if (descriptor) Object.defineProperty(HTMLDialogElement.prototype, name, descriptor);
      else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>)[name];
    }
  });

  it.each(['Mês', 'Lista'])('opens from %s, focuses close, and restores its trigger', (view) => {
    render(<CalendarView records={records} onCreate={vi.fn()} />);
    if (view === 'Lista') fireEvent.click(screen.getByRole('button', { name: 'Lista de compromissos' }));
    const trigger = view === 'Lista' ? listTrigger() : cardTrigger();
    trigger.focus();
    fireEvent.click(trigger);
    expect(within(panel()).getByRole('heading', { name: 'Ver detalhes' })).toBeInTheDocument();
    expect(within(panel()).getByText(records[0].contact)).toBeInTheDocument();
    const closeButton = within(panel()).getByRole('button', { name: 'Fechar detalhes' });
    expect(closeButton).toHaveFocus();
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    fireEvent.click(closeButton);
    absentPanel();
    expect(trigger).toHaveFocus();
  });

  it('updates one panel when another appointment is selected and restores that trigger on Escape', () => {
    render(<CalendarView records={records} onCreate={vi.fn()} />);
    fireEvent.click(cardTrigger());
    const selected = cardTrigger(secondName);
    fireEvent.click(selected);
    expect(screen.getAllByRole('complementary', { name: 'Detalhes da consulta' })).toHaveLength(1);
    expect(within(panel()).getByText(records[1].contact)).toBeInTheDocument();
    expect(within(panel()).queryByText(records[0].contact)).not.toBeInTheDocument();
    fireEvent.keyDown(within(panel()).getByRole('button', { name: 'Fechar detalhes' }), { key: 'Escape' });
    absentPanel();
    expect(selected).toHaveFocus();
  });

  it('uses the Lisbon date and time, honest missing metadata, and the current state', () => {
    render(<CalendarView records={records} onCreate={vi.fn()} />);
    fireEvent.click(cardTrigger());
    expect(panel()).toHaveTextContent('01/09/2026');
    expect(panel()).toHaveTextContent('00:30');
    expect(panel()).toHaveTextContent('Estado');
    expect(within(panel()).getByText('Confirmado')).toBeInTheDocument();
    for (const label of ['Proprietário do compromisso', 'Calendário', 'Convidados', 'Gabinete', 'Origem']) {
      expect(within(panel()).getByText(label)).toBeInTheDocument();
    }
    expect(within(panel()).getAllByText('Não indicado').length).toBeGreaterThanOrEqual(6);
    expect(panel()).not.toHaveTextContent(/Google Calendar|Equipa clínica|30 min/);
    expect(within(panel()).getAllByText(records[0].contact)).toHaveLength(1);
    expect(within(panel()).getByRole('combobox', { name: 'Estado' })).toHaveValue('Confirmado');
    expect(within(panel()).getByRole('button', { name: 'Abrir contacto' })).toBeInTheDocument();
  });

  it('closes hidden selection and does not reopen it when the search clears', () => {
    const onCreate = vi.fn();
    const { rerender } = render(<CalendarView records={records} onCreate={onCreate} />);
    fireEvent.click(cardTrigger());
    rerender(<CalendarView records={records} query="Boreal" onCreate={onCreate} />);
    absentPanel();
    rerender(<CalendarView records={records} query="" onCreate={onCreate} />);
    absentPanel();
    expect(cardTrigger()).toBeInTheDocument();
  });

  it('closes on month navigation and stays closed when returning', () => {
    render(<CalendarView records={records} onCreate={vi.fn()} />);
    fireEvent.click(cardTrigger());
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    absentPanel();
    fireEvent.click(screen.getByRole('button', { name: 'Mês anterior' }));
    absentPanel();
  });

  it('closes details if the selected record is removed', () => {
    const onCreate = vi.fn();
    const { rerender } = render(<CalendarView records={records} onCreate={onCreate} />);
    fireEvent.click(cardTrigger());
    rerender(<CalendarView records={[records[1]]} onCreate={onCreate} />);
    absentPanel();
  });

  it('leaves Escape to the booking modal while details are open', () => {
    Object.defineProperty(HTMLDialogElement.prototype, 'showModal', { configurable: true, value: function (this: HTMLDialogElement) { this.setAttribute('open', ''); } });
    Object.defineProperty(HTMLDialogElement.prototype, 'close', { configurable: true, value: function (this: HTMLDialogElement) { this.removeAttribute('open'); this.dispatchEvent(new Event('close')); } });
    render(<CalendarView records={records} onCreate={vi.fn()} />);
    fireEvent.click(cardTrigger());
    fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
    const dialog = screen.getByRole('dialog', { name: 'Nova consulta' });
    const escape = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true });
    fireEvent(within(dialog).getByLabelText('Nome'), escape);
    expect(escape.defaultPrevented).toBe(false);
    expect(panel()).toBeInTheDocument();
    fireEvent(dialog, new Event('cancel', { cancelable: true }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(panel()).toBeInTheDocument();
  });
});
