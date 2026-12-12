/**
 * Email draft and formal PROFECO / bank claim document builders for Fugas.
 *
 * - Profile fields (`name`, `email`, `last4`) are kept locally in localStorage
 *   so the user never has to retype them and nothing leaves the computer until
 *   explicitly confirmed.
 * - Formal claims are strictly local dry drafts ("nunca se envía"); the user
 *   downloads or copies the document to file it directly.
 */
import type { LeakKind, LeakV2 } from "../../api/v2";
import { formatMoney } from "../../components/ui";
import { formatIsoDateShort } from "./leakMeta";

export interface UserEmailProfile {
  name: string;
  email: string;
  last4: string;
}

export interface EmailDraft {
  kind: "cancel" | "claim";
  kindLabel: string;
  to: string;
  subject: string;
  body: string;
  missingFields: string[];
}

export interface FormalClaimDoc {
  authority: "PROFECO" | "Banco / CONDUSEF";
  title: string;
  subtitle: string;
  filename: string;
  content: string;
  legalNote: string;
}

const PROFILE_KEY = "bond.fugas.profile";

const DEFAULT_PROFILE: UserEmailProfile = {
  name: "",
  email: "",
  last4: "",
};

export function loadUserProfile(): UserEmailProfile {
  try {
    const raw = window.localStorage.getItem(PROFILE_KEY);
    if (!raw) return { ...DEFAULT_PROFILE };
    const parsed = JSON.parse(raw) as Partial<UserEmailProfile>;
    return {
      name: typeof parsed.name === "string" ? parsed.name : "",
      email: typeof parsed.email === "string" ? parsed.email : "",
      last4:
        typeof parsed.last4 === "string"
          ? parsed.last4.replace(/\D/g, "").slice(0, 4)
          : "",
    };
  } catch {
    return { ...DEFAULT_PROFILE };
  }
}

export function saveUserProfile(profile: UserEmailProfile): void {
  try {
    window.localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
  } catch {
    /* ignore storage errors */
  }
}

const MERCHANT_EMAILS: Record<string, string> = {
  "sports world": "atencionaclientes@sportsworld.com.mx",
  "disney+": "ayuda@disneyplus.com",
  canva: "support@canva.com",
  spotify: "support@spotify.com",
  telcel: "atencionaclientes@telcel.com",
  alegra: "soporte@alegra.com",
  duolingo: "plus_support@duolingo.com",
  "apple music": "support@apple.com",
  "comisión bancaria": "aclaraciones@tubanco.com.mx",
  "comisión por tipo de cambio": "aclaraciones@tubanco.com.mx",
};

function recipientFor(leak: LeakV2): string {
  const fromDetails =
    typeof leak.details.email_contact === "string" ? leak.details.email_contact.trim() : "";
  if (fromDetails) return fromDetails;
  const normalized = leak.merchant.trim().toLowerCase();
  return MERCHANT_EMAILS[normalized] ?? "soporte@comercio.com";
}

function isCancelKind(kind: LeakKind): boolean {
  return (
    kind === "ghost_subscription" ||
    kind === "free_trial_converted" ||
    kind === "overlapping_service"
  );
}

export function buildEmailDraft(leak: LeakV2, profile: UserEmailProfile): EmailDraft {
  const name = profile.name.trim() || "[Tu nombre completo]";
  const email = profile.email.trim() || "[tu@correo.com]";
  const last4 = profile.last4.trim() || "[0000]";

  const missingFields: string[] = [];
  if (!profile.name.trim()) missingFields.push("nombre");
  if (!profile.email.trim()) missingFields.push("correo");
  if (!/^\d{4}$/.test(profile.last4.trim())) missingFields.push("últimos 4 dígitos");

  const to = recipientFor(leak);
  const monthly = formatMoney(leak.monthly_amount, { currency: "MXN" });
  const latestDate =
    leak.timeline.length > 0
      ? formatIsoDateShort(leak.timeline[leak.timeline.length - 1].date)
      : "fecha reciente";

  if (isCancelKind(leak.kind)) {
    const reasonLine =
      leak.kind === "free_trial_converted"
        ? `Detecté que una prueba de ${leak.merchant} se convirtió en un cargo recurrente de ${monthly} al mes (último cargo: ${latestDate}).`
        : leak.kind === "overlapping_service"
          ? `Deseo cancelar mi suscripción activa de ${leak.merchant} (${monthly} al mes) ya que cuento con otro servicio similar.`
          : `Solicito la cancelación inmediata de mi suscripción activa de ${leak.merchant} por ${monthly} al mes (último cargo registrado: ${latestDate}).`;

    return {
      kind: "cancel",
      kindLabel: "Correo de baja",
      to,
      subject: `Solicitud de cancelación — ${leak.merchant} (tarjeta terminación ${last4})`,
      body: [
        `Hola, equipo de ${leak.merchant}:`,
        "",
        reasonLine,
        "",
        "Datos de mi cuenta:",
        `- Nombre: ${name}`,
        `- Correo registrado: ${email}`,
        `- Tarjeta con terminación: **** ${last4}`,
        "",
        "Por favor confirmen por este medio que la baja quedó aplicada y que no habrá cargos futuros.",
        "",
        "Gracias,",
        name,
      ].join("\n"),
      missingFields,
    };
  }

  const claimReason =
    leak.kind === "duplicate_charge"
      ? `Identifiqué un cargo duplicado de ${leak.merchant} por ${monthly} registrado el ${latestDate}. Solicito la bonificación del cargo repetido.`
      : leak.kind === "price_increase"
        ? `Noté un aumento reciente en mi plan de ${leak.merchant} (+${monthly} al mes). Solicito revisar la tarifa anterior o una alternativa de retención.`
        : leak.kind === "fx_fee"
          ? `He pagado comisiones por tipo de cambio (${monthly} al mes) en cargos en moneda extranjera. Solicito aclaración y opciones sin comisión FX.`
          : `He recibido cargos por ${leak.merchant} de ${monthly} al mes (último cargo: ${latestDate}). Solicito la condonación de esta comisión.`;

  return {
    kind: "claim",
    kindLabel: "Correo de reclamo",
    to,
    subject: `Solicitud de aclaración y bonificación — ${leak.merchant} (terminación ${last4})`,
    body: [
      `Hola, equipo de atención a clientes de ${leak.merchant}:`,
      "",
      claimReason,
      "",
      "Datos para ubicar el movimiento:",
      `- Titular: ${name}`,
      `- Correo de contacto: ${email}`,
      `- Tarjeta terminación: **** ${last4}`,
      `- Referencia interna: ${leak.id} (${leak.timeline.length} cargo(s) en evidencia)`,
      "",
      "Agradezco su confirmación y número de folio de seguimiento.",
      "",
      "Saludos,",
      name,
    ].join("\n"),
    missingFields,
  };
}

