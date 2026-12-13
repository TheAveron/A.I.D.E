import { Link } from "react-router";

import { useFollows } from "../../hooks/follows/follows";
import type { FollowTarget, FollowType } from "../../types/follows";

const GROUPS: { target: FollowTarget; label: string }[] = [
    { target: "line", label: "Lignes" },
    { target: "station", label: "Gares" },
    { target: "faction", label: "Factions" },
];

/**
 * The lines, stations and factions the player follows, each with a way to
 * stop. Following is done from their own pages.
 */
export default function FollowsPanel() {
    const { follows, loading, error, actionError, remove } = useFollows();

    return (
        <div className="snippet-container follows-panel">
            <h2>Suivis</h2>
            <p className="admin-note">
                Suivez une ligne, une gare ou une faction depuis sa page (bouton
                « Suivre ») pour être notifié de ses perturbations, ou des
                annonces publiques et événements de la faction. Où vous recevez
                ces notifications se règle plus bas.
            </p>
            {error ? (
                <p role="alert">{error}</p>
            ) : loading ? (
                <p>Chargement...</p>
            ) : follows.length === 0 ? (
                <p>Vous ne suivez rien pour l&apos;instant.</p>
            ) : (
                GROUPS.map(({ target, label }) => {
                    const rows = follows.filter((f) => f.target === target);
                    if (rows.length === 0) return null;
                    return (
                        <div key={target} className="follows-group">
                            <h3>{label}</h3>
                            <ul className="follows-list">
                                {rows.map((f) => (
                                    <FollowRow
                                        key={f.key}
                                        follow={f}
                                        onRemove={() => remove(f)}
                                    />
                                ))}
                            </ul>
                        </div>
                    );
                })
            )}
            {actionError && <p role="alert">{actionError}</p>}
        </div>
    );
}

function FollowRow({
    follow,
    onRemove,
}: {
    follow: FollowType;
    onRemove: () => void;
}) {
    return (
        <li>
            <Link to={follow.link}>{follow.name}</Link>
            <button
                type="button"
                className="button button-quiet"
                aria-label={`Ne plus suivre ${follow.name}`}
                onClick={onRemove}
            >
                Ne plus suivre
            </button>
        </li>
    );
}
