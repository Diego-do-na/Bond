/**
 * Tooltip & Popover — Straight-edged floating helpers (radius 0).
 *
 * `Tooltip`:
 * - Appears on hover and keyboard focus (`role="tooltip"`, `aria-describedby`).
 * - Dismisses on Escape.
 * - Props: `content`, `placement?: "top" | "bottom" | "left" | "right"`, `children`.
 *
 * `Popover`:
 * - Click-toggled floating panel (`role="dialog"`, `aria-expanded`, `aria-haspopup="dialog"`).
 * - Dismisses on outside click or Escape.
 * - Props: `trigger`, `align?: "start" | "end"`, `ariaLabel?`, `open?`, `onOpenChange?`, `children`.
 *
 * Example:
 * ```tsx
 * <Tooltip content="Cifra verificada contra el estado de cuenta">
 *   <button type="button">[9 mov.]</button>
 * </Tooltip>
 * <Popover trigger={<Button variant="ghost" size="sm">Detalles</Button>}>
 *   <p>Desglose de movimientos…</p>
 * </Popover>
 * ```
 */
import {
  cloneElement,
  isValidElement,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type ReactElement,
  type ReactNode,
} from "react";
import { Button } from "./Button";
import styles from "./Tooltip.module.css";

export type TooltipPlacement = "top" | "bottom" | "left" | "right";

export interface TooltipProps {
  content: ReactNode;
  placement?: TooltipPlacement;
  children: ReactNode;
  className?: string;
}

export function Tooltip({
  content,
  placement = "top",
  children,
  className,
}: TooltipProps) {
  const [visible, setVisible] = useState(false);
  const tipId = useId();

  const handleKeyDown = (event: KeyboardEvent<HTMLSpanElement>) => {
    if (event.key === "Escape") {
      setVisible(false);
    }
  };

  return (
    <span
      className={`${styles.wrap} ${className ?? ""}`}
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
      onFocus={() => setVisible(true)}
      onBlur={() => setVisible(false)}
      onKeyDown={handleKeyDown}
      aria-describedby={visible ? tipId : undefined}
    >
      {children}
      {visible && (
        <span
          id={tipId}
          role="tooltip"
          className={`${styles.tooltip} ${styles[placement]}`}
        >
          {content}
        </span>
      )}
    </span>
  );
}

export type PopoverAlign = "start" | "end";

export interface PopoverProps {
  trigger: ReactNode;
  align?: PopoverAlign;
  ariaLabel?: string;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  children: ReactNode;
  className?: string;
}

export function Popover({
  trigger,
  align = "start",
  ariaLabel = "Información adicional",
  open: controlledOpen,
  onOpenChange,
  children,
  className,
}: PopoverProps) {
  const [internalOpen, setInternalOpen] = useState(false);
  const open = controlledOpen !== undefined ? controlledOpen : internalOpen;
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const panelId = useId();

  const setOpen = (next: boolean) => {
    if (controlledOpen === undefined) {
      setInternalOpen(next);
    }
    onOpenChange?.(next);
  };

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const isButtonTrigger =
    isValidElement(trigger) &&
    (trigger.type === "button" || trigger.type === Button);

  const renderedTrigger = isButtonTrigger
    ? cloneElement(
        trigger as ReactElement<{
          onClick?: (e: ReactMouseEvent<HTMLButtonElement>) => void;
          "aria-haspopup"?: "dialog";
          "aria-expanded"?: boolean;
          "aria-controls"?: string;
        }>,
        {
          "aria-haspopup": "dialog",
          "aria-expanded": open,
          "aria-controls": open ? panelId : undefined,
          onClick: (event: ReactMouseEvent<HTMLButtonElement>) => {
            const orig = (
              trigger.props as {
                onClick?: (e: ReactMouseEvent<HTMLButtonElement>) => void;
              }
            ).onClick;
            orig?.(event);
            setOpen(!open);
          },
        }
      )
    : (
        <button
          type="button"
          className={styles.trigger}
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-controls={open ? panelId : undefined}
          onClick={() => setOpen(!open)}
        >
          {trigger}
        </button>
      );

  return (
    <div ref={wrapRef} className={`${styles.wrap} ${className ?? ""}`}>
      {renderedTrigger}
      {open && (
        <div
          id={panelId}
          role="dialog"
          aria-label={ariaLabel}
          className={`${styles.popover} ${align === "end" ? styles.alignEnd : styles.alignStart}`}
        >
          {children}
        </div>
      )}
    </div>
  );
}
