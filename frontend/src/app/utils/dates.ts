/**
 * Dates as the site shows them, in French whatever the browser's language:
 * "08 déc. 2026" and "08 déc. 2026, 09:56". The API sends ISO strings.
 */

const DATE = new Intl.DateTimeFormat("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
});

const DATE_TIME = new Intl.DateTimeFormat("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
});

type DateInput = string | number | Date;

export function formatDate(value: DateInput): string {
    return DATE.format(new Date(value));
}

export function formatDateTime(value: DateInput): string {
    return DATE_TIME.format(new Date(value));
}
