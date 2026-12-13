import { useApiGet } from "../../utils/useapiget";

/** Number of members of every faction, by faction id, in a single request. */
export function useMemberCounts(): {
    counts: Record<string, number>;
    loading: boolean;
    refresh: () => void;
} {
    const { data, loading, refresh } = useApiGet<Record<string, number>>(
        "/factions/member_counts",
        "Impossible de charger le nombre de membres",
        { public: true },
    );

    return { counts: data ?? {}, loading, refresh };
}
