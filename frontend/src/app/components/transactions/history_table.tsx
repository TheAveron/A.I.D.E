import { useOfferHistoriesByActor } from "../../hooks/offers/offer_history";
import Username from "../users/username";
import Factionname from "../factions/factionname";
import { Offername } from "../offers/offername";
import { useMemo } from "react";
import { Pagination } from "../common/pagination";
import { usePagination } from "../../hooks/common/pagination";
import ExportCsvButton from "../common/export_button";
import { formatDateTime } from "../../utils/dates";
import {
    offerActionLabel,
    translateHistoryNote,
} from "../../utils/historynotes";

export default function HistoryTable({
    factionId,
    userId,
    HistoriesPerPage = 10,
    title = "Historique des offres",
}: {
    factionId?: string;
    userId?: string;
    HistoriesPerPage?: number;
    /** null: the page names the table already (a tab). */
    title?: string | null;
}) {
    const { offerHistories, loading, error } = useOfferHistoriesByActor({
        actorFactionId: factionId ?? null,
        actorUserId: userId ?? null,
    });

    const sortedHistories = useMemo(() => {
        const copy = [...(offerHistories || [])];

        copy.sort(
            (a, b) =>
                new Date(b.timestamp).getTime() -
                new Date(a.timestamp).getTime(),
        );

        return copy;
    }, [offerHistories]);

    const {
        pageItems: paginatedHistories,
        page,
        totalPages,
        setPage,
    } = usePagination(sortedHistories, HistoriesPerPage);

    // The same filters as the list: the file holds what the table shows
    const exportParams = new URLSearchParams();
    if (factionId !== undefined) {
        exportParams.append("actor_faction_id", factionId);
    }
    if (userId !== undefined) exportParams.append("actor_user_id", userId);

    return (
        <div className="snippet-container history-container">
            {(title || !!offerHistories?.length) && (
                <div className="info-header">
                    {title ? <h2 className="info-title">{title}</h2> : <span />}
                    {!!offerHistories?.length && (
                        <ExportCsvButton
                            url={`/history/export?${exportParams.toString()}`}
                            fallbackName="historique_offres.csv"
                        />
                    )}
                </div>
            )}
            <div className="table-container">
                <table className="card-table">
                    <thead>
                        <tr>
                            <th>Nom</th>
                            <th>Action</th>
                            <th>Utilisateur</th>
                            <th>Notes</th>
                            <th>Date</th>
                        </tr>
                    </thead>
                    <tbody>
                        {!error ? (
                            !loading ? (
                                paginatedHistories &&
                                paginatedHistories.length > 0 ? (
                                    paginatedHistories.map((offer) => (
                                        <tr key={offer.history_id}>
                                            <td data-label="Nom">
                                                <Offername
                                                    offerId={offer.offer_id}
                                                />
                                            </td>
                                            <td data-label="Action">
                                                {offerActionLabel(offer.action)}
                                            </td>
                                            <td data-label="Utilisateur">
                                                {!offer.actor_faction_id ? (
                                                    offer.actor_user_id ? (
                                                        <Username
                                                            userId={offer.actor_user_id.toString()}
                                                        />
                                                    ) : (
                                                        ""
                                                    )
                                                ) : (
                                                    <Factionname
                                                        factionId={offer.actor_faction_id.toString()}
                                                    />
                                                )}
                                            </td>
                                            <td
                                                className="card-wide"
                                                data-label="Notes"
                                            >
                                                {translateHistoryNote(offer.notes)}
                                            </td>
                                            <td data-label="Date">
                                                {formatDateTime(offer.timestamp)}
                                            </td>
                                        </tr>
                                    ))
                                ) : (
                                    <tr>
                                        <td colSpan={5}>
                                            Aucune offre publiée pour le moment.
                                        </td>
                                    </tr>
                                )
                            ) : (
                                <tr>
                                    <td colSpan={5}>
                                        Chargement de l'historique...
                                    </td>
                                </tr>
                            )
                        ) : (
                            <tr>
                                <td colSpan={5}>{error}</td>
                            </tr>
                        )}
                    </tbody>
                </table>
            </div>
            <Pagination page={page} totalPages={totalPages} setPage={setPage} />
        </div>
    );
}
