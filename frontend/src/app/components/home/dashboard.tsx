import { Link } from "react-router";

import LineStatusBadge from "../network/line_status_badge";
import { useApiGet } from "../../utils/useapiget";
import { formatExpiry } from "../../utils/expiry";
import { useFactionAnnouncements } from "../../hooks/announcements/announcements";
import { useFaction } from "../../hooks/factions/faction";
import { useLineNotices } from "../../hooks/network/linenotices";
import { useMe } from "../../hooks/users/me";
import type { DashboardOffer, DashboardType } from "../../types/dashboard";

const NO_FACTION_NAME = "Sans Faction";
// Lines of the network card; the rest are counted
const NOTICES_SHOWN = 3;
const FACTION_ANNOUNCEMENTS_SHOWN = 2;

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

/** The lines that do not run normally right now, or "all clear". */
function NetworkCard() {
    const { notices, error } = useLineNotices();
    if (error) return null;
    const current = notices.filter((n) => n.active);

    return (
        <article className="dashboard-card">
            <h3>État du réseau</h3>
            {current.length === 0 ? (
                <p className="dashboard-ok">
                    ✓ Toutes les lignes circulent normalement.
                </p>
            ) : (
                <ul className="dashboard-list">
                    {current.slice(0, NOTICES_SHOWN).map((n) => (
                        <li key={n.notice_id}>
                            <span className="dashboard-notice-head">
                                <LineStatusBadge status={n.status} />
                                <Link to={`/line/${encodeURIComponent(n.line_code)}`}>
                                    Ligne {n.line_code}
                                </Link>
                            </span>
                            <small>{n.message}</small>
                        </li>
                    ))}
                </ul>
            )}
            {current.length > NOTICES_SHOWN && (
                <small>
                    et {current.length - NOTICES_SHOWN} autre
                    {current.length - NOTICES_SHOWN > 1 ? "s" : ""}
                </small>
            )}
            <Link to="/network">Plan du réseau</Link>
        </article>
    );
}

/** The player's faction and its latest announcements, or how to join one. */
function FactionCard({ factionId }: { factionId: number }) {
    const { faction } = useFaction(String(factionId));
    const inFaction = !!faction && faction.name !== NO_FACTION_NAME;
    const { announcements } = useFactionAnnouncements(
        inFaction ? String(factionId) : null,
        false,
    );
    if (!faction) return null;

    if (!inFaction) {
        return (
            <article className="dashboard-card">
                <h3>Ma faction</h3>
                <p>
                    Vous n'avez pas encore de faction. Rejoignez-en une pour
                    commercer en son nom et partager sa monnaie.
                </p>
                <Link to="/factions">Trouver une faction</Link>
            </article>
        );
    }

    return (
        <article className="dashboard-card">
            <h3>{faction.name}</h3>
            {announcements.length === 0 ? (
                <p className="dashboard-muted">Aucune annonce de la faction.</p>
            ) : (
                <ul className="dashboard-list">
                    {announcements
                        .slice(0, FACTION_ANNOUNCEMENTS_SHOWN)
                        .map((a) => (
                            <li key={a.announcement_id}>
                                <span>
                                    {a.pinned && "📌 "}
                                    {a.title}
                                </span>
                                <small>
                                    {new Date(a.created_at).toLocaleDateString(
                                        "fr-FR",
                                        { day: "numeric", month: "long" },
                                    )}
                                </small>
                            </li>
                        ))}
                </ul>
            )}
            <Link to={`/faction/${factionId}`}>Ouvrir la faction</Link>
        </article>
    );
}

/**
 * The logged-in player's home: a greeting with shortcuts, then what needs
 * their attention (requests, notifications, the network), then their faction,
 * offers and trains.
 */
export default function Dashboard() {
    const { user } = useMe();
    const { data, error } = useApiGet<DashboardType>(
        "/me/dashboard",
        "Impossible de charger votre tableau de bord",
    );

    if (!user) return null;

    return (
        <div className="dashboard">
            <div className="dashboard-head">
                <h1>Bonjour {user.username}</h1>
                <div className="dashboard-shortcuts">
                    <Link className="button" to="/actual">
                        Ouvrir la carte
                    </Link>
                    <Link className="button button-quiet" to="/offers">
                        Marché
                    </Link>
                    <Link className="button button-quiet" to="/network">
                        Plan du réseau
                    </Link>
                </div>
            </div>
            {error && <p role="alert">{error}</p>}
            <div className="dashboard-cards">
                {!!data?.pending_join_requests && (
                    <article className="dashboard-card dashboard-card-todo">
                        <h3>Demandes d'adhésion</h3>
                        <p>
                            {data.pending_join_requests} demande
                            {data.pending_join_requests > 1 ? "s" : ""} à
                            traiter.
                        </p>
                        {user.faction_id !== null && (
                            <Link to={`/faction/${user.faction_id}/membres`}>
                                Voir les demandes
                            </Link>
                        )}
                    </article>
                )}

                {!!data && data.unread_notifications > 0 && (
                    <article className="dashboard-card">
                        <h3>
                            Notifications non lues ({data.unread_notifications})
                        </h3>
                        <ul className="dashboard-list">
                            {data.notifications.slice(0, 4).map((n) => (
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

                <NetworkCard />

                {user.faction_id !== null && (
                    <FactionCard factionId={user.faction_id} />
                )}

                {!!data && data.open_offers.length > 0 && (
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

                {!!data && data.accepted_offers.length > 0 && (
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

                {!!data && data.train_count > 0 && (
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
        </div>
    );
}
