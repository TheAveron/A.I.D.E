import { usePublicGet } from "../network/map";
import { useApiGet } from "../../utils/useapiget";
import type { AnnouncementType } from "../../types/announcements";

/**
 * The announcements for the whole server (no account needed). Admins, who
 * write them, also get the expired ones.
 */
export function useServerAnnouncements(includeExpired: boolean) {
    const { data, loading, error, refresh } = usePublicGet<AnnouncementType[]>(
        includeExpired ? "/announcements/all" : "/announcements",
        "Impossible de charger les annonces",
    );
    return { announcements: data ?? [], loading, error, refresh };
}

/** A faction's announcements: its members and admins; `all` adds expired ones. */
export function useFactionAnnouncements(
    factionId: string | null,
    all: boolean,
) {
    const { data, loading, error, refresh } = useApiGet<AnnouncementType[]>(
        factionId
            ? `/announcements/faction/${encodeURIComponent(factionId)}${all ? "?include_expired=true" : ""}`
            : null,
        "Impossible de charger les annonces",
    );
    return { announcements: data ?? [], loading, error, refresh };
}
