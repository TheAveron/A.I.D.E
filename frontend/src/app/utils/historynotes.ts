/**
 * The offer and currency histories, in French. The server records its notes
 * in English ("Offer created", "Accepted by alice (quantity: 3)"): the known
 * ones are translated here, anything else (a player's own reason) is shown
 * as it is.
 */

const OFFER_ACTIONS: Record<string, string> = {
    CREATED: "Création",
    UPDATED: "Modification",
    ACCEPTED: "Acceptation",
    CANCELLED: "Annulation",
};

export function offerActionLabel(action: string | null | undefined): string {
    if (!action) return "";
    return OFFER_ACTIONS[action.toUpperCase()] ?? action.toLowerCase();
}

const NOTES: [RegExp, (m: RegExpMatchArray) => string][] = [
    [/^Offer created$/, () => "Offre créée"],
    [/^Offer expired$/, () => "Offre expirée"],
    [
        /^Offer (cancelled|updated)(?: by (.+))?$/,
        (m) =>
            `Offre ${m[1] === "cancelled" ? "annulée" : "modifiée"}` +
            (m[2] ? ` par ${m[2]}` : ""),
    ],
    [
        /^Accepted by (.+) \(quantity: (\d+)\)$/,
        (m) => `Acceptée par ${m[1]} (quantité : ${m[2]})`,
    ],
    [
        /^Offer cancelled: the faction was deleted by (.+)$/,
        (m) => `Offre annulée : faction supprimée par ${m[1]}`,
    ],
    [
        /^Transaction #(\d+) cancelled by an administrator: ([\s\S]*)$/,
        (m) => `Transaction n° ${m[1]} annulée par un administrateur : ${m[2]}`,
    ],
    [
        /^Cancelled by an administrator: ([\s\S]*)$/,
        (m) => `Annulée par un administrateur : ${m[1]}`,
    ],
    [
        /^Initial value at currency creation$/,
        () => "Valeur initiale à la création de la monnaie",
    ],
];

export function translateHistoryNote(note: string | null | undefined): string {
    if (!note) return "";
    for (const [pattern, render] of NOTES) {
        const m = note.match(pattern);
        if (m) return render(m);
    }
    return note;
}
