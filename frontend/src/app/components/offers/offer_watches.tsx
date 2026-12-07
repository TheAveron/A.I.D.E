import { useState } from "react";

import { useOfferWatches } from "../../hooks/offers/offer_watches";
import type { OfferTypeLiteral } from "../../types/offers";

const MAX_WATCHES = 20;

const TYPE_LABELS: Record<OfferTypeLiteral, string> = {
    SELL: "ventes",
    BUY: "achats",
};

/** What an alert watches, in words. */
function describe(w: {
    offer_type: OfferTypeLiteral | null;
    currency_name: string | null;
}): string {
    return [
        w.offer_type ? TYPE_LABELS[w.offer_type] : "achats et ventes",
        w.currency_name ?? "toutes monnaies",
    ].join(" · ");
}

/**
 * "Mes alertes": the searches the player is told about. A new matching offer
 * sends a notification, at most one per alert and per hour.
 */
export default function OfferWatches({
    currencies,
    suggestion,
}: {
    currencies: string[];
    /** The market's current search, offered as a ready-made alert. */
    suggestion: {
        keyword: string;
        offerType: string;
        currency: string;
    };
}) {
    const { watches, loading, error, actionError, add, remove } =
        useOfferWatches();
    const [keyword, setKeyword] = useState("");
    const [offerType, setOfferType] = useState("");
    const [currency, setCurrency] = useState("");

    const create = (k: string, t: string, c: string) =>
        add({
            keyword: k.trim(),
            offer_type: (t || null) as OfferTypeLiteral | null,
            currency_name: c || null,
        });

    const canFollow = suggestion.keyword.trim().length > 0;

    return (
        <div className="offer-watches">
            <p className="offer-watches-help">
                Recevez une notification quand une offre qui vous est
                destinée contient votre mot-clé (une par alerte et par heure
                au plus, {MAX_WATCHES} alertes maximum).
            </p>
            {error && <p role="alert">{error}</p>}
            {actionError && <p role="alert">{actionError}</p>}

            {canFollow && (
                <button
                    type="button"
                    onClick={() =>
                        void create(
                            suggestion.keyword,
                            suggestion.offerType,
                            suggestion.currency,
                        )
                    }
                >
                    Suivre cette recherche : « {suggestion.keyword.trim()} »
                </button>
            )}

            <form
                className="offer-watches-form"
                onSubmit={(e) => {
                    e.preventDefault();
                    void create(keyword, offerType, currency).then((ok) => {
                        if (ok) setKeyword("");
                    });
                }}
            >
                <input
                    type="text"
                    aria-label="Mot-clé de l'alerte"
                    placeholder="Mot-clé (ex. diamant)"
                    maxLength={100}
                    required
                    value={keyword}
                    onChange={(e) => setKeyword(e.target.value)}
                />
                <select
                    aria-label="Type d'offre"
                    value={offerType}
                    onChange={(e) => setOfferType(e.target.value)}
                >
                    <option value="">Achats et ventes</option>
                    <option value="SELL">Ventes</option>
                    <option value="BUY">Achats</option>
                </select>
                <select
                    aria-label="Monnaie"
                    value={currency}
                    onChange={(e) => setCurrency(e.target.value)}
                >
                    <option value="">Toutes les monnaies</option>
                    {currencies.map((c) => (
                        <option key={c} value={c}>
                            {c}
                        </option>
                    ))}
                </select>
                <button type="submit" disabled={!keyword.trim()}>
                    Ajouter l'alerte
                </button>
            </form>

            {loading ? (
                <p>Chargement...</p>
            ) : watches.length === 0 ? (
                <p>Aucune alerte.</p>
            ) : (
                <ul className="offer-watches-list">
                    {watches.map((w) => (
                        <li key={w.watch_id}>
                            <span>
                                <strong>{w.keyword}</strong>{" "}
                                <small>{describe(w)}</small>
                            </span>
                            <button
                                type="button"
                                aria-label={`Supprimer l'alerte « ${w.keyword} »`}
                                onClick={() => void remove(w.watch_id)}
                            >
                                Supprimer
                            </button>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    );
}
