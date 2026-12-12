/**
 * CategoriesSection — Expense Donut + interactive category list with inline
 * category correction (`PATCH /v2/transactions/{id}/category`) and
 * "Aplicar a este comercio" option.
 */
import { useRef, useState } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import {
  CATEGORIES,
  type Category,
  type CategoryAmount,
  type Transaction,
} from "../../api/v2";
import { Donut } from "../../components/charts";
import { TraceLink } from "../../components/Explain";
import { Button, Card, Money } from "../../components/ui";
import {
  categoryColorAt,
  categoryTxRefs,
  formatPercent,
  formatShortDate,
} from "./dineroHelpers";
import styles from "./DineroScreen.module.css";

export interface CategoriesSectionProps {
  categories: readonly CategoryAmount[];
  periodTransactions: readonly Transaction[];
  allTransactions: readonly Transaction[];
  onCorrectCategory: (
    tx: Transaction,
    newCategory: Category,
    applyToMerchant: boolean
  ) => Promise<void>;
}

export function CategoriesSection({
  categories,
  periodTransactions,
  allTransactions,
  onCorrectCategory,
}: CategoriesSectionProps) {
  const [editingCategory, setEditingCategory] = useState<Category | null>(null);
  const [selectedTxId, setSelectedTxId] = useState<string>("");
  const [targetCategory, setTargetCategory] = useState<Category>("Comida");
  const [applyToMerchant, setApplyToMerchant] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const sectionRef = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      const root = sectionRef.current;
      if (!root || categories.length === 0 || typeof window === "undefined" || typeof window.matchMedia !== "function") {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const rows = root.querySelectorAll("[data-category-row]");
        if (rows.length > 0) {
          gsap.from(rows, {
            opacity: 0,
            y: 10,
            duration: 0.36,
            stagger: 0.045,
            ease: "power3.out",
            clearProps: "transform,opacity",
          });
        }
      });
      return () => mm.revert();
    },
    { scope: sectionRef, dependencies: [categories.length] }
  );

  const slices = categories.map((cat, idx) => ({
    label: cat.category,
    value: Number(cat.amount),
    color: categoryColorAt(idx),
  }));

  const openEditor = (category: Category) => {
    if (editingCategory === category) {
      setEditingCategory(null);
      setError(null);
      return;
    }
    const matching = periodTransactions.filter(
      (tx) => tx.category === category && Number(tx.amount) > 0
    );
    const fallback =
      matching.length > 0
        ? matching
        : allTransactions.filter((tx) => tx.category === category && Number(tx.amount) > 0);

    setEditingCategory(category);
    setSelectedTxId(fallback[0]?.id ?? "");
    const nextCat = CATEGORIES.find((c) => c !== category && c !== "Ingresos") ?? "Otros";
    setTargetCategory(nextCat);
    setApplyToMerchant(true);
    setError(null);
  };

  const handleSave = async (tx: Transaction) => {
    if (targetCategory === tx.category) {
      setError("Elige una categoría distinta a la actual.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await onCorrectCategory(tx, targetCategory, applyToMerchant);
      setEditingCategory(null);
    } catch (err) {
      setError(
        err instanceof Error && err.message
          ? err.message
          : "No pudimos guardar la corrección."
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div ref={sectionRef}>
      <Card
        className={styles.panelCard}
        surface="glass"
        title="Gastos por categoría"
        subtitle="Corrige cualquier categoría para que Bond aprenda tus comercios."
      >
      {categories.length === 0 ? (
        <p className={styles.emptyNote}>No hay gastos categorizados en este periodo.</p>
      ) : (
        <div className={styles.categoriesLayout}>
          <div className={styles.donutWrap}>
            <Donut
              slices={slices}
              size={188}
              title="Distribución de gastos por categoría"
              centerLabel="Gastos"
            />
          </div>

          <ul className={styles.categoryList} aria-label="Lista de categorías">
            {categories.map((cat, idx) => {
              const refs = categoryTxRefs(periodTransactions, cat.category);
              const isEditing = editingCategory === cat.category;
              const categoryTxs = periodTransactions.filter(
                (tx) => tx.category === cat.category && Number(tx.amount) > 0
              );
              const editableTxs =
                categoryTxs.length > 0
                  ? categoryTxs
                  : allTransactions.filter(
                      (tx) => tx.category === cat.category && Number(tx.amount) > 0
                    );
              const activeTx =
                editableTxs.find((t) => t.id === selectedTxId) ?? editableTxs[0] ?? null;
              const similarCount = activeTx
                ? allTransactions.filter(
                    (t) =>
                      t.id !== activeTx.id &&
                      (t.merchant ?? t.description) ===
                        (activeTx.merchant ?? activeTx.description)
                  ).length
                : 0;

              return (
                <li key={cat.category} className={styles.categoryItem} data-category-row>
                  <div className={styles.categoryRow}>
                    <div className={styles.categoryNameCell}>
                      <i
                        className={styles.swatch}
                        style={{ background: categoryColorAt(idx) }}
                        aria-hidden="true"
                      />
                      <span className={styles.categoryName}>{cat.category}</span>
                      <span className={styles.categoryMeta}>
                        {formatPercent(cat.share)} · {cat.tx_count} mov.
                      </span>
                    </div>

                    {cat.delta_pct !== null ? (
                      <span
                        className={`${styles.categoryDelta} ${
                          cat.delta_pct > 0.01
                            ? styles.deltaUp
                            : cat.delta_pct < -0.01
                              ? styles.deltaDown
                              : styles.deltaFlat
                        }`}
                      >
                        {formatPercent(cat.delta_pct / 100, true)}
                      </span>
                    ) : (
                      <span className={`${styles.categoryDelta} ${styles.deltaFlat}`}>—</span>
                    )}

                    <div className={styles.categoryAmountCell}>
                      <TraceLink
                        txRefs={refs}
                        transactions={allTransactions}
                        align="end"
                        title={`Movimientos de ${cat.category}`}
                      >
                        <Money amount={cat.amount} size="sm" />
                      </TraceLink>
                    </div>

                    <Button
                      variant={isEditing ? "secondary" : "ghost"}
                      size="sm"
                      onClick={() => openEditor(cat.category)}
                      aria-expanded={isEditing}
                      aria-label={`Corregir categoría ${cat.category}`}
                    >
                      {isEditing ? "Cerrar" : "Corregir"}
                    </Button>
                  </div>

                  {isEditing && (
                    <div
                      className={styles.inlineEditor}
                      data-testid={`category-editor-${cat.category}`}
                    >
                      {activeTx ? (
                        <>
                          <div className={styles.editorGrid}>
                            <label className={styles.fieldGroup}>
                              <span className={styles.fieldLabel}>Movimiento</span>
                              <select
                                name="transaction_id"
                                className={styles.select}
                                aria-label="Movimiento a corregir"
                                value={activeTx.id}
                                onChange={(e) => setSelectedTxId(e.target.value)}
                              >
                                {editableTxs.map((tx) => (
                                  <option key={tx.id} value={tx.id}>
                                    {tx.merchant ?? tx.description} · {formatShortDate(tx.date)} · $
                                    {Number(tx.amount).toLocaleString("en-US", {
                                      minimumFractionDigits: 2,
                                      maximumFractionDigits: 2,
                                    })}
                                  </option>
                                ))}
                              </select>
                            </label>

                            <label className={styles.fieldGroup}>
                              <span className={styles.fieldLabel}>Nueva categoría</span>
                              <select
                                name="category"
                                className={styles.select}
                                aria-label="Nueva categoría"
                                value={targetCategory}
                                onChange={(e) => setTargetCategory(e.target.value as Category)}
                              >
                                {CATEGORIES.map((option) => (
                                  <option key={option} value={option}>
                                    {option}
                                  </option>
                                ))}
                              </select>
                            </label>
                          </div>

                          {error && (
                            <p className={styles.editorError} role="alert">
                              {error}
                            </p>
                          )}

                          <div className={styles.editorFooter}>
                            <label className={styles.checkboxLabel}>
                              <input
                                type="checkbox"
                                name="apply_to_merchant"
                                className={styles.checkbox}
                                checked={applyToMerchant}
                                onChange={(e) => setApplyToMerchant(e.target.checked)}
                              />
                              <span>
                                Aplicar a este comercio (
                                {activeTx.merchant ?? activeTx.description}
                                {similarCount > 0 ? ` · +${similarCount} similares` : ""})
                              </span>
                            </label>

                            <div className={styles.editorActions}>
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => {
                                  setEditingCategory(null);
                                  setError(null);
                                }}
                                disabled={saving}
                              >
                                Cancelar
                              </Button>
                              <Button
                                variant="primary"
                                size="sm"
                                loading={saving}
                                loadingLabel="Guardando…"
                                onClick={() => void handleSave(activeTx)}
                              >
                                Guardar cambio
                              </Button>
                            </div>
                          </div>
                        </>
                      ) : (
                        <p className={styles.emptyNote}>
                          No encontramos movimientos individuales para corregir en esta categoría.
                        </p>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
      </Card>
    </div>
  );
}
