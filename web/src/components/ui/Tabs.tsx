/**
 * Tabs — Straight-edged accessible tab strip (radius 0) with keyboard
 * navigation (ArrowLeft, ArrowRight, Home, End), optional per-tab counts,
 * and optional tabpanel rendering.
 *
 * Props:
 * - `items`: `TabItem[]` (`{ id, label, count?, disabled?, content? }`).
 * - `value`: active tab id (controlled).
 * - `defaultValue`: initial tab id (uncontrolled).
 * - `onChange`: `(id: string) => void`.
 * - `ariaLabel`: accessible name for the `tablist` (default `"Pestañas"`).
 *
 * Example:
 * ```tsx
 * <Tabs
 *   items={[
 *     { id: "proposed", label: "Por aprobar", count: 3, content: <p>…</p> },
 *     { id: "sent", label: "Enviadas", count: 2, content: <p>…</p> },
 *   ]}
 *   value={tab}
 *   onChange={setTab}
 * />
 * ```
 */
import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import styles from "./Tabs.module.css";

export interface TabItem {
  id: string;
  label: string;
  count?: number;
  disabled?: boolean;
  content?: ReactNode;
}

export interface TabsProps {
  items: readonly TabItem[];
  value?: string;
  defaultValue?: string;
  onChange?: (id: string) => void;
  ariaLabel?: string;
  className?: string;
}

export function Tabs({
  items,
  value,
  defaultValue,
  onChange,
  ariaLabel = "Pestañas",
  className,
}: TabsProps) {
  const baseId = useId();
  const [internalValue, setInternalValue] = useState(
    () => defaultValue ?? items.find((i) => !i.disabled)?.id ?? items[0]?.id ?? ""
  );
  const activeId = value !== undefined ? value : internalValue;
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const selectTab = (id: string) => {
    if (value === undefined) {
      setInternalValue(id);
    }
    onChange?.(id);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const enabled = items
      .map((item, idx) => ({ item, idx }))
      .filter(({ item }) => !item.disabled);
    if (enabled.length === 0) return;

    const currentPos = enabled.findIndex(({ idx }) => idx === index);
    let nextPos: number | null = null;

    if (event.key === "ArrowRight") {
      nextPos = (currentPos + 1) % enabled.length;
    } else if (event.key === "ArrowLeft") {
      nextPos = (currentPos - 1 + enabled.length) % enabled.length;
    } else if (event.key === "Home") {
      nextPos = 0;
    } else if (event.key === "End") {
      nextPos = enabled.length - 1;
    }

    if (nextPos !== null) {
      event.preventDefault();
      const target = enabled[nextPos].item;
      selectTab(target.id);
      tabRefs.current[target.id]?.focus();
    }
  };

  const activeItem = items.find((i) => i.id === activeId);
  const hasPanels = items.some((i) => i.content !== undefined);

  return (
    <div className={`${styles.root} ${className ?? ""}`}>
      <div className={styles.list} role="tablist" aria-label={ariaLabel}>
        {items.map((item, index) => {
          const selected = item.id === activeId;
          const tabId = `${baseId}-tab-${item.id}`;
          const panelId = `${baseId}-panel-${item.id}`;
          return (
            <button
              key={item.id}
              ref={(el) => {
                tabRefs.current[item.id] = el;
              }}
              id={tabId}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={hasPanels ? panelId : undefined}
              tabIndex={selected ? 0 : -1}
              disabled={item.disabled}
              className={styles.tab}
              onClick={() => selectTab(item.id)}
              onKeyDown={(e) => handleKeyDown(e, index)}
            >
              <span>{item.label}</span>
              {typeof item.count === "number" && (
                <span className={styles.count}>{item.count}</span>
              )}
            </button>
          );
        })}
      </div>

      {hasPanels && activeItem && (
        <div
          id={`${baseId}-panel-${activeItem.id}`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${activeItem.id}`}
          className={styles.panel}
        >
          {activeItem.content}
        </div>
      )}
    </div>
  );
}
