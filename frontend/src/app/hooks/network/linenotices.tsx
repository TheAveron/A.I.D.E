import { usePublicGet } from "./map";

import type { LineNoticeType } from "../../types/trains";

/** Notices in force or coming, for every line (public). */
export function useLineNotices() {
    const { data, loading, error, refresh } = usePublicGet<LineNoticeType[]>(
        "/line-notices",
        "Erreur lors du chargement de l'état des lignes",
    );
    return { notices: data ?? [], loading, error, refresh };
}

/** One line's notices: in force or coming, or the latest ones (history). */
export function useLineNoticesOf(code: string | undefined, history = false) {
    const { data, loading, error, refresh } = usePublicGet<LineNoticeType[]>(
        code
            ? `/lines/${encodeURIComponent(code)}/notices${history ? "?history=true" : ""}`
            : null,
        "Erreur lors du chargement de l'état de la ligne",
    );
    return { notices: data ?? [], loading, error, refresh };
}
