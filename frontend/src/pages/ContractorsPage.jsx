import { useEffect, useState } from 'react';
import { Users, Search, Edit2, Trash2, AlertCircle } from 'lucide-react';
import { apiFetch, apiPost, apiPatch, apiDelete } from '../api/client';
import { getFieldError } from '../utils/format';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';
import DataTable from '../components/DataTable';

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

const formatStreet = (r) => {
  const apt = r.apartment_number ? `/${r.apartment_number}` : '';
  return `${r.street || ''} ${r.building_number || ''}${apt}`.trim() || '—';
};

export default function ContractorsPage() {
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [form, setForm] = useState(EMPTY_FORM);
  const [editingId, setEditingId] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [gusLoading, setGusLoading] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      const data = await apiFetch('/api/contractors/');
      const results = data.results || [];
      setRows(results);
      setCount(data.count ?? results.length);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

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
      if (err.status === 400) setFieldErrors(err.fields);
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
          <button type="button" className="btn-icon-danger" onClick={() => handleDelete(r.id)}>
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
          label="Zarejestrowani kontrahenci"
          value={loading ? '...' : count}
          icon={Users}
          variant="blue"
        />
      </section>

      <form className="panel-card" onSubmit={handleSubmit}>
        <h2>{editingId ? 'Edycja kontrahenta' : 'Dodaj kontrahenta'}</h2>
        <div className="form-grid-3">
          <div className="form-field">
            <label>NIP</label>
            <div className="input-group-inline">
              <input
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

          <div className="form-field">
            <label>Nazwa firmy</label>
            <input
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              required
            />
            {getFieldError(fieldErrors, 'name') && (
              <small className="field-error">{getFieldError(fieldErrors, 'name')}</small>
            )}
          </div>

          <div className="form-field">
            <label>REGON</label>
            <input
              type="text"
              value={form.regon}
              onChange={(e) => setForm({ ...form, regon: e.target.value })}
            />
            {getFieldError(fieldErrors, 'regon') && (
              <small className="field-error">{getFieldError(fieldErrors, 'regon')}</small>
            )}
          </div>

          <div className="form-field">
            <label>Ulica</label>
            <input
              type="text"
              value={form.street}
              onChange={(e) => setForm({ ...form, street: e.target.value })}
            />
            {getFieldError(fieldErrors, 'street') && (
              <small className="field-error">{getFieldError(fieldErrors, 'street')}</small>
            )}
          </div>

          <div className="form-field">
            <label>Nr budynku / nr lokalu</label>
            <div className="input-group-inline">
              <input
                type="text"
                placeholder="budynek"
                value={form.building_number}
                onChange={(e) => setForm({ ...form, building_number: e.target.value })}
              />
              <input
                type="text"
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

          <div className="form-field">
            <label>Kod pocztowy</label>
            <input
              type="text"
              value={form.postal_code}
              onChange={(e) => setForm({ ...form, postal_code: e.target.value })}
              required
            />
            {getFieldError(fieldErrors, 'postal_code') && (
              <small className="field-error">{getFieldError(fieldErrors, 'postal_code')}</small>
            )}
          </div>

          <div className="form-field">
            <label>Miasto</label>
            <input
              type="text"
              value={form.city}
              onChange={(e) => setForm({ ...form, city: e.target.value })}
              required
            />
            {getFieldError(fieldErrors, 'city') && (
              <small className="field-error">{getFieldError(fieldErrors, 'city')}</small>
            )}
          </div>

          <div className="form-field">
            <label>Województwo</label>
            <input
              type="text"
              value={form.province}
              onChange={(e) => setForm({ ...form, province: e.target.value })}
            />
          </div>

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

      <DataTable
        columns={columns}
        rows={rows}
        loading={loading}
        emptyMessage="Brak zapisanych kontrahentów w bazie danych."
      />
    </Layout>
  );
}
