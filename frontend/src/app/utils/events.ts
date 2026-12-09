import { MAP_PATH, cleanName } from "./maplink";
import type { ServerEventType } from "../types/events";

const DAY = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
});
const TIME = new Intl.DateTimeFormat("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
});
const DAY_NUMBER = new Intl.DateTimeFormat("fr-FR", { day: "numeric" });
const MONTH = new Intl.DateTimeFormat("fr-FR", { month: "short" });

export const DIMENSION_LABELS: Record<string, string> = {
    overworld: "Overworld",
    nether: "Nether",
    end: "End",
};

function sameDay(a: Date, b: Date): boolean {
    return a.toDateString() === b.toDateString();
}

/** "jeudi 10 décembre, 20:00 – 22:00", or across days. */
export function eventWhen(event: ServerEventType): string {
    const start = new Date(event.starts_at);
    const end = new Date(event.ends_at);
    if (sameDay(start, end)) {
        return `${DAY.format(start)}, ${TIME.format(start)} – ${TIME.format(end)}`;
    }
    return `du ${DAY.format(start)}, ${TIME.format(start)} au ${DAY.format(end)}, ${TIME.format(end)}`;
}

/** The day and month shown in the date block of a card. */
export function eventDay(event: ServerEventType): { day: string; month: string } {
    const start = new Date(event.starts_at);
    return {
        day: DAY_NUMBER.format(start),
        month: MONTH.format(start).replace(".", ""),
    };
}

export type EventState = "upcoming" | "running" | "past" | "cancelled";

export function eventState(event: ServerEventType, now = Date.now()): EventState {
    if (event.cancelled_at) return "cancelled";
    if (new Date(event.ends_at).getTime() <= now) return "past";
    if (new Date(event.starts_at).getTime() <= now) return "running";
    return "upcoming";
}

/** The map link of the event's place, or null without coordinates. */
export function eventMapLink(event: ServerEventType): string | null {
    if (event.x === null || event.z === null) return null;
    const params = new URLSearchParams();
    if (event.dimension && event.dimension !== "overworld") {
        params.set("dim", event.dimension);
    }
    params.set("x", String(event.x));
    params.set("z", String(event.z));
    params.set("zoom", "4");
    const name = cleanName(event.place ?? event.title);
    if (name) params.set("nom", name);
    return `${MAP_PATH}?${params.toString()}`;
}

/** A date from the server (UTC) as the value of a datetime-local field. */
export function toLocalInput(iso: string | null): string {
    if (!iso) return "";
    const date = new Date(iso);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
