import { useState } from "react";
import type { Action, ActionKind } from "../api";
import { Button, Card } from "./ui";
import { EmailPreview } from "./EmailPreview";
import styles from "../screens/Actions.module.css";

export interface ActionCardProps {
  action: Action;
  merchant: string;
  onConfirm: (
    actionId: string,
    payload?: Record<string, unknown>
  ) => Promise<Action>;
  onOpenMiniApp: (action: Action) => Promise<void>;
}

const ACTION_LABELS: Record<ActionKind, string> = {
  cancel_email: "Enviar baja",
  claim_email: "Enviar reclamo",
  replace_with_miniapp: "Reemplazar por mini-app",
  ignore: "Ignorar",
};

function getString(payload: Record<string, unknown>, key: string): string {
  const value = payload[key];
  return typeof value === "string" ? value : "";
}

function getMissingFields(payload: Record<string, unknown>): string[] {
  const fields = payload.missing_fields;
  return Array.isArray(fields)
    ? fields.filter((field): field is string => typeof field === "string")
    : [];
}

function formatExecutionTime(value: string | null): string {
  if (!value) return "hora no disponible";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "hora no disponible"
    : date.toLocaleString("es-MX");
}

function getButtonLabel(kind: ActionKind): string {
  if (kind === "replace_with_miniapp") return "Abrir mini-app";
  if (kind === "ignore") return "Ignorar acción";
  return ACTION_LABELS[kind];
}

export function ActionCard({
  action,
  merchant,
  onConfirm,
  onOpenMiniApp,
}: ActionCardProps) {
  const [last4, setLast4] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const payload = action.payload ?? {};
  const missingFields = getMissingFields(payload);
  const needsLast4 = missingFields.length > 0;
  const isEmailAction =
    action.kind === "cancel_email" || action.kind === "claim_email";
  const isComplete =
    action.status === "sent" ||
    action.status === "confirmed" ||
    action.status === "skipped";

  const handleAction = async () => {
    setBusy(true);
    setError("");
    try {
      if (action.kind === "replace_with_miniapp") {
        await onOpenMiniApp(action);
      } else {
        const updated = await onConfirm(
          action.id,
          needsLast4 ? { last4 } : undefined
        );
        if (updated.status === "failed") {
          setError("No se pudo completar esta acción. Inténtalo de nuevo.");
        }
      }
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "No se pudo completar esta acción. Inténtalo de nuevo."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card as="article" className={styles.card}>
      <div className={styles.heading}>
        <div>
          <p className={styles.actionKind}>{ACTION_LABELS[action.kind]}</p>
          <h2>{merchant}</h2>
        </div>
        {action.status !== "proposed" && (
          <span className={styles.status}>
            {action.status === "sent"
              ? "Enviada"
              : action.status === "confirmed"
                ? "Confirmada"
                : action.status === "skipped"
                  ? "Ignorada"
                  : "Fallida"}
          </span>
        )}
      </div>

      <p className={styles.rationale}>{action.rationale}</p>

      {isEmailAction && (
        <>
          <EmailPreview
            subject={payload.subject}
            body={payload.body_text ?? payload.body}
          />
          {getString(payload, "to") && (
            <div className={styles.recipient}>
              <span className={styles.fieldLabel}>Destinatario</span>
              <span>{getString(payload, "to")}</span>
              {payload.to_is_user === true && (
                <p className={styles.notice}>
                  Este correo se enviará a tu dirección para que puedas
                  reenviarlo al comercio o pegarlo en su portal.
                </p>
              )}
            </div>
          )}
          {needsLast4 && !isComplete && (
            <label className={styles.last4Label}>
              Últimos 4 dígitos de tu tarjeta
              <input
                type="text"
                inputMode="numeric"
                autoComplete="off"
                maxLength={4}
                pattern="[0-9]{4}"
                value={last4}
                aria-label={`Últimos 4 dígitos para ${merchant}`}
                onChange={(event) =>
                  setLast4(event.currentTarget.value.replace(/\D/g, "").slice(0, 4))
                }
              />
            </label>
          )}
        </>
      )}

      {action.status === "sent" && isEmailAction && (
        <p className={styles.success} role="status">
          Enviado a {getString(payload, "to") || "destinatario"} a las{" "}
          {formatExecutionTime(action.executed_at)}.
        </p>
      )}
      {action.status === "skipped" && (
        <p className={styles.success} role="status">
          Esta acción se marcó para ignorarse.
        </p>
      )}
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      {!isComplete && (
        <Button
          type="button"
          variant="primary"
          loading={busy}
          loadingLabel="Procesando…"
          disabled={needsLast4 && !/^\d{4}$/.test(last4)}
          onClick={() => void handleAction()}
        >
          {getButtonLabel(action.kind)}
        </Button>
      )}
    </Card>
  );
}
