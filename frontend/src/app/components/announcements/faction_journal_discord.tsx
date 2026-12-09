import axios from "axios";
import { useId, useState, type FormEvent } from "react";

import { getErrorMessage } from "../../utils/apierror";
import type { DiscordFactionChannelType } from "../../types/discord";

/**
 * Which groups of the faction's activity feed are also posted on its Discord
 * channel. The feed is for the members only: switching a group on asks the
 * member to say that only the faction can read the channel.
 */
export default function FactionJournalDiscord({
    channel,
    onSaved,
}: {
    channel: DiscordFactionChannelType;
    onSaved: () => void;
}) {
    const [groups, setGroups] = useState<string[]>(channel.journal_groups);
    const [isPrivate, setIsPrivate] = useState(false);
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");
    const privateId = useId();

    const adding = groups.some((g) => !channel.journal_groups.includes(g));
    const changed =
        adding || channel.journal_groups.some((g) => !groups.includes(g));

    const toggle = (group: string, on: boolean) =>
        setGroups((current) =>
            on ? [...current, group] : current.filter((g) => g !== group),
        );

    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        setMessage("");
        try {
            await axios.put(`/discord/factions/${channel.faction_id}/journal`, {
                groups,
                private: isPrivate,
            });
            setMessage("✅ Enregistré");
            setIsPrivate(false);
            onSaved();
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
        } finally {
            setBusy(false);
        }
    };

    return (
        <details className="faction-journal-discord">
            <summary>
                Journal et adhésions sur Discord
                {channel.journal_groups.length > 0
                    ? ` (${channel.journal_groups.length} activé${channel.journal_groups.length > 1 ? "s" : ""})`
                    : " (désactivé)"}
            </summary>
            <form onSubmit={submit}>
                <p className="admin-note">
                    Le journal est réservé aux membres de la faction. Ne
                    l&apos;activez que si le salon n&apos;est lisible que par
                    eux. Les demandes d&apos;adhésion ne sont publiées que si
                    leur case est cochée, par un membre qui gère les adhésions ;
                    un clic sur Accepter ou Refuser agit avec les droits du
                    compte du site lié à Discord.
                </p>
                <fieldset>
                    <legend>Publier dans le salon</legend>
                    {channel.journal_choices.map((choice) => (
                        <label key={choice.group}>
                            <input
                                type="checkbox"
                                checked={groups.includes(choice.group)}
                                disabled={busy}
                                onChange={(e) =>
                                    toggle(choice.group, e.target.checked)
                                }
                            />
                            {choice.label}
                        </label>
                    ))}
                </fieldset>
                {adding && (
                    <label
                        htmlFor={privateId}
                        className="faction-journal-private"
                    >
                        <input
                            id={privateId}
                            type="checkbox"
                            checked={isPrivate}
                            disabled={busy}
                            onChange={(e) => setIsPrivate(e.target.checked)}
                        />
                        Je confirme que seuls les membres de la faction peuvent
                        lire ce salon
                    </label>
                )}
                <div className="toolbar">
                    <button
                        type="submit"
                        className="button"
                        disabled={busy || !changed || (adding && !isPrivate)}
                    >
                        Enregistrer
                    </button>
                </div>
                {message && <p role="status">{message}</p>}
            </form>
        </details>
    );
}
