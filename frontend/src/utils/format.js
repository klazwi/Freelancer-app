const currencyFormatter = new Intl.NumberFormat('pl-PL', {
  style: 'currency',
  currency: 'PLN',
  minimumFractionDigits: 2,
});

// Formatuje liczbę na kwotę np. "7 380,00 zł"
export function formatCurrency(value) {
  const num = Number(value);
  if (Number.isNaN(num)) return '0,00 zł';
  return currencyFormatter.format(num);
}

// Konwertuje datę RRRR-MM-DD na format DD.MM.RRRR
export function formatDate(dateString) {
  if (!dateString) return '—';
  const parts = String(dateString).split('-');
  if (parts.length === 3) {
    return `${parts[2]}.${parts[1]}.${parts[0]}`;
  }
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return dateString;
  return date.toLocaleDateString('pl-PL');
}

// Wyciąga czytelny komunikat błędu walidacji DRF dla wskazanego pola
export function getFieldError(fieldsObj, fieldName) {
  if (!fieldsObj || !fieldsObj[fieldName]) return null;
  const val = fieldsObj[fieldName];
  if (Array.isArray(val)) return val.join(' ');
  if (typeof val === 'string') return val;
  return JSON.stringify(val);
}
