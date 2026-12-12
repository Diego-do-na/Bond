/**
 * ConnectTab — Local read-only MCP server screen under Agentes:
 * - MCP server status (available / running / read-only / transport / command / clients)
 * - Available read-only tools list
 * - Claude Desktop configuration in CodePanel with copy button
 * - 3 example questions ready to copy
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { api, type BondV2Client, type McpStatus } from "../../../api/v2";
import { AgentPresence } from "../../../components/AgentPresence";
import { CodePanel } from "../../../components/CodePanel";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Skeleton,
  Toast,
  ToastStack,
} from "../../../components/ui";
import styles from "./ConnectTab.module.css";

export interface ConnectTabProps {
  /** Optional API client override for deterministic tests. */
  client?: BondV2Client;
}

interface ToastState {
  title: string;
  description?: string;
  tone: "info" | "savings" | "attention" | "danger";
}

interface ExampleQuestion {
  id: string;
  question: string;
  tools: string;
}

const TOOL_DESCRIPTIONS: Record<string, string> = {
  get_overview:
    "Devuelve el resumen del periodo: ahorro detectado, confirmado, conseguido y fugas abiertas.",
  list_leaks:
    "Lista tus fugas detectadas con monto mensual, anual, estado y facilidad para resolverlas.",
  get_leak:
    "Entrega el detalle completo de una fuga específica, su línea de tiempo y cómo se calculó.",
  money_summary:
    "Resume ingresos, gastos, balance, tasa de ahorro, categorías y comercios principales.",
  ask:
    "Consulta al Consultor de Bond con lenguaje natural y recibe cifras con su traza de cálculo.",
};

const EXAMPLE_QUESTIONS: readonly ExampleQuestion[] = [
  {
    id: "ex-leaks",
    question:
      "¿Cuánto dinero estoy perdiendo en suscripciones y fugas abiertas este año? Ordénalas de mayor a menor.",
    tools: "get_overview · list_leaks",
  },
  {
    id: "ex-summary",
    question:
      "Resume mis gastos de este mes por categoría y dime en qué comercios se fue más dinero.",
    tools: "money_summary",
  },
  {
    id: "ex-detail",
    question:
      "Revísame la fuga de Sports World: ¿por qué se detectó y cuánto ahorraría al año si la cancelo?",
    tools: "get_leak · ask",
  },
];

function formatDateTime(iso: string | null): string {
  if (!iso) return "Sin llamadas aún";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return new Intl.DateTimeFormat("es-MX", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall back to execCommand below
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "true");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}

