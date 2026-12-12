/**
 * AppGalleryCard — Card for a user's mini-app in the Apps gallery.
 *
 * Shows a live scaled thumbnail (published URL iframe or scaled `SpecPreview`
 * for drafts), published/draft status badge, version, honest SaaS savings note,
 * and actions: Abrir, Editar, and Publicar (for drafts).
 */

import { useMemo } from "react";
import { isMock } from "../../api/v2";
import type { AppCard, AppTemplate } from "../../api/v2/types";
import { SpecPreview } from "../../components/SpecPreview";
import { Badge, Button, Card, Money } from "../../components/ui";
import { APP_FAMILY_LABELS, buildSpecForPreview, formatShortDate } from "./appMeta";
import styles from "./AppsScreen.module.css";

export interface AppGalleryCardProps {
  app: AppCard;
  template?: AppTemplate;
  publishing?: boolean;
  onOpen: (app: AppCard) => void;
  onEdit: (app: AppCard) => void;
  onPublish: (app: AppCard) => void;
}

export function AppGalleryCard({
  app,
  template,
  publishing = false,
  onOpen,
  onEdit,
  onPublish,
}: AppGalleryCardProps) {
  const isPublished = Boolean(app.url);
  const spec = useMemo(() => buildSpecForPreview(app, template), [app, template]);

  return (
    <Card
      as="article"
      surface="glass"
      padding="none"
      className={styles.appCard}
      data-testid={`app-card-${app.id}`}
    >
      <div className={styles.thumbFrame}>
        <div className={styles.thumbBar}>
          <span className={styles.thumbUrl} translate="no" title={app.url ?? "Borrador local"}>
            {app.url ? app.url.replace(/^https?:\/\//, "") : `borrador · ${app.family}`}
          </span>
          <span className={styles.thumbVersion}>v{app.version}</span>
        </div>

        <div className={styles.thumbViewport}>
          {isPublished && app.url && !isMock ? (
            <iframe
              src={app.url}
              title={`Vista previa de ${app.name}`}
              className={styles.thumbIframe}
              sandbox="allow-scripts allow-same-origin allow-forms"
              loading="lazy"
              tabIndex={-1}
            />
          ) : (
            <div className={styles.thumbSpecScale} aria-label={`Estructura de ${app.name}`}>
              <SpecPreview spec={spec} />
            </div>
          )}
        </div>
      </div>

      <div className={styles.appBody}>
        <div className={styles.appHeaderRow}>
          <div className={styles.appTitleGroup}>
            <h4 className={styles.appName}>{app.name}</h4>
            <span className={styles.appFamily}>
              {APP_FAMILY_LABELS[app.family] ?? app.family} · {formatShortDate(app.updated_at)}
            </span>
          </div>
          <Badge tone={isPublished ? "savings" : "attention"} dot>
            {isPublished ? "Publicada" : "Borrador"}
          </Badge>
        </div>

        <p className={styles.appDescription}>{app.description}</p>

        {app.saas_replaced && app.saas_annual && (
          <div className={styles.savingsStrip}>
            <span className={styles.savingsLabel}>Reemplaza a {app.saas_replaced}</span>
            <span className={styles.savingsNumbers}>
              <span className={styles.saasOld}>
                <Money amount={app.saas_annual} size="sm" />/año
              </span>
              <span aria-hidden="true">→</span>
              <Money amount="0.00" tone="savings" size="sm" />
            </span>
          </div>
        )}

        <div className={styles.appActions}>
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => onOpen(app)}
          >
            Abrir
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => onEdit(app)}
          >
            Editar
          </Button>
          {!isPublished && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              loading={publishing}
              loadingLabel="Publicando…"
              onClick={() => onPublish(app)}
            >
              Publicar
            </Button>
          )}
        </div>
      </div>
    </Card>
  );
}
