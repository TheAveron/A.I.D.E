import axios from "axios";
import { useId, useState, type FormEvent } from "react";

import { getErrorMessage } from "../../utils/apierror";
import { toLocalInput } from "../../utils/events";
import type { EventDimension, ServerEventType } from "../../types/events";

export interface Organiser {
    /** null: the whole server */
    factionId: number | null;
    label: string;
}

/**
 * Create an event (`event` null) for one of `organisers`, or edit one.
 * Times are typed in the visitor's own time zone.
 */
export default function EventForm({
    event,
    organisers,
    onSaved,
}: {
    event: ServerEventType | null;
    organisers: Organiser[];
    onSaved: () => void;
}) {
    const id = useId();
    const [organiser, setOrganiser] = useState(
        organisers[0]?.factionId ?? null,
    );
    const [title, setTitle] = useState(event?.title ?? "");
    const [description, setDescription] = useState(event?.description ?? "");
    const [startsAt, setStartsAt] = useState(toLocalInput(event?.starts_at ?? null));
    const [endsAt, setEndsAt] = useState(toLocalInput(event?.ends_at ?? null));
    const [place, setPlace] = useState(event?.place ?? "");
    const [dimension, setDimension] = useState<EventDimension>(
        event?.dimension ?? "overworld",
    );
    const [x, setX] = useState(event?.x?.toString() ?? "");
    const [z, setZ] = useState(event?.z?.toString() ?? "");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const submit = async (e: FormEvent) => {
        e.preventDefault();
        if ((x === "") !== (z === "")) {
            setError("Donnez les deux coordonnées X et Z, ou aucune.");
            return;
        }
        setBusy(true);
        setError("");
        const hasPoint = x !== "" && z !== "";
        const body = {
            title: title.trim(),
            description: description.trim() || null,
            starts_at: new Date(startsAt).toISOString(),
            ends_at: new Date(endsAt).toISOString(),
            place: place.trim() || null,
            dimension: hasPoint ? dimension : null,
            x: hasPoint ? Number(x) : null,
            z: hasPoint ? Number(z) : null,
        };
        try {
            if (event) {
                await axios.put(`/events/${event.event_id}`, body);
            } else {
                await axios.post("/events", { ...body, faction_id: organiser });
            }
            onSaved();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit} className="event-form">
            {!event && organisers.length > 1 && (
                <div className="modal-field">
                    <label htmlFor={`${id}-organiser`}>Organisé par</label>
                    <select
                        id={`${id}-organiser`}
                        value={organiser ?? ""}
                        onChange={(e) =>
                            setOrganiser(
                                e.target.value ? Number(e.target.value) : null,
                            )
                        }
                    >
                        {organisers.map((o) => (
                            <option key={o.factionId ?? "server"} value={o.factionId ?? ""}>
                                {o.label}
                            </option>
                        ))}
                    </select>
                </div>
            )}
            <div className="modal-field">
                <label htmlFor={`${id}-title`}>Titre</label>
                <input
                    id={`${id}-title`}
                    type="text"
                    maxLength={100}
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    required
                />
            </div>
            <div className="event-form-row">
                <div className="modal-field">
                    <label htmlFor={`${id}-start`}>Début</label>
                    <input
                        id={`${id}-start`}
                        type="datetime-local"
                        value={startsAt}
                        onChange={(e) => setStartsAt(e.target.value)}
                        required
                    />
                </div>
                <div className="modal-field">
                    <label htmlFor={`${id}-end`}>Fin</label>
                    <input
                        id={`${id}-end`}
                        type="datetime-local"
                        value={endsAt}
                        min={startsAt || undefined}
                        onChange={(e) => setEndsAt(e.target.value)}
                        required
                    />
                </div>
            </div>
            <div className="modal-field">
                <label htmlFor={`${id}-place`}>Lieu (facultatif)</label>
                <input
                    id={`${id}-place`}
                    type="text"
                    maxLength={100}
                    placeholder="Gare centrale, place du marché…"
                    value={place}
                    onChange={(e) => setPlace(e.target.value)}
                />
            </div>
            <fieldset className="event-form-point">
                <legend>Position sur la carte (facultatif)</legend>
                <div className="event-form-row">
                    <div className="modal-field">
                        <label htmlFor={`${id}-dim`}>Dimension</label>
                        <select
                            id={`${id}-dim`}
                            value={dimension}
                            onChange={(e) =>
                                setDimension(e.target.value as EventDimension)
                            }
                        >
                            <option value="overworld">Overworld</option>
                            <option value="nether">Nether</option>
                            <option value="end">End</option>
                        </select>
                    </div>
                    <div className="modal-field">
                        <label htmlFor={`${id}-x`}>X</label>
                        <input
                            id={`${id}-x`}
                            type="number"
                            step={1}
                            value={x}
                            onChange={(e) => setX(e.target.value)}
                        />
                    </div>
                    <div className="modal-field">
                        <label htmlFor={`${id}-z`}>Z</label>
                        <input
                            id={`${id}-z`}
                            type="number"
                            step={1}
                            value={z}
                            onChange={(e) => setZ(e.target.value)}
                        />
                    </div>
                </div>
            </fieldset>
            <div className="modal-field">
                <label htmlFor={`${id}-description`}>
                    Description (Markdown, facultative)
                </label>
                <textarea
                    id={`${id}-description`}
                    rows={5}
                    maxLength={4000}
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                />
            </div>
            {!event && (
                <small>
                    {organiser === null
                        ? "Tous les joueurs recevront une notification ; l'événement est annoncé sur Discord."
                        : "Les membres de la faction recevront une notification ; l'événement est annoncé sur Discord."}
                </small>
            )}
            {error && <p role="alert">{error}</p>}
            <button type="submit" className="button" disabled={busy}>
                {event ? "Enregistrer" : "Créer l'événement"}
            </button>
        </form>
    );
}
