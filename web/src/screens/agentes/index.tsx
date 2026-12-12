/** Agentes: tabbed container. Each tab is a stub that another task replaces. */
import type { ComponentType } from "react";
import { AGENT_TABS, buildHash, useRoute, type AgentTab } from "../../router";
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
  return (
    <section aria-labelledby="agentes-title" data-screen="agentes">
      <h2 id="agentes-title">Agentes</h2>
      <div role="tablist" aria-label="Pestañas de Agentes" className="bond-tabs">
        {AGENT_TABS.map((tab) => (
          <a
            key={tab}
            role="tab"
            href={buildHash({ section: "agentes", tab })}
            aria-selected={tab === active}
          >
            {TABS[tab].label}
          </a>
        ))}
      </div>
      <div role="tabpanel" aria-label={TABS[active].label}>
        <Component />
      </div>
    </section>
  );
}

export default AgentesScreen;
