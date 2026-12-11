/**
 * Dev-only showcase page ("Kitchen Sink") for Bond's base UI components
 * and design tokens. Not imported in production flows.
 */
import { useState } from "react";
import "../globals.css";
import { BOND_STEPS, theme } from "../theme";
import {
  Badge,
  Button,
  Card,
  Money,
  Progress,
  StepIndicator,
} from "../components/ui";

const SWATCHES = [
  { name: "Fondo (bg)", value: theme.colors.bg },
  { name: "Superficie", value: theme.colors.surface },
  { name: "Texto", value: theme.colors.text },
  { name: "Ahorro (verde)", value: theme.colors.savings },
  { name: "Atención (ámbar)", value: theme.colors.attention },
  { name: "Peligro (rojo)", value: theme.colors.danger },
] as const;

export default function Kitchen() {
  const [step, setStep] = useState<number>(4);

  return (
    <main
      style={{
        maxWidth: "880px",
        margin: "0 auto",
        padding: `${theme.spacing.lg} ${theme.spacing.md}`,
        display: "flex",
        flexDirection: "column",
        gap: theme.spacing.lg,
      }}
    >
      <header style={{ display: "flex", flexDirection: "column", gap: theme.spacing.sm }}>
        <h1 style={{ fontSize: theme.typography.scale.xl, lineHeight: 1.2 }}>
          Bond · Muestra de componentes (dev)
        </h1>
        <p style={{ color: theme.colors.textSecondary }}>
          Tokens de diseño y componentes base para las pantallas de Bond.
        </p>
      </header>

      <Card title="Indicador de 7 pasos" subtitle="Interactivo en pasos completados">
        <StepIndicator
          currentStep={step}
          onStepClick={(next) => setStep(next)}
        />
        <div style={{ display: "flex", gap: theme.spacing.sm, flexWrap: "wrap" }}>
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

      <Card title="Paleta y tipografía" subtitle="Contraste AA · escala 14/16/20/28/40">
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))",
            gap: theme.spacing.sm,
          }}
        >
          {SWATCHES.map((swatch) => (
            <div
              key={swatch.name}
              style={{
                border: `1px solid ${theme.colors.border}`,
                borderRadius: theme.radii.sm,
                padding: theme.spacing.sm,
                backgroundColor: theme.colors.surface,
              }}
            >
              <div
                style={{
                  height: "36px",
                  borderRadius: "6px",
                  backgroundColor: swatch.value,
                  border: `1px solid ${theme.colors.border}`,
                  marginBottom: theme.spacing.xs,
                }}
              />
              <div style={{ fontSize: theme.typography.scale.sm, fontWeight: 600 }}>
                {swatch.name}
              </div>
              <div
                style={{
                  fontSize: "12px",
                  color: theme.colors.textMuted,
                  fontFamily: theme.typography.fontFamily.mono,
                }}
              >
                {swatch.value}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card title="Botones" subtitle="Primary, secondary, danger y estado loading">
        <div style={{ display: "flex", gap: theme.spacing.sm, flexWrap: "wrap" }}>
          <Button variant="primary">Enviar baja</Button>
          <Button variant="secondary">Ver muestra</Button>
          <Button variant="danger">Cancelar ahora</Button>
          <Button variant="primary" loading loadingLabel="Enviando…">
            Enviar baja
          </Button>
          <Button variant="secondary" disabled>
            Deshabilitado
          </Button>
        </div>
      </Card>

      <Card title="Insignias (Badge)" subtitle="Tipos de fuga y tonos semánticos">
        <div style={{ display: "flex", gap: theme.spacing.sm, flexWrap: "wrap" }}>
          <Badge kind="ghost_subscription" dot />
          <Badge kind="price_increase" dot />
          <Badge kind="duplicate_charge" dot />
          <Badge kind="avoidable_fee" dot />
        </div>
        <div style={{ display: "flex", gap: theme.spacing.sm, flexWrap: "wrap" }}>
          <Badge tone="savings">Ahorro confirmado</Badge>
          <Badge tone="attention">Requiere datos</Badge>
          <Badge tone="danger">Falló el envío</Badge>
          <Badge tone="neutral">3 movimientos</Badge>
        </div>
      </Card>

      <Card title="Progreso" subtitle="Determinado e indeterminado">
        <Progress value={68} label="Analizando estados de cuenta" showValue />
        <Progress value={100} label="Tachado local completado" showValue tone="savings" />
        <Progress label="Los agentes están decidiendo acciones…" tone="attention" />
      </Card>

      <Card title="Dinero (Money)" subtitle="Formato MXN con Intl es-MX y signo opcional">
        <div style={{ display: "flex", flexDirection: "column", gap: theme.spacing.sm }}>
          <Money amount={12450} size="xxl" tone="savings" suffix="/año" />
          <Money amount="1037.50" size="xl" tone="savings" suffix="/mes" />
          <div style={{ display: "flex", gap: theme.spacing.md, flexWrap: "wrap" }}>
            <Money amount={219} showSign tone="danger" />
            <Money amount={-450.5} showSign tone="savings" />
            <Money amount="0.00" tone="muted" />
          </div>
        </div>
      </Card>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
          gap: theme.spacing.md,
        }}
      >
        <Card
          tone="savings"
          title="Ahorro estimado"
          subtitle="3 fugas detectadas"
          headerAction={<Badge tone="savings">Listo</Badge>}
          footer={
            <>
              <span style={{ fontSize: theme.typography.scale.sm, color: theme.colors.textSecondary }}>
                Confirmación en 1 clic
              </span>
              <Button size="sm">Ver acciones</Button>
            </>
          }
        >
          <Money amount={7840} size="xl" tone="savings" suffix="/año" />
        </Card>

        <Card
          tone="attention"
          title="Privacidad local"
          subtitle="Tus datos se tachan en tu compu antes de salir a internet"
        >
          <p style={{ fontSize: theme.typography.scale.sm, color: theme.colors.textSecondary }}>
            14 nombres, 3 cuentas y 2 correos tachados antes de consultar a los agentes.
          </p>
        </Card>
      </div>
    </main>
  );
}
