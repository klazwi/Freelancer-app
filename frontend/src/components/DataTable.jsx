import { Inbox } from 'lucide-react';

// Uniwersalna tabela z obsługą szkieletu ładowania (skeleton) i pustego stanu
export default function DataTable({ columns, rows, loading = false, emptyMessage }) {
  return (
    <div className="table-card">
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              {columns.map((col) => (
                <th
                  key={col.key}
                  className={col.align === 'right' ? 'text-right' : ''}
                >
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading ? (
              Array.from({ length: 5 }).map((_, rowIdx) => (
                <tr key={rowIdx}>
                  {columns.map((col) => (
                    <td key={col.key}>
                      <div className="skeleton-line" />
                    </td>
                  ))}
                </tr>
              ))
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="empty-cell">
                  <div className="empty-state">
                    <Inbox size={32} />
                    <p>{emptyMessage || 'Brak rekordów w bazie danych'}</p>
                  </div>
                </td>
              </tr>
            ) : (
              rows.map((row, idx) => (
                <tr key={row.id || idx}>
                  {columns.map((col) => {
                    const classes = [
                      col.align === 'right' ? 'text-right' : '',
                      col.mono ? 'font-mono' : '',
                    ]
                      .filter(Boolean)
                      .join(' ');

                    return (
                      <td key={col.key} className={classes}>
                        {col.render ? col.render(row) : row[col.key]}
                      </td>
                    );
                  })}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
