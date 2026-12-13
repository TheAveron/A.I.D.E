import axios from "axios";
import { useState, type FormEvent } from "react";

import { getErrorMessage } from "../../utils/apierror";
import type { LineType } from "../../types/trains";

type Choice = { toLast: string; toFirst: string };

/**
 * At each stop of a line, the platform where its trains stop in each
 * direction: towards the last stop and towards the first one. The platforms
 * offered are those of the station; all the stops are saved in one go.
 */
export default function LinePlatformsEditor({
    line,
    onChanged,
    close,
}: {
    line: LineType;
    onChanged: () => void;
    close: () => void;
}) {
    const stops = line.stops;
    const first = stops[0]?.station.name ?? "";
    const last = stops[stops.length - 1]?.station.name ?? "";
    const [choices, setChoices] = useState<Record<number, Choice>>(() =>
        Object.fromEntries(
            stops.map((s) => [
                s.station.station_id,
                {
                    toLast: String(s.platform_to_last?.platform_id ?? ""),
                    toFirst: String(s.platform_to_first?.platform_id ?? ""),
                },
            ]),
        ),
    );
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const choose = (stationId: number, change: Partial<Choice>) =>
        setChoices((all) => ({
            ...all,
            [stationId]: { ...all[stationId], ...change },
        }));

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        setBusy(true);
        setError("");
        try {
            await axios.put(`/lines/${line.code}/platforms`, {
                stops: stops.map((s) => {
                    const c = choices[s.station.station_id];
                    return {
                        station_id: s.station.station_id,
                        platform_to_last_id: c.toLast ? Number(c.toLast) : null,
                        platform_to_first_id: c.toFirst
                            ? Number(c.toFirst)
                            : null,
                    };
                }),
            });
            onChanged();
            close();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    if (stops.length < 2) {
        return (
            <p className="empty-state">
                Ajoutez d&apos;abord au moins deux gares à la ligne.
            </p>
        );
    }

    const select = (
        stationName: string,
        platforms: { platform_id: number; name: string }[],
        towards: string,
        value: string,
        onChange: (value: string) => void,
    ) =>
        platforms.length === 0 ? (
            <small>Aucun quai</small>
        ) : (
            <select
                aria-label={`Quai à ${stationName} vers ${towards}`}
                value={value}
                onChange={(e) => onChange(e.target.value)}
            >
                <option value="">-</option>
                {platforms.map((p) => (
                    <option key={p.platform_id} value={p.platform_id}>
                        Quai {p.name}
                    </option>
                ))}
            </select>
        );

    return (
        <form onSubmit={submit}>
            <div className="table-container">
                <table className="card-table">
                    <thead>
                        <tr>
                            <th>Gare</th>
                            <th>Vers {last}</th>
                            <th>Vers {first}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {stops.map((s, i) => {
                            const id = s.station.station_id;
                            const c = choices[id];
                            return (
                                <tr key={id}>
                                    <td data-label="Gare">{s.station.name}</td>
                                    <td data-label={`Vers ${last}`}>
                                        {i === stops.length - 1
                                            ? "Terminus"
                                            : select(
                                                  s.station.name,
                                                  s.station.platforms,
                                                  last,
                                                  c.toLast,
                                                  (v) =>
                                                      choose(id, { toLast: v }),
                                              )}
                                    </td>
                                    <td data-label={`Vers ${first}`}>
                                        {i === 0
                                            ? "Terminus"
                                            : select(
                                                  s.station.name,
                                                  s.station.platforms,
                                                  first,
                                                  c.toFirst,
                                                  (v) =>
                                                      choose(id, {
                                                          toFirst: v,
                                                      }),
                                              )}
                                    </td>
                                </tr>
                            );
                        })}
                    </tbody>
                </table>
            </div>
            <p>
                <small>Les quais se créent sur la page de chaque gare.</small>
            </p>
            <button type="submit" className="button" disabled={busy}>
                Enregistrer les quais
            </button>
            {error && (
                <p role="alert" className="train-form-error">
                    {error}
                </p>
            )}
        </form>
    );
}
