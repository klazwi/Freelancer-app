import { useEffect, useState } from 'react';
import { Receipt, Banknote, AlertCircle } from 'lucide-react';
import { apiFetch, apiPost } from '../api/client';
import { formatCurrency, formatDate, getFieldError } from '../utils/format';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';
import DataTable from '../components/DataTable';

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
  const [summaryTotal, setSummaryTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [filters, setFilters] = useState({ date_from: '', date_to: '', category: '' });
  const [form, setForm] = useState({ ...EMPTY_FORM, expense_date: today });
  const [fieldErrors, setFieldErrors] = useState({});

  async function loadExpenses() {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (filters.date_from) params.append('date_from', filters.date_from);
      if (filters.date_to) params.append('date_to', filters.date_to);
      if (filters.category) params.append('category', filters.category);

      const query = params.toString() ? `?${params.toString()}` : '';
      const [listData, sumData] = await Promise.all([
        apiFetch(`/api/expenses/${query}`),
        apiFetch(`/api/expenses/summary/${query}`),
      ]);

      setRows(listData.results || []);
      setSummaryTotal(sumData?.gross ?? 0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadExpenses();
  }, [filters.date_from, filters.date_to, filters.category]);

  const handleAddExpense = async (e) => {
    e.preventDefault();
    setFieldErrors({});
    setError('');
    try {
      await apiPost('/api/expenses/', {
        title: form.title,
        category: form.category,
        expense_date: form.expense_date,
        net_amount: String(form.net_amount),
        vat_rate: Number(form.vat_rate),
      });
      setForm({ ...EMPTY_FORM, expense_date: today });
      await loadExpenses();
    } catch (err) {
      if (err.status === 400) setFieldErrors(err.fields);
      else setError(err.message);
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
    { key: 'vat_rate', label: 'VAT', align: 'right', render: (r) => `${r.vat_rate}%` },
    {
      key: 'gross_amount',
      label: 'Brutto',
      align: 'right',
      mono: true,
      render: (r) => formatCurrency(r.gross_amount),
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
          value={loading ? '...' : rows.length}
          icon={Receipt}
          variant="blue"
        />
        <StatCard
          label="Suma kosztów brutto"
          value={loading ? '...' : formatCurrency(summaryTotal)}
          icon={Banknote}
          variant="indigo"
        />
      </section>

      <form className="panel-card" onSubmit={handleAddExpense}>
        <h2>Dodaj nowy wydatek</h2>
        <div className="form-grid-3">
          <div className="form-field">
            <label>Tytuł / opis</label>
            <input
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
            <label>Kategoria</label>
            <select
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
            <label>Data kosztu</label>
            <input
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
            <label>Kwota netto (PLN)</label>
            <input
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
            <label>Stawka VAT</label>
            <div className="input-group-inline">
              <select
                value={form.vat_rate}
                onChange={(e) => setForm({ ...form, vat_rate: Number(e.target.value) })}
              >
                <option value={23}>23%</option>
                <option value={8}>8%</option>
                <option value={5}>5%</option>
                <option value={0}>0%</option>
              </select>
              <button type="submit" className="btn-inline-primary">Dodaj</button>
            </div>
            {getFieldError(fieldErrors, 'vat_rate') && (
              <small className="field-error">{getFieldError(fieldErrors, 'vat_rate')}</small>
            )}
          </div>
        </div>
      </form>

      <section className="panel-card filter-bar">
        <div className="form-field">
          <label>Data od</label>
          <input
            type="date"
            value={filters.date_from}
            onChange={(e) => setFilters({ ...filters, date_from: e.target.value })}
          />
        </div>
        <div className="form-field">
          <label>Data do</label>
          <input
            type="date"
            value={filters.date_to}
            onChange={(e) => setFilters({ ...filters, date_to: e.target.value })}
          />
        </div>
        <div className="form-field">
          <label>Kategoria</label>
          <select
            value={filters.category}
            onChange={(e) => setFilters({ ...filters, category: e.target.value })}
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
    </Layout>
  );
}
