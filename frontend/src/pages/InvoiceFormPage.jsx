import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, Send, Check, AlertCircle } from 'lucide-react';
import { apiFetch, apiPost } from '../api/client';
import { formatCurrency, getFieldError } from '../utils/format';
import Layout from '../components/Layout';
import StatusBadge from '../components/StatusBadge';

const EMPTY_ITEM = { name: '', quantity: 1, unit_price_net: '', vat_rate: 23 };

export default function InvoiceFormPage() {
  const navigate = useNavigate();
  const today = new Date().toISOString().slice(0, 10);

  const [contractors, setContractors] = useState([]);
  const [contractor, setContractor] = useState('');
  const [issueDate, setIssueDate] = useState(today);
  const [dueDate, setDueDate] = useState(today);
  const [paymentMethod, setPaymentMethod] = useState('transfer');
  const [items, setItems] = useState([{ ...EMPTY_ITEM }]);

  const [savedInvoice, setSavedInvoice] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [generalError, setGeneralError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiFetch('/api/contractors/')
      .then((data) => setContractors(data.results || []))
      .catch((err) => setGeneralError(err.message));
  }, []);

  const updateItem = (idx, field, value) => {
    setItems((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, [field]: value } : item))
    );
  };

  const addItem = () => setItems((prev) => [...prev, { ...EMPTY_ITEM }]);
  const removeItem = (idx) =>
    setItems((prev) => (prev.length > 1 ? prev.filter((_, i) => i !== idx) : prev));

  // Orientacyjny podgląd kwot przed zapisem (źródłem prawdy jest odpowiedź z serwera)
  const previewNet = items.reduce(
    (sum, it) => sum + Number(it.quantity || 0) * Number(it.unit_price_net || 0),
    0
  );
  const previewVat = items.reduce(
    (sum, it) =>
      sum +
      Number(it.quantity || 0) *
        Number(it.unit_price_net || 0) *
        (Number(it.vat_rate || 0) / 100),
    0
  );
  const previewGross = previewNet + previewVat;

  const handleSaveDraft = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setFieldErrors({});
    setGeneralError('');

    try {
      const created = await apiPost('/api/invoices/', {
        contractor: Number(contractor),
        issue_date: issueDate,
        due_date: dueDate,
        payment_method: paymentMethod,
        items: items.map((it) => ({
          name: it.name,
          quantity: Number(it.quantity),
          unit_price_net: String(it.unit_price_net),
          vat_rate: Number(it.vat_rate),
        })),
      });
      setSavedInvoice(created);
    } catch (err) {
      if (err.status === 400) setFieldErrors(err.fields);
      else setGeneralError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleAction = async (action) => {
    if (!savedInvoice) return;
    setSubmitting(true);
    setGeneralError('');
    try {
      const updated = await apiPost(`/api/invoices/${savedInvoice.id}/${action}/`);
      setSavedInvoice(updated || { ...savedInvoice, status: action === 'issue' ? 'issued' : 'paid' });
    } catch (err) {
      setGeneralError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Layout>
      <header className="page-header page-header-flex">
        <div>
          <h1>{savedInvoice ? 'Szczegóły zapisanej faktury' : 'Kreator nowej faktury'}</h1>
          <p className="page-subtitle">
            Numer dokumentu oraz wiążące kwoty wyliczane są przez serwer DRF
          </p>
        </div>
        <button type="button" className="btn-sm btn-outline" onClick={() => navigate('/invoices')}>
          Powrót do listy
        </button>
      </header>

      {generalError && (
        <div className="alert-error">
          <AlertCircle size={18} />
          <span>{generalError}</span>
        </div>
      )}

      {savedInvoice ? (
        <section className="panel-card">
          <div className="saved-invoice-header">
            <div>
              <span className="muted-text">Numer nadany przez serwer:</span>
              <h2 className="font-mono">
                {savedInvoice.status === 'draft' || !savedInvoice.invoice_number
                  ? 'Brak (Szkic przed wystawieniem)'
                  : savedInvoice.invoice_number}
              </h2>
            </div>
            <StatusBadge status={savedInvoice.status} />
          </div>

          <div className="stats-grid">
            <div className="stat-card">
              <span className="stat-label">Kwota netto (API)</span>
              <strong className="stat-value font-mono">{formatCurrency(savedInvoice.total_net)}</strong>
            </div>
            <div className="stat-card">
              <span className="stat-label">Kwota VAT (API)</span>
              <strong className="stat-value font-mono">{formatCurrency(savedInvoice.total_vat)}</strong>
            </div>
            <div className="stat-card">
              <span className="stat-label">Kwota brutto (API)</span>
              <strong className="stat-value font-mono">{formatCurrency(savedInvoice.total_gross)}</strong>
            </div>
          </div>

          <div className="row-actions">
            {savedInvoice.status === 'draft' && (
              <button
                type="button"
                className="btn-inline-primary"
                disabled={submitting}
                onClick={() => handleAction('issue')}
              >
                <Send size={16} /> Wystaw fakturę (nadaj numer)
              </button>
            )}
            {savedInvoice.status === 'issued' && (
              <button
                type="button"
                className="btn-sm btn-success"
                disabled={submitting}
                onClick={() => handleAction('mark-paid')}
              >
                <Check size={16} /> Oznacz jako opłaconą
              </button>
            )}
          </div>
        </section>
      ) : (
        <form className="panel-card" onSubmit={handleSaveDraft}>
          <div className="form-grid-4">
            <div className="form-field">
              <label>Kontrahent</label>
              <select value={contractor} onChange={(e) => setContractor(e.target.value)} required>
                <option value="">Wybierz kontrahenta...</option>
                {contractors.map((c) => (
                  <option key={c.id} value={c.id}>{c.name} (NIP: {c.nip})</option>
                ))}
              </select>
              {getFieldError(fieldErrors, 'contractor') && (
                <small className="field-error">{getFieldError(fieldErrors, 'contractor')}</small>
              )}
            </div>

            <div className="form-field">
              <label>Data wystawienia</label>
              <input type="date" value={issueDate} onChange={(e) => setIssueDate(e.target.value)} required />
              {getFieldError(fieldErrors, 'issue_date') && (
                <small className="field-error">{getFieldError(fieldErrors, 'issue_date')}</small>
              )}
            </div>

            <div className="form-field">
              <label>Termin płatności</label>
              <input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} required />
              {getFieldError(fieldErrors, 'due_date') && (
                <small className="field-error">{getFieldError(fieldErrors, 'due_date')}</small>
              )}
            </div>

            <div className="form-field">
              <label>Metoda płatności</label>
              <select value={paymentMethod} onChange={(e) => setPaymentMethod(e.target.value)}>
                <option value="transfer">Przelew</option>
                <option value="cash">Gotówka</option>
                <option value="card">Karta</option>
              </select>
            </div>
          </div>

          <h3 className="section-title">Pozycje faktury</h3>
          {items.map((item, idx) => (
            <div key={idx} className="item-row">
              <input
                type="text"
                placeholder="Nazwa usługi / towaru"
                value={item.name}
                onChange={(e) => updateItem(idx, 'name', e.target.value)}
                required
              />
              <input
                type="number"
                min="1"
                step="1"
                placeholder="Ilość"
                value={item.quantity}
                onChange={(e) => updateItem(idx, 'quantity', e.target.value)}
                required
              />
              <input
                type="number"
                step="0.01"
                placeholder="Cena netto"
                value={item.unit_price_net}
                onChange={(e) => updateItem(idx, 'unit_price_net', e.target.value)}
                required
              />
              <select
                value={item.vat_rate}
                onChange={(e) => updateItem(idx, 'vat_rate', e.target.value)}
              >
                <option value={23}>23%</option>
                <option value={8}>8%</option>
                <option value={5}>5%</option>
                <option value={0}>0%</option>
              </select>
              <button type="button" className="btn-icon-danger" onClick={() => removeItem(idx)}>
                <Trash2 size={16} />
              </button>
            </div>
          ))}
          {getFieldError(fieldErrors, 'items') && (
            <small className="field-error">{getFieldError(fieldErrors, 'items')}</small>
          )}

          <div className="invoice-footer">
            <button type="button" className="btn-sm btn-outline" onClick={addItem}>
              <Plus size={16} /> Dodaj pozycję
            </button>

            <div className="preview-totals">
              <span>Orientacyjnie netto: <strong>{formatCurrency(previewNet)}</strong></span>
              <span>VAT: <strong>{formatCurrency(previewVat)}</strong></span>
              <span>Orientacyjnie brutto: <strong>{formatCurrency(previewGross)}</strong></span>
            </div>

            <button type="submit" className="btn-inline-primary" disabled={submitting}>
              {submitting ? 'Zapisywanie...' : 'Zapisz jako szkic'}
            </button>
          </div>
        </form>
      )}
    </Layout>
  );
}
