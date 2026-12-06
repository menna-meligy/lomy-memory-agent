const API = "http://localhost:8000";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("lomy_token");
}

export function setToken(token: string, user: object) {
  localStorage.setItem("lomy_token", token);
  localStorage.setItem("lomy_user", JSON.stringify(user));
}

export function clearAuth() {
  localStorage.removeItem("lomy_token");
  localStorage.removeItem("lomy_user");
}

export function getCachedUser(): { id: string; email: string; full_name: string } | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem("lomy_user");
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export async function apiMe(token: string) {
  const r = await fetch(`${API}/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!r.ok) throw new Error("unauthorized");
  return r.json();
}

export async function apiLogin(email: string, password: string) {
  const r = await fetch(`${API}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  return r.json();
}

export async function apiSignup(payload: object) {
  const r = await fetch(`${API}/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return r.json();
}

export async function apiLogout(token: string) {
  await fetch(`${API}/auth/logout`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  }).catch(() => {});
  clearAuth();
}

export function authHeaders(): HeadersInit {
  const t = getToken();
  return t ? { Authorization: `Bearer ${t}` } : {};
}
