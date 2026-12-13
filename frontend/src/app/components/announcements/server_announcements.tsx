import { Link } from "react-router";

import AnnouncementBoard from "./announcement_board";
import { useServerAnnouncements } from "../../hooks/announcements/announcements";
import { useMe } from "../../hooks/users/me";
import { can } from "../../utils/permissions";

// On the home page: the latest ones, the rest behind a button
const HOME_LIMIT = 3;

/**
 * The announcements for the whole server. On the home page (`manage` false)
 * they are only read; admins write and edit them in the administration.
 */
export default function ServerAnnouncements({
    manage = false,
}: {
    manage?: boolean;
}) {
    const { user } = useMe();
    const isAdmin = can(user, "manage_announcements");
    const canManage = manage && isAdmin;
    const { announcements, error, refresh } =
        useServerAnnouncements(canManage);

    return (
        <AnnouncementBoard
            title="Annonces du serveur"
            factionId={null}
            announcements={announcements}
            error={error}
            canManage={canManage}
            onChange={refresh}
            limit={manage ? undefined : HOME_LIMIT}
            footer={
                !manage && isAdmin ? (
                    <Link
                        className="announcement-manage"
                        to="/admin?onglet=annonces"
                    >
                        Gérer les annonces
                    </Link>
                ) : undefined
            }
        />
    );
}
