import axios from "axios";
import { useState } from "react";

import FormDialog from "../common/form_dialog";
import AnnouncementForm from "./announcement_form";
import AnnouncementText from "./announcement_text";
import { getErrorMessage } from "../../utils/apierror";
import type { AnnouncementType } from "../../types/announcements";

/**
 * A list of announcements, pinned first. `canManage` adds the buttons to
 * write, edit and delete (the server checks the rights again). `factionId`
 * null: announcements for the whole server.
 */
export default function AnnouncementBoard({
    title,
    factionId,
    announcements,
    error,
    canManage,
    onChange,
}: {
    title: string;
    factionId: number | null;
    announcements: AnnouncementType[];
    error: string | null;
    canManage: boolean;
    onChange: () => void;
}) {
    const [actionError, setActionError] = useState("");

    const remove = async (announcement: AnnouncementType) => {
        if (!window.confirm(`Supprimer l'annonce « ${announcement.title} » ?`))
            return;
        setActionError("");
        try {
            await axios.delete(
                `/announcements/${announcement.announcement_id}`,
            );
            onChange();
        } catch (err) {
            setActionError(getErrorMessage(err));
        }
    };

    // Nothing to show, nothing to write: no empty box
    if (!canManage && announcements.length === 0 && !error) return null;

    return (
        <div className="snippet-container announcement-board">
            <h2>{title}</h2>
            {error && <p role="alert">{error}</p>}
            {actionError && <p role="alert">{actionError}</p>}
            {canManage && (
                <FormDialog label="Nouvelle annonce" title="Nouvelle annonce">
                    {(close) => (
                        <AnnouncementForm
                            factionId={factionId}
                            announcement={null}
                            onSaved={() => {
                                close();
                                onChange();
                            }}
                        />
                    )}
                </FormDialog>
            )}
            {announcements.length === 0 ? (
                <p className="empty-state">Aucune annonce.</p>
            ) : (
                <div className="announcement-list">
                    {announcements.map((a) => {
                        const expired =
                            a.ends_at !== null &&
                            new Date(a.ends_at) <= new Date();
                        return (
                            <article
                                key={a.announcement_id}
                                className={
                                    a.pinned
                                        ? "announcement announcement-pinned"
                                        : "announcement"
                                }
                            >
                                <h3>
                                    {a.pinned && (
                                        <span
                                            title="Épinglée"
                                            aria-label="Épinglée"
                                        >
                                            📌{" "}
                                        </span>
                                    )}
                                    {a.title}
                                </h3>
                                <p className="announcement-meta">
                                    {a.author_name ?? "Compte supprimé"} ·{" "}
                                    {new Date(
                                        a.created_at,
                                    ).toLocaleDateString()}
                                    {a.ends_at &&
                                        (expired
                                            ? " · expirée"
                                            : ` · jusqu'au ${new Date(a.ends_at).toLocaleString()}`)}
                                </p>
                                <AnnouncementText content={a.content} />
                                {canManage && (
                                    <div className="announcement-actions">
                                        <FormDialog
                                            label="Modifier"
                                            title="Modifier l'annonce"
                                        >
                                            {(close) => (
                                                <AnnouncementForm
                                                    factionId={factionId}
                                                    announcement={a}
                                                    onSaved={() => {
                                                        close();
                                                        onChange();
                                                    }}
                                                />
                                            )}
                                        </FormDialog>
                                        <button
                                            type="button"
                                            className="button"
                                            onClick={() => remove(a)}
                                        >
                                            Supprimer
                                        </button>
                                    </div>
                                )}
                            </article>
                        );
                    })}
                </div>
            )}
        </div>
    );
}
