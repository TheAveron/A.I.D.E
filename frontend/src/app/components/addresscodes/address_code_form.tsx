import axios from "axios";
import { useId, useState, type FormEvent } from "react";

import { useAddressPlaces } from "../../hooks/addresscodes/addresscodes";
import { useFactions } from "../../hooks/factions/factions";
import { getErrorMessage } from "../../utils/apierror";
import { describePlace } from "../../utils/addresscodes";
import type { AddressCodeType } from "../../types/addresscodes";

type Target = "place" | "faction" | "free";

function targetOf(entry: AddressCodeType | null): Target {
    if (!entry) return "place";
    if (entry.territory_id !== null || entry.marker_id !== null) return "place";
    if (entry.faction_id !== null) return "faction";
    return "free";
}

/** "territory:3" / "project:7", the value of an option of the place list */
function placeKey(entry: AddressCodeType | null): string {
    if (entry?.territory_id != null) return `territory:${entry.territory_id}`;
    if (entry?.marker_id != null) return `project:${entry.marker_id}`;
    return "";
}

/**
 * Admins: enter a code by hand (`entry` null) or rewrite one. A code points
 * at a territory or project of the map, else a faction, else a free name.
 */
export default function AddressCodeForm({
    entry,
    onSaved,
}: {
    entry: AddressCodeType | null;
    onSaved: () => void;
}) {
    const id = useId();
    const { places, error: placesError } = useAddressPlaces();
    const { factions } = useFactions();
    const [code, setCode] = useState(entry?.code ?? "");
    const [target, setTarget] = useState<Target>(targetOf(entry));
    const [place, setPlace] = useState(placeKey(entry));
    const [factionId, setFactionId] = useState(
        entry?.faction_id?.toString() ?? "",
    );
    const [holderName, setHolderName] = useState(
        targetOf(entry) === "free" ? (entry?.holder_name ?? "") : "",
    );
    const [note, setNote] = useState(entry?.note ?? "");
    const [retired, setRetired] = useState(!!entry?.retired_at);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const territories = places.filter((p) => p.kind === "territory");
    const projects = places.filter((p) => p.kind === "project");
    const liveFactions = (factions ?? []).filter(
        (f) => !f.deleted_at && f.name !== "Sans Faction",
    );

    const submit = async (e: FormEvent) => {
        e.preventDefault();
        const [kind, placeId] = place.split(":");
        const body = {
            code: code.trim(),
            territory_id:
                target === "place" && kind === "territory" ? Number(placeId) : null,
            marker_id:
                target === "place" && kind === "project" ? Number(placeId) : null,
            faction_id: target === "faction" ? Number(factionId) : null,
            holder_name: target === "free" ? holderName.trim() : null,
            note: note.trim() || null,
            ...(entry ? { retired } : {}),
        };
        setBusy(true);
        setError("");
        try {
            if (entry) {
                await axios.put(`/address-codes/${entry.code_id}`, body);
            } else {
                await axios.post("/address-codes", body);
            }
            onSaved();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    // Freed, the code may be given again, even automatically
    const free = async () => {
        if (!entry) return;
        if (
            !window.confirm(
                `Libérer le code ${entry.code} ? Il pourra être attribué à quelqu'un d'autre, y compris automatiquement. Pour le garder réservé, cochez plutôt « Retiré ».`,
            )
        )
            return;
        setBusy(true);
        setError("");
        try {
            await axios.delete(`/address-codes/${entry.code_id}`);
            onSaved();
        } catch (err) {
            setError(getErrorMessage(err));
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit} className="address-code-form">
            <div className="modal-field">
                <label htmlFor={`${id}-code`}>Code (deux chiffres)</label>
                <input
                    id={`${id}-code`}
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]{2}"
                    maxLength={2}
                    placeholder="06"
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    required
                />
            </div>

            <fieldset className="address-code-target">
                <legend>Attribué à</legend>
                <div className="address-code-choices">
                    {(
                        [
                            ["place", "Un territoire ou un projet"],
                            ["faction", "Une faction"],
                            ["free", "Autre (nom libre)"],
                        ] as [Target, string][]
                    ).map(([value, label]) => (
                        <label key={value}>
                            <input
                                type="radio"
                                name={`${id}-target`}
                                value={value}
                                checked={target === value}
                                onChange={() => setTarget(value)}
                            />
                            {label}
                        </label>
                    ))}
                </div>

                {target === "place" && (
                    <div className="modal-field">
                        <label htmlFor={`${id}-place`}>Territoire ou projet</label>
                        <select
                            id={`${id}-place`}
                            value={place}
                            onChange={(e) => setPlace(e.target.value)}
                            required
                        >
                            <option value="">Choisir…</option>
                            {territories.length > 0 && (
                                <optgroup label="Territoires">
                                    {territories.map((p) => (
                                        <option
                                            key={`t${p.id}`}
                                            value={`territory:${p.id}`}
                                        >
                                            {describePlace({
                                                place_kind: p.kind,
                                                place_label: p.label,
                                                map_name: p.map_name,
                                            })}
                                            {p.holder ? ` · ${p.holder}` : ""}
                                        </option>
                                    ))}
                                </optgroup>
                            )}
                            {projects.length > 0 && (
                                <optgroup label="Projets">
                                    {projects.map((p) => (
                                        <option
                                            key={`p${p.id}`}
                                            value={`project:${p.id}`}
                                        >
                                            {describePlace({
                                                place_kind: p.kind,
                                                place_label: p.label,
                                                map_name: p.map_name,
                                            })}
                                            {p.holder ? ` · ${p.holder}` : ""}
                                        </option>
                                    ))}
                                </optgroup>
                            )}
                        </select>
                        {placesError && <small role="alert">{placesError}</small>}
                        {entry?.place_lost && (
                            <small>
                                Le territoire ou projet « {entry.place_label} »
                                a été supprimé de la carte.
                            </small>
                        )}
                    </div>
                )}

                {target === "faction" && (
                    <div className="modal-field">
                        <label htmlFor={`${id}-faction`}>Faction</label>
                        <select
                            id={`${id}-faction`}
                            value={factionId}
                            onChange={(e) => setFactionId(e.target.value)}
                            required
                        >
                            <option value="">Choisir…</option>
                            {liveFactions.map((f) => (
                                <option key={f.faction_id} value={f.faction_id}>
                                    {f.name}
                                </option>
                            ))}
                        </select>
                    </div>
                )}

                {target === "free" && (
                    <div className="modal-field">
                        <label htmlFor={`${id}-holder`}>Titulaire</label>
                        <input
                            id={`${id}-holder`}
                            type="text"
                            maxLength={100}
                            placeholder="Services publics, un joueur…"
                            value={holderName}
                            onChange={(e) => setHolderName(e.target.value)}
                            required
                        />
                    </div>
                )}
            </fieldset>

            <div className="modal-field">
                <label htmlFor={`${id}-note`}>Note (facultative)</label>
                <input
                    id={`${id}-note`}
                    type="text"
                    maxLength={200}
                    placeholder="Ville principale, gare centrale…"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                />
            </div>

            {entry && (
                <label className="address-code-retired">
                    <input
                        type="checkbox"
                        checked={retired}
                        onChange={(e) => setRetired(e.target.checked)}
                    />
                    Retiré : n&apos;est plus utilisé, mais reste réservé
                </label>
            )}

            {error && <p role="alert">{error}</p>}
            <div className="address-form-footer">
                <button type="submit" className="button" disabled={busy}>
                    {entry ? "Enregistrer" : "Ajouter le code"}
                </button>
                {entry && (
                    <button
                        type="button"
                        className="button button-danger"
                        disabled={busy}
                        onClick={() => void free()}
                    >
                        Libérer le code
                    </button>
                )}
            </div>
        </form>
    );
}
