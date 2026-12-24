import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import type { Schemas } from '../api/client';
import { moveCard } from '../api/journey';
import { queryKeys } from '../api/queries';
import { explain } from '../api/useSave';

type Card = Schemas['Card'];
type Stage = Card['stage'];

/** Moves cards that were dropped on a stage. A card is there at once, and goes back if the server
 * refuses. Several can be on their way at the same time, each once. */
export function useMoves(readAgain: () => Promise<Card[] | undefined>, onMoved: (stage: Stage) => void) {
  const client = useQueryClient();
  const [moving, setMoving] = useState<ReadonlyMap<string, Stage>>(new Map());
  const [failure, setFailure] = useState('');

  async function move(card: Card, stage: Stage) {
    if (moving.has(card.id) || card.stage === stage) return;
    setFailure('');
    setMoving((current) => new Map(current).set(card.id, stage));
    try {
      const moved = await moveCard(card.id, { version: card.version, to_stage: stage, reason: '' });
      client.setQueryData<Card[]>(queryKeys.board, (cards) => cards && [...cards.filter(({ id }) => id !== card.id), moved]);
      onMoved(stage);
    } catch (error) {
      // Where is it really? Only the answer may have been lost.
      const now = (await readAgain())?.find(({ id }) => id === card.id);
      if (now?.stage === stage) onMoved(stage);
      else setFailure(explain(error));
    } finally {
      setMoving((current) => new Map([...current].filter(([id]) => id !== card.id)));
    }
  }

  return { moving, move, failure };
}
