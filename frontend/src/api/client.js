const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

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

export function logout() {
  localStorage.removeItem('access');
  localStorage.removeItem('refresh');
}

async function refreshAccessToken() {
  const refresh = localStorage.getItem('refresh');
  if (!refresh) return false;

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
  }
}

let refreshing = null; // jedno odświeżanie naraz

function refreshOnce() {
  if (!refreshing) refreshing = refreshAccessToken().finally(() => { refreshing = null; });
  return refreshing;
}

export async function apiFetch(path, retry = true) {
  const token = localStorage.getItem('access');
  const res = await fetch(`${API_URL}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (res.status === 401 && retry) {
    if (await refreshOnce()) return apiFetch(path, false);
    logout();
    window.location.href = '/login';
    throw new Error('Sesja wygasła');
  }
  if (!res.ok) throw new Error(`Błąd HTTP: ${res.status}`);
  return res.json();
}
