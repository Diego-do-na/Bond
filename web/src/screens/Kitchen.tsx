/**
 * Kitchen — Live interactive catalog of Bond's v2 straight-edged UI kit.
 * Supports toggling between night (`data-theme="noche"`) and light
 * (`data-theme="claro"`) themes and demonstrates every component state.
 */
import { useEffect, useState } from "react";
import "../globals.css";
import type { LeakKind } from "../api/v2/types";
import { AgentPresence } from "../components/AgentPresence";
import { BOND_STEPS } from "../theme";
import {
  Badge,
  Button,
  Card,
  Drawer,
  EmptyState,
  ErrorState,
  Input,
  KPI,
  Meter,
  Money,
  Panel,
  Popover,
  Progress,
  Skeleton,
  StepIndicator,
  Table,
  Tabs,
  Tag,
  Textarea,
  Toast,
  ToastStack,
  Toggle,
  Tooltip,
  type TableColumn,
} from "../components/ui";

interface SampleLeak {
  id: string;
  merchant: string;
  kind: LeakKind;
  monthly: number;
  annual: number;
  status: string;
}

const SAMPLE_LEAKS: readonly SampleLeak[] = [
  {
    id: "LK-001",
    merchant: "Sports World",
    kind: "ghost_subscription",
    monthly: 1099,
    annual: 13188,
    status: "Enviada",
  },
  {
    id: "LK-009",
    merchant: "Duolingo",
    kind: "free_trial_converted",
    monthly: 229,
    annual: 2748,
    status: "Detectada",
  },
  {
    id: "LK-010",
    merchant: "Adobe Creative Cloud",
    kind: "fx_fee",
    monthly: 94.5,
    annual: 1134,
    status: "Por aprobar",
  },
  {
    id: "LK-011",
    merchant: "Spotify + Apple Music",
    kind: "overlapping_service",
    monthly: 129,
    annual: 1548,
    status: "Por aprobar",
  },
];

const ALL_LEAK_KINDS: readonly LeakKind[] = [
  "ghost_subscription",
  "price_increase",
  "duplicate_charge",
  "avoidable_fee",
  "free_trial_converted",
  "fx_fee",
  "overlapping_service",
];

const SWATCHES = [
  { name: "Fondo", token: "--bond-bg" },
  { name: "Superficie", token: "--bond-surface" },
  { name: "Borde", token: "--bond-border-strong" },
  { name: "Ahorro", token: "--bond-savings" },
  { name: "Atención", token: "--bond-attention" },
  { name: "Peligro", token: "--bond-danger" },
  { name: "Info", token: "--bond-info" },
] as const;

