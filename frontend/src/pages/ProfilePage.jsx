import { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2 } from 'lucide-react';
import { getSellerProfile, saveSellerProfile } from '../api/client';
import { formatPostalCode, getFieldError } from '../utils/format';
import Layout from '../components/Layout';

// Pola zgodne z SellerProfileSerializer
const FIELDS = [
  { key: 'name', label: 'Nazwa firmy', required: true },
  { key: 'nip', label: 'NIP', required: true, placeholder: '10 cyfr' },
  { key: 'street', label: 'Ulica' },
  { key: 'building_number', label: 'Nr budynku' },
  { key: 'apartment_number', label: 'Nr lokalu' },
  { key: 'postal_code', label: 'Kod pocztowy', required: true, placeholder: '00-000', format: formatPostalCode, maxLength: 6, inputMode: 'numeric' },
  { key: 'city', label: 'Miasto', required: true },
  { key: 'bank_account', label: 'Numer konta (NRB)', placeholder: '26 cyfr, opcjonalnie z PL' },
  { key: 'email', label: 'E-mail', type: 'email' },
  { key: 'phone', label: 'Telefon', type: 'tel' },
];

const EMPTY = Object.fromEntries(FIELDS.map((f) => [f.key, '']));

export default function ProfilePage() {
  const [form, setForm] = useState(EMPTY);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});

  useEffect(() => {
    getSellerProfile({ force: true })
      .then((profile) => {
        if (profile) setForm(Object.fromEntries(FIELDS.map((f) => [f.key, profile[f.key] || ''])));
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSaved(false);
    setError('');
    setFieldErrors({});
    try {
      await saveSellerProfile(form);
      setSaved(true);
    } catch (err) {
      if (err.status === 400) setFieldErrors(err.fields);
      else setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Layout>
      <header className="page-header">
        <h1>O mnie</h1>
        <p className="page-subtitle">
          Dane sprzedawcy drukowane na fakturach PDF i widoczne w panelu bocznym
        </p>
      </header>

      {error && (
        <div className="alert-error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}
      {saved && (
        <p className="muted-text"><CheckCircle2 size={16} /> Zapisano.</p>
      )}

      <form className="panel-card" onSubmit={handleSubmit}>
        <div className="form-grid-3">
          {FIELDS.map((f) => (
            <div className="form-field" key={f.key}>
              <label htmlFor={`profile-${f.key}`}>{f.label}</label>
              <input
                id={`profile-${f.key}`}
                type={f.type || 'text'}
                value={form[f.key]}
                placeholder={f.placeholder}
                required={f.required}
                maxLength={f.maxLength}
                inputMode={f.inputMode}
                disabled={loading}
                onChange={(e) => setForm({ ...form, [f.key]: f.format ? f.format(e.target.value, form[f.key]) : e.target.value })}
              />
              {getFieldError(fieldErrors, f.key) && (
                <small className="field-error">{getFieldError(fieldErrors, f.key)}</small>
              )}
            </div>
          ))}
          <div className="form-actions-bottom">
            <button type="submit" className="btn-inline-primary" disabled={saving || loading}>
              {saving ? 'Zapisywanie...' : 'Zapisz dane firmy'}
            </button>
          </div>
        </div>
      </form>
    </Layout>
  );
}
