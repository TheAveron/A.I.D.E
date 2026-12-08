import axios from "axios";
import { useState, type FormEvent } from "react";

import { getErrorMessage } from "../../utils/apierror";
import { normalizeHex } from "../../utils/mapcolors";
import FactionEmblem from "./faction_emblem";

// The server's limits (schemas/factions.py, schemas/base.py)
const NAME_MAX = 100;
const DESCRIPTION_MAX = 5000;
// crud/faction_emblem.py
const EMBLEM_MAX_BYTES = 512 * 1024;
const EMBLEM_TYPES = ["image/png", "image/jpeg", "image/webp"];
const DEFAULT_COLOR = "#4363d8";

/**
 * Why the draft can't be sent, or "" when it can. The server checks it again
 * (and alone knows whether a similar name is taken: 409).
 */
function validateFactionDraft(name: string, description: string): string {
    const trimmed = name.trim();
    if (!trimmed) return "Le nom est obligatoire.";
    if (trimmed.length > NAME_MAX) {
        return `Le nom ne peut pas dépasser ${NAME_MAX} caractères.`;
    }
    // The server names the documents folder after normalize(name), which
    // drops digits and punctuation: a name needs at least one letter.
    if (!/\p{L}/u.test(trimmed)) {
        return "Le nom doit contenir au moins une lettre.";
    }
    if (description.trim().length > DESCRIPTION_MAX) {
        return `La description ne peut pas dépasser ${DESCRIPTION_MAX} caractères.`;
    }
    return "";
}

/**
 * The emblem: sent (or removed) at once, apart from the form. The server
 * checks the image by its content; checked here first to say why sooner.
 */
function EmblemField({
    factionId,
    name,
    color,
    emblemUrl,
    onChanged,
}: {
    factionId: number;
    name: string;
    color: string | null;
    emblemUrl: string | null;
    onChanged: () => void;
}) {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const send = async (file: File) => {
        if (!EMBLEM_TYPES.includes(file.type)) {
            setError("L'emblème doit être une image PNG, JPEG ou WebP.");
            return;
        }
        if (file.size > EMBLEM_MAX_BYTES) {
            setError("L'emblème ne peut pas dépasser 512 Ko.");
            return;
        }
        const form = new FormData();
        form.append("emblem", file);
        setBusy(true);
        setError("");
        try {
            await axios.put(`/factions/emblem/${factionId}`, form);
            onChanged();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    const remove = async () => {
        setBusy(true);
        setError("");
        try {
            await axios.delete(`/factions/emblem/${factionId}`);
            onChanged();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <div className="modal-field">
            <label htmlFor="faction-emblem">Emblème</label>
            <div className="faction-identity-row">
                <FactionEmblem
                    name={name}
                    color={color}
                    emblemUrl={emblemUrl}
                    size="large"
                />
                <input
                    id="faction-emblem"
                    type="file"
                    accept={EMBLEM_TYPES.join(",")}
                    disabled={busy}
                    onChange={(e) => {
                        const file = e.target.files?.[0];
                        e.target.value = "";
                        if (file) void send(file);
                    }}
                />
                {emblemUrl && (
                    <button
                        type="button"
                        className="button button-quiet button-danger"
                        disabled={busy}
                        onClick={() => void remove()}
                    >
                        Retirer l'emblème
                    </button>
                )}
            </div>
            <small>
                PNG, JPEG ou WebP, 512 Ko au plus. Une image carrée rend le
                mieux.
            </small>
            {busy && <p role="status">Envoi...</p>}
            {error && <p role="alert">{error}</p>}
        </div>
    );
}

/**
 * Change a faction's name, description, colour and emblem (needs
 * manage_roles in it, like the API). Only the fields that changed are sent:
 * renaming moves the faction's documents folder on the server, so a name
 * left as it is must not be sent. The emblem is sent on its own, at once.
 */
export function FactionEditor({
    factionId,
    name,
    description,
    color,
    emblemUrl,
    onEmblemChanged,
    onDone,
}: {
    factionId: number;
    name: string;
    description: string | null;
    color: string | null;
    emblemUrl: string | null;
    onEmblemChanged: () => void;
    onDone: (changed: boolean) => void;
}) {
    const [draftName, setDraftName] = useState(name);
    const [draftDescription, setDraftDescription] = useState(description ?? "");
    const [hasColor, setHasColor] = useState(color !== null);
    const [draftColor, setDraftColor] = useState(color ?? DEFAULT_COLOR);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        const problem = validateFactionDraft(draftName, draftDescription);
        if (problem) {
            setError(problem);
            return;
        }

        const body: {
            name?: string;
            description?: string | null;
            color?: string | null;
        } = {};
        const newName = draftName.trim();
        const newDescription = draftDescription.trim() || null;
        if (newName !== name) body.name = newName;
        if (newDescription !== (description ?? null)) {
            body.description = newDescription;
        }
        const newColor = hasColor ? normalizeHex(draftColor) : null;
        if (newColor !== (color ?? null)) body.color = newColor;
        if (Object.keys(body).length === 0) {
            onDone(false);
            return;
        }

        setSaving(true);
        setError("");
        try {
            await axios.put(`/factions/update/${factionId}`, body);
            onDone(true);
        } catch (err) {
            setError(
                axios.isAxiosError(err) && err.response?.status === 409
                    ? "Une faction porte déjà un nom trop proche."
                    : getErrorMessage(err),
            );
            setSaving(false);
        }
    };

    return (
        <form onSubmit={submit}>
            <div className="modal-field">
                <label htmlFor="faction-name">Nom</label>
                <input
                    id="faction-name"
                    type="text"
                    maxLength={NAME_MAX}
                    value={draftName}
                    onChange={(e) => setDraftName(e.target.value)}
                />
            </div>
            <div className="modal-field">
                <label htmlFor="faction-description">Description</label>
                <textarea
                    id="faction-description"
                    rows={4}
                    maxLength={DESCRIPTION_MAX}
                    value={draftDescription}
                    onChange={(e) => setDraftDescription(e.target.value)}
                />
            </div>
            <div className="modal-field">
                <span>Couleur</span>
                <div className="faction-identity-row">
                    <label>
                        <input
                            type="checkbox"
                            checked={hasColor}
                            onChange={(e) => setHasColor(e.target.checked)}
                        />{" "}
                        Couleur de la faction
                    </label>
                    {hasColor && (
                        <input
                            type="color"
                            aria-label="Couleur de la faction"
                            value={draftColor}
                            onChange={(e) => setDraftColor(e.target.value)}
                        />
                    )}
                </div>
                <small>
                    Elle encadre l'emblème et colore les territoires de la
                    faction qui n'ont pas leur propre couleur.
                </small>
            </div>
            <EmblemField
                factionId={factionId}
                name={name}
                color={hasColor ? normalizeHex(draftColor) : null}
                emblemUrl={emblemUrl}
                onChanged={onEmblemChanged}
            />
            <button type="submit" className="button" disabled={saving}>
                {saving ? "Enregistrement..." : "Enregistrer"}
            </button>{" "}
            <button
                type="button"
                className="button button-quiet"
                disabled={saving}
                onClick={() => onDone(false)}
            >
                Annuler
            </button>
            {error && <p role="alert">{error}</p>}
        </form>
    );
}
