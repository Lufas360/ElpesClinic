import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { type ReactNode } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import AppointmentReplyDialog from './AppointmentReplyDialog';

const showModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const close = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');
const appointment = { id: 'appointment-1', contact: 'contact-1', service_name: 'Consulta fictícia', starts_at: '2026-09-26T09:00:00Z' };
let writes: unknown[];
let responseMode: 'ok' | 'lost' | 'refused' | 'pending';
let failRead: boolean;
let pendingRead: boolean;
let reads: number;
let emptyRead: boolean;
let expectedStart: string;
let release: (() => void) | undefined;
function wrapper({children}: {children:ReactNode}) { return <ApiProvider client={createQueryClient()}>{children}</ApiProvider>; }
function setup(receivedAt = '2026-09-24T09:00:00Z') {
  const dismiss = vi.fn();
  render(<AppointmentReplyDialog messageId="message-1" contactId="contact-1" staffId="staff-1" receivedAt={receivedAt} onDismiss={dismiss}/>, {wrapper});
  return dismiss;
}
async function selectAppointment() {
  await screen.findByRole('option', {name:/Consulta fictícia/});
  fireEvent.change(screen.getByLabelText('Marcação'), {target:{value:'appointment-1'}});
}
function request(reply = 'CHANGE_REQUEST') {
  fireEvent.change(screen.getByLabelText('Resposta do cliente'), {target:{value:reply}});
  fireEvent.click(screen.getByLabelText('Atribuir o seguimento a mim'));
  fireEvent.change(screen.getByLabelText('Data do prazo'), {target:{value:'2026-09-25'}});
  fireEvent.change(screen.getByLabelText('Hora do prazo (Lisboa)'), {target:{value:'11:00'}});
}
beforeEach(() => {
  writes=[]; responseMode='ok'; failRead=false; pendingRead=false; reads=0; emptyRead=false; release=undefined; expectedStart='2026-08-31T23:00:00.000Z';
  HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};
  HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');};
  vi.stubGlobal('fetch', vi.fn(async (req:Request) => {
    const url=new URL(req.url);
    const json=(data:unknown,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}});
    if(req.method==='GET' && url.pathname.endsWith('/appointments')) {
      expect(url.searchParams.get('start')).toBe(expectedStart);
      reads+=1;
      if(pendingRead) return new Promise<Response>(()=>{});
      return failRead ? json({error:{code:'unavailable',message:'Indisponível'}},503) : json(emptyRead ? [] : [appointment,{...appointment,id:'other',contact:'other-contact',service_name:'Não divulgar'}]);
    }
    if(req.method==='POST' && url.pathname.endsWith('/message-1/classify')) {
      writes.push(await req.json());
      if(responseMode==='lost') throw new TypeError('Resposta perdida');
      if(responseMode==='refused') return json({error:{code:'appointment_contact_mismatch',message:'Associação alterada.'}},409);
      if(responseMode==='pending') await new Promise<void>(resolve=>{release=resolve;});
      return json({id:'message-1',appointment:appointment.id,appointment_reply:'CONFIRMED'});
    }
    throw new Error('Unexpected request');
  }));
});
afterEach(()=>{
  release?.(); cleanup(); vi.unstubAllGlobals();
  for(const [name,descriptor] of [['showModal',showModal],['close',close]] as const) {
    if(descriptor) Object.defineProperty(HTMLDialogElement.prototype,name,descriptor);
    else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>)[name];
  }
});

it('filters by linked contact and submits explicit confirmation without a task', async()=>{
  setup(); await selectAppointment();
  expect(screen.queryByRole('option',{name:/Não divulgar/})).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Registar resposta'}));
  await screen.findByText('Resposta registada.');
  expect(writes).toEqual([{appointment:'appointment-1',reply:'CONFIRMED'}]);
});

it.each(['CHANGE_REQUEST','CANCEL_REQUEST'])('requires owner and deadline and posts a Lisbon instant for %s',async(reply)=>{
  setup(); await selectAppointment();
  fireEvent.change(screen.getByLabelText('Resposta do cliente'),{target:{value:'CHANGE_REQUEST'}});
  expect(screen.getByRole('button',{name:'Registar resposta'})).toBeDisabled();
  request(reply); fireEvent.click(screen.getByRole('button',{name:'Registar resposta'}));
  await screen.findByText('Resposta e tarefa registadas.');
  expect(writes).toEqual([{appointment:'appointment-1',reply,follow_up_owner:'staff-1',follow_up_due_at:'2026-09-25T10:00:00.000Z'}]);
});

it('uses the Lisbon month at the UTC month boundary',async()=>{
  expectedStart='2026-09-30T23:00:00.000Z';
  setup('2026-09-30T23:30:00Z');
  await selectAppointment();
  expect(screen.getByLabelText('Mês das marcações')).toHaveValue('2026-10');
});

it('shows empty contact results without permitting submission',async()=>{
  emptyRead=true; setup();
  await screen.findByText('Sem marcações para este contacto neste mês.');
  expect(screen.getByRole('button',{name:'Registar resposta'})).toBeDisabled();
  expect(writes).toHaveLength(0);
});

