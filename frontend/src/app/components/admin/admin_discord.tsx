import axios from "axios";
import { useState, type FormEvent } from "react";

import { useDiscordSettings } from "../../hooks/admin/discord";
import { getErrorMessage } from "../../utils/apierror";
import { formatDateTime } from "../../utils/dates";
import type {
    DiscordChannelType,
    DiscordFeed,
    DiscordFeedType,
    DiscordSettingsType,
} from "../../types/discord";

const FEED_HINTS: Record<DiscordFeed, string> = {
    server_announcements:
        "Chaque annonce du serveur publiée sur le site, signée par son auteur.",
    line_notices:
        "L'ouverture et la fin des perturbations, travaux et fermetures de lignes.",
    public_offers:
        "Chaque nouvelle offre publique du marché. Les offres privées ne sont jamais publiées.",
};

/** The Discord settings: is the bot running, where each feed is posted. */
export default function AdminDiscord() {
    const { settings, loading, error, refresh } = useDiscordSettings();
    const [message, setMessage] = useState("");

    if (error) return <p role="alert">{error}</p>;
    if (loading || !settings) return <p>Chargement...</p>;

    const done = (text: string, changed: boolean) => {
        setMessage(text);
        if (changed) refresh();
    };

    return (
        <>
            <BotStatus settings={settings} />

            <div className="snippet-container">
                <h2>Publications sur Discord</h2>
                <p className="admin-note">
                    Choisissez le salon où le site publie chaque type de
                    message. Un type désactivé ne publie rien, et rien ne
                    s&apos;accumule en attendant : le réactiver ne republie
                    pas le passé.
                </p>
                {settings.channels.length === 0 && (
                    <p className="discord-empty">
                        Aucun salon connu pour l&apos;instant : le bot
                        transmet la liste des salons du serveur Discord dès
                        qu&apos;il est connecté.
                    </p>
                )}
                {message && (
                    <p role="status" className="discord-message">
                        {message}
                    </p>
                )}
                <ul className="discord-feeds">
                    {settings.feeds.map((feed) => (
                        <FeedRow
                            key={`${feed.feed}-${feed.channel_id}-${feed.enabled}`}
                            feed={feed}
                            channels={settings.channels}
                            onDone={done}
                        />
                    ))}
                </ul>
            </div>

            {settings.failures.length > 0 && (
                <Failures settings={settings} onDone={done} />
            )}
        </>
    );
}

function BotStatus({ settings }: { settings: DiscordSettingsType }) {
    const { bot, pending, failed } = settings;
    return (
        <div className="snippet-container">
            <h2>Bot Discord</h2>
            <p
                className={`discord-bot ${bot.running ? "is-running" : "is-stopped"}`}
            >
                <span aria-hidden="true" className="discord-bot-dot" />
                {bot.running
                    ? `Connecté${bot.guild_name ? ` au serveur « ${bot.guild_name} »` : ""}`
                    : "Arrêté"}
                {bot.last_seen_at && (
                    <span className="admin-note">
                        {" "}
                        · dernière activité le {formatDateTime(bot.last_seen_at)}
                    </span>
                )}
            </p>
            {!bot.last_seen_at && (
                <p className="admin-note">
                    Le bot n&apos;a encore jamais été lancé. Les messages
                    l&apos;attendent : il les publiera à son premier
                    démarrage.
                </p>
            )}
            <p>
                {pending === 0
                    ? "Aucun message en attente."
                    : `${pending} message${pending > 1 ? "s" : ""} en attente d'envoi.`}
                {failed > 0 &&
                    ` ${failed} message${failed > 1 ? "s" : ""} en échec (voir plus bas).`}
            </p>
        </div>
    );
}

/** The channels as Discord shows them: grouped by category. */
function ChannelOptions({ channels }: { channels: DiscordChannelType[] }) {
    const groups = new Map<string, DiscordChannelType[]>();
    for (const channel of channels) {
        const key = channel.category ?? "";
        groups.set(key, [...(groups.get(key) ?? []), channel]);
    }
    const option = (c: DiscordChannelType) => (
        <option key={c.channel_id} value={c.channel_id} disabled={!c.can_post}>
            #{c.name}
            {c.can_post ? "" : " (le bot ne peut pas y écrire)"}
        </option>
    );
    return (
        <>
            {[...groups.entries()].map(([category, list]) =>
                category ? (
                    <optgroup key={category} label={category}>
                        {list.map(option)}
                    </optgroup>
                ) : (
                    list.map(option)
                ),
            )}
        </>
    );
}

