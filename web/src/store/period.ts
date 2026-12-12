/**
 * Global period (Mes / Trimestre / Año) shared by every screen.
 * The store anchors on a month ("YYYY-MM") so switching kind keeps the same moment in time.
 */
import { create } from "zustand";
import type { Period, PeriodKind } from "../api/v2/types";

const STEP_MONTHS: Record<PeriodKind, number> = { month: 1, quarter: 3, year: 12 };

export interface PeriodState {
  kind: PeriodKind;
  /** Anchor month, `YYYY-MM`. */
  anchor: string;
  setKind(kind: PeriodKind): void;
  shift(delta: number): void;
  setPeriod(period: Period): void;
  reset(now?: Date): void;
}

function monthOf(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}

function addMonths(anchor: string, delta: number): string {
  const [y, m] = anchor.split("-").map(Number);
  const index = y * 12 + (m - 1) + delta;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
}

export function toPeriod(kind: PeriodKind, anchor: string): Period {
  const [y, m] = anchor.split("-").map(Number);
  if (kind === "month") return { kind, ref: anchor };
  if (kind === "year") return { kind, ref: String(y) };
  return { kind, ref: `${y}-Q${Math.floor((m - 1) / 3) + 1}` };
}

const MONTHS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];

/** Short label: "Nov 2026", "T4 2026", "2026". */
export function shortPeriodLabel(period: Period): string {
  if (period.kind === "month") {
    const [y, m] = period.ref.split("-").map(Number);
    return `${MONTHS[m - 1]} ${y}`;
  }
  if (period.kind === "quarter") {
    const [y, q] = period.ref.split("-Q");
    return `T${q} ${y}`;
  }
  return period.ref;
}

export const usePeriodStore = create<PeriodState>((set, get) => ({
  kind: "quarter",
  anchor: monthOf(new Date()),
  setKind: (kind) => set({ kind }),
  shift: (delta) => set({ anchor: addMonths(get().anchor, delta * STEP_MONTHS[get().kind]) }),
  setPeriod: (period) => {
    if (period.kind === "month") set({ kind: "month", anchor: period.ref });
    else if (period.kind === "year") set({ kind: "year", anchor: `${period.ref}-01` });
    else {
      const [y, q] = period.ref.split("-Q").map(Number);
      set({ kind: "quarter", anchor: `${y}-${String((q - 1) * 3 + 1).padStart(2, "0")}` });
    }
  },
  reset: (now = new Date()) => set({ kind: "quarter", anchor: monthOf(now) }),
}));

/** The current global period as the API expects it. */
export function selectPeriod(state: Pick<PeriodState, "kind" | "anchor">): Period {
  return toPeriod(state.kind, state.anchor);
}

/** Hook: `{ kind, ref }` of the global period. */
export function usePeriod(): Period {
  const kind = usePeriodStore((s) => s.kind);
  const anchor = usePeriodStore((s) => s.anchor);
  return toPeriod(kind, anchor);
}
