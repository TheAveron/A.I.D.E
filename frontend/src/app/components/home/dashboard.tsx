import { Link } from "react-router";

import FactionAnnouncements from "../announcements/faction_announcements";
import { useApiGet } from "../../utils/useapiget";
import { formatExpiry } from "../../utils/expiry";
import { useMe } from "../../hooks/users/me";
import type { DashboardOffer, DashboardType } from "../../types/dashboard";

const NO_FACTION_ID = null;

function OfferLine({ offer }: { offer: DashboardOffer }) {
    return (
        <li>
            <span>
                {offer.offer_type === "BUY" ? "Achat" : "Vente"} ·{" "}
                {offer.quantity} × {offer.item_description} ·{" "}
                {offer.price_per_unit} {offer.currency_name}
            </span>
            {offer.expires_at && (
                <small className={offer.expiring_soon ? "dashboard-soon" : ""}>
                    {offer.expiring_soon && "⚠ Bientôt expirée · "}
                    expire le {formatExpiry(offer.expires_at)}
                </small>
            )}
        </li>
    );
}

/** The logged-in player's own summary, at the top of the home page. */
export default function Dashboard() {
    const { user } = useMe();
    const { data, error } = useApiGet<DashboardType>(
        "/me/dashboard",
        "Impossible de charger votre tableau de bord",
    );

    if (!user) return null;
    if (error) return <p role="alert">{error}</p>;
    if (!data) return null;

    const nothing =
        data.open_offers.length === 0 &&
        data.accepted_offers.length === 0 &&
        data.train_count === 0 &&
        data.unread_notifications === 0 &&
        !data.pending_join_requests;

    return (
        <div className="dashboard">
            <h2>Bonjour {user.username}</h2>
            {nothing && (
                <p className="dashboard-empty">
                    Rien à signaler pour le moment. Vos offres, notifications et
                    trains apparaîtront ici.
                </p>
            )}
            <div className="dashboard-cards">
                {!!data.pending_join_requests && (
                    <article className="dashboard-card dashboard-card-todo">
                        <h3>Demandes d'adhésion</h3>
                        <p>
                            {data.pending_join_requests} demande
                            {data.pending_join_requests > 1 ? "s" : ""} à
                            traiter.
                        </p>
                        {user.faction_id !== NO_FACTION_ID && (
                            <Link to={`/faction/${user.faction_id}`}>
                                Ouvrir la faction
                            </Link>
                        )}
                    </article>
                )}

                {data.unread_notifications > 0 && (
                    <article className="dashboard-card">
                        <h3>
                            Notifications non lues ({data.unread_notifications})
                        </h3>
                        <ul className="dashboard-list">
                            {data.notifications.map((n) => (
                                <li key={n.notification_id}>
                                    {n.link ? (
                                        <Link to={n.link}>{n.message}</Link>
                                    ) : (
                                        n.message
                                    )}
                                </li>
                            ))}
                        </ul>
                        <Link to="/notifications">Tout voir</Link>
                    </article>
                )}

                {data.open_offers.length > 0 && (
                    <article className="dashboard-card">
                        <h3>Mes offres ouvertes</h3>
                        <ul className="dashboard-list">
                            {data.open_offers.map((o) => (
                                <OfferLine key={o.offer_id} offer={o} />
                            ))}
                        </ul>
                        <Link to="/offers">Ouvrir le marché</Link>
                    </article>
                )}

                {data.accepted_offers.length > 0 && (
                    <article className="dashboard-card">
                        <h3>Offres acceptées récemment</h3>
                        <ul className="dashboard-list">
                            {data.accepted_offers.map((o) => (
                                <OfferLine key={o.offer_id} offer={o} />
                            ))}
                        </ul>
                        <Link to="/transactions">Mes transactions</Link>
                    </article>
                )}

                {data.train_count > 0 && (
                    <article className="dashboard-card">
                        <h3>Mes trains ({data.train_count})</h3>
                        <ul className="dashboard-list">
                            {data.trains.map((t) => (
                                <li key={t.train_id}>
                                    <Link to={`/train/${t.train_id}`}>
                                        {t.display_name}
                                    </Link>
                                </li>
                            ))}
                        </ul>
                    </article>
                )}
            </div>

            {user.faction_id !== NO_FACTION_ID && (
                <FactionAnnouncements factionId={String(user.faction_id)} />
            )}
        </div>
    );
}
