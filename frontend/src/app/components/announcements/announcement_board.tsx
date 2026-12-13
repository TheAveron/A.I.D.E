import axios from "axios";
import { useState, type ReactNode } from "react";

import FormDialog from "../common/form_dialog";
import AnnouncementForm from "./announcement_form";
import AnnouncementText from "./announcement_text";
import { getErrorMessage } from "../../utils/apierror";
import type { AnnouncementType } from "../../types/announcements";
import { formatDate, formatDateTime } from "../../utils/dates";

/**
 * A list of announcements, pinned first. `canManage` adds the buttons to
 * write, edit and delete (the server checks the rights again). `factionId`
 * null: announcements for the whole server. `limit` shows only the first
 * ones, with a button for the rest; `footer` goes under the list.
 */
export default function AnnouncementBoard({
    title,
    factionId,
    announcements,
    error,
    canManage,
    onChange,
    limit,
    footer,
}: {
    title: string;
    factionId: number | null;
    announcements: AnnouncementType[];
    error: string | null;
    canManage: boolean;
    onChange: () => void;
    limit?: number;
    footer?: ReactNode;
}) {
    const [actionError, setActionError] = useState("");
    const [showAll, setShowAll] = useState(false);
    const hidden =
        limit !== undefined && !showAll
            ? Math.max(announcements.length - limit, 0)
            : 0;
    const shown = hidden ? announcements.slice(0, limit) : announcements;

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
                    {shown.map((a) => {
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
                                    {formatDate(a.created_at)}
                                    {canManage &&
                                        a.faction_id !== null &&
                                        (a.is_public
                                            ? " · publique"
                                            : " · réservée aux membres")}
                                    {a.ends_at &&
                                        (expired
                                            ? " · expirée"
                                            : ` · jusqu'au ${formatDateTime(a.ends_at)}`)}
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
                                            className="button button-quiet button-danger"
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
            {hidden > 0 && (
                <button
                    type="button"
                    className="button button-quiet announcement-more"
                    onClick={() => setShowAll(true)}
                >
                    {hidden === 1
                        ? "Voir l'annonce plus ancienne"
                        : `Voir les ${hidden} annonces plus anciennes`}
                </button>
            )}
            {footer}
        </div>
    );
}
