import { useEffect, useState } from 'react';
import { Receipt, Banknote, AlertCircle } from 'lucide-react';
import { apiFetch, apiPost } from '../api/client';
import { formatCurrency, formatDate, getFieldError } from '../utils/format';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';
import DataTable from '../components/DataTable';

export default function ExpensesPage() {
  const today = new Date().toISOString().slice(0, 10);

  const [rows, setRows] = useState([]);
  const [summaryTotal, setSummaryTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [filters, setFilters] = useState({ date_from: '', date_to: '', category: '' });
  const [form, setForm] = useState({
    title: '',
    category: 'software',
    expense_date: today,
    amount_gross: '',
  });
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

      setRows(listData.results || listData || []);
      setSummaryTotal(
        sumData?.total_gross ?? sumData?.total ?? sumData?.amount ?? 0
      );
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
        description: form.title,
        category: form.category,
        expense_date: form.expense_date,
        date: form.expense_date,
        amount_gross: String(form.amount_gross),
        amount: String(form.amount_gross),
      });
      setForm({ title: '', category: 'software', expense_date: today, amount_gross: '' });
      await loadExpenses();
    } catch (err) {
      if (err.status === 400) setFieldErrors(err.fields);
      else setError(err.message);
    }
  };

  const columns = [
    {
      key: 'title',
      label: 'Opis wydatku',
      render: (r) => r.title || r.description || r.name || '—',
    },
    { key: 'category', label: 'Kategoria' },
    {
      key: 'expense_date',
      label: 'Data poniesienia',
      render: (r) => formatDate(r.expense_date || r.date),
    },
    {
      key: 'amount_gross',
      label: 'Kwota',
      align: 'right',
      mono: true,
      render: (r) => formatCurrency(r.amount_gross ?? r.total_gross ?? r.amount),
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
          label="Suma kosztów (/expenses/summary/)"
          value={loading ? '...' : formatCurrency(summaryTotal)}
          icon={Banknote}
          variant="indigo"
        />
      </section>

      <form className="panel-card" onSubmit={handleAddExpense}>
        <h2>Dodaj nowy wydatek</h2>
        <div className="form-grid-4">
          <div className="form-field">
            <label>Tytuł / opis</label>
            <input
              type="text"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              required
            />
            {(getFieldError(fieldErrors, 'title') || getFieldError(fieldErrors, 'description')) && (
              <small className="field-error">
                {getFieldError(fieldErrors, 'title') || getFieldError(fieldErrors, 'description')}
              </small>
            )}
          </div>

          <div className="form-field">
            <label>Kategoria</label>
            <select
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            >
              <option value="software">Oprogramowanie i chmura</option>
              <option value="hardware">Sprzęt IT</option>
              <option value="office">Biuro i eksploatacja</option>
              <option value="other">Inne koszty</option>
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
            {(getFieldError(fieldErrors, 'expense_date') || getFieldError(fieldErrors, 'date')) && (
              <small className="field-error">
                {getFieldError(fieldErrors, 'expense_date') || getFieldError(fieldErrors, 'date')}
              </small>
            )}
          </div>

          <div className="form-field">
            <label>Kwota brutto (PLN)</label>
            <div className="input-group-inline">
              <input
                type="number"
                step="0.01"
                value={form.amount_gross}
                onChange={(e) => setForm({ ...form, amount_gross: e.target.value })}
                required
              />
              <button type="submit" className="btn-inline-primary">Dodaj</button>
            </div>
            {(getFieldError(fieldErrors, 'amount_gross') || getFieldError(fieldErrors, 'amount')) && (
              <small className="field-error">
                {getFieldError(fieldErrors, 'amount_gross') || getFieldError(fieldErrors, 'amount')}
              </small>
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
            <option value="software">Oprogramowanie i chmura</option>
            <option value="hardware">Sprzęt IT</option>
            <option value="office">Biuro i eksploatacja</option>
            <option value="other">Inne koszty</option>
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
