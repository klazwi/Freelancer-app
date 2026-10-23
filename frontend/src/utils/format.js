const currencyFormatter = new Intl.NumberFormat('pl-PL', {
  style: 'currency',
  currency: 'PLN',
  minimumFractionDigits: 2,
});

// Formatuje liczbę lub tekst na kwotę np. "7 380,00 zł"
export function formatCurrency(value) {
  const num = Number(value);
  if (Number.isNaN(num)) return '0,00 zł';
  return currencyFormatter.format(num);
}

// Konwertuje datę RRRR-MM-DD na format DD.MM.RRRR
export function formatDate(dateString) {
  if (!dateString) return '—';
  const parts = dateString.split('-');
  if (parts.length === 3) {
    return `${parts[2]}.${parts[1]}.${parts[0]}`;
  }
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return dateString;
  return date.toLocaleDateString('pl-PL');
}
