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
  if (!res.ok) {
    throw new Error(`Błąd serwera (${res.status})`);
  }

  const data = await res.json();
  localStorage.setItem('access', data.access);
  localStorage.setItem('refresh', data.refresh);
  return true;
}

// Usunięcie tokenów z pamięci przeglądarki
export function logout() {
  localStorage.removeItem('access');
  localStorage.removeItem('refresh');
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
  const token = localStorage.getItem('access');
  const headers = {
    Authorization: `Bearer ${token}`,
    ...options.headers,
  };

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });

  if (res.status === 401 && retry) {
    if (await refreshAccessToken()) return apiRequest(path, options, false);
    logout();
    window.location.href = '/login';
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
  return res.json();
}

export const apiFetch = (path) => apiRequest(path);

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
