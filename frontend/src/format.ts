import type { Band, Confidence, Designation, Level } from "./api/types";

export const BAND_COLOR: Record<Band, string> = {
  green: "#2e7d32",
  amber: "#e08e00",
  red: "#c62828",
  unreachable: "#5f6b76",
};

export const BAND_LABEL: Record<Band, string> = {
  green: "Under 30 min",
  amber: "30–60 min",
  red: "Over 60 min",
  unreachable: "No road route",
};

export const LEVEL_LABEL: Record<Level, string> = { L1: "L1 Trauma", L2: "L2 Emergency", L3: "L3 Stabilise" };
export const DESIGNATION_LABEL: Record<Designation, string> = { yes: "Scheme: yes", no: "Scheme: no", unknown: "Scheme: unknown" };
export const CONFIDENCE_LABEL: Record<Confidence, string> = { verified: "Verified", unverified: "Unverified", low: "Low confidence" };
export const PENALTY_LABEL: Record<string, string> = {
  not_scheme_designated: "not scheme-designated",
  low_data_confidence: "low data confidence",
};

export function bandColors(green: number, golden: number) {
  return { [`Under ${green} min`]: BAND_COLOR.green, [`${green}–${golden} min`]: BAND_COLOR.amber, [`Over ${golden} min`]: BAND_COLOR.red };
}

export const fmtMin = (m: number | null | undefined) =>
  m === null || m === undefined ? "—" : m >= 90 ? `${Math.floor(m / 60)} h ${Math.round(m % 60)} min` : `${Math.round(m)} min`;
export const fmtKm = (k: number | null | undefined) => (k === null || k === undefined ? "—" : `${k.toLocaleString("en-IN", { maximumFractionDigits: 1 })} km`);
export const fmtPct = (p: number) => `${p.toLocaleString("en-IN", { maximumFractionDigits: 1 })}%`;
export const fmtDate = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "—";

/** Escape text before inserting it into HTML (used for Leaflet popups built from strings). */
export function escapeHtml(s: string) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}
