import { useRef, useState, type FormEvent } from 'react';
import { lisbonInstant } from '../api/booking';
import type { Schemas } from '../api/client';
import { addNote } from '../api/contacts';
import { completeFollowUp, createFollowUp } from '../api/journey';
import { useContactNotes, useContactTasks, useMe, useStaff } from '../api/queries';
import { useSave } from '../api/useSave';
import { useSendOnce } from '../api/useSendOnce';
import { waitingOnLabel, waitingOnShortLabel } from '../messaging/labels';
import Field from '../ui/Field';
import Loaded from '../ui/Loaded';
import Options from '../ui/Options';
import Pagination from '../ui/Pagination';
import { dayAndTime } from '../ui/time';
import { useUnsaved } from '../ui/useUnsaved';

type Task = Schemas['FollowUp'];

/** What is still to do about a contact, and what the team wrote about them. */
export default function ContactWork({ contactId }: { contactId: string }) {
  return <>
    <Tasks contactId={contactId} />
    <NewTask contactId={contactId} />
    <Notes contactId={contactId} />
  </>;
}

function Tasks({ contactId }: { contactId: string }) {
  const tasks = useContactTasks(contactId);
  const { save, pending, failure } = useSave();
  const [closing, setClosing] = useState<string>();
  const [notice, setNotice] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);

  async function complete(task: Task) {
    setNotice('');
    setClosing(task.id);
    const done = await save(() => completeFollowUp(task.id, task.version), async () => {
      const now = await tasks.refetch();
      return now.isSuccess && !now.data.results.some(({ id }) => id === task.id);
    });
    setClosing(undefined);
    if (!done) return;
    await tasks.refetch(); // the task's row goes, and with it the button that had the focus
    setNotice('Tarefa concluída.');
    heading.current?.focus();
  }

  return <section aria-labelledby="record-tasks">
    <h3 ref={heading} id="record-tasks" tabIndex={-1}>Tarefas por fazer</h3>
    <Loaded query={tasks} loading="A carregar as tarefas…" failed="Não foi possível carregar as tarefas.">{(list) => list.results.length ? <>
      <ul className="entries">{list.results.map((task) => <li key={task.id}>
        <strong>{task.title}</strong>
        <span>{dayAndTime(task.due_at)} · {task.owner_name} · {waitingOnLabel(task.waiting_on)}</span>
        {Date.parse(task.due_at) < tasks.dataUpdatedAt && <span className="late">Em atraso</span>}
        <button className="text-action" type="button" aria-label={`Concluir: ${task.title}`} aria-disabled={pending}
          onClick={() => { if (!pending) void complete(task); }}>{closing === task.id ? 'A concluir…' : 'Concluir'}</button>
      </li>)}</ul>
      {list.next && <p className="booking-note">Estão aqui as primeiras {list.results.length} de {list.count}.</p>}
    </> : <p className="booking-note">Sem tarefas por fazer.</p>}</Loaded>
    {failure && <p className="booking-error" role="alert">{failure}</p>}
    <p role="status">{notice}</p>
  </section>;
}