export function ConnectTab({ client = api }: ConnectTabProps) {
  const contentRef = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<McpStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [toast, setToast] = useState<ToastState | null>(null);

  const load = useCallback(
    async (showSuccess = false) => {
      setLoading(true);
      setError(null);
      try {
        const res = await client.mcpStatus();
        setStatus(res);
        if (showSuccess) {
          setToast({
            tone: "savings",
            title: "Estado del servidor MCP actualizado",
            description: res.available
              ? `${res.tools.length} herramientas de solo lectura disponibles.`
              : "El servidor MCP aún no está disponible en este entorno.",
          });
        }
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "No pudimos consultar el estado del servidor MCP."
        );
      } finally {
        setLoading(false);
      }
    },
    [client]
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  useGSAP(
    () => {
      const root = contentRef.current;
      if (!root || typeof window === "undefined" || typeof window.matchMedia !== "function") return;

      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.from(root.querySelectorAll("[data-connect-reveal]"), {
          opacity: 0,
          y: 8,
          duration: 0.36,
          stagger: 0.05,
          ease: "power3.out",
          clearProps: "transform,opacity",
        });
      });
      return () => mm.revert();
    },
    { scope: contentRef, dependencies: [status] }
  );

  const handleCopyQuestion = async (item: ExampleQuestion) => {
    const ok = await copyToClipboard(item.question);
    if (ok) {
      setCopiedId(item.id);
      setToast({
        tone: "savings",
        title: "Pregunta copiada",
        description: "Pégala directo en Claude Desktop para consultar Bond.",
      });
      window.setTimeout(() => {
        setCopiedId((curr) => (curr === item.id ? null : curr));
      }, 2000);
    } else {
      setToast({
        tone: "attention",
        title: "No pudimos copiar al portapapeles",
        description: "Selecciona el texto manualmente para copiarlo.",
      });
    }
  };

  // 1. Loading state (with AgentPresence)
  if (loading && !status) {
    return (
      <div className={styles.loadingWrap} data-tab="conectar" data-state="loading">
        <AgentPresence
          state="working"
          label="Conectar"
          detail="Revisando el servidor MCP local…"
        />
        <Skeleton variant="block" height={130} />
        <div className={styles.loadingGrid}>
          <Skeleton variant="block" height={240} />
          <Skeleton variant="block" height={240} />
        </div>
      </div>
    );
  }

  // 2. Error state (with retry)
  if (error || !status) {
    return (
      <div className={styles.root} data-tab="conectar" data-state="error">
        <ErrorState
          title="No pudimos revisar el servidor MCP"
          message={error ?? "Respuesta vacía del servidor local."}
          onRetry={() => void load(true)}
          retrying={loading}
        />
      </div>
    );
  }

  // 3. Useful empty state (server unavailable or no tools)
  if (!status.available || status.tools.length === 0) {
    return (
      <div className={styles.root} data-tab="conectar" data-state="empty">
        <EmptyState
          title="El servidor MCP local todavía no está disponible"
          description={`Instala el paquete de Bond en tu entorno y verifica que el comando «${status.command}» responda en local. Todas sus herramientas son de solo lectura.`}
          action={
            <Button
              variant="primary"
              size="sm"
              loading={loading}
              loadingLabel="Revisando…"
              onClick={() => void load(true)}
            >
              Volver a revisar
            </Button>
          }
        />
        {toast && (
          <ToastStack>
            <Toast
              tone={toast.tone}
              title={toast.title}
              description={toast.description}
              duration={4000}
              onClose={() => setToast(null)}
            />
          </ToastStack>
        )}
      </div>
    );
  }

  const dotClass = status.running
    ? styles.dotRunning
    : status.available
      ? styles.dotReady
      : styles.dotUnavailable;

  const statusHeading = status.running
    ? "Servidor MCP activo"
    : "Servidor MCP listo para conectarse";

  const statusDetail = status.running
    ? "Escuchando peticiones locales por stdio. Ninguna herramienta puede enviar correos ni modificar tus datos."
    : "Claude Desktop inicia el proceso automáticamente por stdio cuando abres una conversación.";

  return (
    <div ref={contentRef} className={styles.root} data-tab="conectar" data-state="ready">
      {/* MCP server status card */}
      <Card
        surface="glass"
        tone={status.running ? "savings" : "default"}
        headerAction={
          <Button
            variant="secondary"
            size="sm"
            loading={loading}
            loadingLabel="Actualizando…"
            onClick={() => void load(true)}
          >
            Actualizar estado
          </Button>
        }
        title="Servidor MCP de Bond"
        subtitle="Conecta Claude Desktop u otro cliente compatible con tu workspace local."
      >
        <div className={styles.statusHeader} data-connect-reveal>
          <div className={styles.statusLead}>
            <span className={`${styles.statusDot} ${dotClass}`} aria-hidden="true" />
            <div className={styles.statusTitleGroup}>
              <span className={styles.statusTitle}>{statusHeading}</span>
              <span className={styles.statusSubtitle}>{statusDetail}</span>
            </div>
          </div>
          <div className={styles.statusBadges}>
            <Badge tone="savings">Solo lectura</Badge>
            <Badge tone="info">{status.transport}</Badge>
          </div>
        </div>

        <div className={styles.metaGrid} data-connect-reveal>
          <div className={styles.metaItem}>
            <span className={styles.metaLabel}>Comando</span>
            <span className={styles.metaValue}>{status.command}</span>
          </div>
          <div className={styles.metaItem}>
            <span className={styles.metaLabel}>Herramientas</span>
            <span className={styles.metaValue}>
              {status.tools.length} de solo lectura
            </span>
          </div>
          <div className={styles.metaItem}>
            <span className={styles.metaLabel}>Clientes vistos</span>
            <span className={styles.metaValue}>{status.clients_seen}</span>
          </div>
          <div className={styles.metaItem}>
            <span className={styles.metaLabel}>Última llamada</span>
            <span className={styles.metaValue}>{formatDateTime(status.last_call_at)}</span>
          </div>
        </div>
      </Card>

      {/* Middle grid: Available tools + Claude Desktop config */}
      <div className={styles.mainGrid}>
        <Card
          surface="glass"
          title="Herramientas disponibles"
          subtitle="Todas son de solo lectura y devuelven únicamente datos tachados o agregados."
          headerAction={<Badge tone="savings">Todas solo lectura</Badge>}
        >
          <ul className={styles.toolList} aria-label="Herramientas MCP disponibles">
            {status.tools.map((tool) => (
              <li
                key={tool}
                className={styles.toolRow}
                data-mcp-tool={tool}
                data-connect-reveal
              >
                <div className={styles.toolTop}>
                  <span className={styles.toolName}>{tool}</span>
                  <Badge tone="savings" size="sm">
                    Solo lectura
                  </Badge>
                </div>
                <p className={styles.toolDesc}>
                  {TOOL_DESCRIPTIONS[tool] ??
                    "Consulta información tachada de tu workspace local sin modificar datos."}
                </p>
              </li>
            ))}
          </ul>
        </Card>

        <Card
          surface="glass"
          title="Configuración para Claude Desktop"
          subtitle="Copia este bloque en el archivo de configuración de Claude Desktop."
        >
          <ol className={styles.setupSteps} data-connect-reveal>
            <li>
              <span className={styles.stepNum}>1</span>
              <span>
                Abre <code className={styles.inlineCode}>claude_desktop_config.json</code>{" "}
                desde Ajustes → Desarrollador en Claude Desktop.
              </span>
            </li>
            <li>
              <span className={styles.stepNum}>2</span>
              <span>Pega el bloque de abajo dentro de tu archivo y guarda los cambios.</span>
            </li>
            <li>
              <span className={styles.stepNum}>3</span>
              <span>Reinicia Claude Desktop para ver las herramientas de Bond.</span>
            </li>
          </ol>

          <CodePanel
            className={styles.codePanel}
            title="Configuración de Claude Desktop"
            files={[
              {
                name: "claude_desktop_config.json",
                language: "json",
                content: status.config_snippet,
              },
            ]}
            maxHeight={260}
          />
        </Card>
      </div>

      {/* 3 example questions */}
      <Card
        surface="glass"
        title="3 preguntas de ejemplo"
        subtitle="Pruébalas en Claude Desktop en cuanto conectes Bond."
      >
        <div
          className={styles.examplesGrid}
          data-mcp-examples="true"
          role="group"
          aria-label="Preguntas copiables"
        >
          {EXAMPLE_QUESTIONS.map((item, idx) => (
            <article key={item.id} className={styles.exampleCard} data-connect-reveal>
              <button
                type="button"
                className={styles.examplePill}
                data-copied={copiedId === item.id || undefined}
                aria-label={`Copiar pregunta ${idx + 1}`}
                onClick={() => void handleCopyQuestion(item)}
              >
                <span className={styles.exampleQuote}>«{item.question}»</span>
                <span className={styles.copyLabel} aria-hidden="true">
                  {copiedId === item.id ? "Copiada" : "Copiar"}
                </span>
              </button>
              <span className={styles.exampleTools}>{item.tools}</span>
            </article>
          ))}
        </div>
      </Card>

      {toast && (
        <ToastStack>
          <Toast
            tone={toast.tone}
            title={toast.title}
            description={toast.description}
            duration={4000}
            onClose={() => setToast(null)}
          />
        </ToastStack>
      )}
    </div>
  );
}

export default ConnectTab;
