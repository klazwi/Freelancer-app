// Motyw aplikacji (ciemny / jasny) zapamiętywany w przeglądarce.
// Ustawiany jako atrybut data-theme na <html>, a kolory przełączają zmienne CSS w styles.css.
const STORAGE_KEY = 'theme';

export function getTheme() {
  return localStorage.getItem(STORAGE_KEY) === 'light' ? 'light' : 'dark';
}

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem(STORAGE_KEY, theme);
}
