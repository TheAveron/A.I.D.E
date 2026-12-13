import { useMe } from "../users/me";
import { useRole } from "../factions/role";

import type { StationType, TrainType } from "../../types/trains";
import { can } from "../../utils/permissions";

/** What the logged-in user may do with trains, lines and stations. */
export function useTrainRights() {
    const { user, loading: userLoading } = useMe();
    const { role, loading: roleLoading } = useRole(user?.role_id ?? null);

    const isTrainAdmin = can(user, "manage_network");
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

    // created_by_user_id is the owning player (null when a faction owns it)
    const canManageStation = (station: StationType): boolean =>
        isTrainAdmin ||
        (station.owner_faction_id === null
            ? !!user && station.created_by_user_id === user.user_id
            : factionId !== null && station.owner_faction_id === factionId);

    return {
        user,
        isTrainAdmin,
        // The faction whose trains and lines the user can manage, if any
        factionId,
        ownerFactionId,
        canManage,
        canManageStation,
        loading: userLoading || roleLoading,
    };
}
