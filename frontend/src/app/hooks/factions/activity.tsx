import axios from "axios";
import { useCallback, useMemo, useState } from "react";

import { getErrorMessage } from "../../utils/apierror";
import { useApiGet } from "../../utils/useapiget";
import type { FactionEventType } from "../../types/factionevents";

const PAGE_SIZE = 20;

/**
 * The activity feed of a faction, newest first, for its members (pass null
 * for anybody else: the API answers them 403). `more()` loads older events.
 */
export function useFactionActivity(factionId: string | null) {
    const url = factionId
        ? `/factions/${encodeURIComponent(factionId)}/activity?limit=${PAGE_SIZE}`
        : null;
    const { data, loading, error, refresh } = useApiGet<FactionEventType[]>(
        url,
        "Impossible de charger l'activité de la faction",
    );

    // Older pages, kept with the URL of the first page they follow
    const [older, setOlder] = useState<{
        url: string | null;
        events: FactionEventType[];
        done: boolean;
    }>({ url: null, events: [], done: false });
    const [loadingMore, setLoadingMore] = useState(false);
    const [moreError, setMoreError] = useState<string | null>(null);

    const extra = older.url === url ? older : null;
    const events = useMemo(
        () => [...(data ?? []), ...(extra?.events ?? [])],
        [data, extra],
    );
    const hasMore =
        !extra?.done && (data?.length ?? 0) === PAGE_SIZE && !loading;

    const more = useCallback(async () => {
        if (!url || events.length === 0) return;
        setLoadingMore(true);
        setMoreError(null);
        try {
            const before = events[events.length - 1].event_id;
            const res = await axios.get<FactionEventType[]>(
                `${url}&before=${before}`,
            );
            setOlder({
                url,
                events: [...(extra?.events ?? []), ...res.data],
                done: res.data.length < PAGE_SIZE,
            });
        } catch (err) {
            setMoreError(getErrorMessage(err));
        } finally {
            setLoadingMore(false);
        }
    }, [url, events, extra]);

    const reload = useCallback(() => {
        setOlder({ url: null, events: [], done: false });
        refresh();
    }, [refresh]);

    return {
        events,
        loading,
        error: error ?? moreError,
        hasMore,
        loadingMore,
        more,
        refresh: reload,
    };
}
