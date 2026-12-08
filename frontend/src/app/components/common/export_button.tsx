import { useState } from "react";

import { getErrorMessage } from "../../utils/apierror";
import { downloadFile } from "../../utils/download";

/**
 * Downloads what a table lists as a CSV file. The server applies the same
 * access rules as for the list, and sends every row (not only this page).
 */
export default function ExportCsvButton({
    url,
    fallbackName,
}: {
    url: string;
    fallbackName: string;
}) {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<string | null>(null);

    async function handleClick() {
        setBusy(true);
        setError(null);
        try {
            await downloadFile(url, fallbackName);
        } catch (err) {
            setError(getErrorMessage(err, "Impossible d'exporter"));
        } finally {
            setBusy(false);
        }
    }

    return (
        <div className="export-csv">
            <button
                type="button"
                className="button"
                onClick={handleClick}
                disabled={busy}
                title="Télécharger toutes les lignes, pour un tableur"
            >
                {busy ? "Export..." : "Exporter (CSV)"}
            </button>
            {error && <span role="alert">{error}</span>}
        </div>
    );
}
