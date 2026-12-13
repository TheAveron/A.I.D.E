import axios from "axios";
import { useState } from "react";
import { Link } from "react-router";

import { useStations } from "../../hooks/network/stations";
import { getErrorMessage } from "../../utils/apierror";
import type { LineStationType, LineStopType } from "../../types/trains";

/** "Quai 1 vers Gamma · Quai 2 vers Alpha", or nothing when none is set. */
function platformsText(
    stop: LineStopType | undefined,
    firstName: string,
    lastName: string,
): string {
    if (!stop) return "";
    const parts: string[] = [];
    if (stop.platform_to_last) {
        parts.push(`Quai ${stop.platform_to_last.name} vers ${lastName}`);
    }
    if (stop.platform_to_first) {
        parts.push(`Quai ${stop.platform_to_first.name} vers ${firstName}`);
    }
    return parts.join(" · ");
}

/**
 * The stations of a line, in order: the first and the last are its ends,
 * with the platform of each direction when it is known. Those who may change
 * the line open the editing tools with a button; the new order is saved in
 * one go.
 */
export default function LineStopsEditor({
    code,
    lineStops,
    canManage,
    onChanged,
}: {
    code: string;
    lineStops: LineStopType[];
    canManage: boolean;
    onChanged: () => void;
}) {
    const stops: LineStationType[] = lineStops.map((s) => s.station);
    const { stations } = useStations();
    // null: nothing edited, the stops of the line are shown as they are
    const [draft, setDraft] = useState<LineStationType[] | null>(null);
    const [toAdd, setToAdd] = useState("");
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");
    const [editing, setEditing] = useState(false);
    const canEdit = canManage && editing;

    const shown = draft ?? stops;
    // A line may come back to a station (A - B - C - B), not stay there
    const last = shown[shown.length - 1];
    const available = stations.filter((s) => s.station_id !== last?.station_id);
    const repeatsInARow = shown.some(
        (s, i) => i > 0 && shown[i - 1].station_id === s.station_id,
    );

    const edit = (change: (list: LineStationType[]) => LineStationType[]) =>
        setDraft(change([...shown]));

    const move = (index: number, by: -1 | 1) =>
        edit((list) => {
            const target = index + by;
            if (target < 0 || target >= list.length) return list;
            [list[index], list[target]] = [list[target], list[index]];
            return list;
        });

    const add = () => {
        const station = stations.find((s) => String(s.station_id) === toAdd);
        if (!station) return;
        edit((list) => [...list, station]);
        setToAdd("");
    };

    const save = async () => {
        setBusy(true);
        setMessage("");
        try {
            await axios.put(`/lines/${code}/stops`, {
                station_ids: shown.map((s) => s.station_id),
            });
            setDraft(null);
            setEditing(false);
            setMessage("✅ Gares enregistrées");
            onChanged();
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
        } finally {
            setBusy(false);
        }
    };

    return (
        <div className="snippet-container line-stops-container">
            <h2>Gares de la ligne</h2>
            {shown.length === 0 ? (
                <p className="empty-state">Aucune gare sur cette ligne.</p>
            ) : (
                <ol>
                    {shown.map((s, i) => {
                        // Only for the saved order: a draft moves the ends
                        const platforms =
                            draft === null
                                ? platformsText(
                                      lineStops[i],
                                      shown[0].name,
                                      shown[shown.length - 1].name,
                                  )
                                : "";
                        return (
                            <li key={`${s.station_id}-${i}`}>
                                <Link to={`/station/${s.station_id}`}>
                                    {s.name}
                                </Link>
                                {(i === 0 || i === shown.length - 1) &&
                                    shown.length > 1 && (
                                        <small> (terminus)</small>
                                    )}
                                {platforms && (
                                    <small className="line-stop-platforms">
                                        {platforms}
                                    </small>
                                )}
                                {canEdit && (
                                    <>
                                        {" "}
                                        <button
                                            type="button"
                                            className="button button-quiet icon-button"
                                            aria-label={`Monter ${s.name}`}
                                            disabled={i === 0}
                                            onClick={() => move(i, -1)}
                                        >
                                            <svg
                                                viewBox="0 0 24 24"
                                                strokeWidth="2"
                                                strokeLinecap="round"
                                                strokeLinejoin="round"
                                                aria-hidden="true"
                                            >
                                                <path d="m18 15-6-6-6 6" />
                                            </svg>
                                        </button>{" "}
                                        <button
                                            type="button"
                                            className="button button-quiet icon-button"
                                            aria-label={`Descendre ${s.name}`}
                                            disabled={i === shown.length - 1}
                                            onClick={() => move(i, 1)}
                                        >
                                            <svg
                                                viewBox="0 0 24 24"
                                                strokeWidth="2"
                                                strokeLinecap="round"
                                                strokeLinejoin="round"
                                                aria-hidden="true"
                                            >
                                                <path d="m6 9 6 6 6-6" />
                                            </svg>
                                        </button>{" "}
                                        <button
                                            type="button"
                                            className="button button-quiet"
                                            aria-label={`Retirer ${s.name}`}
                                            onClick={() =>
                                                edit((list) =>
                                                    list.filter(
                                                        (_, j) => j !== i,
                                                    ),
                                                )
                                            }
                                        >
                                            Retirer
                                        </button>
                                    </>
                                )}
                            </li>
                        );
                    })}
                </ol>
            )}
            {canEdit && (
                <>
                    <div className="toolbar">
                        <select
                            aria-label="Gare à ajouter"
                            value={toAdd}
                            onChange={(e) => setToAdd(e.target.value)}
                        >
                            <option value="">
                                Ajouter une gare à la fin...
                            </option>
                            {available.map((s) => (
                                <option key={s.station_id} value={s.station_id}>
                                    {s.name}
                                </option>
                            ))}
                        </select>
                        <button
                            type="button"
                            className="button"
                            disabled={toAdd === ""}
                            onClick={add}
                        >
                            Ajouter
                        </button>
                    </div>
                    <button
                        type="button"
                        className="button"
                        disabled={busy || draft === null || repeatsInARow}
                        onClick={save}
                    >
                        Enregistrer l&apos;ordre
                    </button>{" "}
                    <button
                        type="button"
                        className="button button-quiet"
                        disabled={busy}
                        onClick={() => {
                            setDraft(null);
                            setEditing(false);
                        }}
                    >
                        {draft !== null ? "Annuler les changements" : "Fermer"}
                    </button>
                    {repeatsInARow && (
                        <p role="alert">
                            Une gare ne peut pas se suivre elle-même : séparez
                            les deux passages par une autre gare.
                        </p>
                    )}
                    <p>
                        <small>
                            Le premier et le dernier arrêt sont les deux
                            extrémités : c&apos;est là que s&apos;arrêtent les
                            express (E). Une ligne peut repasser par une gare
                            déjà desservie (par exemple A - B - C - B).
                        </small>
                    </p>
                </>
            )}
            {canManage && !editing && (
                <button
                    type="button"
                    className="button button-quiet"
                    onClick={() => {
                        setMessage("");
                        setEditing(true);
                    }}
                >
                    Modifier les gares
                </button>
            )}
            {message && <p role="status">{message}</p>}
        </div>
    );
}
