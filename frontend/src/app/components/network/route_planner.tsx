import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { usePublicGet } from "../../hooks/network/map";
import type { LineType, RouteType } from "../../types/trains";
import LineStatusBadge from "./line_status_badge";
import LineSwatch from "./line_swatch";

const SERVICE_LABELS = { O: "omnibus", E: "express" } as const;

function plural(n: number, one: string, many: string) {
    return `${n} ${n > 1 ? many : one}`;
}

/** A station id from the address, or nothing. */
function stationParam(value: string | null): string {
    return value && /^\d{1,9}$/.test(value) ? value : "";
}

/** Departure and arrival pickers, and the best way between the two stations. */
export default function RoutePlanner({ lines }: { lines: LineType[] }) {
    // ?de=<station>&a=<station>: a route shared from Discord (/itineraire)
    const [params] = useSearchParams();
    const [from, setFrom] = useState(() => stationParam(params.get("de")));
    const [to, setTo] = useState(() => stationParam(params.get("a")));

    // Only stations served by a line can be reached
    const stations = useMemo(() => {
        const byId = new Map<number, string>();
        for (const line of lines) {
            for (const stop of line.stops) {
                byId.set(stop.station.station_id, stop.station.name);
            }
        }
        return [...byId.entries()]
            .map(([id, name]) => ({ id, name }))
            .sort((a, b) => a.name.localeCompare(b.name, "fr"));
    }, [lines]);

    const ready = from !== "" && to !== "" && from !== to;
    const {
        data: route,
        error,
        loading,
    } = usePublicGet<RouteType>(
        ready ? `/network/route?from=${from}&to=${to}` : null,
        "Erreur lors du calcul de l'itinéraire",
    );

    return (
        <div className="snippet-container network-header route-planner">
            <h2>Itinéraire</h2>
            <div className="route-form">
                <label>
                    Départ{" "}
                    <select
                        value={from}
                        onChange={(e) => setFrom(e.target.value)}
                    >
                        <option value="">Choisir une gare</option>
                        {stations.map((s) => (
                            <option key={s.id} value={s.id}>
                                {s.name}
                            </option>
                        ))}
                    </select>
                </label>
                <label>
                    Arrivée{" "}
                    <select value={to} onChange={(e) => setTo(e.target.value)}>
                        <option value="">Choisir une gare</option>
                        {stations.map((s) => (
                            <option key={s.id} value={s.id}>
                                {s.name}
                            </option>
                        ))}
                    </select>
                </label>
                <button
                    type="button"
                    className="button button-quiet"
                    disabled={from === "" && to === ""}
                    onClick={() => {
                        setFrom(to);
                        setTo(from);
                    }}
                >
                    Inverser
                </button>
            </div>

            {from !== "" && from === to && (
                <p role="alert">Choisis deux gares différentes.</p>
            )}
            {error && <p role="alert">{error}</p>}
            {loading && <p>Calcul en cours...</p>}

            {route && !route.found && (
                <p className="empty-state" role="status">
                    Aucun itinéraire entre {route.from_station.name} et{" "}
                    {route.to_station.name} : aucune combinaison de lignes
                    voyageurs ne relie ces gares.
                </p>
            )}

            {route && route.found && (
                <div role="status">
                    <p>
                        <strong>
                            {plural(route.stops, "arrêt", "arrêts")}
                        </strong>
                        ,{" "}
                        {route.transfers === 0
                            ? "sans correspondance"
                            : plural(
                                  route.transfers,
                                  "correspondance",
                                  "correspondances",
                              )}
                        , environ {Math.round(route.distance)} blocs.
                    </p>
                    <ol className="route-steps">
                        {route.steps.map((step, i) => (
                            <li key={i}>
                                <div className="route-step-head">
                                    <Link to={`/line/${step.line_code}`}>
                                        <LineSwatch
                                            code={step.line_code}
                                            color={step.line_color}
                                        />
                                    </Link>
                                    <span>
                                        {SERVICE_LABELS[step.service]}
                                        {step.line_name
                                            ? `, ${step.line_name}`
                                            : ""}
                                    </span>
                                    {step.line_status && (
                                        <LineStatusBadge
                                            status={step.line_status}
                                        />
                                    )}
                                </div>
                                <p>
                                    Montez à{" "}
                                    <Link
                                        to={`/station/${step.from_station.station_id}`}
                                    >
                                        {step.from_station.name}
                                    </Link>
                                    , descendez à{" "}
                                    <Link
                                        to={`/station/${step.to_station.station_id}`}
                                    >
                                        {step.to_station.name}
                                    </Link>{" "}
                                    ({plural(step.stops, "arrêt", "arrêts")}).
                                </p>
                                {step.line_status && step.line_message && (
                                    <p className="route-step-warning">
                                        {step.line_message}
                                    </p>
                                )}
                            </li>
                        ))}
                    </ol>
                </div>
            )}
        </div>
    );
}
