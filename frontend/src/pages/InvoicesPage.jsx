import { useEffect, useState } from 'react';
import { apiFetch } from '../api/client';
import Navbar from '../components/Navbar';
import DataTable from '../components/DataTable';

export default function InvoicesPage() {
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const columns = [
    { key: 'invoice_number', label: 'Numer faktury' },
    { key: 'issue_date', label: 'Data wystawienia' },
    { key: 'due_date', label: 'Termin płatności' },
    { key: 'contractor_name', label: 'Kontrahent' },
    { key: 'status', label: 'Status' },
    { key: 'total_gross', label: 'Kwota brutto' },
  ];

  useEffect(() => {
    async function loadData() {
      try {
        const [invData, conData] = await Promise.all([
          apiFetch('/api/invoices/'),
          apiFetch('/api/contractors/'),
        ]);

        const contractorMap = {};
        (conData.results || []).forEach((c) => {
          contractorMap[c.id] = c.name;
        });

        const mappedRows = (invData.results || []).map((inv) => ({
          ...inv,
          contractor_name: contractorMap[inv.contractor] || `ID: ${inv.contractor}`,
        }));

        setRows(mappedRows);
        setCount(invData.count || 0);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }

    loadData();
  }, []);

  return (
    <div>
      <Navbar />
      <main className="container">
        <div className="page-header">
          <h1>Faktury</h1>
          <span>Liczba rekordów: <strong>{count}</strong></span>
        </div>
        {loading && <p>Ładowanie danych...</p>}
        {error && <div className="error-msg">{error}</div>}
        {!loading && !error && <DataTable columns={columns} rows={rows} />}
      </main>
    </div>
  );
}
