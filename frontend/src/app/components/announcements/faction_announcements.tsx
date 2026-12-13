import AnnouncementBoard from "./announcement_board";
import FactionDiscord from "./faction_discord";
import { useFactionAnnouncements } from "../../hooks/announcements/announcements";
import { useMe } from "../../hooks/users/me";
import { useRole } from "../../hooks/factions/role";
import { isLeaderRole } from "../../utils/roles";
import { can } from "../../utils/permissions";

/** A faction's announcements, for its members (and admins). */
export default function FactionAnnouncements({
    factionId,
}: {
    factionId: string;
}) {
    const { user } = useMe();
    const { role } = useRole(user?.role_id ?? null);
    const id = Number(factionId);

    // Same rule as the API (crud/announcement): the leader, a role with
    // manage_announcements, or an admin
    const isMember = user?.faction_id === id && role?.faction_id === id;
    const canManage =
        can(user, "manage_announcements") ||
        (isMember && (isLeaderRole(role) || !!role?.manage_announcements));
    const canRead = !!user && (can(user, "manage_announcements") || isMember);

    const { announcements, error, refresh } = useFactionAnnouncements(
        canRead ? factionId : null,
        canManage,
    );

    if (!canRead) return null;
    return (
        <AnnouncementBoard
            title="Annonces de la faction"
            factionId={id}
            announcements={announcements}
            error={error}
            canManage={canManage}
            onChange={refresh}
            footer={canManage ? <FactionDiscord factionId={id} /> : undefined}
        />
    );
}
