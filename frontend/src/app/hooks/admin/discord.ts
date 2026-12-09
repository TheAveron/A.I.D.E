import { useApiGet } from "../../utils/useapiget";
import type { DiscordSettingsType } from "../../types/discord";

/** The Discord tab of the administration: the bot, the feeds, the channels. */
export function useDiscordSettings() {
    const { data, loading, error, refresh } = useApiGet<DiscordSettingsType>(
        "/discord/settings",
        "Erreur lors du chargement des réglages Discord",
    );
    return { settings: data, loading, error, refresh };
}
