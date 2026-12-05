import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  FileText,
  Banknote,
  CheckCircle2,
  Plus,
  Send,
  Check,
  AlertCircle,
  Download,
  Edit2,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { apiDelete, apiFetch, apiPost, downloadInvoicePdf } from '../api/client';
import { formatCurrency, formatDate } from '../utils/format';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import DataTable from '../components/DataTable';
import Pagination from '../components/Pagination';

const EMPTY_FILTERS = { status: '', date_from: '', date_to: '', search: '' };

const KSEF_STATUS = {
  none: { label: 'Nie wysłano', className: 'badge-draft' },
  accepted: { label: 'Przyjęta', className: 'badge-paid' },
  rejected: { label: 'Odrzucona', className: 'badge-ksef-rejected' },
};

// Status KSeF opisany tekstem (nie tylko kolorem); numer lub błąd widoczny pod odznaką
function KsefStatus({ invoice }) {
  const config = KSEF_STATUS[invoice.ksef_status] || KSEF_STATUS.none;
  return (
    <div className="ksef-cell">
      <span className={`status-badge ${config.className}`}>{config.label}</span>
      {invoice.ksef_status === 'accepted' && invoice.ksef_number && (
        <span className="ksef-detail font-mono">{invoice.ksef_number}</span>
      )}
      {invoice.ksef_status === 'rejected' && invoice.ksef_error && (
        <span className="ksef-detail ksef-detail-error" title={invoice.ksef_error}>
          {invoice.ksef_error}
        </span>
      )}
    </div>
  );
}

