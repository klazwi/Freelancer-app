import { useEffect, useState } from 'react';
import { apiFetch } from '../api/client';
import Navbar from '../components/Navbar';
import DataTable from '../components/DataTable';

export default function ContractorsPage() {
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const columns = [
    { key: 'name', label: 'Nazwa' },
    { key: 'nip', label: 'NIP' },
    { key: 'city', label: 'Miasto' },
    { key: 'street', label: 'Ulica' },
    { key: 'postal_code', label: 'Kod pocztowy' },
  ];

  useEffect(() => {
    async function loadData() {
      try {
        const data = await apiFetch('/api/contractors/');
        setRows(data.results || []);
        setCount(data.count || 0);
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
          <h1>Kontrahenci</h1>
          <span>Liczba rekordów: <strong>{count}</strong></span>
        </div>
        {loading && <p>Ładowanie danych...</p>}
        {error && <div className="error-msg">{error}</div>}
        {!loading && !error && <DataTable columns={columns} rows={rows} />}
      </main>
    </div>
  );
}
