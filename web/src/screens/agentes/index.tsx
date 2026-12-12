/**
 * Agentes: tabbed container for Equipo, Actividad, Crear agente,
 * Permisos y privacidad, and Conectar.
 */
import { useRef, type ComponentType, type KeyboardEvent } from "react";
import { AGENT_TABS, buildHash, navigate, useRoute, type AgentTab } from "../../router";
import { ActivityTab } from "./activity/ActivityTab";
import { ConnectTab } from "./connect/ConnectTab";
import { CreateTab } from "./create/CreateTab";
import { PrivacyTab } from "./privacy/PrivacyTab";
import { TeamTab } from "./team/TeamTab";

const TABS: Record<AgentTab, { label: string; Component: ComponentType }> = {
  equipo: { label: "Equipo", Component: TeamTab },
  actividad: { label: "Actividad", Component: ActivityTab },
  crear: { label: "Crear agente", Component: CreateTab },
  permisos: { label: "Permisos y privacidad", Component: PrivacyTab },
  conectar: { label: "Conectar", Component: ConnectTab },
};

export function AgentesScreen() {
  const route = useRoute();
  const active = (route.tab as AgentTab | null) ?? "equipo";
  const { Component } = TABS[active];
  const tabRefs = useRef<Partial<Record<AgentTab, HTMLAnchorElement | null>>>({});

  const handleKeyDown = (event: KeyboardEvent<HTMLAnchorElement>, index: number) => {
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") {
      nextIndex = (index + 1) % AGENT_TABS.length;
    } else if (event.key === "ArrowLeft") {
      nextIndex = (index - 1 + AGENT_TABS.length) % AGENT_TABS.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = AGENT_TABS.length - 1;
    }
    if (nextIndex !== null) {
      event.preventDefault();
      const targetTab = AGENT_TABS[nextIndex];
      navigate({ section: "agentes", tab: targetTab });
      tabRefs.current[targetTab]?.focus();
    }
  };

  return (
    <section
      aria-labelledby="agentes-title"
      data-screen="agentes"
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "var(--bond-space-24)",
        maxWidth: "1120px",
        margin: "0 auto",
        width: "100%",
      }}
    >
      <header
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "var(--bond-space-12)",
          paddingTop: "var(--bond-space-8)",
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            alignSelf: "flex-start",
            gap: "var(--bond-space-8)",
            padding: "4px 12px 4px 6px",
            border: "1px solid var(--bond-border)",
            borderRadius: "var(--bond-radius-pill)",
            background: "var(--bond-surface)",
            boxShadow: "var(--bond-edge-highlight)",
          }}
        >
          <span
            aria-hidden="true"
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              padding: "2px 7px",
              borderRadius: "var(--bond-radius-pill)",
              background: "var(--bond-primary-soft)",
              color: "var(--bond-primary-text)",
              fontFamily: "var(--bond-font-mono)",
              fontSize: "11px",
              fontWeight: 500,
              lineHeight: 1.2,
            }}
          >
            04
          </span>
          <span
            translate="no"
            style={{
              fontFamily: "var(--bond-font-mono)",
              fontSize: "11px",
              fontWeight: 500,
              letterSpacing: "0.06em",
              color: "var(--bond-text-secondary)",
            }}
          >
            AGENTES BOND · OPERACIÓN LOCAL
          </span>
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "flex-end",
            justifyContent: "space-between",
            gap: "var(--bond-space-12)",
          }}
        >
          <h2
            id="agentes-title"
            style={{
              fontSize: "clamp(28px, 3.2vw, 36px)",
              fontWeight: 600,
              lineHeight: 1.15,
              letterSpacing: "-0.03em",
              color: "var(--bond-text)",
              textWrap: "balance",
            }}
          >
            Agentes
          </h2>
          <p
            style={{
              fontSize: "var(--bond-text-base)",
              color: "var(--bond-text-muted)",
              maxWidth: "560px",
              lineHeight: 1.5,
              textWrap: "pretty",
            }}
          >
            Tu equipo local con presupuesto controlado, permisos claros y bitácora trazable.
          </p>
        </div>
      </header>

      <div
        role="tablist"
        aria-label="Pestañas de Agentes"
        className="bond-tabs"
        style={{
          marginBottom: 0,
          gap: "var(--bond-space-8)",
          paddingBottom: "2px",
        }}
      >
        {AGENT_TABS.map((tab, index) => {
          const selected = tab === active;
          return (
            <a
              key={tab}
              ref={(el) => {
                tabRefs.current[tab] = el;
              }}
              id={`agentes-tab-${tab}`}
              role="tab"
              href={buildHash({ section: "agentes", tab })}
              aria-selected={selected}
              aria-controls={`agentes-panel-${tab}`}
              tabIndex={selected ? 0 : -1}
              onKeyDown={(e) => handleKeyDown(e, index)}
              style={{
                padding: "10px 14px",
                borderRadius: "var(--bond-radius)",
                touchAction: "manipulation",
                transition:
                  "color var(--bond-duration-micro) var(--bond-ease-tactical), border-color var(--bond-duration-micro) var(--bond-ease-tactical), background-color var(--bond-duration-micro) var(--bond-ease-tactical)",
              }}
            >
              {TABS[tab].label}
            </a>
          );
        })}
      </div>

      <div
        id={`agentes-panel-${active}`}
        role="tabpanel"
        aria-label={TABS[active].label}
        aria-labelledby={`agentes-tab-${active}`}
        style={{ minWidth: 0 }}
      >
        <Component />
      </div>
    </section>
  );
}

export default AgentesScreen;
