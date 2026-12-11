import { Actions } from "./screens/Actions";
import { AgentsLive } from "./screens/AgentsLive";
import { MiniApp } from "./screens/MiniApp";
import Privacy from "./screens/Privacy";
import { Report } from "./screens/Report";
import { Summary } from "./screens/Summary";
import { Upload } from "./screens/Upload";
import { ErrorScreen } from "./components/ErrorScreen";
import { StepHeader } from "./components/StepHeader";
import { useRunStore, type RunStore } from "./store/run";
import type { StoreApi, UseBoundStore } from "zustand";

export interface AppProps {
  store?: UseBoundStore<StoreApi<RunStore>>;
}

const STEPS_WITH_SCREEN_INDICATOR = new Set(["privacy", "agents", "actions"]);

export default function App({ store = useRunStore }: AppProps) {
  const step = store((state) => state.step);
  const status = store((state) => state.status);
  const errors = store((state) => state.errors);
  const reset = store((state) => state.reset);

  let content;
  if (status === "error") {
    content = <ErrorScreen errors={errors} onRetry={reset} />;
  } else if (status === "uploading") {
    content = (
      <main
        role="status"
        aria-live="polite"
        style={{ margin: "0 auto", maxWidth: 720, padding: "48px 20px" }}
      >
        <h2>Preparando el análisis…</h2>
        <p>Estamos preparando tus estados de cuenta de forma segura.</p>
      </main>
    );
  } else {
    switch (step) {
      case "upload":
        content = <Upload useStore={store} />;
        break;
      case "privacy":
        content = <Privacy store={store} />;
        break;
      case "agents":
        content = <AgentsLive store={store} />;
        break;
      case "report":
        content = <Report useStore={store} />;
        break;
      case "actions":
        content = <Actions store={store} />;
        break;
      case "miniapp":
        content = <MiniApp useStore={store} />;
        break;
      case "summary":
        content = <Summary useStore={store} />;
        break;
    }
  }

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        background: "var(--color-bg, #f8fafc)",
      }}
    >
      <StepHeader
        step={step}
        showProgress={!STEPS_WITH_SCREEN_INDICATOR.has(step)}
      />
      <div style={{ flex: 1 }}>{content}</div>
      <footer
        style={{
          borderTop: "1px solid #e2e8f0",
          color: "#475569",
          fontSize: 14,
          lineHeight: 1.5,
          marginTop: 32,
          padding: "16px 20px",
          textAlign: "center",
        }}
      >
        Tus datos se tachan en tu compu antes de salir a internet.
      </footer>
    </div>
  );
}
