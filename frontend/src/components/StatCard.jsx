// Karta wskaźnika KPI wyświetlana nad tabelą
export default function StatCard({ label, value, icon: Icon, variant = 'default' }) {
  return (
    <div className="stat-card">
      <div className="stat-info">
        <span className="stat-label">{label}</span>
        <strong className="stat-value">{value}</strong>
      </div>
      {Icon && (
        <div className={`stat-icon stat-icon-${variant}`}>
          <Icon size={22} />
        </div>
      )}
    </div>
  );
}