function NewTask({ contactId }: { contactId: string }) {
  const me = useMe(), staff = useStaff();
  const empty = { title: '', date: '', time: '', owner: '', waiting_on: 'CLINIC' as Task['waiting_on'] };
  const [fields, setFields] = useState(empty);
  const [wrong, setWrong] = useState<Partial<Record<'title' | 'date' | 'time' | 'owner', string>>>({});
  const [notice, setNotice] = useState('');
  const { form, submit, pending, unconfirmed, errors, failure } = useSendOnce(createFollowUp);
  const dirty = Object.entries(fields).some(([field, value]) => value !== empty[field as keyof typeof empty]);
  useUnsaved({ dirty, busy: pending });
  const owners = staff.data ?? (me.data ? [me.data] : []);
  const owner = fields.owner || me.data?.id || '';

  async function add(event: FormEvent) {
    event.preventDefault();
    setNotice('');
    const found: typeof wrong = {};
    let due_at = '';
    if (!fields.title.trim()) found.title = 'Indique o que fazer.';
    if (!fields.date || !fields.time) found[fields.date ? 'time' : 'date'] = 'Indique a data e a hora.';
    else try { due_at = lisbonInstant(fields.date, fields.time); } catch { found.time = 'Esta hora não existe ou repete-se nesse dia. Escolha outra.'; }
    if (!owner) found.owner = 'Escolha quem fica responsável.';
    setWrong(found);
    const [first] = Object.keys(found);
    if (first) { form.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus(); return; }
    const added = await submit({ contact: contactId, title: fields.title.trim(), due_at, owner, waiting_on: fields.waiting_on });
    if (added) { setFields(empty); setNotice('Tarefa adicionada.'); }
  }

  const control = (name: keyof typeof empty) => ({
    name, value: fields[name],
    onChange: (event: { target: { value: string } }) => setFields((current) => ({ ...current, [name]: event.target.value })),
  });

  return <details className="new-task">
    <summary>Nova tarefa</summary>
    <form ref={form} className="booking-form" noValidate onSubmit={add}>
      <fieldset className="connected-booking-fields" disabled={pending || unconfirmed}>
        <Field label="O que fazer" error={wrong.title ?? errors.get('title')}>{(field) => <input {...field} {...control('title')} aria-required maxLength={200} autoComplete="off" />}</Field>
        <div className="booking-row">
          <Field label="Data" error={wrong.date ?? errors.get('due_at')}>{(field) => <input {...field} {...control('date')} type="date" aria-required />}</Field>
          <Field label="Hora" error={wrong.time}>{(field) => <input {...field} {...control('time')} type="time" aria-required />}</Field>
        </div>
        <Field label="Responsável pela tarefa" error={wrong.owner ?? errors.get('owner')}>{(field) => <select {...field} {...control('owner')} value={owner}>
          <Options chosen={owner} fixed={owner ? [] : [['', 'Escolher…']]} offered={owners.map(({ id, display_name }) => [id, display_name])} />
        </select>}</Field>
        <Field label="Quem tem de agir" error={errors.get('waiting_on')}>{(field) => <select {...field} {...control('waiting_on')}>
          {(['CLINIC', 'CONTACT'] as const).map((code) => <option key={code} value={code}>{waitingOnShortLabel(code)}</option>)}
        </select>}</Field>
      </fieldset>
      {failure && <p className="booking-error" role="alert">{failure}</p>}
      <div className="record-actions">
        <button className="secondary-button" type="submit" aria-disabled={pending}><span>{pending ? 'A guardar…' : unconfirmed ? 'Confirmar o mesmo pedido' : 'Adicionar tarefa'}</span></button>
        <p role="status">{notice}</p>
      </div>
    </form>
  </details>;
}

function Notes({ contactId }: { contactId: string }) {
  const [page, setPage] = useState(1);
  const notes = useContactNotes(contactId, page);
  const [body, setBody] = useState('');
  const [empty, setEmpty] = useState(false);
  const [notice, setNotice] = useState('');
  const { form, submit, pending, unconfirmed, errors, failure } = useSendOnce((note: { id: string; body: string }) => addNote(contactId, note));
  const field = useRef<HTMLTextAreaElement>(null);
  useUnsaved({ dirty: Boolean(body.trim()), busy: pending });

  async function add(event: FormEvent) {
    event.preventDefault();
    setNotice('');
    setEmpty(!body.trim());
    if (!body.trim()) { field.current?.focus(); return; }
    if (await submit({ body: body.trim() })) { setBody(''); setPage(1); setNotice('Nota adicionada.'); }
  }

  return <section aria-labelledby="record-notes">
    <h3 id="record-notes">Notas</h3>
    <form ref={form} className="booking-form" noValidate onSubmit={add}>
      <Field label="Nova nota" error={empty ? 'Escreva a nota.' : errors.get('body')}>{(control) =>
        <textarea {...control} ref={field} rows={3} maxLength={5000} readOnly={pending || unconfirmed} value={body} onChange={(event) => setBody(event.target.value)} />}</Field>
      {failure && <p className="booking-error" role="alert">{failure}</p>}
      <div className="record-actions">
        <button className="secondary-button" type="submit" aria-disabled={pending}><span>{pending ? 'A guardar…' : unconfirmed ? 'Confirmar o mesmo pedido' : 'Adicionar nota'}</span></button>
        <p role="status">{notice}</p>
      </div>
    </form>
    <Loaded query={notes} loading="A carregar as notas…" failed="Não foi possível carregar as notas.">{(list) => <>
      {list.results.length ? <ul className="entries">{list.results.map((note) => <li key={note.id}>
        <span className="note-body">{note.body}</span>
        <span>{dayAndTime(note.created_at)} · {note.author_name}</span>
      </li>)}</ul> : <p className="booking-note">Sem notas.</p>}
      <Pagination label="Páginas de notas" page={page} list={list} loading={notes.isPlaceholderData} onChange={setPage} />
    </>}</Loaded>
  </section>;
}
