import { useEffect, type ReactNode } from "react";
import type { Confidence, Designation, Level } from "../api/types";
import { CONFIDENCE_LABEL, DESIGNATION_LABEL, LEVEL_LABEL } from "../format";

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="spinner" role="status">
      <span className="spinner-dot" aria-hidden />
      {label}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="alert alert-error" role="alert">
      <span>{message}</span>
      {onRetry && <button className="btn btn-small" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function Notice({ kind = "info", children }: { kind?: "info" | "warn" | "success"; children: ReactNode }) {
  return <div className={`alert alert-${kind}`}>{children}</div>;
}

export function LevelBadge({ level }: { level: Level | null }) {
  if (!level) return <span className="badge badge-muted">No emergency</span>;
  return <span className={`badge badge-${level.toLowerCase()}`}>{LEVEL_LABEL[level]}</span>;
}

export function DesignationBadge({ value }: { value: Designation }) {
  return <span className={`badge badge-des-${value}`}>{DESIGNATION_LABEL[value]}</span>;
}

export function ConfidenceBadge({ value }: { value: Confidence }) {
  return <span className={`badge badge-conf-${value}`}>{CONFIDENCE_LABEL[value]}</span>;
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "good" | "bad" }) {
  return (
    <div className={`stat ${tone ? `stat-${tone}` : ""}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  );
}

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">×</button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

export function BandBar({ green, amber, red, unreachable }: { green: number; amber: number; red: number; unreachable: number }) {
  const total = green + amber + red + unreachable || 1;
  const part = (v: number, cls: string, label: string) =>
    v > 0 ? <span className={`bandbar-part ${cls}`} style={{ width: `${(v / total) * 100}%` }} title={`${label}: ${v.toFixed(1)} km`} /> : null;
  return (
    <div className="bandbar" aria-hidden>
      {part(green, "bg-green", "Green")}
      {part(amber, "bg-amber", "Amber")}
      {part(red, "bg-red", "Red")}
      {part(unreachable, "bg-grey", "No route")}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}
