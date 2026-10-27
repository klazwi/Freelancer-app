import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FileText,
  Banknote,
  CheckCircle2,
  Plus,
  Send,
  Check,
  AlertCircle,
  Download,
} from 'lucide-react';
import { apiFetch, apiPost, downloadInvoicePdf } from '../api/client';
import { formatCurrency, formatDate } from '../utils/format';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';
import StatusBadge from '../components/StatusBadge';
import DataTable from '../components/DataTable';

export default function InvoicesPage() {
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function loadData() {
    setLoading(true);
    setError('');
    try {
      const [invData, conData] = await Promise.all([
        apiFetch('/api/invoices/'),
        apiFetch('/api/contractors/'),
      ]);

      const contractorMap = {};
      (conData.results || []).forEach((c) => {
        contractorMap[c.id] = c.name;
      });

      const mapped = (invData.results || []).map((inv) => ({
        ...inv,
        contractor_name: contractorMap[inv.contractor] || `ID: ${inv.contractor}`,
      }));

      setRows(mapped);
      setCount(invData.count ?? mapped.length);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  // Akcja wystawienia faktury (nadaje numer po stronie serwera)
  const handleIssue = async (id) => {
    try {
      await apiPost(`/api/invoices/${id}/issue/`);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  // Akcja oznaczenia faktury jako opłaconej
  const handleMarkPaid = async (id) => {
    try {
      await apiPost(`/api/invoices/${id}/mark-paid/`);
      await loadData();
    } catch (err) {
      setError(err.message);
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

  const totalGross = rows.reduce((sum, r) => sum + Number(r.total_gross || 0), 0);
  const paidGross = rows
    .filter((r) => r.status === 'paid')
    .reduce((sum, r) => sum + Number(r.total_gross || 0), 0);

  const columns = [
    {
      key: 'invoice_number',
      label: 'Numer faktury',
      mono: true,
      render: (r) =>
        r.status === 'draft' || !r.invoice_number
          ? '— (Szkic)'
          : r.invoice_number,
    },
    { key: 'issue_date', label: 'Data wystawienia', render: (r) => formatDate(r.issue_date) },
    { key: 'due_date', label: 'Termin płatności', render: (r) => formatDate(r.due_date) },
    { key: 'contractor_name', label: 'Kontrahent' },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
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
            <button
              type="button"
              className="btn-sm btn-outline"
              onClick={() => handleIssue(r.id)}
            >
              <Send size={14} /> Wystaw
            </button>
          )}
          {r.status === 'issued' && (
            <button
              type="button"
              className="btn-sm btn-success"
              onClick={() => handleMarkPaid(r.id)}
            >
              <Check size={14} /> Opłacona
            </button>
          )}
          {r.status !== 'draft' && (
            <button type="button" className="btn-sm btn-outline" onClick={() => handlePdf(r)}>
              <Download size={14} /> PDF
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
        <Link to="/invoices/new" className="btn-inline-primary">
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
        <StatCard label="Liczba faktur" value={loading ? '...' : count} icon={FileText} variant="blue" />
        <StatCard
          label="Suma brutto"
          value={loading ? '...' : formatCurrency(totalGross)}
          icon={Banknote}
          variant="indigo"
        />
        <StatCard
          label="Opłacone brutto"
          value={loading ? '...' : formatCurrency(paidGross)}
          icon={CheckCircle2}
          variant="emerald"
        />
      </section>

      <DataTable
        columns={columns}
        rows={rows}
        loading={loading}
        emptyMessage="Brak wystawionych faktur w bazie danych."
      />
    </Layout>
  );
}
