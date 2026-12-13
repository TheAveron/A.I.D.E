import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";

import { useMe } from "../../hooks/users/me";
import { useAdminOverview } from "../../hooks/admin/admin";
import AdminAudit from "../../components/admin/admin_audit";
import AdminCurrencies from "../../components/admin/admin_currencies";
import AdminDiscord from "../../components/admin/admin_discord";
import AdminFactions from "../../components/admin/admin_factions";
import AdminOffers from "../../components/admin/admin_offers";
import AdminTransactions from "../../components/admin/admin_transactions";
import AdminUsers from "../../components/admin/admin_users";
import PageHeader from "../../components/common/page_header";
import ServerAnnouncements from "../../components/announcements/server_announcements";
import {
    CATEGORY_LABELS,
    GLOBAL_ROLES,
    GLOBAL_ROLE_LABELS,
    can,
    isStaff,
} from "../../utils/permissions";

type Tab =
    | "apercu"
    | "comptes"
    | "factions"
    | "offres"
    | "transactions"
    | "monnaies"
    | "trains"
    | "annonces"
    | "moderation"
    | "discord"
    | "journal";

type TabGroup = { label: string | null; tabs: [Tab, string][] };

const ADMIN_SECTION = { id: "admin", label: "Administration" };

/** The administration panel; the tabs shown depend on the capabilities. */
export default function AdminPage() {
    const { user, loading, error } = useMe();
    const [params, setParams] = useSearchParams();
    const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

    if (error) return <p role="alert">{error}</p>;
    if (loading || !user) return <p>Chargement...</p>;

    const roles = user.global_roles ?? [];
    const accounts = can(user, "manage_accounts");
    const factions = can(user, "approve_factions");
    const market = can(user, "moderate_market");
    const currencies = can(user, "manage_currencies");
    const network = can(user, "manage_network");
    const addressCodes = can(user, "manage_address_codes");
    const announcements = can(user, "manage_announcements");
    const community =
        can(user, "manage_map") ||
        can(user, "moderate_schematics") ||
        can(user, "moderate_profiles");
    const discord = can(user, "manage_discord");

    if (!isStaff(user)) {
        return (
            <div className="information-container">
                <PageHeader
                    section={ADMIN_SECTION}
                    title="Accès réservé"
                    description="Cette page est réservée à l'équipe du serveur."
                />
            </div>
        );
    }

    // The tabs, by category of the staff's work: each shows when one of its
    // capabilities is held (the admin, root, sees them all)
    const when = (held: boolean, tab: Tab, label: string): [Tab, string][] =>
        held ? [[tab, label]] : [];
    const allGroups: TabGroup[] = [
        { label: null, tabs: when(true, "apercu", "Aperçu") },
        {
            label: CATEGORY_LABELS.admin,
            tabs: when(accounts, "comptes", "Comptes"),
        },
        {
            label: CATEGORY_LABELS.money_admin,
            tabs: [
                ...when(factions, "factions", "Factions"),
                ...when(market, "offres", "Offres"),
                ...when(market, "transactions", "Transactions"),
                ...when(currencies, "monnaies", "Monnaies"),
            ],
        },
        {
            label: CATEGORY_LABELS.train_admin,
            tabs: when(network || addressCodes, "trains", "Réseau ferré"),
        },
        {
            label: CATEGORY_LABELS.community_admin,
            tabs: [
                ...when(announcements, "annonces", "Annonces"),
                ...when(community, "moderation", "Modération"),
            ],
        },
        {
            label: CATEGORY_LABELS.discord_admin,
            tabs: when(discord, "discord", "Discord"),
        },
        { label: null, tabs: when(true, "journal", "Journal") },
    ];
    const groups = allGroups.filter((g) => g.tabs.length > 0);
    const tabs = groups.flatMap((g) => g.tabs);
    const requested = params.get("onglet");
    const tab: Tab = tabs.some(([value]) => value === requested)
        ? (requested as Tab)
        : "apercu";

    // The tab lives in the address: a reload or a shared link keeps it
    const select = (value: Tab, focus = false) => {
        const next = new URLSearchParams(params);
        if (value === "apercu") next.delete("onglet");
        else next.set("onglet", value);
        setParams(next, { replace: true });
        if (focus) tabRefs.current[value]?.focus();
    };

    // Arrows, Home and End move between tabs (the ARIA tabs pattern)
    const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
        const index = tabs.findIndex(([value]) => value === tab);
        const moves: Record<string, number> = {
            ArrowRight: index + 1,
            ArrowLeft: index - 1,
            Home: 0,
            End: tabs.length - 1,
        };
        if (!(event.key in moves)) return;
        event.preventDefault();
        const target = (moves[event.key] + tabs.length) % tabs.length;
        select(tabs[target][0], true);
    };

    return (
        <div className="information-container admin-page">
            <PageHeader
                section={ADMIN_SECTION}
                title="Panneau d'administration"
                description={
                    <>
                        Connecté en tant que{" "}
                        {roles.map((r) => GLOBAL_ROLE_LABELS[r] ?? r).join(", ")}.
                        Les actions sur ce qui appartient à d&apos;autres
                        joueurs sont inscrites au journal.
                    </>
                }
            />

            <div
                className="admin-tabs"
                role="tablist"
                aria-label="Sections de l'administration"
                onKeyDown={onKeyDown}
            >
                {groups.map((group, index) => (
                    <div
                        key={group.label ?? `g${index}`}
                        className="admin-tab-group"
                        role="presentation"
                    >
                        {group.label && (
                            <span
                                id={`admin-group-${index}`}
                                className="admin-tab-group-label"
                                aria-hidden="true"
                            >
                                {group.label}
                            </span>
                        )}
                        <div className="admin-tab-group-tabs" role="presentation">
                            {group.tabs.map(([value, label]) => (
                                <button
                                    key={value}
                                    ref={(el) => {
                                        tabRefs.current[value] = el;
                                    }}
                                    id={`admin-tab-${value}`}
                                    type="button"
                                    role="tab"
                                    aria-selected={tab === value}
                                    aria-controls="admin-panel"
                                    aria-describedby={
                                        group.label
                                            ? `admin-group-${index}`
                                            : undefined
                                    }
                                    tabIndex={tab === value ? 0 : -1}
                                    onClick={() => select(value)}
                                >
                                    {label}
                                </button>
                            ))}
                        </div>
                    </div>
                ))}
            </div>

            <div
                id="admin-panel"
                className="admin-panel"
                role="tabpanel"
                aria-labelledby={`admin-tab-${tab}`}
            >
                {tab === "apercu" && (
                    <AdminOverview
                        canAccounts={accounts}
                        canFactions={factions}
                        canAddressCodes={addressCodes}
                        canTrains={network}
                        canSchematics={can(user, "moderate_schematics")}
                        onOpen={select}
                    />
                )}
                {tab === "comptes" && accounts && <AdminUsers />}
                {tab === "factions" && factions && (
                    <AdminFactions
                        canDelete={can(user, "delete_factions")}
                        canRemoveEmblem={can(user, "moderate_profiles")}
                    />
                )}
                {tab === "offres" && market && <AdminOffers />}
                {tab === "transactions" && market && <AdminTransactions />}
                {tab === "monnaies" && currencies && <AdminCurrencies />}
                {tab === "trains" && (network || addressCodes) && (
                    <AdminTrains
                        canNetwork={network}
                        canAddressCodes={addressCodes}
                    />
                )}
                {tab === "annonces" && announcements && (
                    <ServerAnnouncements manage />
                )}
                {tab === "discord" && discord && (
                    <AdminDiscord canBotKey={can(user, "manage_bot_key")} />
                )}
                {tab === "moderation" && community && (
                    <AdminModeration
                        canMap={can(user, "manage_map")}
                        canSchematics={can(user, "moderate_schematics")}
                        canProfiles={can(user, "moderate_profiles")}
                    />
                )}
                {tab === "journal" && (
                    <AdminAudit
                        categories={
                            can(user, "view_full_audit")
                                ? GLOBAL_ROLES.slice()
                                : GLOBAL_ROLES.filter((r) => roles.includes(r))
                        }
                    />
                )}
            </div>
        </div>
    );
}