const FORMAL_CLAIM_KINDS: ReadonlySet<LeakKind> = new Set([
  "duplicate_charge",
  "avoidable_fee",
  "fx_fee",
  "price_increase",
]);

/**
 * Returns a downloadable formal PROFECO or bank/CONDUSEF claim document when
 * applicable to the leak (or if `leak.details.formal_claim` is provided).
 * Returns `null` when a formal claim does not apply.
 */
export function buildFormalClaim(
  leak: LeakV2,
  profile: UserEmailProfile
): FormalClaimDoc | null {
  const customDoc =
    typeof leak.details.formal_claim === "string" ? leak.details.formal_claim.trim() : "";
  if (!customDoc && !FORMAL_CLAIM_KINDS.has(leak.kind)) {
    return null;
  }

  const isBankClaim =
    leak.kind === "duplicate_charge" ||
    leak.kind === "avoidable_fee" ||
    leak.kind === "fx_fee";

  const authority: FormalClaimDoc["authority"] = isBankClaim
    ? "Banco / CONDUSEF"
    : "PROFECO";

  const name = profile.name.trim() || "[Tu nombre completo]";
  const email = profile.email.trim() || "[tu@correo.com]";
  const last4 = profile.last4.trim() || "[0000]";
  const today = new Date().toISOString().slice(0, 10);
  const slug = leak.merchant
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

  const timelineLines = leak.timeline.map(
    (p, idx) =>
      `  ${idx + 1}. ${p.date} — ${formatMoney(p.amount, { currency: "MXN" })} (mov. ${p.tx_id})`
  );

  const legalNote = isBankClaim
    ? "Fundamento de referencia: Ley de Transparencia y Ordenamiento de los Servicios Financieros y procedimientos de aclaración ante la UNE del banco / CONDUSEF."
    : "Fundamento de referencia: Ley Federal de Protección al Consumidor (arts. 7 y 7 BIS sobre información clara de precios y modificaciones previas).";

  const content =
    customDoc ||
    [
      `ESCRITO DE RECLAMACIÓN FORMAL — ${authority.toUpperCase()}`,
      `Fecha de emisión del borrador: ${today}`,
      `Referencia Bond: ${leak.id}`,
      "Modo: Borrador local (dry) — Bond nunca envía reclamos formales automáticamente.",
      "",
      "1. DATOS DEL CONSUMIDOR / USUARIO",
      `   Nombre: ${name}`,
      `   Correo de contacto: ${email}`,
      `   Tarjeta terminación: **** ${last4}`,
      "",
      "2. PROVEEDOR / INSTITUCIÓN",
      `   Comercio / Concepto: ${leak.merchant}`,
      `   Monto reclamado (mensual / evento): ${formatMoney(leak.monthly_amount, { currency: "MXN" })}`,
      `   Impacto anual estimado: ${formatMoney(leak.annual_amount, { currency: "MXN" })}`,
      "",
      "3. HECHOS",
      `   ${leak.summary}`,
      `   ${leak.explain.detail}`,
      "",
      "4. EVIDENCIA DE CARGOS EN ESTADO DE CUENTA",
      ...(timelineLines.length > 0 ? timelineLines : ["   (Adjuntar estado de cuenta correspondiente)"]),
      "",
      "5. PETICIÓN",
      "   Solicito la aclaración formal del cobro señalado, la bonificación de los importes improcedentes y confirmación escrita con número de folio.",
      "",
      `6. REFERENCIA NORMATIVA`,
      `   ${legalNote}`,
      "",
      "Atentamente,",
      name,
    ].join("\n");

  return {
    authority,
    title: `Reclamo formal (${authority})`,
    subtitle: isBankClaim
      ? "Escrito listo para entregar en la UNE de tu banco o portal de CONDUSEF."
      : "Escrito listo para Concilianet / PROFECO por ajuste de tarifa.",
    filename: `reclamo-${leak.id.toLowerCase()}-${slug || "fuga"}.txt`,
    content,
    legalNote,
  };
}

/** Generates a deterministic local confirmation token for dry/mock mode. */
export function makeLocalConfirmToken(leakId: string): string {
  let hash = 2166136261;
  for (let i = 0; i < leakId.length; i += 1) {
    hash ^= leakId.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return `dry-${(hash >>> 0).toString(16).padStart(8, "0")}`;
}

/** Triggers a local file download in the browser. */
export function downloadTextFile(filename: string, content: string): void {
  const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
