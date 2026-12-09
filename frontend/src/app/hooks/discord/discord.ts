import axios from "axios";
import { useEffect, useState } from "react";

import { useApiGet } from "../../utils/useapiget";

export interface DiscordLinkType {
    enabled: boolean;
    linked: boolean;
    discord_username: string | null;
    linked_at: string | null;
    // False for an account created with Discord, until a password is set
    has_password: boolean;
}

export interface DiscordOffer {
    /** "Log in with Discord" */
    enabled: boolean;
    /** Creating an account with Discord (members of the server) */
    signup: boolean;
}

/** The Discord account linked to the logged-in user's. */
export function useDiscordLink() {
    const { data, loading, error, refresh } = useApiGet<DiscordLinkType>(
        "/auth/discord/status",
        "Erreur lors du chargement du compte Discord",
    );
    return { link: data, loading, error, refresh };
}

/** What the site offers with Discord (for the login and register pages). */
export function useDiscordOffer(): DiscordOffer {
    const [offer, setOffer] = useState<DiscordOffer>({
        enabled: false,
        signup: false,
    });
    useEffect(() => {
        let alive = true;
        axios
            .get<DiscordOffer>("/auth/discord/enabled")
            .then((res) => {
                if (alive)
                    setOffer({
                        enabled: res.data.enabled === true,
                        signup: res.data.signup === true,
                    });
            })
            .catch(() => {
                // No button rather than an error on the login page
            });
        return () => {
            alive = false;
        };
    }, []);
    return offer;
}