function FeedRow({
    feed,
    channels,
    onDone,
}: {
    feed: DiscordFeedType;
    channels: DiscordChannelType[];
    onDone: (message: string, changed: boolean) => void;
}) {
    const [channelId, setChannelId] = useState(feed.channel_id ?? "");
    const [enabled, setEnabled] = useState(feed.enabled);
    const [busy, setBusy] = useState(false);

    const changed =
        channelId !== (feed.channel_id ?? "") || enabled !== feed.enabled;
    // A channel deleted on Discord since it was chosen
    const lost = feed.channel_id !== null && feed.channel_name === null;

    const save = async (event: FormEvent) => {
        event.preventDefault();
        setBusy(true);
        try {
            await axios.put(`/discord/feeds/${feed.feed}`, {
                channel_id: channelId || null,
                enabled,
            });
            onDone(`✅ ${feed.label} : réglage enregistré`, true);
        } catch (err) {
            onDone(`❌ ${getErrorMessage(err)}`, false);
        } finally {
            setBusy(false);
        }
    };

    const test = async () => {
        setBusy(true);
        try {
            await axios.post(`/discord/feeds/${feed.feed}/test`);
            onDone(
                `✅ Message de test envoyé au bot pour « ${feed.label} »`,
                true,
            );
        } catch (err) {
            onDone(`❌ ${getErrorMessage(err)}`, false);
        } finally {
            setBusy(false);
        }
    };

    const id = `discord-${feed.feed}`;
    return (
        <li className="discord-feed">
            <form onSubmit={save}>
                <div className="discord-feed-text">
                    <h3 id={`${id}-title`}>{feed.label}</h3>
                    <p>{FEED_HINTS[feed.feed]}</p>
                    {feed.updated_at && (
                        <p className="admin-note">
                            Modifié le {formatDateTime(feed.updated_at)}
                            {feed.updated_by && ` par ${feed.updated_by}`}
                        </p>
                    )}
                    {lost && (
                        <p role="alert" className="discord-lost">
                            Le salon choisi n&apos;existe plus sur Discord.
                        </p>
                    )}
                </div>
                <div className="discord-feed-controls">
                    <label htmlFor={`${id}-channel`}>Salon</label>
                    <select
                        id={`${id}-channel`}
                        value={channelId}
                        disabled={channels.length === 0}
                        onChange={(e) => {
                            setChannelId(e.target.value);
                            if (!e.target.value) setEnabled(false);
                        }}
                    >
                        <option value="">Aucun salon</option>
                        <ChannelOptions channels={channels} />
                    </select>
                    <label className="discord-switch">
                        <input
                            type="checkbox"
                            checked={enabled}
                            disabled={!channelId}
                            onChange={(e) => setEnabled(e.target.checked)}
                        />
                        Publier
                    </label>
                    <div className="discord-feed-actions">
                        {/* Only once something changed: a saved row has nothing to save */}
                        {changed && (
                            <button
                                type="submit"
                                className="button"
                                disabled={busy}
                            >
                                Enregistrer
                            </button>
                        )}
                        <button
                            type="button"
                            className="button button-quiet"
                            disabled={!feed.channel_id || changed || busy}
                            title={
                                changed
                                    ? "Enregistrez d'abord le salon choisi"
                                    : undefined
                            }
                            onClick={test}
                        >
                            Envoyer un test
                        </button>
                    </div>
                </div>
            </form>
        </li>
    );
}

function Failures({
    settings,
    onDone,
}: {
    settings: DiscordSettingsType;
    onDone: (message: string, changed: boolean) => void;
}) {
    const labels = Object.fromEntries(
        settings.feeds.map((f) => [f.feed, f.label]),
    );

    const retry = async (outboxId: number) => {
        try {
            await axios.post(`/discord/outbox/${outboxId}/retry`);
            onDone("✅ Le message sera renvoyé", true);
        } catch (err) {
            onDone(`❌ ${getErrorMessage(err)}`, false);
        }
    };

    return (
        <div className="snippet-container">
            <h2>Messages en échec</h2>
            <p className="admin-note">
                Le bot a abandonné ces messages après plusieurs essais.
                Corrigez la cause (salon supprimé, permissions du bot), puis
                renvoyez-les.
            </p>
            <div className="table-container">
                <table>
                    <thead>
                        <tr>
                            <th scope="col">Date</th>
                            <th scope="col">Type</th>
                            <th scope="col">Message</th>
                            <th scope="col">Erreur</th>
                            <th scope="col">
                                Action
                            </th>
                        </tr>
                    </thead>
                    <tbody>
                        {settings.failures.map((f) => (
                            <tr key={f.outbox_id}>
                                <td>{formatDateTime(f.created_at)}</td>
                                <td>{labels[f.feed] ?? f.feed}</td>
                                <td>{f.title}</td>
                                <td>
                                    {f.last_error ?? "-"} ({f.attempts} essais)
                                </td>
                                <td>
                                    <button
                                        type="button"
                                        className="button button-quiet"
                                        onClick={() => retry(f.outbox_id)}
                                    >
                                        Renvoyer
                                    </button>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
}
