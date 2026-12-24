import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import Options from './Options';

type Shown = Parameters<typeof Options>[0];
const select = (shown: Shown) => <select aria-label="Consulta" value={shown.chosen} onChange={() => {}}><Options {...shown} /></select>;
const names = () => screen.queryAllByRole('option').map((option) => option.textContent);
afterEach(cleanup);

it('says that a choice is no longer offered only once it knows what is', () => {
  const { rerender } = render(select({ chosen: 'gone', offered: undefined }));
  expect(names()).toEqual(['Escolha anterior']);

  rerender(select({ chosen: 'gone', offered: [['service-1', 'Avaliação']] }));
  expect(names()).toEqual(['Avaliação', 'Escolha anterior (já não disponível)']);
  expect(screen.getByLabelText('Consulta')).toHaveValue('gone');
});

it('calls a choice what it was called last, and never by the name of another', () => {
  const { rerender } = render(select({ chosen: 'service-1', offered: [['service-1', 'Avaliação']] }));
  rerender(select({ chosen: 'service-1', offered: [['service-1', 'Avaliação inicial']] }));
  rerender(select({ chosen: 'service-1', offered: [] }));
  expect(names()).toEqual(['Avaliação inicial (já não disponível)']);

  rerender(select({ chosen: 'service-2', offered: [] }));
  expect(names()).toEqual(['Escolha anterior (já não disponível)']);
});
