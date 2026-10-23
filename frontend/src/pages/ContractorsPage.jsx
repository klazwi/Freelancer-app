import { useEffect, useState } from 'react';
import { Users, AlertCircle } from 'lucide-react';
import { apiFetch } from '../api/client';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';
import DataTable from '../components/DataTable';

export default function ContractorsPage() {
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    async function loadData() {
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

    loadData();
  }, []);

  const columns = [
    { key: 'name', label: 'Nazwa kontrahenta' },
    { key: 'nip', label: 'NIP', mono: true },
    { key: 'city', label: 'Miasto' },
    { key: 'street', label: 'Ulica' },
    { key: 'postal_code', label: 'Kod pocztowy', mono: true },
  ];

  return (
    <Layout>
      <header className="page-header">
        <div>
          <h1>Kontrahenci</h1>
          <p className="page-subtitle">Baza zapisanych firm i klientów</p>
        </div>
      </header>

      {error ? (
        <div className="alert-error">
          <AlertCircle size={18} />
          <span>Nie udało się pobrać listy kontrahentów: {error}</span>
        </div>
      ) : (
        <>
          <section className="stats-grid stats-grid-single">
            <StatCard
              label="Zarejestrowani kontrahenci"
              value={loading ? '...' : count}
              icon={Users}
              variant="blue"
            />
          </section>

          <DataTable
            columns={columns}
            rows={rows}
            loading={loading}
            emptyMessage="Brak zapisanych kontrahentów w bazie danych."
          />
        </>
      )}
    </Layout>
  );
}
