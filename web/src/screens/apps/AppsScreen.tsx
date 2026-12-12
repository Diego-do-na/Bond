/**
 * AppsScreen — User mini-apps gallery, "Bond puede construir" 6-template
 * catalog with honest SaaS comparisons, and `#/apps/:id` embedded app +
 * natural-language DiffPanel editor + version diff comparator.
 *
 * Implements all 5 required screen states:
 * - Loading (AgentPresence + Skeleton)
 * - Error with retry
 * - Useful empty gallery state (with immediate access to the 6 templates)
 * - Data (KPIs, Gallery, Catalog, Detail view)
 * - Success (Toast notifications + live state updates)
 */

import { useGSAP } from "@gsap/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { editApp as v1EditApp, publishApp as v1PublishApp } from "../../api/client";
import {
  api as defaultApi,
  BondApiError,
  isMock,
  type AppCard,
  type AppFamily,
  type AppTemplate,
  type AppVersion,
  type BondV2Client,
  type Compare,
  type SpecDiffText,
} from "../../api/v2";
import { AgentPresence } from "../../components/AgentPresence";
import {
  Button,
  EmptyState,
  ErrorState,
  Money,
  Skeleton,
  Toast,
  ToastStack,
  type ToastTone,
} from "../../components/ui";
import { navigate, useRoute } from "../../router";
import { AppDetailView } from "./AppDetailView";
import { AppGalleryCard } from "./AppGalleryCard";
import { FALLBACK_COMPARES, type ProposedEditDiff } from "./appMeta";
import { revealIn } from "./appsMotion";
import { TemplateCatalog } from "./TemplateCatalog";
import styles from "./AppsScreen.module.css";

export interface AppsScreenProps {
  /** Optional v2 API client override (defaults to `web/src/api/v2`). */
  v2?: BondV2Client;
  /** Optional publish hook override (defaults to v1 `publishApp` or mock URL in mock mode). */
  onPublishApp?: (app: AppCard) => Promise<{ url: string }>;
  /** Optional edit hook override (defaults to v1 `editApp` or local state update in mock mode). */
  onEditApp?: (
    app: AppCard,
    instruction: string
  ) => Promise<{ version: number; url?: string | null }>;
}

interface ActiveToast {
  id: number;
  title: string;
  description?: string;
  tone: ToastTone;
}

