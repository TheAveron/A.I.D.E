import { Link } from "react-router";

import PageHeader from "../../components/common/page_header";
import {
    useNotificationActions,
    useNotifications,
} from "../../hooks/users/notifications";
import { formatDateTime } from "../../utils/dates";

const ACCOUNT_SECTION = { id: "compte", label: "Mon compte" };

/**
 * The logged-in user's notifications, newest first. Every one has the same
 * layout, read or not: the message, its date under it, and for an unread one
 * a mark on the left and a button to mark it read.
 */
export default function NotificationsPage() {
    const { notifications, loading, error } = useNotifications();
    const {
        markRead,
        markAllRead,
        error: actionError,
    } = useNotificationActions();
    const unread = notifications.filter((n) => !n.is_read).length;

    return (
        <div className="information-container">
            <PageHeader
                section={ACCOUNT_SECTION}
                title="Notifications"
                description={
                    unread > 0
                        ? `${unread} non lue${unread > 1 ? "s" : ""}. Ce que vous recevez, ici ou en message privé Discord, se règle dans les paramètres.`
                        : "Ce que vous recevez, ici ou en message privé Discord, se règle dans les paramètres."
                }
                actions={
                    <>
                        {unread > 0 && (
                            <button
                                type="button"
                                className="button"
                                onClick={markAllRead}
                            >
                                Tout marquer comme lu
                            </button>
                        )}
                        <Link className="button button-quiet" to="/parametres">
                            Paramètres
                        </Link>
                    </>
                }
            />
            <div className="snippet-container notifications-container">
                {(error || actionError) && (
                    <p role="alert">{error ?? actionError}</p>
                )}
                {loading ? (
                    <p>Chargement...</p>
                ) : notifications.length === 0 ? (
                    <p className="empty-state">Aucune notification.</p>
                ) : (
                    <ul className="notification-list">
                        {notifications.map((n) => (
                            <li
                                key={n.notification_id}
                                className={
                                    n.is_read
                                        ? "notification"
                                        : "notification notification-unread"
                                }
                            >
                                <div className="notification-text">
                                    {n.link ? (
                                        <Link
                                            to={n.link}
                                            onClick={() =>
                                                !n.is_read &&
                                                markRead(n.notification_id)
                                            }
                                        >
                                            {n.message}
                                        </Link>
                                    ) : (
                                        <span>{n.message}</span>
                                    )}
                                    <small>
                                        {!n.is_read && (
                                            <span className="visually-hidden">
                                                Non lue,{" "}
                                            </span>
                                        )}
                                        {formatDateTime(n.created_at)}
                                    </small>
                                </div>
                                {!n.is_read && (
                                    <button
                                        type="button"
                                        className="button button-quiet"
                                        onClick={() =>
                                            markRead(n.notification_id)
                                        }
                                    >
                                        Marquer comme lu
                                    </button>
                                )}
                            </li>
                        ))}
                    </ul>
                )}
            </div>
        </div>
    );
}