/** The first tab: the size of things, and what is waiting for the staff. */
function AdminOverview({
    canAccounts,
    canFactions,
    canAddressCodes,
    canTrains,
    canSchematics,
    onOpen,
}: {
    canAccounts: boolean;
    canFactions: boolean;
    canAddressCodes: boolean;
    canTrains: boolean;
    canSchematics: boolean;
    onOpen: (tab: Tab) => void;
}) {
    const { overview, loading, error } = useAdminOverview();

    if (error) return <p role="alert">{error}</p>;
    if (loading || !overview) return <p>Chargement...</p>;

    const tiles: { label: string; value: number; hint?: ReactNode }[] = [
        { label: "Comptes", value: overview.users, hint: `dont ${overview.staff} dans l'équipe` },
        { label: "Factions approuvées", value: overview.factions },
        { label: "Offres ouvertes", value: overview.offers_open },
        { label: "Schematics", value: overview.schematics },
        { label: "Actions au journal", value: overview.audit_last_week, hint: "ces 7 derniers jours" },
    ];

    return (
        <div className="admin-overview">
            {canFactions && overview.factions_pending > 0 && (
                <div className="admin-todo" role="status">
                    <p>
                        <strong>
                            {overview.factions_pending} faction
                            {overview.factions_pending > 1 ? "s attendent" : " attend"}{" "}
                            votre approbation.
                        </strong>{" "}
                        Tant qu&apos;elle n&apos;est pas approuvée, une faction
                        n&apos;apparaît pas dans la liste publique.
                    </p>
                    <button
                        type="button"
                        className="button"
                        onClick={() => onOpen("factions")}
                    >
                        Voir les factions en attente
                    </button>
                </div>
            )}
            {canAddressCodes && overview.address_requests_pending > 0 && (
                <div className="admin-todo" role="status">
                    <p>
                        <strong>
                            {overview.address_requests_pending} demande
                            {overview.address_requests_pending > 1 ? "s" : ""} de
                            code d&apos;adresse en attente.
                        </strong>{" "}
                        Accepter une demande attribue le prochain code libre.
                    </p>
                    <Link className="button" to="/codes-adresse">
                        Voir les demandes
                    </Link>
                </div>
            )}
            {!(
                (canFactions && overview.factions_pending > 0) ||
                (canAddressCodes && overview.address_requests_pending > 0)
            ) && (
                <p className="admin-all-clear">✓ Rien n&apos;attend votre intervention.</p>
            )}

            <dl className="admin-tiles">
                {tiles.map((t) => (
                    <div key={t.label}>
                        <dt>{t.label}</dt>
                        <dd>{t.value.toLocaleString("fr-FR")}</dd>
                        {t.hint && <dd className="admin-tile-hint">{t.hint}</dd>}
                    </div>
                ))}
            </dl>

            <div className="admin-shortcuts">
                <h2>Raccourcis</h2>
                <ul>
                    {canAccounts && (
                        <li>
                            <button type="button" className="link-button" onClick={() => onOpen("comptes")}>
                                Gérer les comptes et les rôles
                            </button>
                        </li>
                    )}
                    {canTrains && (
                        <li>
                            <Link to="/lines">Lignes, gares et trains</Link>
                        </li>
                    )}
                    {canAddressCodes && (
                        <li>
                            <Link to="/codes-adresse">Registre des codes d&apos;adresse</Link>
                        </li>
                    )}
                    {canSchematics && (
                        <li>
                            <Link to="/schematiques">Galerie de schematics</Link>{" "}
                            <span className="admin-note">
                                (supprimer un schematic depuis sa page)
                            </span>
                        </li>
                    )}
                    <li>
                        <button type="button" className="link-button" onClick={() => onOpen("journal")}>
                            Consulter le journal
                        </button>
                    </li>
                </ul>
            </div>
        </div>
    );
}

