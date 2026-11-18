import { ChevronLeft, ChevronRight } from 'lucide-react';
import { PAGE_SIZE } from '../api/client';

// Stronicowanie list: API zwraca po PAGE_SIZE rekordów i łączną liczbę w polu "count"
export default function Pagination({ page, count, onChange }) {
  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));
  if (pages <= 1) return null;

  return (
    <nav className="pagination" aria-label="Stronicowanie">
      <button
        type="button"
        className="btn-sm btn-outline"
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
      >
        <ChevronLeft size={14} /> Poprzednia
      </button>
      <span className="muted-text">
        Strona {page} z {pages} ({count} pozycji)
      </span>
      <button
        type="button"
        className="btn-sm btn-outline"
        disabled={page >= pages}
        onClick={() => onChange(page + 1)}
      >
        Następna <ChevronRight size={14} />
      </button>
    </nav>
  );
}
