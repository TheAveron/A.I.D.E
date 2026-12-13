import { useState, useMemo } from "react";
import { NewFaction } from "./newfaction";
import { useFactions } from "../../hooks/factions/factions";
import { useMemberCounts } from "../../hooks/factions/member_counts";
import { useMe } from "../../hooks/users/me";
import FactionTable from "./factions_table";
import ToolbarPanels from "../network/toolbar_panels";
import SortControl from "../common/sort_control";
import { sortSummary } from "../common/sort_utils";
import { useFaction } from "../../hooks/factions/faction";
import { useCurrencies } from "../../hooks/currencies/currency_links";
import { useAuth } from "../../utils/authcontext";
import LoginHint from "../common/login_hint";

const NO_FACTION = "Sans Faction";

type Props = {
    search: string;
    setSearch: (val: string) => void;
    sortKey: string;
    setSortKey: (key: string) => void;
    sortAsc: boolean;
    setSortAsc: (val: boolean) => void;
};

const SORT_OPTIONS = [
    { value: "name", label: "Nom" },
    { value: "members", label: "Membres" },
    { value: "approved", label: "Validation" },
];

function FactionToolbar({
    search,
    setSearch,
    sortKey,
    setSortKey,
    sortAsc,
    setSortAsc,
}: Props) {
    return (
        <ToolbarPanels
            sortSummary={sortSummary(
                SORT_OPTIONS,
                sortKey,
                sortAsc ? "asc" : "desc",
            )}
            search={
                <input
                    type="text"
                    placeholder="Rechercher une faction..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                />
            }
            sort={
                <SortControl
                    options={SORT_OPTIONS}
                    value={sortKey}
                    direction={sortAsc ? "asc" : "desc"}
                    onChange={(key, direction) => {
                        if (key) setSortKey(key);
                        setSortAsc(direction === "asc");
                    }}
                />
            }
        />
    );
}

export default function FactionList() {
    const { factions, loading, error, refresh } = useFactions();
    const { user } = useMe();
    const { token } = useAuth();
    const loggedIn = !!token;
    const { faction: UserFaction } = useFaction(
        user?.faction_id?.toString() ?? null,
    );

    const [search, setSearch] = useState("");
    const [sortKey, setSortKey] = useState("name");
    const [sortAsc, setSortAsc] = useState(true);
    const [page, setPage] = useState(1);
    const pageSize = 10;

    const { counts: memberCounts, refresh: refreshCounts } = useMemberCounts();

    // Every currency with its factions, in one request (one per row before)
    const { currencies, loading: currenciesLoading } = useCurrencies(loggedIn);
    const currencyByFaction = useMemo(() => {
        const names: Record<number, string> = {};
        for (const currency of currencies) {
            for (const f of currency.factions)
                names[f.faction_id] = currency.name;
        }
        return names;
    }, [currencies]);

    const filteredFactions = useMemo(() => {
        if (!factions) return [];

        return (
            factions
                // "Sans Faction" is where accounts wait, not a faction to join
                .filter((f) => f.name !== NO_FACTION)
                .filter((f) =>
                    [f.name, f.description]
                        .join(" ")
                        .toLowerCase()
                        .includes(search.toLowerCase()),
                )
                .sort((a, b) => {
                    let comp = 0;

                    if (sortKey === "name") {
                        comp = a.name.localeCompare(b.name);
                    } else if (sortKey === "members") {
                        comp =
                            (memberCounts[a.faction_id] ?? 0) -
                            (memberCounts[b.faction_id] ?? 0);
                    } else if (sortKey === "approved") {
                        comp =
                            a.is_approved === b.is_approved
                                ? 0
                                : a.is_approved
                                  ? -1
                                  : 1;
                    }

                    return sortAsc ? comp : -comp;
                })
        );
    }, [factions, search, sortKey, sortAsc, memberCounts]);

    const totalPages = Math.ceil(filteredFactions.length / pageSize);
    // The list can shrink under the current page (search, new data).
    const currentPage = Math.min(page, Math.max(totalPages, 1));

    const paginated = useMemo(() => {
        const start = (currentPage - 1) * pageSize;
        return filteredFactions.slice(start, start + pageSize);
    }, [filteredFactions, currentPage]);

    return (
        <div className="snippet-container factions-container">
            <div className="factions-header">
                <h2>Liste des factions</h2>
                {loggedIn &&
                    (!UserFaction || UserFaction.name === NO_FACTION) && (
                        <NewFaction
                            onCreated={() => {
                                refresh();
                                refreshCounts();
                            }}
                        />
                    )}
            </div>

            {!loggedIn && (
                <LoginHint>
                    pour rejoindre une faction ou fonder la vôtre.
                </LoginHint>
            )}

            <FactionToolbar
                search={search}
                setSearch={(value) => {
                    setSearch(value);
                    setPage(1);
                }}
                sortKey={sortKey}
                setSortKey={setSortKey}
                sortAsc={sortAsc}
                setSortAsc={setSortAsc}
            />

            <FactionTable
                factions={paginated}
                memberCounts={memberCounts}
                currencyByFaction={
                    // The currencies are read by players only (/currencies)
                    !loggedIn
                        ? undefined
                        : currenciesLoading
                          ? null
                          : currencyByFaction
                }
                currentFactionName={
                    UserFaction && UserFaction.name !== NO_FACTION
                        ? UserFaction.name
                        : null
                }
                onJoined={refreshCounts}
                loading={loading}
                error={error}
                totalPages={totalPages}
                page={currentPage}
                setPage={setPage}
                onRetry={refresh}
            />
        </div>
    );
}
