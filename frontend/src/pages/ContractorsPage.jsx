import { useEffect, useState } from 'react';
import { Users, Search, Edit2, Trash2, AlertCircle } from 'lucide-react';
import { apiFetch, apiPost, apiPatch, apiDelete } from '../api/client';
import { formatPostalCode, getFieldError } from '../utils/format';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';
import DataTable from '../components/DataTable';
import Pagination from '../components/Pagination';

// Pola zgodne z ContractorSerializer
const EMPTY_FORM = {
  name: '',
  nip: '',
  regon: '',
  street: '',
  building_number: '',
  apartment_number: '',
  postal_code: '',
  city: '',
  province: '',
};

// Pola tekstowe formularza poza NIP (który ma przycisk GUS) i numerami budynku/lokalu
const TEXT_FIELDS = [
  { key: 'name', label: 'Nazwa firmy', required: true },
  { key: 'regon', label: 'REGON' },
  { key: 'street', label: 'Ulica' },
];
const ADDRESS_FIELDS = [
  { key: 'postal_code', label: 'Kod pocztowy', required: true, placeholder: '00-000', format: formatPostalCode, maxLength: 6, inputMode: 'numeric' },
  { key: 'city', label: 'Miasto', required: true },
  { key: 'province', label: 'Województwo' },
];

const formatStreet = (r) => {
  const apt = r.apartment_number ? `/${r.apartment_number}` : '';
  return `${r.street || ''} ${r.building_number || ''}${apt}`.trim() || '—';
};

