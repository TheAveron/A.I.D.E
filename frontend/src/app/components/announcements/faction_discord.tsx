import axios from "axios";
import { useState } from "react";

import { useFactionDiscord } from "../../hooks/admin/discord";
import { useFaction } from "../../hooks/factions/faction";
import { getErrorMessage } from "../../utils/apierror";
import FactionJournalDiscord from "./faction_journal_discord";

/**
 * Under a faction's announcements, for those who write them: are they also
 * posted on the faction's Discord channel (given by a discord admin)?
 */
export default function FactionDiscord({ factionId }: { factionId: number }) {
    const { channel, error, refresh } = useFactionDiscord(factionId);
    const { faction } = useFaction(String(factionId));
    const [message, setMessage] = useState("");
    const [busy, setBusy] = useState(false);

    if (error) return <p role="alert">{error}</p>;
    if (!channel || !faction) return null;

    // Nothing goes to Discord before the staff approved the faction (API rule)
    if (!faction.is_approved) {
        return (
            <p className="faction-discord admin-note">
                Discord : la publication sur Discord sera possible une fois la
                faction approuvée par l&apos;équipe.
            </p>
        );
    }

    if (!channel.channel_id) {
        return (
            <p className="faction-discord admin-note">
                Discord : aucun salon n&apos;est attribué à la faction. Un admin
                Discord peut vous en attribuer un pour y publier vos annonces.
            </p>
        );
    }

    const act = async (request: () => Promise<unknown>, done: string) => {
        setBusy(true);
        setMessage("");
        try {
            await request();
            setMessage(done);
            refresh();
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
        } finally {
            setBusy(false);
        }
    };

    return (
        <div className="faction-discord">
            <h3>Sur Discord</h3>
            {channel.channel_name === null ? (
                <p role="alert" className="discord-lost">
                    Le salon attribué à la faction n&apos;existe plus sur
                    Discord : demandez-en un autre à un admin Discord.
                </p>
            ) : (
                <p>
                    Salon de la faction : <b>#{channel.channel_name}</b>. Qui
                    peut le lire se règle sur Discord.
                </p>
            )}
            <div className="faction-discord-actions">
                <label>
                    <input
                        type="checkbox"
                        checked={channel.enabled}
                        disabled={busy}
                        onChange={(e) =>
                            act(
                                () =>
                                    axios.put(
                                        `/discord/factions/${factionId}/enabled`,
                                        { enabled: e.target.checked },
                                    ),
                                e.target.checked
                                    ? "✅ Les prochaines annonces seront publiées sur Discord"
                                    : "✅ Les annonces ne sont plus publiées sur Discord",
                            )
                        }
                    />
                    Publier les nouvelles annonces sur Discord
                </label>
                <button
                    type="button"
                    className="button button-quiet"
                    disabled={busy}
                    onClick={() =>
                        act(
                            () =>
                                axios.post(
                                    `/discord/factions/${factionId}/test`,
                                ),
                            "✅ Message de test envoyé au bot",
                        )
                    }
                >
                    Envoyer un test
                </button>
            </div>
            {message && <p role="status">{message}</p>}
            <FactionJournalDiscord
                key={channel.journal_groups.join(",")}
                channel={channel}
                onSaved={refresh}
            />
        </div>
    );
}
