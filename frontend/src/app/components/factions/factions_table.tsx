import { Link } from "react-router";
import type { FactionType } from "../../types/factions";
import { useMe } from "../../hooks/users/me";
import { useRole } from "../../hooks/factions/role";
import { UpdateFactionButton } from "./joinfaction";
import { RequestJoinButton } from "./requestjoin";
import { isLeaderRole } from "../../utils/roles";
import FactionEmblem from "./faction_emblem";

type Props = {
    factions: FactionType[];
    memberCounts: Record<string, number>;
    // The name of each faction's currency (null: still loading, undefined:
    // not shown, for visitors)
    currencyByFaction: Record<number, string> | null | undefined;
    // The viewer's faction, left when joining another (null: none to leave)
    currentFactionName: string | null;
    // Called once the user has joined a faction
    onJoined: () => void;
    loading: boolean;
    error: string | null;
    page: number;
    totalPages: number;
    setPage: (val: number) => void;
    onRetry: () => void;
};

export default function FactionTable({
    factions,
    memberCounts,
    currencyByFaction,
    currentFactionName,
    onJoined,
    loading,
    error,
    page,
    totalPages,
    setPage,
    onRetry,
}: Props) {
    const next = () => setPage(Math.min(page + 1, totalPages));
    const prev = () => setPage(Math.max(page - 1, 1));

    const { user, refresh: refreshMe } = useMe();
    const { role } = useRole(user?.role_id ?? null);

    // A leader can't leave their faction (hand it over first): nothing to
    // join; a visitor has to log in first
    const showActions = !!user && !isLeaderRole(role);
    const showCurrency = currencyByFaction !== undefined;
    const columns = 4 + (showActions ? 1 : 0) + (showCurrency ? 1 : 0);

    return (
        <div className="table-container">
            <table className="card-table">
                <thead>
                    <tr>
                        <th>Nom</th>
                        <th>Description</th>
                        <th>Nombre de membres</th>
                        {showCurrency && <th>Monnaie</th>}
                        <th>Statut</th>
                        {showActions && <th>Action</th>}
                    </tr>
                </thead>
                <tbody>
                    {error ? (
                        <tr>
                            <td colSpan={columns} style={{ color: "red" }}>
                                {error}
                                <button type="button" onClick={onRetry}>
                                    Réessayer
                                </button>
                            </td>
                        </tr>
                    ) : loading ? (
                        <tr>
                            <td colSpan={columns}>
                                Chargement des factions...
                            </td>
                        </tr>
                    ) : factions.length === 0 ? (
                        <tr>
                            <td colSpan={columns} className="empty-state">
                                Aucune faction trouvée.
                            </td>
                        </tr>
                    ) : (
                        factions.map((faction) => {
                            return (
                                <tr key={faction.faction_id}>
                                    <td data-label="Nom">
                                        <Link
                                            to={`/faction/${faction.faction_id}`}
                                            className="faction-name-with-emblem"
                                        >
                                            <FactionEmblem
                                                name={faction.name}
                                                color={faction.color}
                                                emblemUrl={faction.emblem_url}
                                            />
                                            {faction.name}
                                        </Link>
                                    </td>
                                    <td
                                        data-label="Description"
                                        className="faction-description card-wide"
                                    >
                                        {faction.description?.trim() ||
                                            "Pas de description"}
                                    </td>
                                    <td data-label="Membres">
                                        {memberCounts[faction.faction_id] ?? 0}
                                    </td>
                                    {currencyByFaction !== undefined && (
                                        <td data-label="Monnaie">
                                            {currencyByFaction === null
                                                ? "Chargement..."
                                                : (currencyByFaction[
                                                      faction.faction_id
                                                  ] ?? "Pas de monnaie")}
                                        </td>
                                    )}
                                    <td data-label="Statut">
                                        <div
                                            className={`status ${
                                                faction.is_approved
                                                    ? "approved"
                                                    : "not-approved"
                                            }`}
                                        >
                                            {faction.is_approved
                                                ? "Validée \u2705"
                                                : "En attente \u23f3"}
                                        </div>
                                    </td>
                                    {showActions && (
                                        <td className="card-actions">
                                            {user &&
                                                user.faction_id !=
                                                    faction.faction_id &&
                                                (faction.requires_approval ? (
                                                    <RequestJoinButton
                                                        factionId={
                                                            faction.faction_id
                                                        }
                                                    />
                                                ) : (
                                                    <UpdateFactionButton
                                                        userId={user.user_id}
                                                        factionId={
                                                            faction.faction_id
                                                        }
                                                        factionName={
                                                            faction.name
                                                        }
                                                        currentFactionName={
                                                            currentFactionName
                                                        }
                                                        onUpdate={() => {
                                                            refreshMe();
                                                            onJoined();
                                                        }}
                                                    />
                                                ))}
                                        </td>
                                    )}
                                </tr>
                            );
                        })
                    )}
                </tbody>
            </table>
            {totalPages > 1 && (
                <div className="pagination">
                    <button onClick={prev} disabled={page === 1}>
                        ◀ Précédent
                    </button>
                    <span>
                        Page {page} / {totalPages}
                    </span>
                    <button onClick={next} disabled={page === totalPages}>
                        Suivant ▶
                    </button>
                </div>
            )}
        </div>
    );
}
