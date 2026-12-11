import { useApiGet } from "../../utils/useapiget";
import type { FactionApprovalType } from "../../types/factions";

/**
 * Where a faction stands with the staff, and why it lost its approval. For
 * its members and the admins: pass null for anybody else (the API answers
 * them 403).
 */
export function useFactionApproval(factionId: number | null) {
    const { data, loading, error, refresh } = useApiGet<FactionApprovalType>(
        factionId ? `/factions/${factionId}/approval` : null,
        "Impossible de charger l'état de la faction",
    );
    return { approval: data, loading, error, refresh };
}
