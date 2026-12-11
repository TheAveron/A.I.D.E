import { useLocation, useSearchParams } from "react-router";

import { useMe } from "../../hooks/users/me";
import { useRole } from "../../hooks/factions/role";
import HistoryTable from "../../components/transactions/history_table";
import TransactionsTable from "../../components/transactions/transaction_table";
import PageHeader from "../../components/common/page_header";
import PageTabs, { type PageTab } from "../../components/common/page_tabs";

/**
 * The logged-in user's trades (as buyer or as seller), their faction's trades
 * when their role may see them, and what happened to their offers: one tab
 * each, rather than three tables stacked (mostly empty) on one page. The tab
 * lives in the address (?onglet=), so a reload or a shared link keeps it.
 */
function Transactions() {
    const { user, loading, error } = useMe();
    const { role } = useRole(user?.role_id ?? null);
    const [params] = useSearchParams();
    const { pathname } = useLocation();
    // The server only sends a faction's transactions to roles that may see them
    const showFaction =
        !!user?.faction_id &&
        !!role?.view_transactions &&
        role.faction_id === user.faction_id;

    if (error) return <p role="alert">{error}</p>;
    if (loading || !user) return <p>Chargement...</p>;

    const tabs: (PageTab & { id: string })[] = [
        { id: "echanges", to: pathname, label: "Mes échanges" },
        ...(showFaction
            ? [
                  {
                      id: "faction",
                      to: `${pathname}?onglet=faction`,
                      label: "Ma faction",
                  },
              ]
            : []),
        {
            id: "offres",
            to: `${pathname}?onglet=offres`,
            label: "Historique de mes offres",
        },
    ];
    const tab =
        tabs.find((t) => t.id === params.get("onglet")) ?? tabs[0];

    return (
        <div className="information-container">
            <PageHeader
                title="Transactions"
                description="L'historique de vos échanges sur le marché, et ceux de votre faction si votre rôle le permet."
            />
            <PageTabs
                label="Parties des transactions"
                tabs={tabs}
                current={tab.to}
            />
            {tab.id === "echanges" && (
                <TransactionsTable
                    userId={user.user_id.toString()}
                    perPage={15}
                    title={null}
                />
            )}
            {tab.id === "faction" && (
                <TransactionsTable
                    factionId={user.faction_id?.toString()}
                    perPage={15}
                    title={null}
                />
            )}
            {tab.id === "offres" && (
                <HistoryTable
                    userId={user.user_id.toString()}
                    HistoriesPerPage={15}
                    title={null}
                />
            )}
        </div>
    );
}

export default Transactions;
