import { useApiGet } from "../../utils/useapiget";
import type {
    DiscordFactionChannelType,
    DiscordSettingsType,
} from "../../types/discord";

/** The Discord tab of the administration: the bot, the feeds, the channels. */
export function useDiscordSettings() {
    const { data, loading, error, refresh } = useApiGet<DiscordSettingsType>(
        "/discord/settings",
        "Erreur lors du chargement des réglages Discord",
    );
    return { settings: data, loading, error, refresh };
}

/** A faction's Discord channel, for those who write its announcements. */
export function useFactionDiscord(factionId: number | null) {
    const { data, loading, error, refresh } =
        useApiGet<DiscordFactionChannelType>(
            factionId === null ? null : `/discord/factions/${factionId}`,
            "Erreur lors du chargement du salon Discord",
        );
    return { channel: data, loading, error, refresh };
}
