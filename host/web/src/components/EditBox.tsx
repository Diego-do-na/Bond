/**
 * EditBox: "Pide un cambio…" box that edits the mini-app in natural language.
 *
 * Props
 * - `appId`: mini-app to edit.
 * - `onApplied(spec)`: called with the reloaded spec after a successful edit, so the caller can
 *   re-render the current view (e.g. the form shows the new "descuento" field).
 *
 * Behaviour
 * - Submitting calls `edit(appId, instruction)` (`POST /apps/{id}/edit`), shows "Aplicando…",
 *   then reloads the spec with `getSpec` and shows "Listo: versión N". If the reload fails, the
 *   spec returned by the edit is used.
 * - Errors show the host's `error.message` (e.g. "No entendimos el cambio.").
 * - Hidden when printing (`.no-print`).
 */
import { useState, type FormEvent } from "react";
import { edit, getSpec, type MiniAppSpec } from "../api";
import "../print.css";

type EditBoxProps = {
  appId: string;
  onApplied: (spec: MiniAppSpec) => void;
};

type Status = { kind: "busy" | "ok" | "error"; message: string } | null;

export default function EditBox({ appId, onApplied }: EditBoxProps) {
  const [instruction, setInstruction] = useState("");
  const [status, setStatus] = useState<Status>(null);
  const busy = status?.kind === "busy";

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const text = instruction.trim();
    if (busy) return;
    if (!text) {
      setStatus({ kind: "error", message: "Escribe qué quieres cambiar." });
      return;
    }
    setStatus({ kind: "busy", message: "Aplicando…" });
    try {
      const result = await edit(appId, text);
      let spec = result.spec;
      try {
        spec = await getSpec(appId);
      } catch {
        // The edit was saved; the spec in the response is good enough.
      }
      onApplied(spec);
      setInstruction("");
      setStatus({ kind: "ok", message: `Listo: versión ${spec.version}` });
    } catch (reason) {
      setStatus({
        kind: "error",
        message: reason instanceof Error && reason.message ? reason.message : "No se pudo aplicar el cambio.",
      });
    }
  };

  const inputId = `edit-box-${appId}`;
  return (
    <form className="edit-box no-print" onSubmit={onSubmit} aria-label="Cambiar la mini-app">
      <label className="edit-box__label" htmlFor={inputId}>
        ¿Quieres cambiar algo de esta app?
      </label>
      <input
        id={inputId}
        className="edit-box__input"
        type="text"
        placeholder="Pide un cambio…"
        value={instruction}
        onChange={(event) => setInstruction(event.target.value)}
        disabled={busy}
      />
      <button className="edit-box__button" type="submit" disabled={busy}>
        {busy ? "Aplicando…" : "Aplicar"}
      </button>
      <p
        className={`edit-box__status${status?.kind === "error" ? " edit-box__status--error" : status?.kind === "ok" ? " edit-box__status--ok" : ""}`}
        role={status?.kind === "error" ? "alert" : "status"}
        aria-live="polite"
      >
        {status?.message ?? ""}
      </p>
    </form>
  );
}
