import { useFactionApproval } from "../../hooks/factions/approval";
import { formatDate } from "../../utils/dates";

/**
 * What an unapproved faction may not do yet, on its own page: shown to its
 * members (and admins) only, the others just read "en attente d'approbation"
 * under its name. Same list as the API (misc.check_faction_approved).
 */
export default function FactionApprovalNotice({
    factionId,
}: {
    factionId: number;
}) {
    const { approval } = useFactionApproval(factionId);
    if (!approval || approval.state === "approved") return null;

    const suspended = approval.state === "suspended";
    return (
        <div className="approval-notice" role="status">
            <h2>
                {suspended
                    ? "Approbation retirée par l'équipe"
                    : "En attente d'approbation par l'équipe"}
            </h2>
            {suspended ? (
                <p>
                    {approval.since &&
                        `Depuis le ${formatDate(approval.since)}. `}
                    {approval.note
                        ? `Motif : ${approval.note}`
                        : "Aucun motif n'a été donné : contactez l'équipe du serveur."}
                </p>
            ) : (
                <p>
                    Un administrateur doit approuver la faction avant qu'elle
                    puisse agir sur l'économie et la carte. Vous pouvez déjà
                    préparer la faction.
                </p>
            )}
            <div className="approval-notice-lists">
                <div>
                    <h3>Bloqué jusqu'à l'approbation</h3>
                    <ul>
                        <li>créer ou gérer une monnaie</li>
                        <li>
                            publier ou accepter des offres au nom de la faction
                        </li>
                        <li>
                            territoires et marqueurs de la faction sur la carte
                        </li>
                        <li>salon et journal sur Discord</li>
                        <li>posséder des trains ou des lignes</li>
                    </ul>
                </div>
                <div>
                    <h3>Toujours possible</h3>
                    <ul>
                        <li>accueillir des membres, gérer les rôles</li>
                        <li>description, couleur, emblème</li>
                        <li>documents et annonces internes</li>
                        <li>acheter et vendre en son propre nom</li>
                    </ul>
                </div>
            </div>
            {suspended && (
                <p>
                    Les offres ouvertes de la faction sont retirées du marché
                    sans être annulées : elles reviendront avec l'approbation.
                    Vous pouvez toujours les annuler.
                </p>
            )}
        </div>
    );
}
