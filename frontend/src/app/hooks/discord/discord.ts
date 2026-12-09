import axios from "axios";
import { useEffect, useState } from "react";

import { useApiGet } from "../../utils/useapiget";

export interface DiscordLinkType {
    enabled: boolean;
    linked: boolean;
    discord_username: string | null;
    linked_at: string | null;
}

/** The Discord account linked to the logged-in user's. */
export function useDiscordLink() {
    const { data, loading, error, refresh } = useApiGet<DiscordLinkType>(
        "/auth/discord/status",
        "Erreur lors du chargement du compte Discord",
    );
    return { link: data, loading, error, refresh };
}

/** Whether the site offers "log in with Discord" (for the login page). */
export function useDiscordLoginEnabled(): boolean {
    const [enabled, setEnabled] = useState(false);
    useEffect(() => {
        let alive = true;
        axios
            .get<{ enabled: boolean }>("/auth/discord/enabled")
            .then((res) => {
                if (alive) setEnabled(res.data.enabled === true);
            })
            .catch(() => {
                // No button rather than an error on the login page
            });
        return () => {
            alive = false;
        };
    }, []);
    return enabled;
}
