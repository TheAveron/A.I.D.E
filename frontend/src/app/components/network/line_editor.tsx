import axios from "axios";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { getErrorMessage } from "../../utils/apierror";
import { MAINTENANCE_LINE } from "../../utils/trains";
import type { LineType } from "../../types/trains";

/**
 * Change a line's letter, name, colour or description, or delete it. A new
 * letter renames the line's trains (they keep their numbers).
 */
export default function LineEditor({
    line,
    onChanged,
    onClose,
}: {
    line: LineType;
    onChanged: () => void;
    // Shuts the dialog, once the line moved to its new address
    onClose?: () => void;
}) {
    const navigate = useNavigate();
    const [code, setCode] = useState(line.code);
    const [name, setName] = useState(line.name ?? "");
    const [useColor, setUseColor] = useState(line.color !== null);
    const [color, setColor] = useState(line.color ?? "#1ea2a9");
    const [description, setDescription] = useState(line.description ?? "");
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        const newCode = code.trim().toUpperCase();
        const renamed = newCode !== line.code;
        if (
            renamed &&
            !window.confirm(
                `Renommer la ligne ${line.code} en ${newCode} ? Ses trains ` +
                    `garderont leur numéro et prendront la lettre ${newCode} ` +
                    `(par exemple ${line.code}-O01 deviendra ${newCode}-O01).`,
            )
        ) {
            return;
        }
        setBusy(true);
        setMessage("");
        try {
            await axios.put(`/lines/${line.code}`, {
                ...(renamed ? { code: newCode } : {}),
                name: name.trim() || null,
                color: useColor ? color : null,
                description: description.trim() || null,
            });
            if (renamed) {
                onClose?.();
                // The list of lines reloads: the page finds the new letter
                onChanged();
                await navigate(`/line/${newCode}`, { replace: true });
                return;
            }
            setMessage("✅ Ligne modifiée");
            onChanged();
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
        } finally {
            setBusy(false);
        }
    };

    const remove = async () => {
        if (!window.confirm(`Supprimer la ligne ${line.code} ?`)) return;
        setBusy(true);
        setMessage("");
        try {
            await axios.delete(`/lines/${line.code}`);
            await navigate("/lines");
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
            setBusy(false);
        }
    };

    return (
        <>
            <form onSubmit={submit}>
                <div className="toolbar">
                    {line.code !== MAINTENANCE_LINE && (
                        <input
                            type="text"
                            aria-label="Lettre de la ligne"
                            title="Lettre de la ligne (A ou A2)"
                            placeholder="A ou A2"
                            maxLength={2}
                            size={3}
                            value={code}
                            onChange={(e) =>
                                setCode(e.target.value.toUpperCase())
                            }
                            required
                        />
                    )}
                    <input
                        type="text"
                        aria-label="Nom de la ligne"
                        placeholder="Nom"
                        maxLength={60}
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                    />
                    <label>
                        <input
                            type="checkbox"
                            checked={useColor}
                            onChange={(e) => setUseColor(e.target.checked)}
                        />{" "}
                        Couleur{" "}
                        <input
                            type="color"
                            aria-label="Couleur de la ligne"
                            value={color}
                            disabled={!useColor}
                            onChange={(e) => setColor(e.target.value)}
                        />
                    </label>
                </div>
                <div className="modal-field">
                    <label htmlFor="edit-line-description">Description</label>
                    <textarea
                        id="edit-line-description"
                        rows={2}
                        value={description}
                        onChange={(e) => setDescription(e.target.value)}
                    />
                </div>
                <button type="submit" className="button" disabled={busy}>
                    Enregistrer
                </button>{" "}
                <button
                    type="button"
                    className="button button-quiet button-danger"
                    disabled={busy}
                    onClick={remove}
                >
                    Supprimer la ligne
                </button>
            </form>
            {message && <p role="status">{message}</p>}
        </>
    );
}
