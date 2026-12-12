/**
 * InsightsSection — Anomalies and Habit (changepoint) cards, each with
 * TraceLink backing movements and 3-level Explain.
 */
import { useRef } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type { Anomaly, Habit, Transaction } from "../../api/v2";
import { Explain, TraceLink } from "../../components/Explain";
import { Badge, Card, Money } from "../../components/ui";
import { formatMonthLabel, formatShortDate, habitTxRefs } from "./dineroHelpers";
import styles from "./DineroScreen.module.css";

export interface InsightsSectionProps {
  anomalies: readonly Anomaly[];
  habits: readonly Habit[];
  allTransactions: readonly Transaction[];
}

export function InsightsSection({
  anomalies,
  habits,
  allTransactions,
}: InsightsSectionProps) {
  const sectionRef = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      const root = sectionRef.current;
      if (
        !root ||
        (anomalies.length === 0 && habits.length === 0) ||
        typeof window === "undefined" ||
        typeof window.matchMedia !== "function"
      ) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const cards = root.querySelectorAll("[data-insight-card]");
        if (cards.length > 0) {
          gsap.from(cards, {
            opacity: 0,
            y: 12,
            duration: 0.38,
            stagger: 0.045,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }
      });
      return () => mm.revert();
    },
    { scope: sectionRef, dependencies: [anomalies.length, habits.length] }
  );

  return (
    <div ref={sectionRef} className={styles.twoColEqual}>
      <Card
        className={styles.panelCard}
        surface="glass"
        title="Anomalías detectadas"
        subtitle="Cargos fuera de tu rango habitual por comercio."
      >
        {anomalies.length === 0 ? (
          <p className={styles.emptyNote}>
            Sin cargos fuera de lo normal en este periodo.
          </p>
        ) : (
          <div className={styles.insightList}>
            {anomalies.map((anomaly) => (
              <article
                key={anomaly.id}
                className={`${styles.insightCard} ${styles.insightCardDanger}`}
                data-insight-card
              >
                <div className={styles.insightTop}>
                  <div className={styles.insightTitleGroup}>
                    <h4 className={styles.insightTitle}>{anomaly.merchant}</h4>
                    <span className={styles.insightSub}>
                      {formatShortDate(anomaly.date)} · {anomaly.id}
                    </span>
                  </div>
                  <div className={styles.insightBadges}>
                    <Badge tone="neutral" size="sm">
                      {anomaly.category}
                    </Badge>
                    <Badge tone="danger" size="sm">
                      z = {anomaly.z.toFixed(1)}
                    </Badge>
                  </div>
                </div>

                <div className={styles.insightFigures}>
                  <span className={styles.figurePair}>
                    <span>Cobrado:</span>
                    <TraceLink
                      txRefs={[anomaly.tx_id]}
                      transactions={allTransactions}
                      title={`Cargo anómalo en ${anomaly.merchant}`}
                    >
                      <Money amount={anomaly.amount} size="sm" tone="danger" />
                    </TraceLink>
                  </span>
                  <span className={styles.figurePair}>
                    <span>Esperado:</span>
                    <Money amount={anomaly.expected} size="sm" tone="muted" />
                  </span>
                </div>

                <Explain explain={anomaly.explain} compact />
              </article>
            ))}
          </div>
        )}
      </Card>

      <Card
        className={styles.panelCard}
        surface="glass"
        title="Cambios de hábito"
        subtitle="Categorías donde tu gasto mensual cambió de nivel."
      >
        {habits.length === 0 ? (
          <p className={styles.emptyNote}>
            Tus hábitos de gasto por categoría se mantienen estables.
          </p>
        ) : (
          <div className={styles.insightList}>
            {habits.map((habit) => {
              const refs = habitTxRefs(
                allTransactions,
                habit.category,
                habit.changed_at
              );
              const isUp = habit.direction === "up";
              return (
                <article
                  key={`${habit.category}-${habit.changed_at}`}
                  className={`${styles.insightCard} ${
                    isUp ? styles.insightCardAttention : styles.insightCardSavings
                  }`}
                  data-insight-card
                >
                  <div className={styles.insightTop}>
                    <div className={styles.insightTitleGroup}>
                      <h4 className={styles.insightTitle}>{habit.category}</h4>
                      <span className={styles.insightSub}>
                        Cambio desde {formatMonthLabel(habit.changed_at)}
                      </span>
                    </div>
                    <div className={styles.insightBadges}>
                      <Badge tone={isUp ? "attention" : "savings"} size="sm">
                        {isUp ? "Subió" : "Bajó"}
                      </Badge>
                    </div>
                  </div>

                  <div className={styles.insightFigures}>
                    <span className={styles.figurePair}>
                      <span>Antes:</span>
                      <Money amount={habit.before_monthly} size="sm" tone="muted" />
                      <span>/mes</span>
                    </span>
                    <span className={styles.figurePair}>
                      <span>Ahora:</span>
                      <TraceLink
                        txRefs={refs}
                        transactions={allTransactions}
                        title={`Movimientos de ${habit.category} desde ${formatMonthLabel(habit.changed_at)}`}
                      >
                        <Money
                          amount={habit.after_monthly}
                          size="sm"
                          tone={isUp ? "attention" : "savings"}
                        />
                      </TraceLink>
                      <span>/mes</span>
                    </span>
                  </div>

                  <Explain explain={habit.explain} compact />
                </article>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
