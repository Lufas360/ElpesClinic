import { useCardHistory } from '../api/queries';
import Loaded from '../ui/Loaded';
import { dayAndTime } from '../ui/time';
import { stageLabel, stepSourceLabel } from './labels';

/** Every step of a contact in the journey, newest first: from where to where, when, who and why. */
export default function JourneyHistory({ cardId }: { cardId: string }) {
  const history = useCardHistory(cardId);
  return <section aria-label="Histórico da jornada">
    <Loaded query={history} loading="A carregar o histórico…" failed="Não foi possível carregar o histórico.">{(steps) =>
      <ol className="entries">{steps.map((step) => {
        const { from_stage: from, to_stage: to } = step;
        return <li key={step.id}>
          <strong>{from && from !== to ? `${stageLabel(from)} → ${stageLabel(to)}` : stageLabel(to)}</strong>
          <span>{[dayAndTime(step.occurred_at), step.source !== 'MANUAL' && stepSourceLabel(step.source), step.actor_name].filter(Boolean).join(' · ')}</span>
          {step.reason && <span>Motivo: {step.reason}</span>}
        </li>;
      })}</ol>}</Loaded>
  </section>;
}