export default function ContractorsPage() {
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);

  const [form, setForm] = useState(EMPTY_FORM);
  const [editingId, setEditingId] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [gusLoading, setGusLoading] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page });
      if (search) params.append('search', search);
      const data = await apiFetch(`/api/contractors/?${params.toString()}`);
      setRows(data.results || []);
      setCount(data.count);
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
  }, [search, page]);

  // Pobranie danych firmy z rejestru GUS po numerze NIP
  const handleGusLookup = async () => {
    if (!form.nip) return;
    setGusLoading(true);
    setError('');
    setFieldErrors({});
    try {
      const data = await apiFetch(
        `/api/contractors/gus-lookup/?nip=${encodeURIComponent(form.nip)}`
      );
      // Nadpisujemy tylko pola, które GUS faktycznie zwrócił
      setForm((prev) => {
        const next = { ...prev };
        Object.keys(EMPTY_FORM).forEach((key) => {
          if (data[key]) next[key] = data[key];
        });
        return next;
      });
    } catch (err) {
      // Błędny NIP (400) i brak firmy w GUS (404) – komunikat pod polem NIP
      if (err.status === 400 || err.status === 404) setFieldErrors({ nip: err.message });
      else setError(err.message);
    } finally {
      setGusLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFieldErrors({});
    setError('');
    try {
      if (editingId) {
        await apiPatch(`/api/contractors/${editingId}/`, form);
      } else {
        await apiPost('/api/contractors/', form);
      }
      setForm(EMPTY_FORM);
      setEditingId(null);
      await loadData();
    } catch (err) {
      if (err.status === 400) setFieldErrors(err.fields);
      else setError(err.message);
    }
  };

  const handleEdit = (row) => {
    setEditingId(row.id);
    setFieldErrors({});
    setForm(
      Object.fromEntries(Object.keys(EMPTY_FORM).map((key) => [key, row[key] || '']))
    );
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Czy na pewno chcesz usunąć tego kontrahenta?')) return;
    try {
      await apiDelete(`/api/contractors/${id}/`);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const renderField = (f) => (
    <div className="form-field" key={f.key}>
      <label htmlFor={`con-${f.key}`}>{f.label}</label>
      <input
        id={`con-${f.key}`}
        type="text"
        value={form[f.key]}
        required={f.required}
        placeholder={f.placeholder}
        maxLength={f.maxLength}
        inputMode={f.inputMode}
        onChange={(e) => setForm({ ...form, [f.key]: f.format ? f.format(e.target.value, form[f.key]) : e.target.value })}
      />
      {getFieldError(fieldErrors, f.key) && (
        <small className="field-error">{getFieldError(fieldErrors, f.key)}</small>
      )}
    </div>
  );

  const columns = [
    { key: 'name', label: 'Nazwa kontrahenta' },
    { key: 'nip', label: 'NIP', mono: true },
    { key: 'city', label: 'Miasto' },
    { key: 'street', label: 'Adres', render: formatStreet },
    { key: 'postal_code', label: 'Kod pocztowy', mono: true },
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
            aria-label="Usuń kontrahenta"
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
        <h1>Kontrahenci</h1>
        <p className="page-subtitle">Baza zapisanych firm oraz wyszukiwarka GUS BIR1</p>
      </header>

      {error && (
        <div className="alert-error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      <section className="stats-grid stats-grid-single">
        <StatCard
          label={search ? 'Znalezieni kontrahenci' : 'Zarejestrowani kontrahenci'}
          value={loading ? '...' : count}
          icon={Users}
          variant="blue"
        />
      </section>

      <form className="panel-card" onSubmit={handleSubmit}>
        <h2>{editingId ? 'Edycja kontrahenta' : 'Dodaj kontrahenta'}</h2>
        <div className="form-grid-3">
          <div className="form-field">
            <label htmlFor="con-nip">NIP</label>
            <div className="input-group-inline">
              <input
                id="con-nip"
                type="text"
                value={form.nip}
                onChange={(e) => setForm({ ...form, nip: e.target.value })}
                placeholder="np. 5261040828"
                required
              />
              <button
                type="button"
                className="btn-sm btn-outline"
                onClick={handleGusLookup}
                disabled={gusLoading || !form.nip}
              >
                <Search size={14} /> {gusLoading ? 'Szukam...' : 'Pobierz z GUS'}
              </button>
            </div>
            {getFieldError(fieldErrors, 'nip') && (
              <small className="field-error">{getFieldError(fieldErrors, 'nip')}</small>
            )}
          </div>

          {TEXT_FIELDS.map(renderField)}

          <div className="form-field">
            <label htmlFor="con-building_number">Nr budynku / nr lokalu</label>
            <div className="input-group-inline">
              <input
                id="con-building_number"
                type="text"
                placeholder="budynek"
                value={form.building_number}
                onChange={(e) => setForm({ ...form, building_number: e.target.value })}
              />
              <input
                type="text"
                aria-label="Nr lokalu"
                placeholder="lokal"
                value={form.apartment_number}
                onChange={(e) => setForm({ ...form, apartment_number: e.target.value })}
              />
            </div>
            {(getFieldError(fieldErrors, 'building_number') ||
              getFieldError(fieldErrors, 'apartment_number')) && (
              <small className="field-error">
                {getFieldError(fieldErrors, 'building_number') ||
                  getFieldError(fieldErrors, 'apartment_number')}
              </small>
            )}
          </div>

          {ADDRESS_FIELDS.map(renderField)}

          <div className="form-actions-bottom">
            <button type="submit" className="btn-inline-primary">
              {editingId ? 'Zapisz zmiany' : 'Dodaj kontrahenta'}
            </button>
            {editingId && (
              <button
                type="button"
                className="btn-sm btn-outline"
                onClick={() => {
                  setEditingId(null);
                  setForm(EMPTY_FORM);
                }}
              >
                Anuluj
              </button>
            )}
          </div>
        </div>
      </form>

      <section className="panel-card filter-bar">
        <div className="form-field">
          <label htmlFor="con-search">Szukaj kontrahenta</label>
          <input
            id="con-search"
            type="search"
            placeholder="Nazwa lub NIP"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>
      </section>

      <DataTable
        columns={columns}
        rows={rows}
        loading={loading}
        emptyMessage="Brak kontrahentów spełniających kryteria."
      />
      <Pagination page={page} count={count} onChange={setPage} />
    </Layout>
  );
}
