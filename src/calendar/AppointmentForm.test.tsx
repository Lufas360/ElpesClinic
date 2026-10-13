import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../test/TestApp';

const originalShowModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const originalClose = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');

describe('session appointment form', () => {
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
    expect(form.getByRole('button', { name: 'Guardar no exemplo' })).toBeEnabled();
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

  it('saves one trimmed, confirmed appointment and opens its selected month', () => {
    render(<App />);
    const { form } = openForm();
    fireEvent.change(form.getByRole('textbox', { name: 'Nome' }), { target: { value: '  Contacto Exemplo  ' } });
    fireEvent.change(form.getByLabelText('Data'), { target: { value: '2026-10-07' } });
    fireEvent.change(form.getByLabelText('Hora'), { target: { value: '09:30' } });
    const service = form.getByRole('combobox', { name: 'Consulta' });
    const followUp = within(service).getByRole('option', { name: 'Consulta de seguimento' }) as HTMLOptionElement;
    fireEvent.change(service, { target: { value: followUp.value } });

    fireEvent.click(form.getByRole('button', { name: 'Guardar no exemplo' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Outubro de 2026' })).toBeInTheDocument();
    const card = screen.getByRole('article', { name: '09:30 Consulta de seguimento — Contacto Exemplo' });
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(within(card).getByText('Confirmado')).toBeInTheDocument();
    expect(within(card).getByText('Contacto Exemplo')).toHaveTextContent(/^Contacto Exemplo$/);
    expect(card.querySelector('time')).toHaveAttribute('datetime', '2026-10-07T08:30:00.000Z');
    expect(screen.getByRole('status')).toHaveTextContent(/sessão/i);
    expect(screen.getByRole('button', { name: 'Nova consulta' })).toHaveFocus();
  });

  function fillForm(date = '2026-09-24', time = '15:00') {
    const opened = openForm();
    fireEvent.change(opened.form.getByLabelText('Nome'), { target: { value: 'Contacto Exemplo' } });
    fireEvent.change(opened.form.getByLabelText('Data'), { target: { value: date } });
    fireEvent.change(opened.form.getByLabelText('Hora'), { target: { value: time } });
    return opened;
  }

  function submit(dialog: HTMLElement) {
    fireEvent.submit(dialog.querySelector('form')!);
  }

  it.each([
    ['2026-07-14', '15:00', 'Julho de 2026', '2026-07-14T14:00:00.000Z'],
    ['2026-12-14', '15:00', 'Dezembro de 2026', '2026-12-14T15:00:00.000Z'],
    ['9999-12-31', '15:00', 'Dezembro de 9999', '9999-12-31T15:00:00.000Z'],
    ['0999-09-24', '15:00', 'Setembro de 999', '0999-09-24T15:36:45.000Z'],
  ])('shows Lisbon %s %s and exposes the UTC instant on its card', (date, time, month, instant) => {
    // Assert the test browser is outside Lisbon; local parsing must fail here.
    expect(new Date('2026-09-24T15:00:00Z').getTimezoneOffset()).toBe(240);
    render(<App />);
    submit(fillForm(date, time).dialog);
    expect(screen.getByRole('table', { name: month })).toBeInTheDocument();
    const card = screen.getByRole('article', { name: '15:00 Consulta de avaliação — Contacto Exemplo' });
    expect(card.querySelector('time')).toHaveAttribute('datetime', instant);
    expect(card.querySelector('time')).toHaveTextContent('15:00');
  });

  it.each([
    ['Nome', ''], ['Nome', '   '], ['Nome', 'X'.repeat(81)],
    ['Data', ''], ['Data', '2026-02-30'], ['Hora', ''], ['Hora', '25:00'], ['Hora', '15:00:30'],
  ])('rejects invalid %s input %j with an error linked to that field', (label, value) => {
    render(<App />);
    const { dialog, form } = fillForm();
    const field = form.getByLabelText(label);
    fireEvent.change(field, { target: { value } });
    submit(dialog);
    expect(dialog).toHaveAttribute('open');
    expect(screen.getAllByRole('article')).toHaveLength(28);
    expect(screen.queryByRole('article', { name: /Contacto Exemplo/ })).not.toBeInTheDocument();
    expect(field).toHaveAttribute('aria-invalid', 'true');
    const errorIds = field.getAttribute('aria-describedby')?.split(/\s+/) ?? [];
    expect(errorIds.some((id) => !!document.getElementById(id)?.textContent?.trim())).toBe(true);
    expect(document.getElementById(errorIds[0])?.previousElementSibling).toBe(field.closest('label'));
  });

  it.each(['2026-03-29', '2026-10-25'])('rejects the missing or repeated Lisbon hour on %s', (date) => {
    render(<App />);
    const { dialog, form } = fillForm(date, '01:30');
    submit(dialog);
    expect(dialog).toHaveAttribute('open');
    expect(screen.getAllByRole('article')).toHaveLength(28);
    const time = form.getByLabelText('Hora');
    expect(time).toHaveAttribute('aria-invalid', 'true');
    const errorIds = time.getAttribute('aria-describedby')?.split(/\s+/) ?? [];
    expect(errorIds.some((id) => /outr[ao].*hora/i.test(document.getElementById(id)?.textContent ?? ''))).toBe(true);
  });

  it('preserves a saved card across routes but resets it when the app remounts', () => {
    const app = render(<App />);
    submit(fillForm().dialog);
    for (const route of ['contactos', 'agenda']) {
      act(() => {
        window.history.replaceState(null, '', `/#${route}`);
        window.dispatchEvent(new HashChangeEvent('hashchange'));
      });
      expect(screen.getByRole('heading', { level: 1, name: route === 'agenda' ? 'Calendários' : 'Contactos' })).toBeInTheDocument();
    }
    expect(screen.getAllByRole('article', { name: /Contacto Exemplo/ })).toHaveLength(1);
    app.unmount();
    render(<App />);
    expect(screen.queryByRole('article', { name: /Contacto Exemplo/ })).not.toBeInTheDocument();
    expect(screen.getAllByRole('article')).toHaveLength(28);
  });

  it('keeps search active and announces when it hides the saved card', () => {
    render(<App />);
    const search = screen.getByRole('searchbox', { name: 'Pesquisar contactos e consultas' });
    fireEvent.change(search, { target: { value: 'sem correspondência' } });
    submit(fillForm().dialog);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(search).toHaveValue('sem correspondência');
    expect(screen.queryByRole('article')).not.toBeInTheDocument();
    expect(screen.getAllByRole('status').some((status) => /sessão/i.test(status.textContent ?? '') && /pesquisa/i.test(status.textContent ?? ''))).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Limpar pesquisa' }));
    expect(screen.getAllByRole('article', { name: /Contacto Exemplo/ })).toHaveLength(1);
  });

  it('discards cancelled edits and opens fresh defaults without creating a card', () => {
    render(<App />);
    const { form } = fillForm('2026-12-14', '09:30');
    fireEvent.change(form.getByLabelText('Consulta'), { target: { value: 'Consulta de seguimento' } });
    fireEvent.click(form.getByRole('button', { name: 'Cancelar' }));
    const reopened = openForm().form;
    expect(reopened.getByLabelText('Nome')).toHaveValue('');
    expect(reopened.getByLabelText('Data')).toHaveValue('2026-09-24');
    expect(reopened.getByLabelText('Hora')).toHaveValue('15:00');
    expect(reopened.getByLabelText('Consulta')).toHaveValue('Consulta de avaliação');
    expect(screen.getAllByRole('article')).toHaveLength(28);
  });

  it('creates only one card when the same form submits twice before the render flushes', () => {
    render(<App />);
    const { dialog } = fillForm();
    act(() => { submit(dialog); submit(dialog); });
    expect(screen.getAllByRole('article', { name: /Contacto Exemplo/ })).toHaveLength(1);
    expect(screen.getAllByRole('article')).toHaveLength(29);
  });
});