function AdminTrains({
    canNetwork,
    canAddressCodes,
}: {
    canNetwork: boolean;
    canAddressCodes: boolean;
}) {
    return (
        <div className="snippet-container">
            <h2>Réseau ferré</h2>
            {canNetwork && (
                <>
                    <p>
                        Vous pouvez modifier ou retirer tous les trains, lignes et
                        gares, publier des perturbations sur toutes les lignes et
                        dire si un schematic est conforme aux normes
                        ferroviaires, depuis leurs pages. Les actions sur ce qui
                        appartient à d&apos;autres sont inscrites au journal.
                    </p>
                    <div className="toolbar">
                        <Link className="button" to="/trains">
                            Trains
                        </Link>
                        <Link className="button" to="/lines">
                            Lignes
                        </Link>
                        <Link className="button" to="/stations">
                            Gares
                        </Link>
                    </div>
                </>
            )}
            {canAddressCodes && (
                <>
                    <h3>Codes d&apos;adresse</h3>
                    <p>
                        Attribuez, modifiez ou libérez les codes d&apos;adresse
                        des colis, et répondez aux demandes des joueurs.
                    </p>
                    <div className="toolbar">
                        <Link className="button" to="/codes-adresse">
                            Registre des codes d&apos;adresse
                        </Link>
                    </div>
                </>
            )}
        </div>
    );
}

/** The community's moderation: where each tool lives on the site. */
function AdminModeration({
    canMap,
    canSchematics,
    canProfiles,
}: {
    canMap: boolean;
    canSchematics: boolean;
    canProfiles: boolean;
}) {
    return (
        <div className="snippet-container">
            <h2>Modération</h2>
            <p className="admin-note">
                Ces actions se font depuis les pages concernées et sont inscrites
                au journal quand elles touchent ce qui appartient à d&apos;autres.
            </p>
            <ul className="admin-moderation">
                {canMap && (
                    <li>
                        <Link to="/actual">Carte</Link> : modifier ou supprimer les
                        territoires et points de tout le monde, placer le spawn.
                    </li>
                )}
                {canSchematics && (
                    <li>
                        <Link to="/schematiques">Galerie de schematics</Link> :
                        modifier ou supprimer un schematic depuis sa page,
                        afficher de nouveau les{" "}
                        <Link to="/schematiques?masques=1">schematics masqués</Link>.
                    </li>
                )}
                {canProfiles && (
                    <li>
                        Profils : le bouton « Effacer le profil » de la page
                        d&apos;un joueur retire son pseudo Minecraft et sa
                        présentation ; « Retirer l&apos;emblème » sur la page
                        d&apos;une faction retire une image inadaptée.
                    </li>
                )}
            </ul>
        </div>
    );
}
