import type { FactionEventType } from "../types/factionevents";

/** What an event of a faction's activity feed says, as a sentence. */
export function describeFactionEvent(event: FactionEventType): string {
    // A deleted account keeps its name in the event; only a missing one is unknown.
    const actor = event.actor_name ?? "Quelqu'un";
    const target = event.target_name ?? "?";
    const detail = event.detail ?? "";

    switch (event.kind) {
        case "member_joined":
            return event.actor_name
                ? `${target} a rejoint la faction (demande acceptée par ${actor})`
                : `${target} a rejoint la faction`;
        case "member_left":
            return `${actor} a quitté la faction`;
        case "member_kicked":
            return `${actor} a exclu ${target}`;
        case "member_role_changed":
            return `${actor} a donné le rôle « ${detail} » à ${target}`;
        case "leadership_transferred":
            return `${actor} a transmis la direction de la faction à ${target}`;
        case "join_requested":
            return `${target} demande à rejoindre la faction`;
        case "join_refused":
            return `${actor} a refusé la demande d'adhésion de ${target}`;
        case "role_created":
            return `${actor} a créé le rôle « ${target} »`;
        case "role_updated":
            return detail
                ? `${actor} a modifié le rôle « ${target} » (anciennement « ${detail} »)`
                : `${actor} a modifié le rôle « ${target} »`;
        case "role_deleted":
            return `${actor} a supprimé le rôle « ${target} »`;
        case "faction_created":
            return `${actor} a fondé la faction`;
        case "faction_renamed":
            return `${actor} a renommé la faction « ${detail} » en « ${target} »`;
        case "faction_description_changed":
            return `${actor} a modifié la description de la faction`;
        case "faction_admission_changed":
            return detail === "on_request"
                ? `${actor} a soumis les adhésions à validation`
                : `${actor} a ouvert la faction à tous`;
        case "faction_approved":
            return "L'administration a approuvé la faction";
        case "faction_unapproved":
            return detail
                ? `L'administration a retiré l'approbation de la faction : ${detail}`
                : "L'administration a retiré l'approbation de la faction";
        case "offer_created":
            return `${actor} a publié l'offre « ${target} » (${detail})`;
        case "offer_updated":
            return `${actor} a modifié l'offre « ${target} »`;
        case "offer_cancelled":
            return `${actor} a annulé l'offre « ${target} »`;
        case "offer_cancelled_by_admin":
            return `Un administrateur a annulé l'offre « ${target} » : ${detail}`;
        case "offer_sold":
            return `${actor} a accepté l'offre « ${target} » de la faction (${detail})`;
        case "offer_bought":
            return `${actor} a accepté l'offre « ${target} » au nom de la faction (${detail})`;
        case "document_created":
            return `${actor} a créé le document « ${target} »`;
        case "document_updated":
            return `${actor} a modifié le document « ${target} »`;
        case "document_deleted":
            return `${actor} a supprimé le document « ${target} »`;
        case "document_restored":
            return detail
                ? `${actor} a restauré la version ${detail} du document « ${target} »`
                : `${actor} a restauré le document supprimé « ${target} »`;
        default:
            return event.kind;
    }
}
