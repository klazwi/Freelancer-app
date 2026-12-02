import { useEffect, useState } from 'react';
import { Receipt, Banknote, Wallet, Percent, AlertCircle, Edit2, Trash2 } from 'lucide-react';
import { apiDelete, apiFetch, apiPatch, apiPost } from '../api/client';
import { formatCurrency, formatDate, getFieldError } from '../utils/format';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';
import DataTable from '../components/DataTable';
import Pagination from '../components/Pagination';

// Wartości zgodne z Expense.CATEGORY_CHOICES
const EXPENSE_CATEGORIES = [
  { value: 'hardware_software', label: 'Sprzęt i oprogramowanie' },
  { value: 'cloud_hosting', label: 'Serwery i chmura' },
  { value: 'accounting', label: 'Księgowość i prawo' },
  { value: 'office', label: 'Biuro i eksploatacja' },
  { value: 'transport', label: 'Transport i paliwo' },
  { value: 'other', label: 'Inne wydatki' },
];

const EMPTY_FORM = { title: '', category: 'hardware_software', net_amount: '', vat_rate: 23 };

export default function ExpensesPage() {
  const today = new Date().toISOString().slice(0, 10);

  const [rows, setRows] = useState([]);
  const [summary, setSummary] = useState({ count: 0, net: 0, vat: 0, gross: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [filters, setFilters] = useState({ date_from: '', date_to: '', category: '' });
  const [page, setPage] = useState(1);
  const [form, setForm] = useState({ ...EMPTY_FORM, expense_date: today });
  const [editingId, setEditingId] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});

  // Zmiana filtra zawsze wraca na pierwszą stronę wyników
  const updateFilter = (key, value) => {
    setFilters((prev) => ({ ...prev, [key]: value }));
    setPage(1);
  };

  async function loadExpenses() {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (filters.date_from) params.append('date_from', filters.date_from);
      if (filters.date_to) params.append('date_to', filters.date_to);
      if (filters.category) params.append('category', filters.category);
      const filterQuery = params.toString();
      params.append('page', page);

      // Lista to jedna strona; sumę liczy serwer ze wszystkich wydatków spełniających filtry
      const [listData, sumData] = await Promise.all([
        apiFetch(`/api/expenses/?${params.toString()}`),
        apiFetch(`/api/expenses/summary/${filterQuery ? `?${filterQuery}` : ''}`),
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
    loadExpenses();
  }, [filters.date_from, filters.date_to, filters.category, page]);

  const resetForm = () => {
    setEditingId(null);
    setFieldErrors({});
    setForm({ ...EMPTY_FORM, expense_date: today });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFieldErrors({});
    setError('');
    const payload = {
      title: form.title,
      category: form.category,
      expense_date: form.expense_date,
      net_amount: String(form.net_amount),
      vat_rate: Number(form.vat_rate),
    };
    try {
      if (editingId) {
        await apiPatch(`/api/expenses/${editingId}/`, payload);
      } else {
        await apiPost('/api/expenses/', payload);
      }
      resetForm();
      await loadExpenses();
    } catch (err) {
      if (err.status === 400) setFieldErrors(err.fields);
      else setError(err.message);
    }
  };

  const handleEdit = (row) => {
    setEditingId(row.id);
    setFieldErrors({});
    setForm({
      title: row.title,
      category: row.category,
      expense_date: row.expense_date,
      net_amount: row.net_amount,
      vat_rate: row.vat_rate,
    });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Czy na pewno chcesz usunąć ten wydatek?')) return;
    try {
      await apiDelete(`/api/expenses/${id}/`);
      if (editingId === id) resetForm();
      await loadExpenses();
    } catch (err) {
      setError(err.message);
    }
  };

  const columns = [
    { key: 'title', label: 'Opis wydatku' },
    { key: 'category', label: 'Kategoria', render: (r) => r.category_label || r.category },
    { key: 'expense_date', label: 'Data poniesienia', render: (r) => formatDate(r.expense_date) },
    {
      key: 'net_amount',
      label: 'Netto',
      align: 'right',
      mono: true,
      render: (r) => formatCurrency(r.net_amount),
    },
    { key: 'vat_rate', label: 'Stawka VAT', align: 'right', render: (r) => `${r.vat_rate}%` },
    {
      key: 'vat_amount',
      label: 'Kwota VAT',
      align: 'right',
      mono: true,
      render: (r) => formatCurrency(r.vat_amount),
    },
    {
      key: 'gross_amount',
      label: 'Brutto',
      align: 'right',
      mono: true,
      render: (r) => formatCurrency(r.gross_amount),
    },
    {
      key: 'actions',
      label: 'Akcje',
      align: 'right',
      render: (r) => (
        <div className="row-actions">
          <button type="button" className="btn-sm btn-outline" onClick={() => handleEdit(r)}>
            <Edit2 size={14} /> Edytuj
          </button>
          <button
            type="button"
            className="btn-icon-danger"
            aria-label="Usuń wydatek"
            onClick={() => handleDelete(r.id)}
          >
            <Trash2 size={15} />
          </button>
        </div>
      ),
    },
  ];

  return (
    <Layout>
      <header className="page-header">
        <h1>Wydatki</h1>
        <p className="page-subtitle">Ewidencja kosztów prowadzenia działalności</p>
      </header>

      {error && (
        <div className="alert-error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      <section className="stats-grid">
        <StatCard
          label="Liczba pozycji"
          value={loading ? '...' : summary.count}
          icon={Receipt}
          variant="blue"
        />
        {/* Sumy liczone przez serwer (/api/expenses/summary/) dla wszystkich wydatków spełniających filtry */}
        <StatCard
          label="Suma netto"
          value={loading ? '...' : formatCurrency(summary.net)}
          icon={Wallet}
          variant="emerald"
        />
        <StatCard
          label="Suma VAT"
          value={loading ? '...' : formatCurrency(summary.vat)}
          icon={Percent}
          variant="indigo"
        />
        <StatCard
          label="Suma kosztów brutto"
          value={loading ? '...' : formatCurrency(summary.gross)}
          icon={Banknote}
          variant="indigo"
        />
      </section>

      <form className="panel-card" onSubmit={handleSubmit}>
        <h2>{editingId ? 'Edycja wydatku' : 'Dodaj nowy wydatek'}</h2>
        <div className="form-grid-3">
          <div className="form-field">
            <label htmlFor="exp-title">Tytuł / opis</label>
            <input
              id="exp-title"
              type="text"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              required
            />
            {getFieldError(fieldErrors, 'title') && (
              <small className="field-error">{getFieldError(fieldErrors, 'title')}</small>
            )}
          </div>

          <div className="form-field">
            <label htmlFor="exp-category">Kategoria</label>
            <select
              id="exp-category"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            >
              {EXPENSE_CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
            {getFieldError(fieldErrors, 'category') && (
              <small className="field-error">{getFieldError(fieldErrors, 'category')}</small>
            )}
          </div>

          <div className="form-field">
            <label htmlFor="exp-date">Data kosztu</label>
            <input
              id="exp-date"
              type="date"
              value={form.expense_date}
              onChange={(e) => setForm({ ...form, expense_date: e.target.value })}
              required
            />
            {getFieldError(fieldErrors, 'expense_date') && (
              <small className="field-error">{getFieldError(fieldErrors, 'expense_date')}</small>
            )}
          </div>

          <div className="form-field">
            <label htmlFor="exp-net">Kwota netto (PLN)</label>
            <input
              id="exp-net"
              type="number"
              min="0"
              step="0.01"
              value={form.net_amount}
              onChange={(e) => setForm({ ...form, net_amount: e.target.value })}
              required
            />
            {getFieldError(fieldErrors, 'net_amount') && (
              <small className="field-error">{getFieldError(fieldErrors, 'net_amount')}</small>
            )}
          </div>

          <div className="form-field">
            <label htmlFor="exp-vat">Stawka VAT</label>
            <select
              id="exp-vat"
              value={form.vat_rate}
              onChange={(e) => setForm({ ...form, vat_rate: Number(e.target.value) })}
            >
              <option value={23}>23%</option>
              <option value={8}>8%</option>
              <option value={5}>5%</option>
              <option value={0}>0%</option>
            </select>
            {getFieldError(fieldErrors, 'vat_rate') && (
              <small className="field-error">{getFieldError(fieldErrors, 'vat_rate')}</small>
            )}
          </div>

          <div className="form-actions-bottom">
            <button type="submit" className="btn-inline-primary">
              {editingId ? 'Zapisz zmiany' : 'Dodaj wydatek'}
            </button>
            {editingId && (
              <button type="button" className="btn-sm btn-outline" onClick={resetForm}>
                Anuluj
              </button>
            )}
          </div>
        </div>
      </form>

      <section className="panel-card filter-bar">
        <div className="form-field">
          <label htmlFor="exp-filter-from">Data od</label>
          <input
            id="exp-filter-from"
            type="date"
            value={filters.date_from}
            onChange={(e) => updateFilter('date_from', e.target.value)}
          />
        </div>
        <div className="form-field">
          <label htmlFor="exp-filter-to">Data do</label>
          <input
            id="exp-filter-to"
            type="date"
            value={filters.date_to}
            onChange={(e) => updateFilter('date_to', e.target.value)}
          />
        </div>
        <div className="form-field">
          <label htmlFor="exp-filter-category">Kategoria</label>
          <select
            id="exp-filter-category"
            value={filters.category}
            onChange={(e) => updateFilter('category', e.target.value)}
          >
            <option value="">Wszystkie kategorie</option>
            {EXPENSE_CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>{c.label}</option>
            ))}
          </select>
        </div>
      </section>

      <DataTable
        columns={columns}
        rows={rows}
        loading={loading}
        emptyMessage="Brak wydatków spełniających kryteria filtrów."
      />
      <Pagination page={page} count={summary.count} onChange={setPage} />
    </Layout>
  );
}
