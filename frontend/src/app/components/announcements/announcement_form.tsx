import axios from "axios";
import { useState, type FormEvent } from "react";

import { getErrorMessage } from "../../utils/apierror";
import type { AnnouncementType } from "../../types/announcements";

/** A date from the server (UTC) as the value of a datetime-local field. */
function toLocalInput(iso: string | null): string {
    if (!iso) return "";
    const date = new Date(iso);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/**
 * Write an announcement (`announcement` null) for a faction, or the whole
 * server when `factionId` is null; or edit one.
 */
export default function AnnouncementForm({
    factionId,
    announcement,
    onSaved,
}: {
    factionId: number | null;
    announcement: AnnouncementType | null;
    onSaved: () => void;
}) {
    const [title, setTitle] = useState(announcement?.title ?? "");
    const [content, setContent] = useState(announcement?.content ?? "");
    const [pinned, setPinned] = useState(announcement?.pinned ?? false);
    const [isPublic, setIsPublic] = useState(announcement?.is_public ?? false);
    const [endsAt, setEndsAt] = useState(
        toLocalInput(announcement?.ends_at ?? null),
    );
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        setBusy(true);
        setError("");
        const body = {
            title: title.trim(),
            content: content.trim(),
            pinned,
            ...(factionId !== null && { is_public: isPublic }),
            ends_at: endsAt ? new Date(endsAt).toISOString() : null,
        };
        try {
            if (announcement) {
                await axios.put(
                    `/announcements/${announcement.announcement_id}`,
                    body,
                );
            } else {
                await axios.post("/announcements", {
                    ...body,
                    faction_id: factionId,
                });
            }
            onSaved();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit}>
            <div className="modal-field">
                <label htmlFor="announcement-title">Titre</label>
                <input
                    id="announcement-title"
                    type="text"
                    maxLength={120}
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    required
                />
            </div>
            <div className="modal-field">
                <label htmlFor="announcement-content">Texte (Markdown)</label>
                <textarea
                    id="announcement-content"
                    rows={6}
                    maxLength={5000}
                    value={content}
                    onChange={(e) => setContent(e.target.value)}
                    required
                />
            </div>
            <div className="modal-field">
                <label htmlFor="announcement-end">
                    Fin d&apos;affichage (facultatif)
                </label>
                <input
                    id="announcement-end"
                    type="datetime-local"
                    value={endsAt}
                    onChange={(e) => setEndsAt(e.target.value)}
                />
            </div>
            <div className="modal-field">
                <label>
                    <input
                        type="checkbox"
                        checked={pinned}
                        onChange={(e) => setPinned(e.target.checked)}
                    />{" "}
                    Épinglée en haut de la liste
                </label>
            </div>
            {factionId !== null && (
                <div className="modal-field">
                    <label>
                        <input
                            type="checkbox"
                            checked={isPublic}
                            onChange={(e) => setIsPublic(e.target.checked)}
                        />{" "}
                        Publique : lisible par tous les joueurs et envoyée à
                        ceux qui suivent la faction
                    </label>
                </div>
            )}
            {!announcement && (
                <small>
                    {factionId === null
                        ? "Tous les joueurs recevront une notification."
                        : isPublic
                          ? "Les membres de la faction et les joueurs qui la suivent recevront une notification."
                          : "Les membres de la faction recevront une notification."}
                </small>
            )}
            {error && <p role="alert">{error}</p>}
            <button type="submit" className="button" disabled={busy}>
                {announcement ? "Enregistrer" : "Publier"}
            </button>
        </form>
    );
}
