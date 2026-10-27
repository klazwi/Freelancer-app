import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, Send, Check, AlertCircle, Download } from 'lucide-react';
import { apiFetch, apiPost, downloadInvoicePdf, getSellerProfile } from '../api/client';
import { getFieldError } from '../utils/format';
import Layout from '../components/Layout';
import StatusBadge from '../components/StatusBadge';
import InvoicePreview, { formatAddress } from '../components/InvoicePreview';

// Nazwy pól zgodne z InvoiceItemSerializer
const EMPTY_ITEM = { name: '', quantity: '1', unit: 'szt.', unit_net_price: '', vat_rate: 23 };

// Wartości zgodne z Invoice.PAYMENT_METHODS
const PAYMENT_METHODS = [
  { value: 'transfer', label: 'Przelew bankowy' },
  { value: 'cash', label: 'Gotówka' },
  { value: 'card', label: 'Karta płatnicza' },
];

const addDays = (isoDate, days) => {
  const d = new Date(isoDate);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
};

export default function InvoiceFormPage() {
  const navigate = useNavigate();
  const today = new Date().toISOString().slice(0, 10);

  const [contractors, setContractors] = useState([]);
  const [seller, setSeller] = useState(null);
  const [contractor, setContractor] = useState('');
  const [issueDate, setIssueDate] = useState(today);
  const [saleDate, setSaleDate] = useState(today);
  const [dueDate, setDueDate] = useState(addDays(today, 14));
  const [paymentMethod, setPaymentMethod] = useState('transfer');
  const [notes, setNotes] = useState('');
  const [items, setItems] = useState([{ ...EMPTY_ITEM }]);

  const [savedInvoice, setSavedInvoice] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [generalError, setGeneralError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiFetch('/api/contractors/')
      .then((data) => setContractors(data.results || []))
      .catch((err) => setGeneralError(err.message));
    getSellerProfile().then(setSeller).catch(() => setSeller(null));
  }, []);

  const updateItem = (idx, field, value) => {
    setItems((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, [field]: value } : item))
    );
  };

  const addItem = () => setItems((prev) => [...prev, { ...EMPTY_ITEM }]);
  const removeItem = (idx) =>
    setItems((prev) => (prev.length > 1 ? prev.filter((_, i) => i !== idx) : prev));

  // Błąd walidacji konkretnego pola pozycji: DRF zwraca items jako listę obiektów
  const itemError = (idx, field) => {
    const list = fieldErrors.items;
    if (!Array.isArray(list) || typeof list[idx] !== 'object') return null;
    return getFieldError(list[idx], field);
  };
  const itemsGeneralError = Array.isArray(fieldErrors.items) && typeof fieldErrors.items[0] === 'string'
    ? fieldErrors.items.join(' ')
    : null;

  const handleSaveDraft = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setFieldErrors({});
    setGeneralError('');

    try {
      const created = await apiPost('/api/invoices/', {
        contractor: Number(contractor),
        issue_date: issueDate,
        sale_date: saleDate,
        due_date: dueDate,
        payment_method: paymentMethod,
        notes,
        items: items.map((it) => ({
          name: it.name,
          quantity: String(it.quantity),
          unit: it.unit || 'szt.',
          unit_net_price: String(it.unit_net_price),
          vat_rate: Number(it.vat_rate),
        })),
      });
      setSavedInvoice(created);
    } catch (err) {
      if (err.status === 400) {
        setFieldErrors(err.fields);
        const general = getFieldError(err.fields, 'non_field_errors') || err.fields.detail;
        setGeneralError(general || 'Formularz zawiera błędy – sprawdź zaznaczone pola.');
      } else {
        setGeneralError(err.message);
      }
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
      setSavedInvoice(updated);
    } catch (err) {
      setGeneralError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const selectedContractor = contractors.find((c) => String(c.id) === String(contractor));

  // Podgląd po zapisie bazuje wyłącznie na odpowiedzi serwera (migawka nabywcy, kwoty)
  const previewProps = savedInvoice
    ? {
        invoiceNumber: savedInvoice.invoice_number,
        status: savedInvoice.status,
        issueDate: savedInvoice.issue_date,
        saleDate: savedInvoice.sale_date,
        dueDate: savedInvoice.due_date,
        paymentMethod: savedInvoice.payment_method,
        notes: savedInvoice.notes,
        buyer: {
          name: savedInvoice.buyer_name_snapshot,
          nip: savedInvoice.buyer_nip_snapshot,
          address: savedInvoice.buyer_address_snapshot,
        },
        items: savedInvoice.items || [],
        totals: {
          net: Number(savedInvoice.total_net),
          vat: Number(savedInvoice.total_vat),
          gross: Number(savedInvoice.total_gross),
        },
      }
    : {
        invoiceNumber: null,
        status: 'draft',
        issueDate,
        saleDate,
        dueDate,
        paymentMethod,
        notes,
        buyer: selectedContractor && {
          name: selectedContractor.name,
          nip: selectedContractor.nip,
          address: formatAddress(selectedContractor),
        },
        items,
      };

  return (
    <Layout>
      <header className="page-header page-header-flex">
        <div>
          <h1>{savedInvoice ? 'Szczegóły zapisanej faktury' : 'Kreator nowej faktury'}</h1>
          <p className="page-subtitle">
            {savedInvoice
              ? 'Dane i kwoty pochodzą z odpowiedzi serwera'
              : 'Podgląd aktualizuje się na bieżąco; wiążące kwoty i numer nadaje serwer'}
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

      <div className="invoice-editor">
        {savedInvoice ? (
          <section className="panel-card">
            <div className="saved-invoice-header">
              <div>
                <span className="muted-text">Numer nadany przez serwer:</span>
                <h2 className="font-mono">
                  {savedInvoice.invoice_number || 'Brak (szkic przed wystawieniem)'}
                </h2>
              </div>
              <StatusBadge status={savedInvoice.status} />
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
              {savedInvoice.status === 'paid' && (
                <span className="muted-text">Faktura opłacona – cykl życia zakończony.</span>
              )}
              {savedInvoice.status !== 'draft' && (
                <button
                  type="button"
                  className="btn-sm btn-outline"
                  onClick={() => downloadInvoicePdf(savedInvoice).catch((err) => setGeneralError(err.message))}
                >
                  <Download size={16} /> Pobierz PDF
                </button>
              )}
            </div>
          </section>
        ) : (
          <form className="panel-card" onSubmit={handleSaveDraft}>
            <div className="form-grid-3">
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
                <label>Data sprzedaży</label>
                <input type="date" value={saleDate} onChange={(e) => setSaleDate(e.target.value)} required />
                {getFieldError(fieldErrors, 'sale_date') && (
                  <small className="field-error">{getFieldError(fieldErrors, 'sale_date')}</small>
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
                  {PAYMENT_METHODS.map((m) => (
                    <option key={m.value} value={m.value}>{m.label}</option>
                  ))}
                </select>
                {getFieldError(fieldErrors, 'payment_method') && (
                  <small className="field-error">{getFieldError(fieldErrors, 'payment_method')}</small>
                )}
              </div>

              <div className="form-field">
                <label>Uwagi</label>
                <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)} />
              </div>
            </div>

            <h3 className="section-title">Pozycje faktury</h3>
            {items.map((item, idx) => (
              <div key={idx} className="item-block">
                <div className="item-row">
                  <input
                    type="text"
                    placeholder="Nazwa usługi / towaru"
                    value={item.name}
                    onChange={(e) => updateItem(idx, 'name', e.target.value)}
                    required
                  />
                  <input
                    type="number"
                    min="0.01"
                    step="0.01"
                    placeholder="Ilość"
                    value={item.quantity}
                    onChange={(e) => updateItem(idx, 'quantity', e.target.value)}
                    required
                  />
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    placeholder="Cena netto"
                    value={item.unit_net_price}
                    onChange={(e) => updateItem(idx, 'unit_net_price', e.target.value)}
                    required
                  />
                  <select
                    value={item.vat_rate}
                    onChange={(e) => updateItem(idx, 'vat_rate', Number(e.target.value))}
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
                {['name', 'quantity', 'unit_net_price', 'vat_rate'].map((f) =>
                  itemError(idx, f) ? (
                    <small key={f} className="field-error">{itemError(idx, f)}</small>
                  ) : null
                )}
              </div>
            ))}
            {itemsGeneralError && <small className="field-error">{itemsGeneralError}</small>}

            <div className="invoice-footer">
              <button type="button" className="btn-sm btn-outline" onClick={addItem}>
                <Plus size={16} /> Dodaj pozycję
              </button>

              <button type="submit" className="btn-inline-primary" disabled={submitting}>
                {submitting ? 'Zapisywanie...' : 'Zapisz jako szkic'}
              </button>
            </div>
          </form>
        )}

        <section className="invoice-preview-pane">
          <h3 className="section-title">
            {savedInvoice ? 'Faktura (dane z serwera)' : 'Podgląd faktury'}
          </h3>
          <InvoicePreview {...previewProps} seller={seller} />
        </section>
      </div>
    </Layout>
  );
}
