import { useFactionActivity } from "../../hooks/factions/activity";
import { useMe } from "../../hooks/users/me";
import { describeFactionEvent } from "../../utils/factionevents";

/**
 * What happened in the faction (members, roles, offers, documents), for its
 * members only. Join requests appear only for those who handle members: the
 * API leaves them out for the others.
 */
export default function FactionActivity({ factionId }: { factionId: string }) {
    const { user } = useMe();
    const isMember = !!user && user.faction_id === Number(factionId);
    const { events, loading, error, hasMore, loadingMore, more, refresh } =
        useFactionActivity(isMember ? factionId : null);

    if (!isMember) return null;

    return (
        <div className="snippet-container activity-container">
            <h2>Activité</h2>
            <button type="button" className="button" onClick={refresh}>
                Actualiser
            </button>
            {error && <p role="alert">{error}</p>}
            <div className="table-container">
                <table>
                    <thead>
                        <tr>
                            <th>Date</th>
                            <th>Événement</th>
                        </tr>
                    </thead>
                    <tbody>
                        {loading && events.length === 0 ? (
                            <tr>
                                <td colSpan={2}>Chargement de l'activité...</td>
                            </tr>
                        ) : events.length === 0 ? (
                            <tr>
                                <td colSpan={2}>
                                    Aucune activité pour l'instant.
                                </td>
                            </tr>
                        ) : (
                            events.map((event) => (
                                <tr key={event.event_id}>
                                    <td>
                                        {new Date(
                                            event.created_at,
                                        ).toLocaleString()}
                                    </td>
                                    <td>{describeFactionEvent(event)}</td>
                                </tr>
                            ))
                        )}
                    </tbody>
                </table>
            </div>
            {hasMore && (
                <button
                    type="button"
                    className="button"
                    disabled={loadingMore}
                    onClick={more}
                >
                    {loadingMore ? "Chargement..." : "Voir plus"}
                </button>
            )}
        </div>
    );
}
