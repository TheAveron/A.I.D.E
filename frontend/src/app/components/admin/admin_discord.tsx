import axios from "axios";
import { useState, type FormEvent } from "react";

import { useDiscordSettings } from "../../hooks/admin/discord";
import { getErrorMessage } from "../../utils/apierror";
import { formatDateTime } from "../../utils/dates";
import type {
    DiscordChannelType,
    DiscordFactionChannelType,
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
    schematics:
        "Un salon de type forum : un fil par schematic publié, où arrivent ses nouvelles versions et le badge « conforme aux normes ferroviaires ».",
    network_board:
        "Un seul message que le bot met à jour : l'état de chaque ligne et les perturbations en cours. Choisissez un salon où personne n'écrit, et épinglez-y le message si vous le souhaitez.",
    events: "Les événements du serveur publiés sur le site, et leur rappel une heure avant.",
    site_status:
        "Le bot prévient ici quand le site ne lui répond plus depuis une minute et demie, puis quand il répond de nouveau. Un salon lu par l'équipe suffit.",
    staff_alerts:
        "Chaque rôle de l'équipe donné ou retiré, et chaque mot de passe réinitialisé par un admin. Choisissez un salon que seule l'équipe peut lire.",
};

/** The Discord settings: is the bot running, where each feed is posted. */
export default function AdminDiscord({ canBotKey }: { canBotKey: boolean }) {
    const { settings, error, refresh } = useDiscordSettings();
    const [message, setMessage] = useState("");

    if (error) return <p role="alert">{error}</p>;
    // Only the first load shows the placeholder: a refresh keeps the blocks
    // mounted, or the new bot key (shown once, kept in BotKey's state) would
    // vanish as soon as it is created.
    if (!settings) return <p>Chargement...</p>;

    const done = (text: string, changed: boolean) => {
        setMessage(text);
        if (changed) refresh();
    };

    return (
        <>
            <BotStatus settings={settings} />
            {canBotKey && (
                <BotKey settings={settings} onGenerated={() => refresh()} />
            )}

            <div className="snippet-container">
                <h2>Publications sur Discord</h2>
                <p className="admin-note">
                    Choisissez le salon où le site publie chaque type de
                    message. Un type désactivé ne publie rien, et rien ne
                    s&apos;accumule en attendant : le réactiver ne republie pas
                    le passé.
                </p>
                {settings.channels.length === 0 && (
                    <p className="discord-empty">
                        Aucun salon connu pour l&apos;instant : le bot transmet
                        la liste des salons du serveur Discord dès qu&apos;il
                        est connecté.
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
                            factionChannels={
                                new Map(
                                    settings.factions
                                        .filter((f) => f.channel_id)
                                        .map((f) => [
                                            f.channel_id as string,
                                            f.faction_name,
                                        ]),
                                )
                            }
                            onDone={done}
                        />
                    ))}
                </ul>
            </div>

            <FactionChannels settings={settings} onDone={done} />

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
                        · dernière activité le{" "}
                        {formatDateTime(bot.last_seen_at)}
                    </span>
                )}
            </p>
            {!bot.last_seen_at && (
                <p className="admin-note">
                    Le bot n&apos;a encore jamais été lancé. Les messages
                    l&apos;attendent : il les publiera à son premier démarrage.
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

/** The key the bot uses to call the site. Shown once, when generated: only
 * its fingerprint is kept. */
function BotKey({
    settings,
    onGenerated,
}: {
    settings: DiscordSettingsType;
    onGenerated: () => void;
}) {
    const created = settings.bot.key_created_at;
    const [key, setKey] = useState("");
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);

    const generate = async () => {
        if (
            created &&
            !window.confirm(
                "L'ancienne clé cessera aussitôt de fonctionner : le bot s'arrêtera jusqu'à ce que la nouvelle soit dans ses réglages. Continuer ?",
            )
        )
            return;
        setBusy(true);
        setError("");
        try {
            const r = await axios.post<{ key: string }>("/discord/bot-key");
            setKey(r.data.key);
            onGenerated();
        } catch (err) {
            setError(`❌ ${getErrorMessage(err)}`);
        } finally {
            setBusy(false);
        }
    };

    return (
        <div className="snippet-container">
            <h2>Clé du bot</h2>
            <p className="admin-note">
                Le bot passe par le site avec cette clé, et seulement depuis
                la machine du site.{" "}
                {created
                    ? `Clé actuelle créée le ${formatDateTime(created)}.`
                    : "Aucune clé pour l'instant : le bot ne peut pas fonctionner."}
            </p>
            {key ? (
                <div className="discord-key" role="status">
                    <p>
                        Copiez cette clé dans le réglage{" "}
                        <code>AIDE_BOT_API_KEY</code> du bot, puis redémarrez le
                        bot. Elle ne sera plus jamais affichée.
                    </p>
                    <input
                        type="text"
                        readOnly
                        value={key}
                        aria-label="Nouvelle clé du bot"
                        onFocus={(e) => e.target.select()}
                    />
                </div>
            ) : (
                <button
                    type="button"
                    className="button"
                    disabled={busy}
                    onClick={generate}
                >
                    {created ? "Changer la clé" : "Créer la clé"}
                </button>
            )}
            {error && <p role="alert">{error}</p>}
        </div>
    );
}

/** The channels as Discord shows them: grouped by category. `taken` (id →
 * who uses it) greys out the channels that belong to somebody else. */
function ChannelOptions({
    channels,
    taken = new Map(),
}: {
    channels: DiscordChannelType[];
    taken?: Map<string, string>;
}) {
    const groups = new Map<string, DiscordChannelType[]>();
    for (const channel of channels) {
        const key = channel.category ?? "";
        groups.set(key, [...(groups.get(key) ?? []), channel]);
    }
    const option = (c: DiscordChannelType) => {
        const user = taken.get(c.channel_id);
        return (
            <option
                key={c.channel_id}
                value={c.channel_id}
                disabled={!c.can_post || user !== undefined}
            >
                #{c.name}
                {!c.can_post
                    ? " (le bot ne peut pas y écrire)"
                    : user
                      ? ` (${user})`
                      : ""}
            </option>
        );
    };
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
    factionChannels,
    onDone,
}: {
    feed: DiscordFeedType;
    channels: DiscordChannelType[];
    /** The factions' channels, which a feed may not use */
    factionChannels: Map<string, string>;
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
                        <ChannelOptions
                            channels={channels.filter(
                                (c) =>
                                    c.kind ===
                                    (feed.feed === "schematics"
                                        ? "forum"
                                        : "text"),
                            )}
                            taken={factionChannels}
                        />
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
                Le bot a abandonné ces messages après plusieurs essais. Corrigez
                la cause (salon supprimé, permissions du bot), puis
                renvoyez-les.
            </p>
            <div className="table-container">
                <table className="card-table">
                    <thead>
                        <tr>
                            <th scope="col">Date</th>
                            <th scope="col">Type</th>
                            <th scope="col">Message</th>
                            <th scope="col">Erreur</th>
                            <th scope="col">Action</th>
                        </tr>
                    </thead>
                    <tbody>
                        {settings.failures.map((f) => (
                            <tr key={f.outbox_id}>
                                <td data-label="Date">
                                    {formatDateTime(f.created_at)}
                                </td>
                                <td data-label="Type">
                                    {labels[f.feed] ?? f.feed}
                                </td>
                                <td className="card-wide" data-label="Message">
                                    {f.title}
                                </td>
                                <td className="card-wide" data-label="Erreur">
                                    {f.last_error ?? "-"} ({f.attempts} essais)
                                </td>
                                <td className="card-actions">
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

/** Each faction's announcement channel: given here, switched on by the
 * faction (those who write its announcements) on its page. */
function FactionChannels({
    settings,
    onDone,
}: {
    settings: DiscordSettingsType;
    onDone: (message: string, changed: boolean) => void;
}) {
    const [busy, setBusy] = useState<number | null>(null);

    // Who uses each channel already: a channel serves one faction or one feed
    const usedBy = (faction: DiscordFactionChannelType) => {
        const taken = new Map<string, string>();
        for (const f of settings.feeds) {
            if (f.channel_id) taken.set(f.channel_id, f.label);
        }
        for (const f of settings.factions) {
            if (f.channel_id && f.faction_id !== faction.faction_id) {
                taken.set(f.channel_id, f.faction_name);
            }
        }
        return taken;
    };

    const give = async (
        faction: DiscordFactionChannelType,
        channelId: string,
    ) => {
        setBusy(faction.faction_id);
        try {
            await axios.put(`/discord/factions/${faction.faction_id}/channel`, {
                channel_id: channelId || null,
            });
            onDone(
                channelId
                    ? `✅ Salon attribué à ${faction.faction_name}. La faction active la publication depuis sa page.`
                    : `✅ Salon retiré à ${faction.faction_name}`,
                true,
            );
        } catch (err) {
            onDone(`❌ ${getErrorMessage(err)}`, false);
        } finally {
            setBusy(null);
        }
    };

    return (
        <div className="snippet-container">
            <h2>Salons d&apos;annonces des factions</h2>
            <p className="admin-note">
                Attribuez à une faction son salon d&apos;annonces, après en
                avoir réglé l&apos;accès sur Discord. Ceux qui écrivent les
                annonces de la faction choisissent ensuite, sur sa page, de les
                y publier. Un salon ne sert qu&apos;à une faction.
            </p>
            {settings.factions.length === 0 ? (
                <p className="empty-state">Aucune faction approuvée.</p>
            ) : (
                <div className="table-container">
                    <table className="discord-factions">
                        <thead>
                            <tr>
                                <th scope="col">Faction</th>
                                <th scope="col">Salon</th>
                                <th scope="col">Publication</th>
                            </tr>
                        </thead>
                        <tbody>
                            {settings.factions.map((f) => (
                                <tr key={f.faction_id}>
                                    <th scope="row">{f.faction_name}</th>
                                    <td>
                                        <select
                                            aria-label={`Salon de ${f.faction_name}`}
                                            value={f.channel_id ?? ""}
                                            disabled={
                                                busy !== null ||
                                                settings.channels.length === 0
                                            }
                                            onChange={(e) =>
                                                give(f, e.target.value)
                                            }
                                        >
                                            <option value="">
                                                Aucun salon
                                            </option>
                                            <ChannelOptions
                                                channels={settings.channels.filter(
                                                    (c) => c.kind === "text",
                                                )}
                                                taken={usedBy(f)}
                                            />
                                        </select>
                                        {f.channel_id && !f.channel_name && (
                                            <p className="discord-lost">
                                                Ce salon n&apos;existe plus.
                                            </p>
                                        )}
                                    </td>
                                    <td>
                                        {!f.channel_id
                                            ? "-"
                                            : f.enabled
                                              ? "Activée par la faction"
                                              : "Pas encore activée"}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </div>
    );
}
