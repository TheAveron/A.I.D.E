import { useApiGet } from "../../utils/useapiget";
import type {
    DeletedDocument,
    DocumentHistory,
    DocumentVersion,
    VersionDiff,
} from "../../types/documents";

function documentUrl(factionId: string, docName: string): string {
    return `/documents/faction/${encodeURIComponent(factionId)}/${encodeURIComponent(docName)}`;
}

/** The versions of a faction document (its members only), newest first. */
export function useDocumentHistory(factionId?: string, docName?: string) {
    const { data, loading, error, refresh } = useApiGet<DocumentHistory>(
        factionId && docName
            ? `${documentUrl(factionId, docName)}/versions`
            : null,
        "Impossible de charger l'historique",
    );
    return { history: data, loading, error, refresh };
}

/** One version, with its text. */
export function useDocumentVersion(
    factionId: string | undefined,
    docName: string | undefined,
    number: number | null,
) {
    const { data, loading, error } = useApiGet<DocumentVersion>(
        factionId && docName && number
            ? `${documentUrl(factionId, docName)}/versions/${number}`
            : null,
        "Impossible de charger cette version",
    );
    return { version: data, loading, error };
}

/** What a version changed from the one before it. */
export function useVersionDiff(
    factionId: string | undefined,
    docName: string | undefined,
    number: number | null,
) {
    const { data, loading, error } = useApiGet<VersionDiff>(
        factionId && docName && number
            ? `${documentUrl(factionId, docName)}/versions/${number}/diff`
            : null,
        "Impossible de comparer cette version",
    );
    return { diff: data, loading, error };
}

/** The deleted documents of a faction (its members only; null: none asked). */
export function useDeletedDocuments(factionId: string | null) {
    const { data, loading, error, refresh } = useApiGet<DeletedDocument[]>(
        factionId
            ? `/documents/deleted/faction/${encodeURIComponent(factionId)}`
            : null,
        "Impossible de charger les documents supprimés",
    );
    return { deleted: data ?? [], loading, error, refresh };
}
