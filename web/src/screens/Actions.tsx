/**
 * Actions screen: review proposed actions, complete required email details,
 * and confirm sending or opening a generated mini-app.
 */
import type { StoreApi, UseBoundStore } from "zustand";
import type { Action } from "../api";
import { ActionCard } from "../components/ActionCard";
import { Card, StepIndicator } from "../components/ui";
import { useRunStore, type RunStore } from "../store/run";
import styles from "./Actions.module.css";

export interface ActionsProps {
  store?: UseBoundStore<StoreApi<RunStore>>;
}

export function Actions({ store = useRunStore }: ActionsProps) {
  const step = store((state) => state.step);
  const actions = store((state) => state.actions);
  const report = store((state) => state.report);
  const confirmAction = store((state) => state.confirmAction);
  const proposeApp = store((state) => state.proposeApp);
  const sentCount = actions.filter((action) => action.status === "sent").length;
  const merchants = new Map(
    (report?.leaks ?? []).map((leak) => [leak.id, leak.merchant])
  );

  const handleConfirm = async (
    actionId: string,
    payload?: Record<string, unknown>
  ): Promise<Action> => {
    const updated = await confirmAction(actionId, payload);
    if (updated) return updated;
    const errors = store.getState().errors;
    const latestError = errors[errors.length - 1];
    throw new Error(latestError?.message ?? "No se pudo enviar la acción.");
  };

  const handleOpenMiniApp = async (action: Action) => {
    const spec = await proposeApp(action.leak_id);
    if (!spec) {
      const errors = store.getState().errors;
      const latestError = errors[errors.length - 1];
      throw new Error(latestError?.message ?? "No se pudo preparar la mini-app.");
    }
  };

  return (
    <main className={styles.screen}>
      <StepIndicator currentStep={step} onStepClick={() => undefined} />

      <header className={styles.header}>
        <div>
          <p className={styles.eyebrow}>Decisiones del coordinador</p>
          <h1>Acciones</h1>
          <p className={styles.description}>
            Revisa cada propuesta y confirma las que quieras ejecutar.
          </p>
        </div>
      </header>

      <section className={styles.summary} aria-label="Resumen de acciones">
        <Card padding="sm">
          <span className={styles.summaryValue}>{actions.length}</span>
          <span className={styles.summaryLabel}>acciones</span>
        </Card>
        <Card padding="sm" tone="savings">
          <span className={styles.summaryValue}>{sentCount}</span>
          <span className={styles.summaryLabel}>enviadas</span>
        </Card>
      </section>

      {actions.length ? (
        <section className={styles.actionList} aria-label="Acciones propuestas">
          {actions.map((action) => (
            <ActionCard
              key={action.id}
              action={action}
              merchant={merchants.get(action.leak_id) ?? "Servicio"}
              onConfirm={handleConfirm}
              onOpenMiniApp={handleOpenMiniApp}
            />
          ))}
        </section>
      ) : (
        <Card>
          <p className={styles.empty}>
            No hay acciones disponibles todavía.
          </p>
        </Card>
      )}
    </main>
  );
}

export default Actions;
