import { useEffect, useState } from 'react';
import {
  TrendingUp,
  TrendingDown,
  Wallet,
  Calculator,
  AlertCircle,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
} from 'recharts';
import { apiFetch } from '../api/client';
import { formatCurrency } from '../utils/format';
import Layout from '../components/Layout';
import StatCard from '../components/StatCard';

export default function DashboardPage() {
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState(currentYear);
  const [taxForm, setTaxForm] = useState('scale');

  const [summary, setSummary] = useState(null);
  const [taxEstimate, setTaxEstimate] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Pobranie podsumowania rocznego i szacunku podatku z API
  useEffect(() => {
    async function loadDashboard() {
      setLoading(true);
      setError('');
      try {
        const [sumData, taxData] = await Promise.all([
          apiFetch(`/api/dashboard/summary/?year=${year}`),
          apiFetch(`/api/dashboard/tax-estimate/?year=${year}&tax_form=${taxForm}`),
        ]);
        setSummary(sumData);
        setTaxEstimate(taxData);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }
    loadDashboard();
  }, [year, taxForm]);

  const monthsData = summary?.months || summary?.monthly || [];
  const totalRevenue = summary?.total_revenue ?? summary?.revenue ?? 0;
  const totalExpenses = summary?.total_expenses ?? summary?.expenses ?? 0;
  const totalProfit = summary?.profit ?? totalRevenue - totalExpenses;
  const estimatedTax =
    taxEstimate?.estimated_tax ?? taxEstimate?.tax_amount ?? taxEstimate?.tax ?? 0;

  return (
    <Layout>
      <header className="page-header page-header-flex">
        <div>
          <h1>Dashboard finansowy</h1>
          <p className="page-subtitle">Przychody, koszty i prognoza podatku z API</p>
        </div>
        <div className="toolbar-group">
          <label className="inline-label">
            Rok:
            <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
              {[currentYear - 1, currentYear, currentYear + 1].map((y) => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
          </label>
        </div>
      </header>

      {error && (
        <div className="alert-error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      <section className="stats-grid">
        <StatCard
          label="Przychody (netto)"
          value={loading ? '...' : formatCurrency(totalRevenue)}
          icon={TrendingUp}
          variant="emerald"
        />
        <StatCard
          label="Koszty uzyskania"
          value={loading ? '...' : formatCurrency(totalExpenses)}
          icon={TrendingDown}
          variant="indigo"
        />
        <StatCard
          label="Dochód"
          value={loading ? '...' : formatCurrency(totalProfit)}
          icon={Wallet}
          variant="blue"
        />
      </section>

      <div className="dashboard-grid">
        <section className="panel-card">
          <h2>Przychody vs Koszty ({year})</h2>
          <div className="chart-box">
            {loading ? (
              <p className="muted-text">Ładowanie wykresu...</p>
            ) : monthsData.length === 0 ? (
              <p className="muted-text">Brak danych miesięcznych dla wybranego roku.</p>
            ) : (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={monthsData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                  <XAxis dataKey="month" stroke="#94a3b8" />
                  <YAxis stroke="#94a3b8" />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#111827', borderColor: '#334155' }}
                    formatter={(val) => formatCurrency(val)}
                  />
                  <Legend />
                  <Bar dataKey="revenue" name="Przychody" fill="#10b981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="expenses" name="Koszty" fill="#ef4444" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>

        <section className="panel-card">
          <div className="panel-header-inline">
            <h2>Szacunek podatku</h2>
            <Calculator size={20} className="muted-text" />
          </div>

          <div className="tax-switcher">
            {[
              { id: 'scale', label: 'Skala (12%/32%)' },
              { id: 'linear', label: 'Liniowy (19%)' },
              { id: 'lump_sum', label: 'Ryczałt' },
            ].map((mode) => (
              <button
                key={mode.id}
                type="button"
                className={`btn-tab ${taxForm === mode.id ? 'active' : ''}`}
                onClick={() => setTaxForm(mode.id)}
              >
                {mode.label}
              </button>
            ))}
          </div>

          <div className="tax-summary-box">
            <span>Prognozowany podatek dochodowy:</span>
            <strong className="tax-value font-mono">
              {loading ? '...' : formatCurrency(estimatedTax)}
            </strong>
            {taxEstimate?.effective_rate !== undefined && (
              <small className="muted-text">
                Efektywna stawka: {taxEstimate.effective_rate}%
              </small>
            )}
          </div>
        </section>
      </div>
    </Layout>
  );
}
