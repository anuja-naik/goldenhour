import type {
  Config, DispatchLog, DispatchResult, Gap, Hospital, HospitalInput, NetworkStatus, Run, SegmentCollection,
  Severity, User, WhatIfResult,
} from "./types";

const TOKEN_KEY = "goldenhour.token";
const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

export const tokenStore = {
  get: () => {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  set: (t: string) => {
    try { localStorage.setItem(TOKEN_KEY, t); } catch { /* storage unavailable */ }
  },
  clear: () => {
    try { localStorage.removeItem(TOKEN_KEY); } catch { /* storage unavailable */ }
  },
};

async function request<T>(path: string, init: RequestInit = {}, raw = false): Promise<T> {
  const headers = new Headers(init.headers);
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
  }
  if (res.status === 401 && !path.startsWith("/api/auth/login")) {
    tokenStore.clear();
    onUnauthorized();
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") msg = body.detail;
    } catch { /* not JSON */ }
    throw new ApiError(res.status, msg);
  }
  if (raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({ method, body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/login", json("POST", { email, password })),
  me: () => request<User>("/api/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    request<void>("/api/auth/change-password", json("POST", { current_password, new_password })),

  users: () => request<User[]>("/api/users"),
  createUser: (u: { email: string; full_name: string; role: string; password: string }) => request<User>("/api/users", json("POST", u)),
  updateUser: (id: number, u: Partial<{ full_name: string; role: string; is_active: boolean; password: string }>) =>
    request<User>(`/api/users/${id}`, json("PATCH", u)),
  deleteUser: (id: number) => request<void>(`/api/users/${id}`, { method: "DELETE" }),

  hospitals: (params: Record<string, string | number | undefined>) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== "") q.set(k, String(v)); });
    return request<{ items: Hospital[]; total: number }>(`/api/hospitals?${q}`);
  },
  districts: () => request<string[]>("/api/hospitals/districts"),
  createHospital: (h: HospitalInput) => request<Hospital>("/api/hospitals", json("POST", h)),
  updateHospital: (id: number, h: HospitalInput) => request<Hospital>(`/api/hospitals/${id}`, json("PUT", h)),
  deleteHospital: (id: number) => request<void>(`/api/hospitals/${id}`, { method: "DELETE" }),
  importHospitals: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ created: number; updated: number; errors: { line: number; error: string }[] }>(
      "/api/hospitals/import", { method: "POST", body: fd });
  },
  download: async (path: string, filename: string) => {
    const res = await request<Response>(path, {}, true);
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },

  config: () => request<Config>("/api/config"),
  saveConfig: (c: Omit<Config, "updated_at">) => request<Config>("/api/config", json("PUT", c)),
  network: () => request<NetworkStatus>("/api/network/status"),

  runs: () => request<Run[]>("/api/coverage/runs"),
  run: (id: number) => request<Run>(`/api/coverage/runs/${id}`),
  startRun: () => request<Run>("/api/coverage/runs", { method: "POST" }),
  latestRun: () => request<Run>("/api/coverage/latest"),
  segments: (runId?: number) => request<SegmentCollection>(`/api/coverage/segments${runId ? `?run_id=${runId}` : ""}`),
  gaps: (limit = 20) => request<{ run_id: number; gaps: Gap[] }>(`/api/coverage/gaps?limit=${limit}`),
  whatIf: (sites: { lat: number; lon: number; name?: string }[]) => request<WhatIfResult>("/api/coverage/what-if", json("POST", { sites })),

  dispatch: (lat: number, lon: number, severity: Severity) => request<DispatchResult>("/api/dispatch", json("POST", { lat, lon, severity })),
  dispatchHistory: (limit = 15) => request<DispatchLog[]>(`/api/dispatch/history?limit=${limit}`),
};
