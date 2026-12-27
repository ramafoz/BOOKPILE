import type { LocaleContextValue } from "./LocaleContext";
import { ServerApiError } from "./serverApi";

export function friendlyError(error: unknown, t: LocaleContextValue["t"]): string {
  if (error instanceof ServerApiError) {
    if (error.status === 422 || error.status === 409) {
      if (error.message === "The Local catalogue took too long to check. No books were imported.") {
        return t("localImportTimeout");
      }
      if (error.message.startsWith("No safe importer is available for Local backup format ")
          || error.message.startsWith("The Local-v8 catalogue is missing tables:")
          || error.message === "The Local catalogue requires ordinary tables for the supported schema.") {
        return t("localImportIncompatible");
      }
      if (error.message === "bookpile.db is not a valid Local SQLite catalogue."
          || error.message === "The inspected Local-v8 database cannot be adapted."
          || error.message === "The Local catalogue failed SQLite integrity checking."
          || error.message === "The Local catalogue contains broken foreign-key relationships.") {
        return t("localImportDamaged");
      }
    }
    if (error.status === 429) {
      const minutes = error.retryAfter
        ? Math.max(1, Math.ceil(error.retryAfter / 60))
        : null;
      return minutes
        ? t(minutes === 1 ? "tooManyAttemptsMinutesOne" : "tooManyAttemptsMinutesMany", { minutes })
        : t("tooManyAttempts");
    }
    return error.message;
  }
  return t("serverUnavailable");
}
