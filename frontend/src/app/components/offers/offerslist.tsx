import { useEffect, useState, useMemo } from "react";
import { Link } from "react-router";

import { NewOffer } from "./newoffer";
import OfferWatches from "./offer_watches";
import { useOffersList } from "../../hooks/offers/offers";

import type { OfferType } from "../../types/offers";
import type { UserType } from "../../types/users";
import { AcceptOfferButton } from "./acceptoffer";
import { useMe } from "../../hooks/users/me";
import { useRole } from "../../hooks/factions/role";
import { ManageOfferButtons } from "./manageoffer";
import ToolbarPanels from "../network/toolbar_panels";
import { formatExpiry } from "../../utils/expiry";
import { formatAmount } from "../../utils/numbers";

import SortControl from "../common/sort_control";
import { sortSummary, type SortOption } from "../common/sort_utils";

const STATUS_LABELS: Record<string, string> = {
    OPEN: "Ouvert",
    CLOSED: "Complétée",
    CANCELLED: "Annulée",
};

const STATUS_CLASSES: Record<string, string> = {
    OPEN: "status open",
    CLOSED: "status closed",
    CANCELLED: "status cancelled",
};

const SERVER_OFFER_LIMIT = 200;

/** Who an offer comes from: its faction, or the player who published it. */
function OfferAuthor({ offer }: { offer: OfferType }) {
    if (offer.faction_id !== null && offer.faction_id !== undefined) {
        return (
            <Link to={`/faction/${offer.faction_id}`}>
                {offer.faction_name ?? "Faction"}
            </Link>
        );
    }
    if (offer.user_id !== null && offer.user_id !== undefined) {
        return (
            <Link to={`/user/${offer.user_id}`}>
                {offer.user_name ?? "Joueur"}
            </Link>
        );
    }
    return <>-</>;
}

function OfferRow({
    offer,
    user,
    canManage,
    showAuthor,
    onAccepted,
    onChanged,
}: {
    offer: OfferType;
    user: UserType | null;
    /** Not on a player's or a faction's page: they are its author. */
    showAuthor: boolean;
    // Whether the viewer may change or cancel this offer
    canManage: boolean;
    onAccepted: () => void;
    onChanged: () => void;
}) {
    return (
        <tr>
            <td data-label="Type">
                {offer.offer_type === "BUY" ? "Achat" : "Vente"}
            </td>
            <td data-label="Statut">
                <span className={STATUS_CLASSES[offer.status] || "status"}>
                    {STATUS_LABELS[offer.status] || offer.status}
                </span>
                {offer.status === "OPEN" && offer.expires_at && (
                    <small> jusqu'au {formatExpiry(offer.expires_at)}</small>
                )}
            </td>
            <td data-label="Item" className="offer-item card-title">
                {offer.item_description}
                {offer.offer_type === "BUY" && offer.delivery_address && (
                    <small title="Adresse de livraison de l'acheteur">
                        {" "}
                        📦 {offer.delivery_address}
                    </small>
                )}
                {offer.is_private && (
                    <span
                        className="status"
                        title="Visible seulement par les destinataires"
                    >
                        {" "}
                        🔒 Privée
                    </span>
                )}
            </td>
            {showAuthor && (
                <td data-label="De">
                    <OfferAuthor offer={offer} />
                </td>
            )}
            <td data-label="Quantité">
                {offer.status === "OPEN" ? offer.quantity : offer.init_quantity}
            </td>
            <td data-label="Prix par unité">
                {formatAmount(offer.price_per_unit)} {offer.currency_name}
            </td>
            <td data-label="Création">
                {new Date(offer.created_at).toLocaleDateString("fr-FR", {
                    day: "2-digit",
                    month: "short",
                    year: "numeric",
                })}
            </td>
            <td className="offer-actions card-actions">
                {offer.status === "OPEN" &&
                offer.user_id !== user?.user_id &&
                (offer.faction_id == null ||
                    offer.faction_id !== user?.faction_id) ? (
                    <AcceptOfferButton
                        offerId={offer.offer_id}
                        offerQuantity={offer.quantity}
                        offerType={offer.offer_type}
                        offerUserId={offer.user_id}
                        offerFactionId={offer.faction_id}
                        offerDeliveryAddress={offer.delivery_address}
                        onAccepted={onAccepted}
                    />
                ) : (
                    <></>
                )}
                {offer.status === "OPEN" && canManage && (
                    <ManageOfferButtons
                        key={`${offer.price_per_unit}/${offer.quantity}`}
                        offer={offer}
                        onChanged={onChanged}
                    />
                )}
            </td>
        </tr>
    );
}

