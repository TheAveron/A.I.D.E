import axios from "axios";
import { useCallback, useState } from "react";

import { getErrorMessage } from "../../utils/apierror";
import { useApiGet } from "../../utils/useapiget";
import type { NotificationSettings } from "../../types/preferences";

/** Where each kind of notification arrives: on the site, in a Discord DM. */
export function useNotificationSettings() {
    const { data, loading, error, refresh } = useApiGet<NotificationSettings>(
        "/notifications/settings",
        "Erreur lors du chargement des notifications",
    );
    const [saved, setSaved] = useState<NotificationSettings | null>(null);
    const [busy, setBusy] = useState<string | null>(null);
    const [saveError, setSaveError] = useState("");

    const change = useCallback(
        async (kind: string, where: "site" | "discord", on: boolean) => {
            setBusy(kind);
            setSaveError("");
            try {
                const res = await axios.put<NotificationSettings>(
                    `/notifications/settings/${encodeURIComponent(kind)}`,
                    { [where]: on },
                );
                setSaved(res.data);
            } catch (err) {
                setSaveError(getErrorMessage(err));
                setSaved(null);
                refresh();
            } finally {
                setBusy(null);
            }
        },
        [refresh],
    );

    return {
        settings: saved ?? data,
        loading,
        error,
        busy,
        saveError,
        change,
    };
}
