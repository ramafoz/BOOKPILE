import { english, type MessageKey } from "./locales/en";

export { english } from "./locales/en";
export type { MessageKey } from "./locales/en";

export const rejectedStepUpLabel: Record<AppLocale, string> = {
  en: "Rejected admin passkey checks",
  es: "Verificaciones adicionales con passkey rechazadas",
  gl: "Verificacións adicionais con passkey rexeitadas",
  pt: "Verificações adicionais com passkey rejeitadas",
  ca: "Verificacions addicionals amb passkey rebutjades",
  it: "Verifiche aggiuntive con passkey rifiutate",
  fr: "Vérifications supplémentaires par clé d’accès rejetées",
  eu: "Baztertutako passkey bidezko egiaztapen gehigarriak",
  oc: "Verificacions addicionaus damb passkey refusades",
  zh: "管理员通行密钥二次验证被拒",
};

export const LOCALE_STORAGE_KEY = "bookpile.server.locale";

// A language belongs here only after the current route is fully translated.
export const availableLocales = ["en", "gl", "es", "pt", "ca", "it", "fr", "eu", "oc", "zh"] as const;
export type AppLocale = (typeof availableLocales)[number];

export const localeNames: Record<AppLocale, string> = {
  en: "English",
  gl: "Galego",
  es: "Español",
  pt: "Português",
  ca: "Català",
  it: "Italiano",
  fr: "Français",
  eu: "Euskara",
  oc: "Aranés",
  zh: "简体中文",
};

const intlLocales: Record<AppLocale, string> = {
  // BOOKPILE deliberately offers one Portuguese catalogue for every regional
  // variant. pt-PT provides deterministic date and number conventions; it
  // does not restrict language matching to Portugal.
  en: "en-GB", gl: "gl-ES", es: "es-ES", pt: "pt-PT", ca: "ca-ES", it: "it-IT", fr: "fr-FR", eu: "eu-ES", oc: "oc-ES", zh: "zh-CN",
};
const catalogues: Partial<Record<AppLocale, Record<MessageKey, string>>> = { en: english };

export function registerMessageCatalogue(
  locale: AppLocale,
  catalogue: Record<MessageKey, string>,
): void {
  catalogues[locale] = catalogue;
}

export function intlLocale(locale: AppLocale): string {
  return intlLocales[locale];
}

export function parseLocale(value: string | null | undefined): AppLocale | null {
  const normalized = value?.trim().toLowerCase().replaceAll("_", "-");
  const subtags = normalized?.split("-") ?? [];
  const base = subtags[0];
  if (base === "zh") {
    if (normalized === "zh" || normalized === "zh-cn" || normalized === "zh-sg"
      || subtags.includes("hans")) return "zh";
    return null;
  }
  return availableLocales.find((locale) => locale === base) ?? null;
}

function parseBrowserLocale(value: string): AppLocale | null {
  const normalized = value.trim().toLowerCase().replaceAll("_", "-");
  const subtags = normalized.split("-");
  if (subtags[0] !== "zh") return parseLocale(normalized);
  if (subtags.includes("hant")) return null;
  if (subtags.includes("hans") || normalized === "zh-cn" || normalized === "zh-sg") return "zh";
  return null;
}

export function resolveLocale(
  saved: string | null | undefined,
  browserLanguages: readonly string[] = [],
): AppLocale {
  const preference = parseLocale(saved);
  if (preference) return preference;
  for (const language of browserLanguages) {
    const supported = parseBrowserLocale(language);
    if (supported) return supported;
  }
  return "en";
}

export function formatLocalDateTime(value: string | Date, locale: AppLocale): string {
  return new Intl.DateTimeFormat(intlLocales[locale], {
    dateStyle: "medium", timeStyle: "short",
  }).format(new Date(value));
}

export function formatLocalNumber(value: number, locale: AppLocale): string {
  return new Intl.NumberFormat(intlLocales[locale]).format(value);
}

export function translate(
  locale: AppLocale,
  key: MessageKey,
  values: Record<string, string | number> = {},
): string {
  const catalogue = catalogues[locale];
  if (!catalogue) throw new Error(`Locale catalogue not loaded: ${locale}`);
  return catalogue[key].replace(/\{(\w+)\}/g, (token, name: string) =>
    Object.hasOwn(values, name) ? String(values[name]) : token,
  );
}
