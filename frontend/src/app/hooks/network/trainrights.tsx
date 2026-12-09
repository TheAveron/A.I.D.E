import { useMe } from "../users/me";
import { useRole } from "../factions/role";

import type { TrainType } from "../../types/trains";

/** What the logged-in user may do with trains, lines and stations. */
export function useTrainRights() {
    const { user, loading: userLoading } = useMe();
    const { role, loading: roleLoading } = useRole(user?.role_id ?? null);

    const isTrainAdmin = !!user?.global_roles?.includes("train_admin");
    // manage_trains in the user's own faction
    const factionId =
        role?.manage_trains && user?.faction_id ? user.faction_id : null;

    // The faction that may receive new trains and lines: once the staff
    // approved it (crud/train._owner_faction); what it owns stays manageable
    const ownerFactionId = user?.faction_approved === false ? null : factionId;

    const canManage = (train: TrainType): boolean =>
        isTrainAdmin ||
        (!!user && train.owner_user_id === user.user_id) ||
        (factionId !== null && train.owner_faction_id === factionId);

    return {
        user,
        isTrainAdmin,
        // The faction whose trains and lines the user can manage, if any
        factionId,
        ownerFactionId,
        canManage,
        loading: userLoading || roleLoading,
    };
}
