/**
 * TemplateCatalog — "Bond puede construir" catalog of all 6 app templates,
 * each paired with an honest SaaS vs local app comparison (SaaS replaced,
 * annual cost vs $0.00, what it covers, and what it honestly does NOT cover)
 * and a "Crear" action.
 */

import type { AppFamily, AppTemplate, Compare } from "../../api/v2/types";
import { Badge, Button, Card, Money } from "../../components/ui";
import { FALLBACK_COMPARES } from "./appMeta";
import styles from "./AppsScreen.module.css";

export interface TemplateCatalogProps {
  templates: AppTemplate[];
  compares: Partial<Record<AppFamily, Compare>>;
  creatingFamily: AppFamily | null;
  onCreate: (template: AppTemplate) => void;
}

export function TemplateCatalog({
  templates,
  compares,
  creatingFamily,
  onCreate,
}: TemplateCatalogProps) {
  return (
    <section
      className={styles.sectionBlock}
      aria-labelledby="apps-catalog-title"
      data-testid="apps-catalog"
    >
      <div className={styles.sectionHeader}>
        <div>
          <h3 id="apps-catalog-title" className={styles.sectionTitle}>
            Bond puede construir
          </h3>
          <p className={styles.sectionSubtitle}>
            Plantillas locales sin renta mensual. Te decimos con honestidad qué cubren y qué no.
          </p>
        </div>
        <span className={styles.sectionCount}>
          {templates.length} {templates.length === 1 ? "plantilla" : "plantillas"}
        </span>
      </div>

      <div className={styles.catalogGrid}>
        {templates.map((template) => {
          const compare = compares[template.family] ?? FALLBACK_COMPARES[template.family];
          const isCreating = creatingFamily === template.family;

          return (
            <Card
              key={template.family}
              as="article"
              surface="glass"
              padding="md"
              className={styles.templateCard}
              data-testid={`template-card-${template.family}`}
            >
              <div className={styles.templateTop}>
                <div className={styles.templateHeading}>
                  <h4 className={styles.templateName}>{template.name}</h4>
                  {template.uses_categories && (
                    <Badge tone="info" size="sm">
                      Usa tus categorías
                    </Badge>
                  )}
                </div>
                <p className={styles.templateDesc}>{template.description}</p>

                <ul className={styles.fieldChipRow} aria-label={`Campos de ${template.name}`}>
                  {template.fields_preview.map((field) => (
                    <li key={field} className={styles.fieldChip}>
                      {field}
                    </li>
                  ))}
                </ul>
              </div>

              <div className={styles.compareBox}>
                <div className={styles.compareHeader}>
                  <div className={styles.compareSaas}>
                    <span className={styles.compareEyebrow}>SaaS que reemplaza</span>
                    <strong className={styles.compareSaasName}>
                      {compare.saas}
                      {template.saas_examples.length > 1 && (
                        <span className={styles.compareExamples}>
                          {" "}
                          (ej. {template.saas_examples.join(", ")})
                        </span>
                      )}
                    </strong>
                  </div>
                  <div className={styles.comparePricing}>
                    <span className={styles.compareOldPrice}>
                      <Money amount={compare.saas_annual} size="sm" />
                      <span>/año</span>
                    </span>
                    <span className={styles.compareArrow} aria-hidden="true">
                      →
                    </span>
                    <span className={styles.compareNewPrice}>
                      <Money amount={compare.app_annual} tone="savings" size="sm" />
                      <span>/año</span>
                    </span>
                  </div>
                </div>

                <div className={styles.compareColumns}>
                  <div className={styles.compareCol}>
                    <h5 className={styles.compareColTitleCovers}>Cubre</h5>
                    <ul className={styles.compareList}>
                      {compare.covers.map((item) => (
                        <li key={item} className={styles.compareItem}>
                          <span className={styles.markCover} aria-hidden="true">
                            ✓
                          </span>
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className={styles.compareCol}>
                    <h5 className={styles.compareColTitleMissing}>No cubre</h5>
                    <ul className={styles.compareList}>
                      {compare.missing.map((item) => (
                        <li key={item} className={styles.compareItem}>
                          <span className={styles.markMissing} aria-hidden="true">
                            —
                          </span>
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>

              <div className={styles.templateFooter}>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  loading={isCreating}
                  loadingLabel="Creando…"
                  disabled={creatingFamily !== null && !isCreating}
                  onClick={() => onCreate(template)}
                >
                  Crear
                </Button>
              </div>
            </Card>
          );
        })}
      </div>
    </section>
  );
}
