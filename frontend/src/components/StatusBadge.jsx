const STATUS_CONFIG = {
  draft: { label: 'Szkic', className: 'badge-draft' },
  issued: { label: 'Wystawiona', className: 'badge-issued' },
  paid: { label: 'Opłacona', className: 'badge-paid' },
};

// Kolorowa odznaka statusu faktury
export default function StatusBadge({ status }) {
  const config = STATUS_CONFIG[status] || {
    label: status || 'Nieznany',
    className: 'badge-draft',
  };

  return <span className={`status-badge ${config.className}`}>{config.label}</span>;
}
