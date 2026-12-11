import styles from "../screens/Actions.module.css";

export interface EmailPreviewProps {
  subject?: unknown;
  body?: unknown;
}

function asText(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function EmailPreview({ subject, body }: EmailPreviewProps) {
  const emailSubject = asText(subject);
  const emailBody = asText(body);

  return (
    <section className={styles.emailPreview} aria-label="Vista previa del correo">
      <p className={styles.emailSubject}>
        <strong>Asunto:</strong> {emailSubject || "Sin asunto"}
      </p>
      {emailBody ? (
        <details className={styles.emailDetails}>
          <summary>Ver cuerpo del correo</summary>
          <p className={styles.emailBody}>{emailBody}</p>
        </details>
      ) : (
        <p className={styles.emailEmpty}>No hay cuerpo de correo disponible.</p>
      )}
    </section>
  );
}
