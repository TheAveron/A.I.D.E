import { Navigate, useParams } from "react-router";

import FactionAnnouncements from "../../components/announcements/faction_announcements";
import LoginHint from "../../components/common/login_hint";
import PageTabs from "../../components/common/page_tabs";
import CurrencyInfo from "../../components/currencies/currency_info";
import FactionActivity from "../../components/factions/faction_activity";
import FactionApprovalNotice from "../../components/factions/faction_approval_notice";
import FactionBanner from "../../components/factions/faction_banner";
import FactionDocuments from "../../components/factions/faction_documents";
import FactionInfo from "../../components/factions/faction_infos";
import JoinRequestsPanel from "../../components/factions/join_requests_panel";
import RolesTable from "../../components/factions/roles_table";
import OfferList from "../../components/offers/offerslist";
import HistoryTable from "../../components/transactions/history_table";
import TransactionsTable from "../../components/transactions/transaction_table";
import UsersTable from "../../components/users/userlist";
import { useFaction } from "../../hooks/factions/faction";
import { useRoles } from "../../hooks/factions/factionroles";
import { useRole } from "../../hooks/factions/role";
import { useMe } from "../../hooks/users/me";
import { useAuth } from "../../utils/authcontext";
import { usePageTitle } from "../../utils/pagetitle";
import { can } from "../../utils/permissions";

// The parts of the page, by address segment ("" is the overview)
// (`public`: shown to visitors, whose page leaves out the members' parts)
const TABS = [
    { slug: "", label: "Aperçu", public: true },
    { slug: "membres", label: "Membres", public: false },
    { slug: "monnaie", label: "Monnaie", public: false },
    { slug: "marche", label: "Marché", public: false },
    { slug: "documents", label: "Documents", public: true },
] as const;

const MEMBERS_PARTS =
    "pour voir les membres, la monnaie, le marché et l'activité de la faction.";

type TabSlug = (typeof TABS)[number]["slug"];

function isTab(value: string): value is TabSlug {
    return TABS.some((t) => t.slug === value);
}

export default function FactionDashboard() {
    const { factionid, tab: tabParam } = useParams();
    const slug = tabParam ?? "";
    const tab: TabSlug = isTab(slug) ? slug : "";

    const { token } = useAuth();
    const loggedIn = !!token;
    const { faction, loading, error, refresh } = useFaction(factionid ?? null);
    usePageTitle(faction?.name);
    const { user } = useMe();
    const { role } = useRole(user?.role_id ?? null);
    const { roles } = useRoles(factionid ?? null);

    const id = Number(factionid);
    const ownRole = !!role && role.faction_id === id && user?.faction_id === id;
    // Same rule as the API (crud/offer_history): view_transactions in this faction
    const canSeeHistory = ownRole && !!role?.view_transactions;
    const canHandleRequests = !!role?.handle_members && role.faction_id === id;
    const canManageRoles =
        !!role &&
        !!role.manage_roles &&
        !!roles?.some((r) => r.role_id === role.role_id);

    if (error) {
        return (
            <div className="information-container">
                <p role="alert">{error}</p>
            </div>
        );
    }
    if (loading || !factionid) {
        return (
            <div className="information-container">
                <p>Chargement de la faction...</p>
            </div>
        );
    }
    if (!faction) {
        return (
            <div className="information-container">
                <p>Faction introuvable.</p>
            </div>
        );
    }

    const base = `/faction/${faction.faction_id}`;

    return (
        <div className={`information-container faction-tab-${tab || "apercu"}`}>
            <FactionBanner faction={faction} onChanged={refresh} />
            {/* Members (and admins) read what waits for the approval */}
            {!faction.is_approved &&
                !faction.deleted_at &&
                (user?.faction_id === id || can(user, "approve_factions")) && (
                    <FactionApprovalNotice factionId={id} />
                )}
            <PageTabs
                label="Parties de la faction"
                current={tab ? `${base}/${tab}` : base}
                tabs={TABS.filter((t) => loggedIn || t.public).map((t) => ({
                    to: t.slug ? `${base}/${t.slug}` : base,
                    label: t.label,
                }))}
            />

            {tab === "" && (
                <>
                    <FactionInfo faction={faction} onChanged={refresh} />
                    {loggedIn ? (
                        <>
                            <FactionAnnouncements factionId={factionid} />
                            <FactionActivity factionId={factionid} />
                        </>
                    ) : (
                        <LoginHint>{MEMBERS_PARTS}</LoginHint>
                    )}
                </>
            )}

            {/* A visitor following a link to a members' part: the overview
                says what logging in shows */}
            {!loggedIn && !TABS.find((t) => t.slug === tab)?.public && (
                <Navigate to={base} replace />
            )}

            {loggedIn && tab === "membres" && (
                <>
                    <UsersTable />
                    {canHandleRequests && (
                        <JoinRequestsPanel factionId={factionid} />
                    )}
                    {canManageRoles && <RolesTable />}
                </>
            )}

            {loggedIn && tab === "monnaie" && <CurrencyInfo />}

            {loggedIn && tab === "marche" && (
                <>
                    <OfferList
                        factionId={factionid}
                        offersPerPage={10}
                        canCreate={user?.faction_id === id}
                    />
                    {role?.view_transactions && (
                        <TransactionsTable factionId={factionid} />
                    )}
                    {canSeeHistory && (
                        <HistoryTable
                            factionId={factionid}
                            HistoriesPerPage={10}
                        />
                    )}
                </>
            )}

            {tab === "documents" && <FactionDocuments factionId={factionid} />}
        </div>
    );
}
