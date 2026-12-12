/**
 * AgentProfile — cabecera explicativa de la ventana de un agente:
 * qué hace, cómo fluye su trabajo (de dónde recibe → qué hace → a quién entrega),
 * qué NO puede hacer y su límite de tokens.
 */
import type { AgentInfo } from "../../../api/v2";
import styles from "./AgentProfile.module.css";

interface Profile {
  what: string;
  flow: [string, string][];
  limits: string[];
  tone: "savings" | "attention" | "info" | "neutral";
}

const PROFILES: Record<string, Profile> = {
  coordinator: {
    what: "Es el director de orquesta: recibe tus estados de cuenta ya tachados, decide qué agente trabaja en qué y junta los resultados.",
    flow: [
      ["Recibe", "Movimientos tachados en tu compu"],
      ["Reparte", "Asigna trabajo al Auditor y al Consultor"],
      ["Junta", "Une hallazgos y quita duplicados"],
      ["Entrega", "Te muestra el resumen en Inicio"],
    ],
    limits: ["No envía nada a nadie", "No toca tu dinero"],
    tone: "neutral",
  },
  auditor: {
    what: "Revisa cada cargo buscando fugas: suscripciones olvidadas, aumentos de precio, cargos duplicados y comisiones evitables.",
    flow: [
      ["Recibe", "Movimientos del Coordinador"],
      ["Analiza", "Recurrencia, montos y cambios de precio"],
      ["Califica", "Confianza calibrada con tus decisiones"],
      ["Entrega", "Fugas con evidencia en Fugas"],
    ],
    limits: ["Solo lectura", "No contacta comercios"],
    tone: "attention",
  },
  negotiator: {
    what: "Convierte una fuga en acción: redacta el correo de baja o aclaración y el escrito formal (PROFECO / CONDUSEF).",
    flow: [
      ["Recibe", "Una fuga que tú apruebas"],
      ["Redacta", "Correo y reclamo con tus datos"],
      ["Espera", "Tu confirmación explícita"],
      ["Envía", "Solo si tú lo confirmas"],
    ],
    limits: ["Nunca envía sin tu confirmación", "Reclamos formales solo como borrador"],
    tone: "savings",
  },
  builder: {
    what: "Construye mini-apps locales (como un cotizador) cuando una herramienta te ahorra pagar un servicio.",
    flow: [
      ["Recibe", "Tu idea o una plantilla"],
      ["Construye", "Una mini-app que corre en tu compu"],
      ["Compara", "Contra el servicio que reemplaza"],
      ["Publica", "En Apps, cuando tú decides"],
    ],
    limits: ["Corre solo en local", "No publica sin tu permiso"],
    tone: "info",
  },
  consultor: {
    what: "Contesta tus preguntas sobre dinero con tus propios datos y te enseña cómo calculó cada número.",
    flow: [
      ["Recibe", "Tu pregunta en Inicio"],
      ["Consulta", "Herramientas locales sobre tus movimientos"],
      ["Explica", "Cifra, gráfica y cómo la calculó"],
      ["Fija", "Lo que quieras ver vivo en Inicio"],
    ],
    limits: ["Solo lectura", "No inventa cifras: todo sale de tus datos"],
    tone: "savings",
  },
};

function profileFor(agent: AgentInfo): Profile {
  const builtin = PROFILES[agent.id];
  if (builtin) return builtin;
  const spec = agent.spec;
  return {
    what: spec?.goal ?? agent.role,
    flow: [
      ["Vigila", spec?.trigger ? `Se activa: ${spec.trigger}` : "Tus movimientos"],
      ["Evalúa", "Tu regla contra cada movimiento"],
      ["Decide", spec?.effect === "propose" ? "Prepara una propuesta" : "Te avisa"],
      ["Entrega", "En la campana de notificaciones"],
    ],
    limits: ["Creado por ti", "Solo lectura"],
    tone: "neutral",
  };
}

const NUM = new Intl.NumberFormat("es-MX");

export function AgentProfile({ agent }: { agent: AgentInfo }) {
  const p = profileFor(agent);
  const pct = agent.budget_tokens > 0 ? Math.min(100, Math.round((agent.used_tokens / agent.budget_tokens) * 100)) : 0;
  const status = agent.status === "working" ? "Trabajando" : agent.status === "paused" ? "Pausado" : "En espera";
  return (
    <section className={styles.profile} data-tone={p.tone} aria-label={`Qué hace ${agent.name}`}>
      <div className={styles.top}>
        <p className={styles.what}>{p.what}</p>
        <span className={styles.status} data-status={agent.status}>
          {status}
        </span>
      </div>

      <ol className={styles.flow} aria-label="Cómo trabaja">
        {p.flow.map(([step, text], i) => (
          <li key={step} className={styles.step}>
            <span className={styles.stepNum}>{i + 1}</span>
            <span className={styles.stepName}>{step}</span>
            <span className={styles.stepText}>{text}</span>
          </li>
        ))}
      </ol>

      <div className={styles.bottom}>
        <div className={styles.budget}>
          <div className={styles.budgetHead}>
            <span className={styles.label}>Límite de tokens del mes</span>
            <span className={styles.budgetValue}>
              {NUM.format(agent.used_tokens)} <small>/ {NUM.format(agent.budget_tokens)}</small>
            </span>
          </div>
          <span className={styles.bar} aria-hidden="true">
            <i style={{ width: `${pct}%` }} data-high={pct >= 80 || undefined} />
          </span>
          <span className={styles.note}>
            {pct}% usado · al llegar al límite pasa solo a modo dry (no gasta más)
          </span>
        </div>
        <div className={styles.limits}>
          <span className={styles.label}>Lo que nunca hace</span>
          <ul>
            {p.limits.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}

export default AgentProfile;
