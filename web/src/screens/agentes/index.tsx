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
      style={{ display: "flex", flexDirection: "column", gap: "var(--bond-space-12)" }}
    >
      <header
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "baseline",
          justifyContent: "space-between",
          gap: "var(--bond-space-8)",
        }}
      >
        <h2
          id="agentes-title"
          style={{ fontSize: "var(--bond-text-xl)", fontWeight: 600, letterSpacing: "-0.01em" }}
        >
          Agentes
        </h2>
        <p style={{ fontSize: "var(--bond-text-sm)", color: "var(--bond-text-muted)" }}>
          Tu equipo local con presupuesto controlado, permisos claros y bitácora trazable.
        </p>
      </header>

      <div role="tablist" aria-label="Pestañas de Agentes" className="bond-tabs">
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
      >
        <Component />
      </div>
    </section>
  );
}

export default AgentesScreen;
