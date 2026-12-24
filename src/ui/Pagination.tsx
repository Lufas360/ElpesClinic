/** Moves between the pages of a list; shows nothing when there is only one. While another page loads,
 * `list` is still the one before. The buttons stay focusable at either end, so that keyboard users
 * keep their place. */
export default function Pagination({ label, page, list, loading, onChange }: {
  label: string;
  page: number;
  list: { next: string | null; previous: string | null };
  loading: boolean;
  onChange: (page: number) => void;
}) {
  if (!list.next && !list.previous) return null;
  const before = !loading && list.previous, after = !loading && list.next;
  return <nav className="history-pagination" aria-label={label}>
    <button className="secondary-button" type="button" aria-disabled={!before} onClick={() => { if (before) onChange(page - 1); }}><span>Página anterior</span></button>
    <span>{loading ? 'A carregar…' : `Página ${page}`}</span>
    <button className="secondary-button" type="button" aria-disabled={!after} onClick={() => { if (after) onChange(page + 1); }}><span>Página seguinte</span></button>
  </nav>;
}
