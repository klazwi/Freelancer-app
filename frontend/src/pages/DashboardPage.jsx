import { useEffect, useState } from 'react';
import {
  TrendingUp,
  TrendingDown,
  Wallet,
  Calculator,
  AlertCircle,
  Percent,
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

const MONTH_NAMES = [
  'Sty', 'Lut', 'Mar', 'Kwi', 'Maj', 'Cze',
  'Lip', 'Sie', 'Wrz', 'Paź', 'Lis', 'Gru',
];

// Klucze zgodne z tax_config.ZUS_VARIANTS
const ZUS_VARIANTS = [
  { id: 'pelny', label: 'Pełny ZUS' },
  { id: 'preferencyjny', label: 'Preferencyjny ZUS' },
  { id: 'ulga_na_start', label: 'Ulga na start' },
];

// Wartości zgodne z TaxEstimateQuerySerializer.form
const TAX_FORMS = [
  { id: 'liniowy', label: 'Liniowy (19%)' },
  { id: 'ryczalt', label: 'Ryczałt' },
];

export default function DashboardPage() {
  const now = new Date();
  const currentYear = now.getFullYear();
  const [year, setYear] = useState(currentYear);
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [taxForm, setTaxForm] = useState('liniowy');
  const [zusVariant, setZusVariant] = useState('pelny');

  const [summary, setSummary] = useState(null);
  const [taxEstimate, setTaxEstimate] = useState(null);
  const [loading, setLoading] = useState(true);
  const [summaryError, setSummaryError] = useState('');
  const [taxError, setTaxError] = useState('');

  // Pobranie podsumowania rocznego i szacunku podatku; błąd jednego nie blokuje drugiego
  useEffect(() => {
    // Po zmianie filtrów spóźniona odpowiedź dla poprzedniego wyboru jest ignorowana
    let stale = false;
    async function loadDashboard() {
      setLoading(true);
      setSummaryError('');
      setTaxError('');
      const [sumRes, taxRes] = await Promise.allSettled([
        apiFetch(`/api/dashboard/summary/?year=${year}`),
        apiFetch(
          `/api/dashboard/tax-estimate/?year=${year}&month=${month}&form=${taxForm}&zus=${zusVariant}`
        ),
      ]);
      if (stale) return;
      if (sumRes.status === 'fulfilled') setSummary(sumRes.value);
      else setSummaryError(sumRes.reason.message);
      if (taxRes.status === 'fulfilled') setTaxEstimate(taxRes.value);
      else setTaxError(taxRes.reason.message);
      setLoading(false);
    }
    loadDashboard();
    return () => {
      stale = true;
    };
  }, [year, month, taxForm, zusVariant]);

  const totals = summary?.totals;
  const chartData = (summary?.months || []).map((m) => ({
    name: MONTH_NAMES[m.month - 1],
    revenue: Number(m.revenue_net),
    costs: Number(m.costs_net),
  }));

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

      {summaryError && (
        <div className="alert-error">
          <AlertCircle size={18} />
          <span>{summaryError}</span>
        </div>
      )}

      <section className="stats-grid">
        <StatCard
          label="Przychody (netto)"
          value={loading ? '...' : formatCurrency(totals?.revenue_net)}
          icon={TrendingUp}
          variant="emerald"
        />
        <StatCard
          label="Koszty (netto)"
          value={loading ? '...' : formatCurrency(totals?.costs_net)}
          icon={TrendingDown}
          variant="indigo"
        />
        <StatCard
          label="Zysk (netto)"
          value={loading ? '...' : formatCurrency(totals?.profit_net)}
          icon={Wallet}
          variant="blue"
        />
        <StatCard
          label="Saldo VAT do zapłaty"
          value={loading ? '...' : formatCurrency(totals?.vat_balance)}
          icon={Percent}
          variant="indigo"
        />
      </section>

      <div className="dashboard-grid">
        <section className="panel-card">
          <h2>Przychody vs Koszty ({year})</h2>
          <div className="chart-box">
            {loading ? (
              <p className="muted-text">Ładowanie wykresu...</p>
            ) : chartData.length === 0 ? (
              <p className="muted-text">Brak danych miesięcznych dla wybranego roku.</p>
            ) : (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                  <XAxis dataKey="name" stroke="var(--chart-axis)" />
                  <YAxis stroke="var(--chart-axis)" />
                  <Tooltip
                    contentStyle={{ backgroundColor: 'var(--bg-panel)', borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
                    formatter={(val) => formatCurrency(val)}
                  />
                  <Legend />
                  <Bar dataKey="revenue" name="Przychody" fill="#10b981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="costs" name="Koszty" fill="#ef4444" radius={[4, 4, 0, 0]} />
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
            {TAX_FORMS.map((mode) => (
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

          <div className="tax-options">
            <label className="inline-label">
              Miesiąc:
              <select value={month} onChange={(e) => setMonth(Number(e.target.value))}>
                {MONTH_NAMES.map((name, i) => (
                  <option key={name} value={i + 1}>{name}</option>
                ))}
              </select>
            </label>
            <label className="inline-label">
              Składki ZUS:
              <select value={zusVariant} onChange={(e) => setZusVariant(e.target.value)}>
                {ZUS_VARIANTS.map((v) => (
                  <option key={v.id} value={v.id}>{v.label}</option>
                ))}
              </select>
            </label>
          </div>

          {taxError ? (
            <div className="alert-error">
              <AlertCircle size={18} />
              <span>{taxError}</span>
            </div>
          ) : (
            <>
              <div className="tax-summary-box">
                <span>Podatek dochodowy za miesiąc:</span>
                <strong className="tax-value font-mono">
                  {loading ? '...' : formatCurrency(taxEstimate?.tax)}
                </strong>
                <small className="muted-text">
                  Łączne obciążenie (podatek + ZUS + zdrowotna):{' '}
                  {loading ? '...' : formatCurrency(taxEstimate?.total_burden)}
                </small>
              </div>

              {!loading && taxEstimate && (
                <dl className="tax-breakdown">
                  <dt>Przychód netto</dt>
                  <dd className="font-mono">{formatCurrency(taxEstimate.revenue_net)}</dd>
                  {taxEstimate.form === 'liniowy' && (
                    <>
                      <dt>Koszty netto</dt>
                      <dd className="font-mono">{formatCurrency(taxEstimate.costs_net)}</dd>
                      <dt>Dochód</dt>
                      <dd className="font-mono">{formatCurrency(taxEstimate.income)}</dd>
                    </>
                  )}
                  <dt>Składki społeczne</dt>
                  <dd className="font-mono">{formatCurrency(taxEstimate.social_contributions)}</dd>
                  <dt>Składka zdrowotna</dt>
                  <dd className="font-mono">
                    {taxEstimate.health_contribution === null
                      ? 'brak danych'
                      : formatCurrency(taxEstimate.health_contribution)}
                  </dd>
                  <dt>Podstawa opodatkowania</dt>
                  <dd className="font-mono">{formatCurrency(taxEstimate.tax_base)}</dd>
                  <dt>Stawka</dt>
                  <dd className="font-mono">{(Number(taxEstimate.tax_rate) * 100).toFixed(1)}%</dd>
                </dl>
              )}

              {!loading && taxEstimate && Number(taxEstimate.revenue_net) === 0 && (
                <p className="tax-note">
                  W tym miesiącu nie ma przychodu, ale składki ZUS są należne za każdy miesiąc
                  prowadzenia działalności (chyba że jest zawieszona).
                </p>
              )}

              {taxEstimate?.warnings?.length > 0 && (
                <ul className="tax-warnings">
                  {taxEstimate.warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      </div>
    </Layout>
  );
}
