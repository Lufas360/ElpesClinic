import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { ApiProvider } from '../api/provider';
import ContactLinkDialog from './ContactLinkDialog';

const showModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const close = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');
const rows = [{ id:'contact-1',display_name:'Contacto fictício A',phone:'+1 202 555 0199',email:null },{id:'contact-2',display_name:'Contacto fictício B',phone:null,email:'contacto@example.invalid'}];
let writes: unknown[], reads: URL[], readFailure: boolean, readPending: boolean;
let mode: 'ok'|'conflict'|'lost'|'pending';
let release: (()=>void)|undefined;
function setup(version=3) {
  const dismiss=vi.fn();
  const result=render(<ApiProvider><ContactLinkDialog identityId="identity-1" version={version} displayName="Perfil fictício" onDismiss={dismiss}/></ApiProvider>);
  return {...result,dismiss};
}
async function selectContact() { fireEvent.click(await screen.findByRole('radio',{name:/Contacto fictício A/})); }
beforeEach(()=>{
  writes=[]; reads=[]; readFailure=false; readPending=false; mode='ok'; release=undefined;
  HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};
  HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');};
  vi.stubGlobal('fetch',vi.fn(async(req:Request)=>{
    const url=new URL(req.url), json=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
    if(req.method==='GET' && url.pathname.endsWith('/contacts')) {
      reads.push(url);
      if(readFailure) return json({error:{code:'unavailable',message:'Indisponível.'}},503);
      if(readPending) return new Promise<Response>(()=>{});
      return json({count:21,results:url.searchParams.get('q')==='ausente'?[]:rows,next:url.searchParams.get('page')==='1'?'unused':null,previous:url.searchParams.get('page')==='2'?'unused':null});
    }
    if(req.method==='POST' && url.pathname.endsWith('/identity-1/link')) {
      writes.push(await req.json());
      if(mode==='lost') throw new TypeError('Resposta perdida');
      if(mode==='pending') await new Promise<void>(resolve=>{release=resolve;});
      if(mode==='conflict') return json({error:{code:'conflict',message:'Associação alterada.'}},409);
      return json({id:'identity-1',version:4,contact:'contact-1',link_state:'LINKED'});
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

it('requires explicit contact selection and confirms the existing versioned command',async()=>{
  setup(); expect(screen.getByRole('button',{name:'Confirmar associação'})).toBeDisabled();
  await selectContact(); fireEvent.click(screen.getByRole('button',{name:'Confirmar associação'}));
  await screen.findByText('Contacto associado.');
  expect(writes).toEqual([{contact:'contact-1',version:3}]);
});

it.each([['is under way', false], ['failed', true]])('keeps the contacts, the choice and the focus while a new read of them %s', async (_, fails) => {
  setup(); await selectContact();
  const chosen = screen.getByRole('radio', { name: /Contacto fictício A/ });
  chosen.focus(); readFailure = fails; readPending = !fails;
  // Any write in the app has what is on screen read again, as when a message that came is marked as read.
  await api.POST('/api/v1/calendars/sync').catch(() => undefined);
  await waitFor(() => expect(reads).toHaveLength(2));
  if (fails) await screen.findByText('Não foi possível pesquisar contactos.');
  else await act(async () => { await new Promise((resolve) => { setTimeout(resolve, 20); }); });

  expect(chosen).toBeInTheDocument();
  expect(chosen).toBeChecked();
  expect(chosen).toHaveFocus();
  expect(screen.queryByText('A pesquisar contactos…')).not.toBeInTheDocument();
  for (const name of ['Confirmar associação', 'Página seguinte']) expect(screen.getByRole('button', { name })).toBeEnabled();
});

it('still shows who was chosen when the answer is lost and nothing can be read any more', async () => {
  setup(); await selectContact(); mode = 'lost'; readFailure = true;
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar associação' }));
  await screen.findByText('Não foi possível pesquisar contactos.');

  expect(screen.getByRole('button', { name: 'Confirmar o mesmo pedido' })).toBeEnabled();
  expect(screen.getByRole('radio', { name: /Contacto fictício A/ })).toBeChecked();
});

it('searches and pages without writing an association or reusing a previous selection',async()=>{
  setup(); await selectContact();
  fireEvent.change(screen.getByLabelText('Nome, telefone ou e-mail'),{target:{value:'Contacto'}});
  expect(screen.getByRole('button',{name:'Confirmar associação'})).toBeDisabled();
  fireEvent.click(screen.getByRole('button',{name:'Pesquisar'}));
  await waitFor(()=>expect(reads.at(-1)?.searchParams.get('q')).toBe('Contacto'));
  expect(screen.getByRole('button',{name:'Confirmar associação'})).toBeDisabled();
  fireEvent.click(screen.getByRole('button',{name:'Página seguinte'}));
  await waitFor(()=>expect(reads.at(-1)?.searchParams.get('page')).toBe('2'));
  expect(writes).toHaveLength(0);
});

it('keeps the identity/version observed at open when parent metadata changes',async()=>{
  const {rerender,dismiss}=setup(); await selectContact();
  rerender(<ApiProvider><ContactLinkDialog identityId="identity-1" version={9} displayName="Perfil atualizado" onDismiss={dismiss}/></ApiProvider>);
  fireEvent.click(screen.getByRole('button',{name:'Confirmar associação'}));
  await screen.findByText('Contacto associado.');
  expect(writes).toEqual([{contact:'contact-1',version:3}]);
});

it('surfaces a conflict and requires fresh review instead of silently adopting a newer version',async()=>{
  mode='conflict'; const {dismiss}=setup(); await selectContact();
  fireEvent.click(screen.getByRole('button',{name:'Confirmar associação'}));
  await screen.findByText(/A associação mudou/);
  expect(screen.getByRole('button',{name:'Confirmar associação'})).toBeDisabled();
  fireEvent.click(screen.getByRole('button',{name:'Fechar'}));
  expect(dismiss).toHaveBeenCalledOnce(); expect(writes).toHaveLength(1);
});

it.each(['pending','lost'] as const)('locks a %s association even when discard was already offered',async(outcome)=>{
  mode=outcome; const {dismiss}=setup(); await selectContact();
  fireEvent.click(screen.getByRole('button',{name:'Fechar'}));
  expect(screen.getByRole('button',{name:'Descartar alterações'})).toBeEnabled();
  fireEvent.click(screen.getByRole('button',{name:'Confirmar associação'}));
  await waitFor(()=>expect(writes).toHaveLength(1));
  if(outcome==='lost') await screen.findByText(/Não foi possível confirmar a associação/);
  expect(screen.queryByRole('button',{name:'Descartar alterações'})).not.toBeInTheDocument();
  fireEvent(screen.getByRole('dialog'),new Event('cancel',{bubbles:true,cancelable:true}));
  expect(dismiss).not.toHaveBeenCalled();
  if(outcome==='lost') {
    mode='ok'; fireEvent.click(screen.getByRole('button',{name:'Confirmar o mesmo pedido'}));
    await screen.findByText('Contacto associado.'); expect(writes[1]).toEqual(writes[0]);
  } else { release?.(); await screen.findByText('Contacto associado.'); }
});

it('shows lookup failure without selectable stale contacts',async()=>{
  readFailure=true; setup();
  await screen.findByText('Não foi possível pesquisar contactos.');
  expect(screen.queryByRole('radio')).not.toBeInTheDocument();
  expect(screen.getByRole('button',{name:'Confirmar associação'})).toBeDisabled();
  expect(reads).toHaveLength(1); expect(writes).toHaveLength(0);
});

it('shows an honest empty search result',async()=>{
  setup(); await screen.findByRole('radio',{name:/Contacto fictício A/});
  fireEvent.change(screen.getByLabelText('Nome, telefone ou e-mail'),{target:{value:'ausente'}});
  fireEvent.click(screen.getByRole('button',{name:'Pesquisar'}));
  await screen.findByText('Não foram encontrados contactos.');
  expect(screen.queryByRole('radio')).not.toBeInTheDocument(); expect(writes).toHaveLength(0);
});

it('discards only after explicit confirmation and closes native modal before restoring focus',async()=>{
  const {dismiss}=setup(); await selectContact();
  fireEvent.click(screen.getByRole('button',{name:'Fechar'}));
  expect(dismiss).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Descartar alterações'}));
  expect(dismiss).toHaveBeenCalledOnce();
  expect(screen.getByRole('dialog',{hidden:true})).not.toHaveAttribute('open'); expect(writes).toHaveLength(0);
});

it.each(['edit','search','page'])('keeps unsaved-selection protection after a search %s',async(action)=>{
  const {dismiss}=setup(); await selectContact();
  if(action==='edit') fireEvent.change(screen.getByLabelText('Nome, telefone ou e-mail'),{target:{value:'Outro'}});
  if(action==='search') fireEvent.click(screen.getByRole('button',{name:'Pesquisar'}));
  if(action==='page') fireEvent.click(screen.getByRole('button',{name:'Página seguinte'}));
  fireEvent.click(screen.getByRole('button',{name:'Fechar'}));
  expect(dismiss).not.toHaveBeenCalled();
  expect(screen.getByRole('button',{name:'Descartar alterações'})).toBeEnabled();
  fireEvent(screen.getByRole('dialog'),new Event('cancel',{bubbles:true,cancelable:true}));
  expect(dismiss).not.toHaveBeenCalled(); expect(writes).toHaveLength(0);
});
