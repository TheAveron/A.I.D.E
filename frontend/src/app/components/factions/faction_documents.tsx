import { Link } from "react-router";

import { useFactionDocuments } from "../../hooks/factions/documents";
import { useDeletedDocuments } from "../../hooks/documents/history";
import FormDialog from "../common/form_dialog";
import { formatDateTime } from "../../utils/dates";
import { useMe } from "../../hooks/users/me";
import { useRole } from "../../hooks/factions/role";
import axios from "axios";
import { getErrorMessage } from "../../utils/apierror";
import { useState } from "react";

/** The documents of a faction; its members who manage docs can add some. */
export default function FactionDocuments({ factionId }: { factionId: string }) {
    const { documents, loading, error, refresh } =
        useFactionDocuments(factionId);
    const { user } = useMe();
    const { role } = useRole(user?.role_id ?? null);

    // Same rule as the API: documents are written in one's own faction
    const [deleteError, setDeleteError] = useState<string | null>(null);

    const remove = async (docName: string, title: string) => {
        if (!window.confirm(`Supprimer « ${title} » ?`)) return;
        setDeleteError(null);
        try {
            await axios.delete(
                `/documents/faction/${factionId}/${encodeURIComponent(docName)}`,
            );
            refresh();
        } catch (err) {
            setDeleteError(getErrorMessage(err));
        }
    };

    const isMember = user?.faction_id === Number(factionId);
    const canWrite = !!role?.manage_docs && isMember;

    // Deleted documents: listed to the members, brought back by the writers
    const { deleted, refresh: refreshDeleted } = useDeletedDocuments(
        isMember ? factionId : null,
    );
    const [restoreError, setRestoreError] = useState<string | null>(null);
    const [restoring, setRestoring] = useState<number | null>(null);

    const restore = async (documentId: number) => {
        setRestoreError(null);
        setRestoring(documentId);
        try {
            await axios.post(
                `/documents/deleted/faction/${factionId}/${documentId}/restore`,
            );
            refresh();
            refreshDeleted();
        } catch (err) {
            setRestoreError(
                axios.isAxiosError(err) && err.response?.status === 409
                    ? "Un document porte déjà ce titre : renommez-le d'abord."
                    : getErrorMessage(err),
            );
        } finally {
            setRestoring(null);
        }
    };

    return (
        <div className="snippet-container documents-container">
            <h2>Documents</h2>
            {(canWrite || deleted.length > 0) && (
                <div className="documents-actions">
                    {canWrite && (
                        <Link
                            className="button"
                            to={`/faction/${factionId}/documents/new`}
                        >
                            Nouveau document
                        </Link>
                    )}
                    {deleted.length > 0 && (
                        <FormDialog
                            label={`Documents supprimés (${deleted.length})`}
                            title="Documents supprimés"
                            buttonClassName="button button-quiet"
                        >
                            <div className="documents-deleted-body">
                                <p className="documents-deleted-intro">
                                    {canWrite
                                        ? "Un document restauré revient avec sa dernière version et tout son historique."
                                        : "Les membres qui gèrent les documents peuvent les restaurer."}
                                </p>
                                {restoreError && (
                                    <p role="alert">{restoreError}</p>
                                )}
                                <ul className="documents-deleted">
                                    {deleted.map((doc) => (
                                        <li key={doc.document_id}>
                                            <span>
                                                <strong>{doc.title}</strong>
                                                {doc.deleted_at && (
                                                    <small>
                                                        Supprimé
                                                        {doc.deleted_by_name
                                                            ? ` par ${doc.deleted_by_name}`
                                                            : ""}{" "}
                                                        le{" "}
                                                        {formatDateTime(
                                                            doc.deleted_at,
                                                        )}
                                                    </small>
                                                )}
                                            </span>
                                            {canWrite && (
                                                <button
                                                    type="button"
                                                    className="button button-quiet"
                                                    disabled={
                                                        restoring !== null
                                                    }
                                                    onClick={() =>
                                                        restore(doc.document_id)
                                                    }
                                                >
                                                    {restoring ===
                                                    doc.document_id
                                                        ? "Restauration…"
                                                        : "Restaurer"}
                                                </button>
                                            )}
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        </FormDialog>
                    )}
                </div>
            )}
            {deleteError && <p role="alert">{deleteError}</p>}
            {error && <p role="alert">{error}</p>}
            {loading ? (
                <p>Chargement des documents...</p>
            ) : documents.length === 0 ? (
                <p className="empty-state">Aucun document.</p>
            ) : (
                <ul>
                    {documents.map((doc) => (
                        <li key={doc.doc_name}>
                            <Link
                                to={`/faction/${factionId}/documents/${encodeURIComponent(doc.doc_name)}`}
                            >
                                {doc.title}
                            </Link>
                            {canWrite && (
                                <>
                                    {" "}
                                    <Link
                                        to={`/faction/${factionId}/documents/${encodeURIComponent(doc.doc_name)}/edit`}
                                    >
                                        Modifier
                                    </Link>{" "}
                                    <button
                                        type="button"
                                        className="button button-quiet button-danger"
                                        onClick={() =>
                                            remove(doc.doc_name, doc.title)
                                        }
                                    >
                                        Supprimer
                                    </button>
                                </>
                            )}
                        </li>
                    ))}
                </ul>
            )}
        </div>
    );
}
