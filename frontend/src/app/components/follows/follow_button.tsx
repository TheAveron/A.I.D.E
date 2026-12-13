import { useFollow } from "../../hooks/follows/follows";
import type { FollowTarget } from "../../types/follows";

const WHAT: Record<FollowTarget, string> = {
    line: "cette ligne",
    station: "cette gare",
    faction: "cette faction",
};

const TOLD: Record<FollowTarget, string> = {
    line: "Être notifié des perturbations, travaux et fermetures de la ligne",
    station:
        "Être notifié des perturbations, travaux et fermetures des lignes qui desservent la gare",
    faction:
        "Être notifié des annonces publiques et des événements de la faction",
};

/**
 * Follow or stop following a line, a station or a faction. What arrives,
 * and where (site, Discord), is chosen in the settings.
 */
export default function FollowButton({
    target,
    targetKey,
}: {
    target: FollowTarget;
    /** A line's code, or the id of a station or a faction */
    targetKey: string;
}) {
    const { following, ready, busy, error, toggle } = useFollow(
        target,
        targetKey,
    );
    if (!ready) return null;

    return (
        <>
            <button
                type="button"
                className={following ? "button button-quiet" : "button"}
                aria-pressed={following}
                title={
                    following ? `Ne plus suivre ${WHAT[target]}` : TOLD[target]
                }
                disabled={busy}
                onClick={toggle}
            >
                {following ? "✓ Suivi" : "Suivre"}
            </button>
            {error && <p role="alert">{error}</p>}
        </>
    );
}