const SORT_OPTIONS: SortOption<"price" | "date">[] = [
    { value: "date", label: "Date" },
    { value: "price", label: "Prix" },
];

export default function OfferList({
    userId,
    factionId,
    offersPerPage = 10,
    canCreate = true,
    title = "Liste des offres",
}: {
    userId?: string | null;
    factionId?: string | null;
    offersPerPage?: number;
    // Whether to offer creating one here: not on another player's or
    // another faction's page, where the new offer wouldn't show up
    canCreate?: boolean;
    /** null: the page's own header already names the list (the market). */
    title?: string | null;
}) {
    const showAuthor = !userId && !factionId;
    const columns = showAuthor ? 8 : 7;
    const [search, setSearch] = useState("");
    // The text is sent to the server once typing pauses
    const [searchSent, setSearchSent] = useState("");
    const [typeFilter, setTypeFilter] = useState("");
    const [minPrice, setMinPrice] = useState("");
    const [maxPrice, setMaxPrice] = useState("");
    const [statusFilter, setStatusFilter] = useState("");
    const [currencyFilter, setCurrencyFilter] = useState("");
    const [knownCurrencies, setKnownCurrencies] = useState<string[]>([]);
    const [sortBy, setSortBy] = useState<"price" | "date" | null>(null);
    const [sortDirection, setSortDirection] = useState<"asc" | "desc">("asc");
    const [page, setPage] = useState(1);

    const { user } = useMe();
    const { role } = useRole(user?.role_id ?? null);
    // Same rule as the API: one's own offers, or one's faction's with create_offers
    const canManageOffer = (offer: OfferType) =>
        !!user &&
        (offer.user_id === user.user_id ||
            (offer.faction_id != null &&
                offer.faction_id === user.faction_id &&
                !!role?.create_offers &&
                role.faction_id === user.faction_id));

    useEffect(() => {
        const timer = setTimeout(() => setSearchSent(search), 300);
        return () => clearTimeout(timer);
    }, [search]);

    const { offers, loading, error, refresh } = useOffersList({
        currency: currencyFilter || undefined,
        status: statusFilter || undefined,
        offerType: typeFilter || undefined,
        search: searchSent,
        minPrice,
        maxPrice,
        userId,
        factionId,
    });

    // A currency seen in a list of offers stays in the filter choices. Added
    // during render (React's "adjust state when a prop changes"), not in an
    // effect, and only when one is missing, so it settles at once.
    const newCurrencies = (offers ?? [])
        .map((offer) => offer.currency_name)
        .filter((name) => !knownCurrencies.includes(name));
    if (newCurrencies.length > 0) {
        setKnownCurrencies(
            [...new Set([...knownCurrencies, ...newCurrencies])].sort((a, b) =>
                a.localeCompare(b),
            ),
        );
    }

    const sortedOffers = useMemo(() => {
        const copy = [...(offers ?? [])];

        if (sortBy === "price") {
            copy.sort((a, b) => a.price_per_unit - b.price_per_unit);
        } else if (sortBy === "date") {
            copy.sort(
                (a, b) =>
                    new Date(a.created_at).getTime() -
                    new Date(b.created_at).getTime(),
            );
        }
        return sortDirection === "asc" ? copy : copy.reverse();
    }, [offers, sortBy, sortDirection]);

    const totalPages = Math.ceil(sortedOffers.length / offersPerPage);

    const currentPage = Math.min(page, Math.max(totalPages, 1));

    const paginatedOffers = useMemo(() => {
        const start = (currentPage - 1) * offersPerPage;
        return sortedOffers.slice(start, start + offersPerPage);
    }, [sortedOffers, currentPage, offersPerPage]);

    return (
        <div className="snippet-container offers-container">
            {(title || canCreate) && (
                <div className="offers-header">
                    {title && <h2>{title}</h2>}
                    {canCreate && <NewOffer onCreated={refresh} />}
                </div>
            )}

            <ToolbarPanels
                activeFilters={
                    [
                        typeFilter,
                        minPrice,
                        maxPrice,
                        statusFilter,
                        currencyFilter,
                    ].filter(Boolean).length
                }
                sortSummary={sortSummary(SORT_OPTIONS, sortBy, sortDirection)}
                search={
                    <input
                        type="text"
                        placeholder="Rechercher un item..."
                        value={search}
                        onChange={(e) => {
                            setSearch(e.target.value);
                            setPage(1);
                        }}
                    />
                }
                filters={
                    <>
                        <select
                            aria-label="Filtrer par type"
                            value={typeFilter}
                            onChange={(event) => {
                                setTypeFilter(event.target.value);
                                setPage(1);
                            }}
                        >
                            <option value="">Achats et ventes</option>
                            <option value="SELL">Ventes</option>
                            <option value="BUY">Achats</option>
                        </select>
                        <input
                            type="number"
                            min="0"
                            step="any"
                            aria-label="Prix minimum"
                            placeholder="Prix min"
                            value={minPrice}
                            onChange={(e) => {
                                setMinPrice(e.target.value);
                                setPage(1);
                            }}
                        />
                        <input
                            type="number"
                            min="0"
                            step="any"
                            aria-label="Prix maximum"
                            placeholder="Prix max"
                            value={maxPrice}
                            onChange={(e) => {
                                setMaxPrice(e.target.value);
                                setPage(1);
                            }}
                        />
                        <select
                            aria-label="Filtrer par statut"
                            value={statusFilter}
                            onChange={(event) => {
                                setStatusFilter(event.target.value);
                                setPage(1);
                            }}
                        >
                            <option value="">Tous les statuts</option>
                            <option value="OPEN">Ouvertes</option>
                            <option value="CLOSED">Complétées</option>
                            <option value="CANCELLED">Annulées</option>
                        </select>
                        <select
                            aria-label="Filtrer par monnaie"
                            value={currencyFilter}
                            onChange={(event) => {
                                setCurrencyFilter(event.target.value);
                                setPage(1);
                            }}
                        >
                            <option value="">Toutes les monnaies</option>
                            {knownCurrencies.map((currency) => (
                                <option key={currency} value={currency}>
                                    {currency}
                                </option>
                            ))}
                        </select>
                    </>
                }
                sort={
                    <SortControl
                        options={SORT_OPTIONS}
                        value={sortBy}
                        direction={sortDirection}
                        noneLabel="Par défaut"
                        defaultDirection={(value) =>
                            value === "date" ? "desc" : "asc"
                        }
                        onChange={(value, direction) => {
                            setSortBy(value);
                            setSortDirection(direction);
                            setPage(1);
                        }}
                    />
                }
            />

            {canCreate && user && (
                <details className="offer-watches-details">
                    <summary>Mes alertes</summary>
                    <OfferWatches
                        currencies={knownCurrencies}
                        suggestion={{
                            keyword: search,
                            offerType: typeFilter,
                            currency: currencyFilter,
                        }}
                    />
                </details>
            )}

            <div className="table-container">
                <table className="offers-table card-table">
                    <thead>
                        <tr>
                            <th>Type</th>
                            <th>Statut</th>
                            <th>Item</th>
                            {showAuthor && <th>De</th>}
                            <th>Quantité</th>
                            <th>Prix par unité</th>
                            <th>Création</th>
                            <th>Action</th>
                        </tr>
                    </thead>
                    <tbody>
                        {error ? (
                            <tr>
                                <td colSpan={columns} style={{ color: "red" }}>
                                    Erreur lors du chargement des offres.
                                    <button
                                        type="button"
                                        className="button button-quiet"
                                        onClick={refresh}
                                    >
                                        Réessayer
                                    </button>
                                </td>
                            </tr>
                        ) : loading ? (
                            <tr>
                                <td colSpan={columns}>Chargement des offres...</td>
                            </tr>
                        ) : paginatedOffers.length > 0 ? (
                            paginatedOffers.map((offer) => (
                                <OfferRow
                                    key={offer.offer_id}
                                    offer={offer}
                                    user={user}
                                    canManage={canManageOffer(offer)}
                                    showAuthor={showAuthor}
                                    onAccepted={refresh}
                                    onChanged={refresh}
                                />
                            ))
                        ) : (
                            <tr className="empty-state">
                                <td colSpan={columns}>Aucune offre disponible.</td>
                            </tr>
                        )}
                    </tbody>
                </table>
            </div>

            {(offers?.length ?? 0) >= SERVER_OFFER_LIMIT && (
                <p className="empty-state">
                    Seules les {SERVER_OFFER_LIMIT} offres les plus récentes
                    sont affichées : affinez avec les filtres.
                </p>
            )}

            {totalPages > 1 && (
                <div className="pagination-controls">
                    <button
                        onClick={() => setPage(Math.max(currentPage - 1, 1))}
                        disabled={currentPage === 1}
                        className="button"
                    >
                        Précédent
                    </button>
                    <span>
                        Page {currentPage} / {totalPages}
                    </span>
                    <button
                        onClick={() =>
                            setPage(Math.min(currentPage + 1, totalPages))
                        }
                        disabled={currentPage >= totalPages}
                        className="button"
                    >
                        Suivant
                    </button>
                </div>
            )}
        </div>
    );
}
