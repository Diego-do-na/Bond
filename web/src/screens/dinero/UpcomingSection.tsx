/**
 * UpcomingSection — UpcomingCalendar of recurring charges + projected balance
 * LineChart with the lowest-margin day explicitly marked, plus 3-level Explain.
 */
import { useMemo, useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type { MoneyUpcoming, UpcomingCharge } from "../../api/v2";
import { LineChart, UpcomingCalendar, type CalendarCharge } from "../../components/charts";
import { Explain } from "../../components/Explain";
import { Badge, Button, Card, Money } from "../../components/ui";
import { navigate } from "../../router";
import { findLowestMarginPoint, formatMonthLabel, formatShortDate } from "./dineroHelpers";
import styles from "./DineroScreen.module.css";

export interface UpcomingSectionProps {
  upcoming: MoneyUpcoming;
}

export function UpcomingSection({ upcoming }: UpcomingSectionProps) {
  const chargesOnly = useMemo(
    () => upcoming.items.filter((item) => Number(item.amount) > 0),
    [upcoming.items]
  );

  const months = useMemo(() => {
    const unique = Array.from(new Set(chargesOnly.map((c) => c.date.slice(0, 7)))).sort();
    return unique;
  }, [chargesOnly]);

  const [monthIdx, setMonthIdx] = useState(0);
  const activeMonth = months[monthIdx] ?? months[0];

  const [selectedDate, setSelectedDate] = useState<string | null>(
    () => chargesOnly[0]?.date ?? null
  );

  const calendarCharges: CalendarCharge[] = useMemo(
    () =>
      chargesOnly.map((item) => ({
        date: item.date,
        merchant: item.merchant,
        amount: Number(item.amount),
        leak: item.leak_id !== null,
      })),
    [chargesOnly]
  );

  const selectedDayItems: UpcomingCharge[] = useMemo(() => {
    if (!selectedDate) return [];
    return upcoming.items.filter((item) => item.date === selectedDate);
  }, [upcoming.items, selectedDate]);

  const biggest = useMemo(
    () => chargesOnly.reduce<(typeof chargesOnly)[number] | null>((a, c) => (!a || Number(c.amount) > Number(a.amount) ? c : a), null),
    [chargesOnly]
  );
  const fmtMXN = (n: number) =>
    new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN", maximumFractionDigits: 0 }).format(n);

  const lowestMargin = useMemo(
    () => findLowestMarginPoint(upcoming.projected_balance),
    [upcoming.projected_balance]
  );

  const balancePoints = useMemo(
    () =>
      upcoming.projected_balance.map((pt) => {
        const isLowest = lowestMargin !== null && pt.date === lowestMargin.date;
        const label = `${pt.date.slice(8, 10)}/${pt.date.slice(5, 7)}${isLowest ? " ★" : ""}`;
        return {
          label,
          forecast: Number(pt.balance),
        };
      }),
    [upcoming.projected_balance, lowestMargin]
  );

  const sectionRef = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      const root = sectionRef.current;
      if (!root || typeof window === "undefined" || typeof window.matchMedia !== "function") return;
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const els = root.querySelectorAll("[data-upcoming-reveal]");
        if (els.length > 0) {
          gsap.from(els, {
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
    { scope: sectionRef, dependencies: [upcoming.items.length] }
  );

  return (
    <div ref={sectionRef}>
      <Card
        className={styles.panelCard}
        surface="glass"
        title="Próximos cargos y saldo proyectado"
        subtitle="Cargos recurrentes estimados a 30 días y día con menor colchón."
      >
        <div className={styles.upcomingLayout}>
          <div className={styles.calendarColumn} data-upcoming-reveal>
          {months.length > 1 && (
            <div className={styles.monthSwitch}>
              <span className={styles.fieldLabel}>Mes en calendario</span>
              <div className={styles.metricTabs} role="group" aria-label="Cambiar mes del calendario">
                {months.map((ym, idx) => (
                  <button
                    key={ym}
                    type="button"
                    className={styles.metricBtn}
                    aria-pressed={idx === monthIdx}
                    onClick={() => setMonthIdx(idx)}
                  >
                    {formatMonthLabel(ym)}
                  </button>
                ))}
              </div>
            </div>
          )}

          <UpcomingCalendar
            charges={calendarCharges}
            month={activeMonth}
            selectedDate={selectedDate}
            onSelectDay={(date) => setSelectedDate(date)}
            emptyText="No hay cargos recurrentes programados este mes."
          />

          {selectedDate && selectedDayItems.length > 0 && (
            <div className={styles.dayDetail} aria-live="polite">
              <span className={styles.dayDetailTitle}>
                Movimientos del {formatShortDate(selectedDate)}
              </span>
              <ul className={styles.dayChargeList}>
                {selectedDayItems.map((item, idx) => {
                  const isIncome = Number(item.amount) < 0;
                  return (
                    <li key={`${item.date}-${item.merchant}-${idx}`} className={styles.dayChargeRow}>
                      <div className={styles.dayChargeInfo}>
                        <span className={styles.merchantName}>{item.merchant}</span>
                        <Badge tone={isIncome ? "savings" : "neutral"} size="sm">
                          {item.category}
                        </Badge>
                        {item.leak_id && (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => navigate({ section: "fugas", id: item.leak_id })}
                          >
                            Ver fuga
                          </Button>
                        )}
                      </div>
                      <Money
                        amount={item.amount}
                        size="sm"
                        tone={item.leak_id ? "danger" : isIncome ? "savings" : "default"}
                      />
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </div>

        <div className={styles.balanceColumn}>
          {lowestMargin && (
            <div className={styles.lowestMarginBox} data-testid="lowest-margin-day" data-upcoming-reveal>
              <div className={styles.lowestMarginMeta}>
                <span className={styles.lowestMarginLabel}>Día de menor margen</span>
                <span className={styles.lowestMarginDate}>
                  {formatShortDate(lowestMargin.date)}
                </span>
              </div>
              <Money amount={lowestMargin.balance} size="lg" tone="attention" />
            </div>
          )}

          <div data-upcoming-reveal>
            <LineChart
              points={balancePoints}
              height={220}
              title="Saldo proyectado a 30 días"
              emptyText="Sin suficientes datos para proyectar tu saldo."
            />
          </div>

          <dl className={styles.upStats} data-upcoming-reveal>
            <div>
              <dt>Cargos en 30 días</dt>
              <dd>{chargesOnly.length}</dd>
            </div>
            <div>
              <dt>Total a pagar</dt>
              <dd>{fmtMXN(chargesOnly.reduce((t, c) => t + Number(c.amount), 0))}</dd>
            </div>
            <div data-tone="danger">
              <dt>Son fugas</dt>
              <dd>
                {chargesOnly.filter((c) => c.leak_id).length}
                <small> · {fmtMXN(chargesOnly.filter((c) => c.leak_id).reduce((t, c) => t + Number(c.amount), 0))}</small>
              </dd>
            </div>
            <div>
              <dt>Cargo más grande</dt>
              <dd>{biggest ? biggest.merchant : "—"}</dd>
            </div>
          </dl>

          <Explain explain={upcoming.explain} compact />
        </div>
      </div>
      </Card>
    </div>
  );
}
