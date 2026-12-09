import { usePublicGet } from "../network/map";
import type { ServerEventType } from "../../types/events";

/** Coming events, then those of the last 30 days (no account needed). */
export function useEvents() {
    const { data, loading, error, refresh } = usePublicGet<ServerEventType[]>(
        "/events",
        "Impossible de charger les événements",
    );
    return { events: data ?? [], loading, error, refresh };
}