export function AppsScreen({
  v2 = defaultApi,
  onPublishApp,
  onEditApp,
}: AppsScreenProps) {
  const route = useRoute();
  const selectedAppId = route.section === "apps" ? route.id : null;

  const [apps, setApps] = useState<AppCard[]>([]);
  const [templates, setTemplates] = useState<AppTemplate[]>([]);
  const [compares, setCompares] = useState<Partial<Record<AppFamily, Compare>>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; code?: string } | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const [publishingId, setPublishingId] = useState<string | null>(null);
  const [creatingFamily, setCreatingFamily] = useState<AppFamily | null>(null);
  const [focusEditOnOpen, setFocusEditOnOpen] = useState(false);

  // Locally appended versions/diffs after applying natural-language edits (essential for mock mode)
  const [localVersionsByApp, setLocalVersionsByApp] = useState<Record<string, AppVersion[]>>({});
  const [localDiffsByApp, setLocalDiffsByApp] = useState<Record<string, SpecDiffText[]>>({});

  const [toasts, setToasts] = useState<ActiveToast[]>([]);
  const catalogRef = useRef<HTMLDivElement | null>(null);

  const galleryRef = useRef<HTMLElement | null>(null);
  const showingGallery = !loading && !error && !selectedAppId;

  // Entrance choreography each time the gallery view appears
  useGSAP(() => revealIn(galleryRef.current, "[data-reveal], article"), {
    scope: galleryRef,
    dependencies: [showingGallery],
    revertOnUpdate: true,
  });

  const pushToast = useCallback(
    (toast: { title: string; description?: string; tone?: ToastTone }) => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setToasts((prev) => [
        ...prev.slice(-2),
        {
          id,
          title: toast.title,
          description: toast.description,
          tone: toast.tone ?? "info",
        },
      ]);
    },
    []
  );

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // Load apps, templates, and honest comparisons via API v2
  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);

    Promise.all([v2.listApps(), v2.listAppTemplates()])
      .then(async ([appList, templateList]) => {
        if (!alive) return;
        setApps(appList.items);
        setTemplates(templateList.items);

        // Fetch honest comparisons for each template family; fall back gracefully on 404
        const compareEntries = await Promise.all(
          templateList.items.map(async (tpl) => {
            try {
              const cmp = await v2.compareApp(tpl.family);
              return [tpl.family, cmp] as const;
            } catch {
              return [tpl.family, FALLBACK_COMPARES[tpl.family]] as const;
            }
          })
        );
        if (!alive) return;
        const map: Partial<Record<AppFamily, Compare>> = {};
        for (const [family, cmp] of compareEntries) {
          map[family] = cmp;
        }
        setCompares(map);
        setLoading(false);
      })
      .catch((err) => {
        if (!alive) return;
        setError({
          message:
            err instanceof Error
              ? err.message
              : "No pudimos cargar tus apps y plantillas.",
          code: err instanceof BondApiError ? err.code : undefined,
        });
        setLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [v2, reloadNonce]);

  const templateByFamily = useMemo(() => {
    const map = new Map<AppFamily, AppTemplate>();
    for (const tpl of templates) map.set(tpl.family, tpl);
    return map;
  }, [templates]);

  const stats = useMemo(() => {
    const publishedCount = apps.filter((a) => Boolean(a.url)).length;
    const draftCount = apps.length - publishedCount;
    const annualSavings = apps.reduce(
      (sum, a) => sum + (a.saas_annual ? Number(a.saas_annual) : 0),
      0
    );
    return { publishedCount, draftCount, annualSavings };
  }, [apps]);

  const handleOpenApp = useCallback((app: AppCard) => {
    setFocusEditOnOpen(false);
    navigate({ section: "apps", id: app.id });
  }, []);

  const handleEditAppNav = useCallback((app: AppCard) => {
    setFocusEditOnOpen(true);
    navigate({ section: "apps", id: app.id });
  }, []);

  const handleBackToGallery = useCallback(() => {
    setFocusEditOnOpen(false);
    navigate({ section: "apps" });
  }, []);

  const handlePublish = useCallback(
    async (app: AppCard) => {
      if (publishingId) return;
      setPublishingId(app.id);
      try {
        let publishedUrl: string;
        if (onPublishApp) {
          const res = await onPublishApp(app);
          publishedUrl = res.url;
        } else if (isMock || v2 !== defaultApi) {
          publishedUrl = `http://localhost:8001/a/${encodeURIComponent(app.id)}`;
        } else {
          const res = await v1PublishApp(app.id);
          publishedUrl = res.url;
        }

        const nowIso = new Date().toISOString();
        setApps((prev) =>
          prev.map((item) =>
            item.id === app.id ? { ...item, url: publishedUrl, updated_at: nowIso } : item
          )
        );
        pushToast({
          tone: "savings",
          title: `${app.name} publicada`,
          description: `Disponible en ${publishedUrl}`,
        });
      } catch (err) {
        pushToast({
          tone: "danger",
          title: "No pudimos publicar la app",
          description: err instanceof Error ? err.message : "Intenta de nuevo en unos segundos.",
        });
      } finally {
        setPublishingId(null);
      }
    },
    [publishingId, onPublishApp, v2, pushToast]
  );

  const handleCreateFromTemplate = useCallback(
    async (template: AppTemplate) => {
      if (creatingFamily) return;
      setCreatingFamily(template.family);
      try {
        const created = await v2.appFromTemplate(template.family);
        setApps((prev) => [created, ...prev.filter((a) => a.id !== created.id)]);
        pushToast({
          tone: "savings",
          title: `${created.name} creada`,
          description: "Ya aparece en tu galería. Puedes abrirla, editarla o publicarla.",
        });
      } catch (err) {
        pushToast({
          tone: "danger",
          title: "No pudimos crear la app",
          description: err instanceof Error ? err.message : "Intenta de nuevo.",
        });
      } finally {
        setCreatingFamily(null);
      }
    },
    [creatingFamily, v2, pushToast]
  );

  const handleApplyEdit = useCallback(
    async (app: AppCard, proposal: ProposedEditDiff) => {
      let nextVersion = proposal.toVersion;
      let nextUrl = app.url;

      if (onEditApp) {
        const res = await onEditApp(app, proposal.instruction);
        nextVersion = res.version;
        if (res.url !== undefined) nextUrl = res.url;
      } else if (!isMock && v2 === defaultApi) {
        const res = await v1EditApp(app.id, proposal.instruction);
        nextVersion = res.spec.version;
        if (res.url) nextUrl = res.url;
      }

      const nowIso = new Date().toISOString();
      setApps((prev) =>
        prev.map((item) =>
          item.id === app.id
            ? { ...item, version: nextVersion, url: nextUrl, updated_at: nowIso }
            : item
        )
      );

      setLocalVersionsByApp((prev) => {
        const existing = prev[app.id] ?? [];
        const entry: AppVersion = {
          version: nextVersion,
          created_at: nowIso,
          summary: proposal.summary,
          author: "user",
        };
        return {
          ...prev,
          [app.id]: [...existing.filter((v) => v.version !== nextVersion), entry],
        };
      });

      setLocalDiffsByApp((prev) => {
        const existing = prev[app.id] ?? [];
        const diffEntry: SpecDiffText = {
          from: proposal.fromVersion,
          to: nextVersion,
          unified: proposal.unified,
        };
        return {
          ...prev,
          [app.id]: [
            ...existing.filter((d) => !(d.from === diffEntry.from && d.to === diffEntry.to)),
            diffEntry,
          ],
        };
      });

      pushToast({
        tone: "savings",
        title: `Versión ${nextVersion} aplicada`,
        description: proposal.summary,
      });
    },
    [onEditApp, v2, pushToast]
  );

  const handleDiscardEdit = useCallback(() => {
    pushToast({
      tone: "info",
      title: "Cambio descartado",
      description: "Tu app se mantiene sin modificaciones.",
    });
  }, [pushToast]);

  const handleCopyUrl = useCallback(
    (url: string) => {
      pushToast({
        tone: "info",
        title: "Enlace copiado",
        description: url,
      });
    },
    [pushToast]
  );

  const renderToasts = () =>
    toasts.length > 0 ? (
      <ToastStack>
        {toasts.map((toast) => (
          <Toast
            key={toast.id}
            tone={toast.tone}
            title={toast.title}
            description={toast.description}
            duration={4500}
            onClose={() => dismissToast(toast.id)}
          />
        ))}
      </ToastStack>
    ) : null;

  // State 1: Loading with AgentPresence
  if (loading) {
    return (
      <section className={styles.screen} aria-labelledby="apps-title" data-screen="apps">
        <header className={styles.header}>
          <div className={styles.titleGroup}>
            <h2 id="apps-title" className={styles.title}>
              Apps
            </h2>
            <p className={styles.subtitle}>
              Mini-apps locales que reemplazan software de renta mensual.
            </p>
          </div>
        </header>

        <div className={styles.loadingWrap}>
          <div className={styles.loadingBanner}>
            <AgentPresence
              state="working"
              label="Constructor"
              detail="Cargando tus apps y plantillas disponibles…"
              size={28}
            />
          </div>
          <div className={styles.kpiGrid}>
            <Skeleton variant="block" height={86} />
            <Skeleton variant="block" height={86} />
            <Skeleton variant="block" height={86} />
          </div>
          <div className={styles.galleryGrid}>
            <Skeleton variant="block" height={280} />
            <Skeleton variant="block" height={280} />
            <Skeleton variant="block" height={280} />
          </div>
        </div>
      </section>
    );
  }

  // State 2: Error with retry
  if (error) {
    return (
      <section className={styles.screen} aria-labelledby="apps-title" data-screen="apps">
        <header className={styles.header}>
          <div className={styles.titleGroup}>
            <h2 id="apps-title" className={styles.title}>
              Apps
            </h2>
            <p className={styles.subtitle}>
              Mini-apps locales que reemplazan software de renta mensual.
            </p>
          </div>
        </header>

        <ErrorState
          title="No pudimos cargar tus apps"
          message={error.message}
          code={error.code}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      </section>
    );
  }

  // Detail route: #/apps/:id
  if (selectedAppId) {
    const selectedApp = apps.find((a) => a.id === selectedAppId);
    if (!selectedApp) {
      return (
        <section className={styles.screen} aria-labelledby="apps-title" data-screen="apps">
          <header className={styles.header}>
            <Button type="button" variant="ghost" size="sm" onClick={handleBackToGallery}>
              ← Todas las apps
            </Button>
          </header>
          <ErrorState
            title="No encontramos esa app"
            message={`La app "${selectedAppId}" no existe en tu espacio de trabajo.`}
            code="not_found"
            retryLabel="Volver a la galería"
            onRetry={handleBackToGallery}
          />
          {renderToasts()}
        </section>
      );
    }

    return (
      <>
        <AppDetailView
          app={selectedApp}
          template={templateByFamily.get(selectedApp.family)}
          compare={compares[selectedApp.family]}
          v2={v2}
          autoFocusEdit={focusEditOnOpen}
          publishing={publishingId === selectedApp.id}
          localVersions={localVersionsByApp[selectedApp.id]}
          localDiffs={localDiffsByApp[selectedApp.id]}
          onBack={handleBackToGallery}
          onPublish={(a) => void handlePublish(a)}
          onApplyEdit={handleApplyEdit}
          onDiscardEdit={handleDiscardEdit}
          onCopyUrl={handleCopyUrl}
        />
        {renderToasts()}
      </>
    );
  }

  // Main Gallery + Catalog view (#/apps)
  return (
    <section
      ref={galleryRef}
      className={styles.screen}
      aria-labelledby="apps-title"
      data-screen="apps"
    >
      <header className={styles.header}>
        <div className={styles.titleGroup}>
          <h2 id="apps-title" className={styles.title}>
            Apps
          </h2>
          <p className={styles.subtitle}>
            Herramientas hechas a tu medida que viven en tu compu. Sin rentas.
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => {
            const reduce =
              typeof window.matchMedia === "function" &&
              window.matchMedia("(prefers-reduced-motion: reduce)").matches;
            catalogRef.current?.scrollIntoView({ behavior: reduce ? "auto" : "smooth" });
          }}
        >
          Explorar plantillas ({templates.length})
        </Button>
      </header>

      {apps.length > 0 && (
        <div className={styles.rentLedger} data-reveal>
          <p className={styles.rentSentence}>
            Con {apps.length === 1 ? "tu app" : `tus ${apps.length} apps`} dejas de pagar{" "}
            <span className={styles.rentFigure}>
              <Money amount={stats.annualSavings.toFixed(2)} tone="savings" />
            </span>{" "}
            al año en rentas.
          </p>
          <ul className={styles.rentStubs} aria-label="Rentas que ya no pagas">
            {apps
              .filter((a) => a.saas_replaced && a.saas_annual)
              .map((a) => (
                <li key={a.id} className={styles.rentStub}>
                  <span className={styles.rentStubName}>{a.saas_replaced}</span>
                  <span className={styles.rentStubPrice}>
                    <Money amount={a.saas_annual as string} size="sm" />
                    /año
                  </span>
                  <span className={styles.rentStubStamp} aria-hidden="true">
                    cancelado
                  </span>
                </li>
              ))}
          </ul>
          <p className={styles.rentMeta}>
            {stats.publishedCount} publicadas · {stats.draftCount} en borrador ·{" "}
            {templates.length} plantillas listas
          </p>
        </div>
      )}

      {/* User gallery (or useful empty state) */}
      <section className={styles.sectionBlock} aria-labelledby="apps-gallery-title">
        <div className={styles.sectionHeader}>
          <div>
            <h3 id="apps-gallery-title" className={styles.sectionTitle}>
              Tus apps
            </h3>
            <p className={styles.sectionSubtitle}>
              Ábrelas o pídele cambios a Bond en tus palabras. Antes de aplicar ves qué cambia.
            </p>
          </div>
          <span className={styles.sectionCount}>
            {apps.length} {apps.length === 1 ? "app" : "apps"}
          </span>
        </div>

        {apps.length === 0 ? (
          <EmptyState
            title="Todavía no tienes apps propias"
            description="Elige una plantilla de abajo para reemplazar software de renta por una mini-app local sin costo."
            media={
              <AgentPresence
                state="idle"
                label="Constructor"
                detail="Listo para crear tu primera app"
                size={26}
              />
            }
            action={
              templates.length > 0 ? (
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  loading={creatingFamily === templates[0].family}
                  loadingLabel="Creando…"
                  onClick={() => void handleCreateFromTemplate(templates[0])}
                >
                  Crear {templates[0].name}
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className={styles.galleryGrid} data-testid="apps-gallery">
            {apps.map((app) => (
              <AppGalleryCard
                key={app.id}
                app={app}
                template={templateByFamily.get(app.family)}
                publishing={publishingId === app.id}
                onOpen={handleOpenApp}
                onEdit={handleEditAppNav}
                onPublish={(a) => void handlePublish(a)}
              />
            ))}
          </div>
        )}
      </section>

      {/* Catalog: Bond puede construir */}
      <div ref={catalogRef} className={styles.catalogAnchor}>
        <TemplateCatalog
          templates={templates}
          compares={compares}
          creatingFamily={creatingFamily}
          onCreate={(tpl) => void handleCreateFromTemplate(tpl)}
        />
      </div>

      {renderToasts()}
    </section>
  );
}

export default AppsScreen;
