import { useState } from "react";
import { Link, useParams } from "react-router";

import { useLines } from "../../hooks/network/trains";
import { useStation } from "../../hooks/network/stations";
import { useTrainRights } from "../../hooks/network/trainrights";
import PlatformsPanel from "../../components/network/platforms_panel";
import StationEditor from "../../components/network/station_editor";
import StationTransfer from "../../components/network/station_transfer";
import Username from "../../components/users/username";
import { DIMENSIONS, type LineType } from "../../types/trains";
import { usePageTitle } from "../../utils/pagetitle";
import FollowButton from "../../components/follows/follow_button";

/**
 * " (quai 1 vers Gamma, quai 2 vers Alpha)" for a line at this station; a
 * line that passes the station twice lists the platforms of both passes.
 */
function servedPlatforms(line: LineType, stationId: number): string {
    const first = line.stops[0]?.station.name;
    const last = line.stops[line.stops.length - 1]?.station.name;
    const parts: string[] = [];
    for (const stop of line.stops) {
        if (stop.station.station_id !== stationId) continue;
        if (stop.platform_to_last) {
            parts.push(`quai ${stop.platform_to_last.name} vers ${last}`);
        }
        if (stop.platform_to_first) {
            parts.push(`quai ${stop.platform_to_first.name} vers ${first}`);
        }
    }
    const unique = [...new Set(parts)];
    return unique.length > 0 ? ` (${unique.join(", ")})` : "";
}

/** One station: place, platforms, the lines that serve it. */
export default function StationPage() {
    const { stationid } = useParams();
    const { station, loading, error, refresh } = useStation(stationid);
    usePageTitle(station?.name);
    const { lines } = useLines();
    const rights = useTrainRights();
    const [transferredTo, setTransferredTo] = useState("");

    if (error) return <p role="alert">{error}</p>;
    if (loading || !station) return <p>Chargement...</p>;

    const canManage = rights.canManageStation(station);
    const serving = lines.filter((l) =>
        l.stops.some((s) => s.station.station_id === station.station_id),
    );

    return (
        <div className="information-container">
            <div className="snippet-container">
                <h2>{station.name}</h2>
                <ul>
                    <li>
                        Position : X {station.x}
                        {station.y !== null && `, Y ${station.y}`}, Z{" "}
                        {station.z} ({DIMENSIONS[station.dimension]})
                    </li>
                    {station.description && <li>{station.description}</li>}
                    <li>
                        Lignes :{" "}
                        {serving.length === 0
                            ? "aucune"
                            : serving.map((l, i) => (
                                  <span key={l.code}>
                                      {i > 0 && ", "}
                                      <Link to={`/line/${l.code}`}>
                                          {l.code}
                                      </Link>
                                      {servedPlatforms(l, station.station_id)}
                                  </span>
                              ))}
                    </li>
                    <li>
                        Propriétaire :{" "}
                        {station.owner_faction_id ? (
                            <Link to={`/faction/${station.owner_faction_id}`}>
                                {station.owner_name ?? "Faction"}
                            </Link>
                        ) : station.created_by_user_id ? (
                            <Username
                                userId={String(station.created_by_user_id)}
                            />
                        ) : (
                            "aucun"
                        )}
                    </li>
                </ul>
                <div className="toolbar">
                    <Link className="button button-quiet" to="/stations">
                        Toutes les gares
                    </Link>
                    <FollowButton
                        target="station"
                        targetKey={String(station.station_id)}
                    />
                    {canManage && (
                        <StationTransfer
                            station={station}
                            isTrainAdmin={rights.isTrainAdmin}
                            factionId={rights.ownerFactionId}
                            onTransferred={(name) => {
                                setTransferredTo(name);
                                refresh();
                            }}
                        />
                    )}
                </div>
                {transferredTo && (
                    <p role="status">✅ Gare transférée à {transferredTo}</p>
                )}
            </div>

            <PlatformsPanel
                stationId={station.station_id}
                platforms={station.platforms}
                canManage={canManage}
                onChanged={refresh}
            />

            {canManage && (
                <StationEditor
                    key={station.updated_at}
                    station={station}
                    onChanged={refresh}
                />
            )}
        </div>
    );
}
