/**
 * UpcomingSection — UpcomingCalendar of recurring charges + projected balance
 * LineChart with the lowest-margin day explicitly marked, plus 3-level Explain.
 */
import { useMemo, useState } from "react";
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

  return (
    <Card
      surface="glass"
      title="Próximos cargos y saldo proyectado"
      subtitle="Cargos recurrentes estimados a 30 días y día con menor colchón."
    >
      <div className={styles.upcomingLayout}>
        <div className={styles.calendarColumn}>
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
            <div className={styles.lowestMarginBox} data-testid="lowest-margin-day">
              <div className={styles.lowestMarginMeta}>
                <span className={styles.lowestMarginLabel}>Día de menor margen</span>
                <span className={styles.lowestMarginDate}>
                  {formatShortDate(lowestMargin.date)}
                </span>
              </div>
              <Money amount={lowestMargin.balance} size="lg" tone="attention" />
            </div>
          )}

          <LineChart
            points={balancePoints}
            height={220}
            title="Saldo proyectado a 30 días"
            emptyText="Sin suficientes datos para proyectar tu saldo."
          />

          <Explain explain={upcoming.explain} compact />
        </div>
      </div>
    </Card>
  );
}
