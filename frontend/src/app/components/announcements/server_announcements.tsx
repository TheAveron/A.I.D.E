import AnnouncementBoard from "./announcement_board";
import { useServerAnnouncements } from "../../hooks/announcements/announcements";
import { useMe } from "../../hooks/users/me";

/** The announcements for the whole server, on the home page. */
export default function ServerAnnouncements() {
    const { user } = useMe();
    const isAdmin = !!user?.is_admin;
    const { announcements, error, refresh } = useServerAnnouncements(isAdmin);

    return (
        <AnnouncementBoard
            title="Annonces du serveur"
            factionId={null}
            announcements={announcements}
            error={error}
            canManage={isAdmin}
            onChange={refresh}
        />
    );
}
