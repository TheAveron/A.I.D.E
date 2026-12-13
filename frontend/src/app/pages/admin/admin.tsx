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
import { GLOBAL_ROLE_LABELS, can, isStaff } from "../../utils/permissions";

type Tab =
    | "apercu"
    | "comptes"
    | "factions"
    | "offres"
    | "transactions"
    | "monnaies"
    | "trains"
    | "annonces"
    | "discord"
    | "journal";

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
    const currencies = can(user, "manage_currencies") || market;
    const network = can(user, "manage_network");
    // The network tab also tells whoever hands out roles who runs it
    const networkTab = network || can(user, "manage_roles");
    const announcements = can(user, "manage_announcements");
    const addressCodes = can(user, "manage_address_codes");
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

    const tabs: [Tab, string][] = [
        ["apercu", "Aperçu"],
        ...(accounts ? ([["comptes", "Comptes"]] as [Tab, string][]) : []),
        ...(factions ? ([["factions", "Factions"]] as [Tab, string][]) : []),
        ...(market
            ? ([
                  ["offres", "Offres"],
                  ["transactions", "Transactions"],
              ] as [Tab, string][])
            : []),
        ...(currencies ? ([["monnaies", "Monnaies"]] as [Tab, string][]) : []),
        ...(networkTab
            ? ([["trains", "Réseau ferré"]] as [Tab, string][])
            : []),
        ...(announcements
            ? ([["annonces", "Annonces"]] as [Tab, string][])
            : []),
        ...(discord ? ([["discord", "Discord"]] as [Tab, string][]) : []),
        ["journal", "Journal"],
    ];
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
                {tabs.map(([value, label]) => (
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
                        tabIndex={tab === value ? 0 : -1}
                        onClick={() => select(value)}
                    >
                        {label}
                    </button>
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
                        canTrains={networkTab}
                        onOpen={select}
                    />
                )}
                {tab === "comptes" && accounts && <AdminUsers />}
                {tab === "factions" && factions && <AdminFactions />}
                {tab === "offres" && market && <AdminOffers />}
                {tab === "transactions" && market && <AdminTransactions />}
                {tab === "monnaies" && currencies && <AdminCurrencies />}
                {tab === "trains" && <AdminTrains isTrainAdmin={network} />}
                {tab === "annonces" && announcements && (
                    <ServerAnnouncements manage />
                )}
                {tab === "discord" && discord && (
                    <AdminDiscord canBotKey={can(user, "manage_bot_key")} />
                )}
                {tab === "journal" && <AdminAudit />}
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
    onOpen,
}: {
    canAccounts: boolean;
    canFactions: boolean;
    canAddressCodes: boolean;
    canTrains: boolean;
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
                    <li>
                        <Link to="/schematiques">Galerie de schematics</Link>{" "}
                        <span className="admin-note">
                            (un admin peut supprimer un schematic depuis sa page)
                        </span>
                    </li>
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

function AdminTrains({ isTrainAdmin }: { isTrainAdmin: boolean }) {
    return (
        <div className="snippet-container">
            <h2>Réseau ferré</h2>
            <p>
                {isTrainAdmin
                    ? "En tant qu'admin réseau, vous pouvez modifier ou retirer tous les trains, lignes et gares depuis leurs pages. Ces actions sont inscrites au journal."
                    : "Seul un admin réseau peut modifier les trains, lignes et gares des autres. Donnez ce rôle depuis l'onglet Comptes."}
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
        </div>
    );
}
