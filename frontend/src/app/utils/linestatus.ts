import type { LineNoticeType, LineStatus } from "../types/trains";

export const STATUS_LABELS: Record<LineStatus, string> = {
    NORMAL: "Trafic normal",
    DISRUPTED: "Perturbé",
    WORKS: "Travaux",
    CLOSED: "Fermé",
};

// Text symbols, so the status never relies on colour alone
export const STATUS_ICONS: Record<LineStatus, string> = {
    NORMAL: "✓",
    DISRUPTED: "⚠",
    WORKS: "⚒",
    CLOSED: "✕",
};

// From best to worst
const SEVERITY: LineStatus[] = ["NORMAL", "DISRUPTED", "WORKS", "CLOSED"];

/** The state of a line: the worst of its notices in force (normal if none). */
export function lineStatus(
    notices: LineNoticeType[],
    code: string,
): LineStatus {
    let worst: LineStatus = "NORMAL";
    for (const n of notices) {
        if (
            n.line_code === code &&
            n.active &&
            SEVERITY.indexOf(n.status) > SEVERITY.indexOf(worst)
        ) {
            worst = n.status;
        }
    }
    return worst;
}

/** "27 déc. 14:30" */
export function formatNoticeDate(iso: string): string {
    return new Date(iso).toLocaleString("fr-FR", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
    });
}

/** The value of a datetime-local input (local time) for an ISO date. */
export function toLocalInput(iso: string | null): string {
    if (!iso) return "";
    const d = new Date(iso);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
