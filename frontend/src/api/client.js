const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

// Współdzielona obietnica odświeżania tokenu
let refreshPromise = null;

// Logowanie użytkownika i zapis tokenów JWT w localStorage
export async function login(username, password) {
  const res = await fetch(`${API_URL}/api/auth/token/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });

  if (res.status === 401) {
    throw new Error('Nieprawidłowy login lub hasło');
  }
  if (res.status === 429) {
    throw new Error('Zbyt wiele prób logowania. Spróbuj ponownie za minutę.');
  }
  if (!res.ok) {
    throw new Error(`Błąd serwera (${res.status})`);
  }

  const data = await res.json();
  localStorage.setItem('access', data.access);
  localStorage.setItem('refresh', data.refresh);
  return true;
}

// Rejestracja konta wraz z danymi firmy; błąd 400 niesie słownik błędów pól (także company.*)
export async function register(payload) {
  const res = await fetch(`${API_URL}/api/auth/register/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.detail || `Błąd rejestracji (${res.status})`);
    err.status = res.status;
    err.fields = data;
    throw err;
  }
  return data;
}

// Wylogowanie: token odświeżający trafia na czarną listę serwera, potem czyścimy przeglądarkę.
// Tokeny usuwamy od razu – błąd sieci nie może zablokować wylogowania po stronie klienta.
export function logout() {
  const refresh = localStorage.getItem('refresh');
  localStorage.removeItem('access');
  localStorage.removeItem('refresh');
  profileCache = undefined;
  if (!refresh) return Promise.resolve();
  return fetch(`${API_URL}/api/auth/logout/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh }),
    keepalive: true,
  }).catch(() => {});
}

// Odświeżenie tokenu z blokadą równoległych wywołań
async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;

  const refresh = localStorage.getItem('refresh');
  if (!refresh) return false;

  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_URL}/api/auth/token/refresh/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh }),
      });

      if (!res.ok) return false;

      const data = await res.json();
      localStorage.setItem('access', data.access);
      if (data.refresh) {
        localStorage.setItem('refresh', data.refresh);
      }
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

// Bazowa funkcja komunikacji z API obsługująca błędy walidacji DRF (400)
export async function apiRequest(path, options = {}, retry = true) {
  const { asBlob, ...fetchOptions } = options;
  const token = localStorage.getItem('access');
  const headers = {
    Authorization: `Bearer ${token}`,
    ...fetchOptions.headers,
  };

  const res = await fetch(`${API_URL}${path}`, { ...fetchOptions, headers });

  if (res.status === 401 && retry) {
    if (await refreshAccessToken()) return apiRequest(path, options, false);
    logout();
    window.location.href = '/logowanie';
    throw new Error('Sesja wygasła');
  }

  if (!res.ok) {
    let errorData = null;
    try {
      errorData = await res.json();
    } catch {
      // Brak ciała JSON w odpowiedzi błędu
    }
    const err = new Error(
      errorData?.detail || `Błąd zapytania HTTP (${res.status})`
    );
    err.status = res.status;
    err.fields = errorData || {};
    throw err;
  }

  if (res.status === 204) return null;
  return asBlob ? res.blob() : res.json();
}

export const apiFetch = (path) => apiRequest(path);

// Rozmiar strony ustawiony w API (REST_FRAMEWORK.PAGE_SIZE)
export const PAGE_SIZE = 20;

// Pobiera wszystkie strony listy (np. kontrahenci do pola wyboru), idąc po polu "next"
export async function apiFetchAll(path) {
  const results = [];
  let page = 1;
  let data;
  do {
    const separator = path.includes('?') ? '&' : '?';
    data = await apiRequest(`${path}${separator}page=${page}`);
    results.push(...(data.results || []));
    page += 1;
  } while (data.next);
  return results;
}

export const apiPost = (path, body = {}) =>
  apiRequest(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

export const apiPatch = (path, body = {}) =>
  apiRequest(path, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

export const apiDelete = (path) =>
  apiRequest(path, { method: 'DELETE' });

export const apiPut = (path, body = {}) =>
  apiRequest(path, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

// Pobranie PDF faktury: plik wymaga nagłówka JWT, więc zwykły link <a href> nie wystarczy
export async function downloadInvoicePdf(invoice) {
  const blob = await apiRequest(`/api/invoices/${invoice.id}/pdf/`, { asBlob: true });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `${invoice.invoice_number.replaceAll('/', '_')}.pdf`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Profil sprzedawcy współdzielony przez sidebar i stronę "O mnie" (jedno zapytanie na sesję)
let profileCache;

export async function getSellerProfile({ force = false } = {}) {
  if (profileCache !== undefined && !force) return profileCache;
  try {
    profileCache = await apiFetch('/api/profile/');
  } catch (err) {
    if (err.status !== 404) throw err;
    profileCache = null;
  }
  return profileCache;
}

export async function saveSellerProfile(data) {
  profileCache = await apiPut('/api/profile/', data);
  // Powiadomienie sekcji "O mnie" w sidebarze o nowych danych
  window.dispatchEvent(new CustomEvent('seller-profile-updated', { detail: profileCache }));
  return profileCache;
}