export default function Kitchen() {
  const [themeMode, setThemeMode] = useState<"noche" | "claro">("noche");
  const [step, setStep] = useState<number>(4);
  const [activeTab, setActiveTab] = useState<string>("por_aprobar");
  const [selectedLeak, setSelectedLeak] = useState<SampleLeak | null>(SAMPLE_LEAKS[0]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [airplane, setAirplane] = useState(false);
  const [paused, setPaused] = useState(true);
  const [limitValue, setLimitValue] = useState("4000.00");
  const [ruleText, setRuleText] = useState("Avísame si el súper pasa de $4,000 al mes.");
  const [toastOpen, setToastOpen] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.theme = themeMode;
  }, [themeMode]);

  const columns: readonly TableColumn<SampleLeak>[] = [
    { key: "id", label: "ID", mono: true, width: "92px", sortable: true },
    { key: "merchant", label: "Comercio", sortable: true },
    {
      key: "kind",
      label: "Tipo",
      render: (row) => <Badge kind={row.kind} dot />,
    },
    {
      key: "annual",
      label: "Anual",
      align: "right",
      mono: true,
      sortable: true,
      render: (row) => <Money amount={row.annual} tone="savings" />,
    },
    {
      key: "status",
      label: "Estado",
      align: "right",
      render: (row) => <Tag tone="neutral">{row.status}</Tag>,
    },
  ];

  return (
    <main
      style={{
        maxWidth: "1240px",
        margin: "0 auto",
        padding: "var(--bond-space-24) var(--bond-space-16)",
        display: "flex",
        flexDirection: "column",
        gap: "var(--bond-space-24)",
      }}
    >
      <header
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "var(--bond-space-12)",
          paddingBottom: "var(--bond-space-16)",
          borderBottom: "1px solid var(--bond-border)",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
          <h1 style={{ fontSize: "var(--bond-text-xl)", lineHeight: 1.2 }}>
            Bond · Catálogo UI v2
          </h1>
          <p style={{ color: "var(--bond-text-secondary)", fontSize: "var(--bond-text-sm)" }}>
            Bordes rectos (radius 0), modo oscuro por defecto y claro, contraste AA.
          </p>
        </div>
        <div style={{ display: "flex", gap: "var(--bond-space-8)", alignItems: "center" }}>
          <Button
            variant={themeMode === "noche" ? "primary" : "secondary"}
            size="sm"
            onClick={() => setThemeMode("noche")}
          >
            Modo noche
          </Button>
          <Button
            variant={themeMode === "claro" ? "primary" : "secondary"}
            size="sm"
            onClick={() => setThemeMode("claro")}
          >
            Modo claro
          </Button>
        </div>
      </header>

      {/* KPIs */}
      <section aria-label="Indicadores KPI">
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
            gap: "var(--bond-space-12)",
          }}
        >
          <KPI
            label="Ahorro detectado"
            value="29044.00"
            format="money"
            suffix="/año"
            tone="savings"
            delta="+3 fugas"
            deltaTone="attention"
            deltaLabel="este trimestre"
          />
          <KPI
            label="Ahorro confirmado"
            value="20863.00"
            format="money"
            suffix="/año"
            delta="71.8%"
            deltaTone="savings"
            deltaLabel="del detectado"
          />
          <KPI
            label="Ahorro conseguido"
            value="499.00"
            format="money"
            suffix="/año"
            surface="solid"
            hint="Verificado en estado de cuenta posterior"
          />
          <KPI
            label="Fugas abiertas"
            value={8}
            surface="solid"
            delta="-2"
            deltaTone="savings"
            deltaLabel="contra mes pasado"
          />
        </div>
      </section>

      {/* Tokens */}
      <Card surface="solid" title="Tokens de color" subtitle="Variables CSS de globals.css">
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))",
            gap: "var(--bond-space-8)",
          }}
        >
          {SWATCHES.map((swatch) => (
            <div
              key={swatch.token}
              style={{
                border: "1px solid var(--bond-border)",
                padding: "var(--bond-space-8)",
                backgroundColor: "var(--bond-surface-muted)",
              }}
            >
              <div
                style={{
                  height: "28px",
                  backgroundColor: `var(${swatch.token})`,
                  border: "1px solid var(--bond-border)",
                  marginBottom: "6px",
                }}
              />
              <div style={{ fontSize: "var(--bond-text-sm)", fontWeight: 600 }}>
                {swatch.name}
              </div>
              <div
                style={{
                  fontSize: "var(--bond-text-xs)",
                  color: "var(--bond-text-muted)",
                  fontFamily: "var(--bond-font-mono)",
                }}
              >
                {swatch.token}
              </div>
            </div>
          ))}
        </div>
      </Card>

      {/* Buttons */}
      <Card
        title="Botones"
        subtitle="Primario, secundario, fantasma, peligro, tamaños y estado cargando"
      >
        <div style={{ display: "flex", gap: "var(--bond-space-8)", flexWrap: "wrap" }}>
          <Button variant="primary">Enviar baja</Button>
          <Button variant="secondary">Ver muestra</Button>
          <Button variant="ghost">Descartar</Button>
          <Button variant="danger">Borrar datos</Button>
          <Button variant="primary" loading loadingLabel="Enviando…">
            Enviar baja
          </Button>
          <Button variant="secondary" disabled>
            Deshabilitado
          </Button>
        </div>
        <div
          style={{
            display: "flex",
            gap: "var(--bond-space-8)",
            flexWrap: "wrap",
            alignItems: "center",
          }}
        >
          <Button size="sm" variant="secondary">
            Chico (sm)
          </Button>
          <Button size="md" variant="secondary">
            Mediano (md)
          </Button>
          <Button size="lg" variant="secondary">
            Grande (lg)
          </Button>
        </div>
      </Card>

      {/* Badges & Tags */}
      <Card
        title="Insignias y etiquetas (Badge / Tag)"
        subtitle="Los 7 tipos de fuga v2 y tonos semánticos"
      >
        <div style={{ display: "flex", gap: "var(--bond-space-8)", flexWrap: "wrap" }}>
          {ALL_LEAK_KINDS.map((kind) => (
            <Badge key={kind} kind={kind} dot />
          ))}
        </div>
        <div style={{ display: "flex", gap: "var(--bond-space-8)", flexWrap: "wrap" }}>
          <Tag tone="savings" dot>
            Resuelta verificada
          </Tag>
          <Tag tone="attention" dot>
            Por aprobar
          </Tag>
          <Tag tone="danger" dot>
            Error de envío
          </Tag>
          <Tag tone="info">IA local</Tag>
          <Tag tone="neutral">9 movimientos</Tag>
        </div>
      </Card>

      {/* Tabs + Table + Drawer */}
      <Card
        title="Pestañas, tabla densa y panel lateral (Drawer)"
        subtitle="Ordena columnas o selecciona una fila para abrir el panel derecho"
        headerAction={
          <Button size="sm" variant="primary" onClick={() => setDrawerOpen(true)}>
            Abrir panel lateral
          </Button>
        }
      >
        <Tabs
          ariaLabel="Estado de fugas"
          value={activeTab}
          onChange={setActiveTab}
          items={[
            {
              id: "por_aprobar",
              label: "Por aprobar",
              count: 3,
              content: (
                <Table
                  caption="Fugas detectadas"
                  columns={columns}
                  rows={SAMPLE_LEAKS}
                  rowKey={(r) => r.id}
                  selectedKey={selectedLeak?.id}
                  onRowSelect={(row) => {
                    setSelectedLeak(row);
                    setDrawerOpen(true);
                  }}
                  defaultSort={{ key: "annual", direction: "desc" }}
                  maxHeight="260px"
                />
              ),
            },
            {
              id: "enviadas",
              label: "Enviadas",
              count: 1,
              content: (
                <p style={{ color: "var(--bond-text-secondary)", fontSize: "var(--bond-text-sm)" }}>
                  1 solicitud de baja enviada en modo dry (Sports World).
                </p>
              ),
            },
            {
              id: "resueltas",
              label: "Resueltas",
              count: 1,
              content: (
                <p style={{ color: "var(--bond-text-secondary)", fontSize: "var(--bond-text-sm)" }}>
                  1 ahorro verificado en estado de cuenta posterior.
                </p>
              ),
            },
          ]}
        />
      </Card>

      {/* Glass vs Solid Panels + Tooltip / Popover */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
          gap: "var(--bond-space-16)",
        }}
      >
        <Card
          surface="glass"
          title="Tarjeta de vidrio (glass)"
          subtitle="Borde de 1 px y desenfoque sutil"
          headerAction={
            <Tooltip content="Cifra calculada con movimientos tachados en tu compu">
              <Tag tone="info">[9 mov.]</Tag>
            </Tooltip>
          }
          footer={
            <>
              <Popover
                ariaLabel="Detalle del cálculo"
                trigger={
                  <Button variant="ghost" size="sm">
                    ¿Cómo lo calculé?
                  </Button>
                }
              >
                <p style={{ fontSize: "var(--bond-text-sm)", color: "var(--bond-text-secondary)" }}>
                  Sumé 9 cargos de la categoría Comida en el trimestre 2026-T4.
                </p>
              </Popover>
              <Button size="sm" onClick={() => setToastOpen(true)}>
                Mostrar aviso (Toast)
              </Button>
            </>
          }
        >
          <Money amount="1204.44" size="xl" tone="savings" suffix="MXN" />
        </Card>

        <Panel
          title="Panel sólido (Panel)"
          subtitle="Sin blur; ideal para formularios y bloques de código"
        >
          <Toggle
            label="Modo avión"
            description="Fuerza respuestas locales (dry/Ollama) aunque exista clave."
            checked={airplane}
            onChange={setAirplane}
          />
          <Toggle
            label="Pausar agente Auditor"
            description="Detiene revisiones automáticas al cargar nuevos archivos."
            checked={paused}
            onChange={setPaused}
          />
        </Panel>
      </div>

      {/* Inputs & Meters */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
          gap: "var(--bond-space-16)",
        }}
      >
        <Panel title="Campos de entrada (Input / Textarea)">
          <Input
            label="Límite mensual de Súper"
            prefix="$"
            suffix="MXN"
            mono
            value={limitValue}
            onChange={(e) => setLimitValue(e.target.value)}
            hint="Se evaluará al cierre de cada mes."
          />
          <Input
            label="Confirmación de borrado"
            placeholder="Escribe BORRAR"
            error="Escribe BORRAR en mayúsculas para continuar."
          />
          <Textarea
            label="Instrucción para agente propio"
            value={ruleText}
            onChange={(e) => setRuleText(e.target.value)}
            hint="Bond generará la especificación YAML antes de activarlo."
          />
        </Panel>

        <Panel title="Medidores de presupuesto (Meter) y Progreso">
          <Meter
            label="Auditor · tokens del mes"
            value={58900}
            max={200000}
            unit="tokens"
            caption="Al llegar al 100%, el agente pasa a modo dry automáticamente."
          />
          <Meter
            label="Consultor · tokens del mes"
            value={162000}
            max={200000}
            unit="tokens"
          />
          <Meter
            label="Negociador · tokens del mes"
            value={194000}
            max={200000}
            unit="tokens"
          />
          <Progress value={68} label="Analizando estados de cuenta" showValue />
          <Progress label="Los agentes están revisando movimientos…" tone="attention" />
        </Panel>
      </div>

      {/* States: Skeleton, EmptyState, ErrorState */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
          gap: "var(--bond-space-16)",
        }}
      >
        <Panel title="Cargando (Skeleton)">
          <Skeleton variant="kpi" />
          <Skeleton variant="text" lines={3} />
          <Skeleton variant="row" lines={2} />
        </Panel>

        <EmptyState
          title="Todavía no hay estados de cuenta"
          description="Suelta un PDF o CSV de tu banco, o prueba con el historial de ejemplo de 6 meses."
          media={<AgentPresence state="idle" size={28} />}
          action={<Button variant="primary">Probar con datos de ejemplo</Button>}
          secondaryAction={<Button variant="secondary">Subir archivo</Button>}
        />

        <Panel title="Error con reintento (ErrorState)">
          <ErrorState
            message="El servidor local no respondió al pedir el resumen del periodo."
            code="network_error"
            onRetry={() => setToastOpen(true)}
          />
          <ErrorState
            compact
            title="Sin conexión"
            message="Modo avión activo."
            onRetry={() => setToastOpen(true)}
          />
        </Panel>
      </div>

      {/* Legacy StepIndicator (updated to radius 0) */}
      <Card title="Indicador de pasos" subtitle="Bordes rectos v2">
        <StepIndicator currentStep={step} onStepClick={(next) => setStep(next)} />
        <div style={{ display: "flex", gap: "var(--bond-space-8)" }}>
          <Button
            variant="secondary"
            size="sm"
            disabled={step <= 1}
            onClick={() => setStep((s) => Math.max(1, s - 1))}
          >
            Paso anterior
          </Button>
          <Button
            variant="primary"
            size="sm"
            disabled={step >= BOND_STEPS.length}
            onClick={() => setStep((s) => Math.min(BOND_STEPS.length, s + 1))}
          >
            Siguiente paso
          </Button>
        </div>
      </Card>

      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={selectedLeak ? selectedLeak.merchant : "Detalle de fuga"}
        subtitle={selectedLeak ? `Folio ${selectedLeak.id}` : undefined}
        headerAction={selectedLeak ? <Badge kind={selectedLeak.kind} dot /> : undefined}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDrawerOpen(false)}>
              Cerrar
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                setDrawerOpen(false);
                setToastOpen(true);
              }}
            >
              Aprobar baja
            </Button>
          </>
        }
      >
        <p style={{ fontSize: "var(--bond-text-sm)", color: "var(--bond-text-secondary)" }}>
          El foco permanece atrapado dentro de este panel mientras esté abierto. Presiona
          Escape o haz clic fuera para cerrarlo y regresar el foco al disparador.
        </p>
        {selectedLeak && (
          <KPI
            surface="solid"
            label="Impacto anual estimado"
            value={selectedLeak.annual}
            format="money"
            suffix="/año"
            tone="savings"
          />
        )}
      </Drawer>

      {toastOpen && (
        <ToastStack>
          <Toast
            tone="savings"
            title="Acción registrada en modo dry"
            description="No se envió ningún correo real; puedes revisar el borrador en Fugas."
            onClose={() => setToastOpen(false)}
          />
        </ToastStack>
      )}
    </main>
  );
}
