import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

const originalShowModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const originalClose = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');

describe('appointment form shell', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-09-24T11:00:00Z'));
    window.history.replaceState(null, '', '/#agenda');
    // jsdom has no native dialog lifecycle. Browser verification covers modal
    // focus trapping, Escape, backdrop hit testing, and background inertness.
    Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
      configurable: true,
      value: function (this: HTMLDialogElement) {
        this.setAttribute('open', '');
      },
    });
    Object.defineProperty(HTMLDialogElement.prototype, 'close', {
      configurable: true,
      value: function (this: HTMLDialogElement) {
        this.removeAttribute('open');
        this.dispatchEvent(new Event('close'));
      },
    });
  });

  afterEach(() => {
    cleanup();
    if (originalShowModal) Object.defineProperty(HTMLDialogElement.prototype, 'showModal', originalShowModal);
    else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>).showModal;
    if (originalClose) Object.defineProperty(HTMLDialogElement.prototype, 'close', originalClose);
    else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>).close;
    vi.useRealTimers();
    window.history.replaceState(null, '', '/');
  });

  function openForm() {
    const trigger = screen.getByRole('button', { name: 'Nova consulta' });
    trigger.focus();
    fireEvent.click(trigger);
    const dialog = screen.getByRole('dialog', { name: 'Nova consulta' });
    return { trigger, dialog, form: within(dialog) };
  }

  it('opens a named native dialog with the reference fields, defaults, and services', () => {
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: 'Calendários' })).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    const { dialog, form } = openForm();
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    const name = form.getByRole('textbox', { name: 'Nome' });
    expect(name).toHaveValue('');
    expect(name).toHaveAttribute('maxlength', '80');
    expect(name).toBeRequired();
    expect(name).toHaveFocus();
    const date = form.getByLabelText('Data');
    expect(date).toHaveAttribute('type', 'date');
    expect(date).toHaveValue('2026-09-24');
    expect(date).toBeRequired();
    const time = form.getByLabelText('Hora');
    expect(time).toHaveAttribute('type', 'time');
    expect(time).toHaveValue('15:00');
    expect(time).toBeRequired();
    const service = form.getByRole('combobox', { name: 'Consulta' });
    expect(within(service).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Consulta de avaliação', 'Consulta de seguimento',
    ]);
    expect(within(service).getByRole('option', { name: 'Consulta de avaliação' })).toHaveProperty('selected', true);
    expect(form.getByRole('button', { name: 'Cancelar' })).toBeEnabled();
    expect(form.getByRole('button', { name: 'Fechar janela' })).toBeEnabled();
    expect(form.getByRole('button', { name: 'Guardar no exemplo' })).toBeDisabled();
  });

  it.each(['Cancelar', 'Fechar janela', 'native cancel'])('dismisses through %s and restores the trigger focus', (action) => {
    render(<App />);
    const { trigger, dialog, form } = openForm();
    fireEvent.change(form.getByRole('textbox', { name: 'Nome' }), { target: { value: 'Contacto Exemplo' } });
    if (action === 'native cancel') {
      fireEvent(dialog, new Event('cancel', { cancelable: true }));
    } else {
      fireEvent.click(form.getByRole('button', { name: action }));
    }

    expect(screen.queryByRole('dialog', { name: 'Nova consulta' })).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
    expect(screen.getAllByRole('article')).toHaveLength(28);
  });

  it('keeps saving unavailable even after the shell fields are filled', () => {
    render(<App />);
    const { form } = openForm();
    fireEvent.change(form.getByRole('textbox', { name: 'Nome' }), { target: { value: 'Contacto Exemplo' } });
    fireEvent.change(form.getByLabelText('Data'), { target: { value: '2026-10-07' } });
    fireEvent.change(form.getByLabelText('Hora'), { target: { value: '09:30' } });
    const service = form.getByRole('combobox', { name: 'Consulta' });
    const followUp = within(service).getByRole('option', { name: 'Consulta de seguimento' }) as HTMLOptionElement;
    fireEvent.change(service, { target: { value: followUp.value } });

    expect(form.getByRole('button', { name: 'Guardar no exemplo' })).toBeDisabled();
    expect(screen.getAllByRole('article')).toHaveLength(28);
  });
});