export default function InvoicesPage() {
  const navigate = useNavigate();
  const [rows, setRows] = useState([]);
  const [summary, setSummary] = useState({ count: 0, total_gross: 0, paid_gross: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [sendingId, setSendingId] = useState(null);

  // Zmiana filtra zawsze wraca na pierwszą stronę wyników
  const updateFilter = (key, value) => {
    setFilters((prev) => ({ ...prev, [key]: value }));
    setPage(1);
  };

  async function loadData() {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      Object.entries(filters).forEach(([key, value]) => {
        if (value) params.append(key, value);
      });
      const filterQuery = params.toString();
      params.append('page', page);

      // Lista to jedna strona; kafelki liczy serwer ze wszystkich faktur spełniających filtry
      const [listData, sumData] = await Promise.all([
        apiFetch(`/api/invoices/?${params.toString()}`),
        apiFetch(`/api/invoices/summary/${filterQuery ? `?${filterQuery}` : ''}`),
      ]);
      setRows(listData.results || []);
      setSummary(sumData);
    } catch (err) {
      // Po usunięciu ostatniej pozycji ze strony API zwraca 404 – wracamy na początek
      if (err.status === 404 && page > 1) setPage(1);
      else setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, [filters.status, filters.date_from, filters.date_to, filters.search, page]);

  const runAction = async (action) => {
    setError('');
    try {
      await action();
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  // Wystawienie nadaje numer po stronie serwera i jest nieodwracalne – wymaga potwierdzenia
  const handleIssue = (invoice) => {
    const ok = window.confirm(
      `Wystawić fakturę dla „${invoice.buyer_name_snapshot}” na ${formatCurrency(invoice.total_gross)}?\n\n` +
        'Po wystawieniu faktura otrzyma numer i nie będzie można jej edytować ani usunąć.'
    );
    if (ok) runAction(() => apiPost(`/api/invoices/${invoice.id}/issue/`));
  };

  const handleMarkPaid = (id) => runAction(() => apiPost(`/api/invoices/${id}/mark-paid/`));

  const handleDelete = (id) => {
    if (window.confirm('Czy na pewno chcesz usunąć ten szkic faktury?')) {
      runAction(() => apiDelete(`/api/invoices/${id}/`));
    }
  };

  // Wysyłka do KSeF (środowisko testowe MF); po sukcesie podmieniamy tylko ten wiersz
  const handleSendKsef = async (invoice) => {
    setError('');
    setSendingId(invoice.id);
    try {
      const updated = await apiPost(`/api/invoices/${invoice.id}/send-ksef/`);
      setRows((prev) => prev.map((row) => (row.id === updated.id ? updated : row)));
    } catch (err) {
      setError(err.message);
      // Odrzucenie zapisuje status i błąd po stronie serwera – odświeżamy listę
      if (err.fields?.ksef_error) await loadData();
    } finally {
      setSendingId(null);
    }
  };

  const handlePdf = async (invoice) => {
    setError('');
    try {
      await downloadInvoicePdf(invoice);
    } catch (err) {
      setError(err.message);
    }
  };

  const columns = [
    {
      key: 'invoice_number',
      label: 'Numer faktury',
      mono: true,
      render: (r) => r.invoice_number || '— (Szkic)',
    },
    { key: 'issue_date', label: 'Data wystawienia', render: (r) => formatDate(r.issue_date) },
    { key: 'due_date', label: 'Termin płatności', render: (r) => formatDate(r.due_date) },
    { key: 'buyer_name_snapshot', label: 'Kontrahent' },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'ksef_status',
      label: 'KSeF',
      render: (r) => (r.status === 'draft' ? '—' : <KsefStatus invoice={r} />),
    },
    {
      key: 'total_gross',
      label: 'Kwota brutto',
      align: 'right',
      mono: true,
      render: (r) => formatCurrency(r.total_gross),
    },
    {
      key: 'actions',
      label: 'Akcje',
      align: 'right',
      render: (r) => (
        <div className="row-actions">
          {r.status === 'draft' && (
            <>
              <button type="button" className="btn-sm btn-outline" onClick={() => handleIssue(r)}>
                <Send size={14} /> Wystaw
              </button>
              <button
                type="button"
                className="btn-sm btn-outline btn-compact"
                onClick={() => navigate(`/faktury/${r.id}/edycja`)}
                aria-label="Edytuj szkic"
                title="Edytuj szkic"
              >
                <Edit2 size={14} aria-hidden="true" /> <span className="btn-label">Edytuj</span>
              </button>
              <button
                type="button"
                className="btn-icon-danger"
                aria-label="Usuń szkic"
                onClick={() => handleDelete(r.id)}
              >
                <Trash2 size={15} />
              </button>
            </>
          )}
          {r.status === 'issued' && (
            <button
              type="button"
              className="btn-sm btn-success btn-compact-narrow"
              onClick={() => handleMarkPaid(r.id)}
              aria-label="Oznacz jako opłaconą"
              title="Oznacz jako opłaconą"
            >
              <Check size={14} aria-hidden="true" /> <span className="btn-label">Opłacona</span>
            </button>
          )}
          {r.status !== 'draft' && r.ksef_status !== 'accepted' && (
            <button
              type="button"
              className="btn-sm btn-outline btn-compact"
              onClick={() => handleSendKsef(r)}
              disabled={sendingId !== null}
              aria-busy={sendingId === r.id}
              aria-label={sendingId === r.id ? 'Wysyłanie do KSeF…' : 'Wyślij do KSeF'}
              title="Wyślij do KSeF"
            >
              <UploadCloud size={14} aria-hidden="true" />{' '}
              <span className="btn-label">{sendingId === r.id ? 'Wysyłanie…' : 'Wyślij do KSeF'}</span>
            </button>
          )}
          {r.status !== 'draft' && (
            <button
              type="button"
              className="btn-sm btn-outline btn-compact"
              onClick={() => handlePdf(r)}
              aria-label="Pobierz PDF"
              title="Pobierz PDF"
            >
              <Download size={14} aria-hidden="true" /> <span className="btn-label">PDF</span>
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <Layout>
      <header className="page-header page-header-flex">
        <div>
          <h1>Faktury</h1>
          <p className="page-subtitle">Zestawienie wystawionych dokumentów sprzedaży</p>
        </div>
        <Link to="/faktury/nowa" className="btn-inline-primary">
          <Plus size={18} /> Nowa faktura
        </Link>
      </header>

      {error && (
        <div className="alert-error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      <section className="stats-grid">
        <StatCard
          label="Liczba faktur"
          value={loading ? '...' : summary.count}
          icon={FileText}
          variant="blue"
        />
        <StatCard
          label="Suma brutto"
          value={loading ? '...' : formatCurrency(summary.total_gross)}
          icon={Banknote}
          variant="indigo"
        />
        <StatCard
          label="Opłacone brutto"
          value={loading ? '...' : formatCurrency(summary.paid_gross)}
          icon={CheckCircle2}
          variant="emerald"
        />
      </section>

      <section className="panel-card filter-bar">
        <div className="form-field">
          <label htmlFor="inv-search">Szukaj</label>
          <input
            id="inv-search"
            type="search"
            placeholder="Numer, nazwa lub NIP nabywcy"
            value={filters.search}
            onChange={(e) => updateFilter('search', e.target.value)}
          />
        </div>
        <div className="form-field">
          <label htmlFor="inv-status">Status</label>
          <select
            id="inv-status"
            value={filters.status}
            onChange={(e) => updateFilter('status', e.target.value)}
          >
            <option value="">Wszystkie</option>
            <option value="draft">Szkic</option>
            <option value="issued">Wystawiona</option>
            <option value="paid">Opłacona</option>
          </select>
        </div>
        <div className="form-field">
          <label htmlFor="inv-date-from">Wystawione od</label>
          <input
            id="inv-date-from"
            type="date"
            value={filters.date_from}
            onChange={(e) => updateFilter('date_from', e.target.value)}
          />
        </div>
        <div className="form-field">
          <label htmlFor="inv-date-to">Wystawione do</label>
          <input
            id="inv-date-to"
            type="date"
            value={filters.date_to}
            onChange={(e) => updateFilter('date_to', e.target.value)}
          />
        </div>
      </section>

      <DataTable
        columns={columns}
        rows={rows}
        loading={loading}
        emptyMessage="Brak faktur spełniających kryteria filtrów."
      />
      <Pagination page={page} count={summary.count} onChange={setPage} />
    </Layout>
  );
}
