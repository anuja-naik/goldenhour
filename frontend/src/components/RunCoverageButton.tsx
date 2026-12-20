import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";

/** Starts a coverage run and polls until it finishes. */
export function RunCoverageButton({ onDone, label = "Run coverage now" }: { onDone: () => void; label?: string }) {
  const [state, setState] = useState<"idle" | "running" | "error">("idle");
  const [msg, setMsg] = useState<string | null>(null);
  const timer = useRef<number>();

  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function poll(id: number) {
    try {
      const run = await api.run(id);
      if (run.status === "completed") {
        setState("idle");
        setMsg(`Run ${id} completed`);
        onDone();
      } else if (run.status === "failed") {
        setState("error");
        setMsg(`Run ${id} failed: ${run.error}`);
      } else {
        timer.current = window.setTimeout(() => poll(id), 1500);
      }
    } catch (e) {
      setState("error");
      setMsg((e as Error).message);
    }
  }

  async function start() {
    setState("running");
    setMsg(null);
    try {
      const run = await api.startRun();
      void poll(run.id);
    } catch (e) {
      setState("error");
      setMsg((e as Error).message);
    }
  }

  return (
    <span className="run-btn">
      <button className="btn btn-primary" onClick={start} disabled={state === "running"}>
        {state === "running" ? "Computing coverage…" : label}
      </button>
      {msg && <span className={state === "error" ? "text-error" : "muted"}>{msg}</span>}
    </span>
  );
}