it('freezes ambiguous intent and retries only the identical payload',async()=>{
  responseMode='lost'; const dismiss=setup(); await selectAppointment(); request();
  fireEvent.click(screen.getByRole('button',{name:'Registar resposta'}));
  await screen.findByText(/Não foi possível confirmar o resultado/);
  expect(screen.getByLabelText('Marcação')).toBeDisabled();
  expect(screen.getByLabelText('Hora do prazo (Lisboa)')).toBeDisabled();
  fireEvent(screen.getByRole('dialog'),new Event('cancel',{bubbles:true,cancelable:true}));
  expect(dismiss).not.toHaveBeenCalled();
  expect(writes).toHaveLength(1);
  responseMode='ok'; fireEvent.click(screen.getByRole('button',{name:'Confirmar o mesmo pedido'}));
  await screen.findByText('Resposta e tarefa registadas.');
  expect(writes).toHaveLength(2); expect(writes[1]).toEqual(writes[0]);
});

it('blocks duplicate submits and dismissal while pending',async()=>{
  responseMode='pending'; const dismiss=setup(); await selectAppointment();
  const submit=screen.getByRole('button',{name:'Registar resposta'});
  fireEvent.click(submit); fireEvent.click(submit);
  await waitFor(()=>expect(writes).toHaveLength(1));
  expect(screen.getByLabelText('Marcação')).toBeDisabled();
  fireEvent(screen.getByRole('dialog'),new Event('cancel',{bubbles:true,cancelable:true}));
  expect(dismiss).not.toHaveBeenCalled();
  release?.(); await screen.findByText('Resposta registada.');
});

it.each(['pending','lost'] as const)('cannot discard a %s request through an already-open discard prompt',async(mode)=>{
  responseMode=mode; const dismiss=setup(); await selectAppointment();
  fireEvent.click(screen.getByRole('button',{name:'Fechar'}));
  expect(screen.getByRole('button',{name:'Descartar alterações'})).toBeEnabled();
  fireEvent.click(screen.getByRole('button',{name:'Registar resposta'}));
  await waitFor(()=>expect(writes).toHaveLength(1));
  if(mode==='lost') await screen.findByText(/Não foi possível confirmar o resultado/);
  expect(screen.queryByRole('button',{name:'Descartar alterações'})).not.toBeInTheDocument();
  fireEvent(screen.getByRole('dialog'),new Event('cancel',{bubbles:true,cancelable:true}));
  expect(dismiss).not.toHaveBeenCalled();
  if(mode==='pending') { release?.(); await screen.findByText('Resposta registada.'); }
});

it('shows definitive refusal and allows correcting the form',async()=>{
  responseMode='refused'; setup(); await selectAppointment();
  fireEvent.click(screen.getByRole('button',{name:'Registar resposta'}));
  await screen.findByText(/Associação alterada/);
  expect(screen.getByLabelText('Marcação')).toBeEnabled();
  expect(writes).toHaveLength(1);
});

it('does not submit without a successful appointment read',async()=>{
  failRead=true; setup();
  await screen.findByText(/Não foi possível carregar as marcações/);
  expect(screen.getByRole('button',{name:'Registar resposta'})).toBeDisabled();
  expect(writes).toHaveLength(0);
});

it.each([['is under way',false],['failed',true]])('keeps the button and its focus while a new read of the appointments %s',async(_,fails)=>{
  setup(); await selectAppointment();
  const save=screen.getByRole('button',{name:'Registar resposta'});
  save.focus(); failRead=fails; pendingRead=!fails;
  // Any write in the app has them read again, as when a message that came is marked as read.
  await api.POST('/api/v1/calendars/sync').catch(()=>undefined);
  await waitFor(()=>expect(reads).toBe(2));
  if(fails) await screen.findByText(/Não foi possível carregar as marcações/);
  else await act(async()=>{await new Promise(resolve=>{setTimeout(resolve,20);});});

  expect(screen.getByLabelText('Marcação')).toHaveValue('appointment-1');
  expect(save).toBeEnabled(); expect(save).toHaveFocus();
});

it('requires explicit discard for dirty forms',async()=>{
  const dismiss=setup(); await selectAppointment();
  fireEvent.click(screen.getByRole('button',{name:'Fechar'}));
  expect(dismiss).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Descartar alterações'}));
  expect(dismiss).toHaveBeenCalledOnce(); expect(writes).toHaveLength(0);
});

it('releases native modal inertness before asking the parent to restore focus',async()=>{
  let wasOpen: boolean | undefined;
  render(<AppointmentReplyDialog messageId="message-1" contactId="contact-1" staffId="staff-1" receivedAt="2026-09-24T09:00:00Z"
    onDismiss={()=>{wasOpen=screen.getByRole('dialog',{hidden:true}).hasAttribute('open');}}/>,{wrapper});
  await screen.findByRole('option',{name:/Consulta fictícia/});
  fireEvent.click(screen.getByRole('button',{name:'Fechar'}));
  expect(wasOpen).toBe(false);
});

it('rejects a Lisbon clock gap without any write',async()=>{
  setup(); await selectAppointment(); request();
  fireEvent.change(screen.getByLabelText('Data do prazo'),{target:{value:'2027-03-28'}});
  fireEvent.change(screen.getByLabelText('Hora do prazo (Lisboa)'),{target:{value:'01:30'}});
  fireEvent.click(screen.getByRole('button',{name:'Registar resposta'}));
  await screen.findByText(/Hora inválida ou ambígua/);
  expect(writes).toHaveLength(0);
});
