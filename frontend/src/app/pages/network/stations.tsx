import { useState } from "react";
import { Link } from "react-router";

import { useStations } from "../../hooks/network/stations";
import { usePagination } from "../../hooks/common/pagination";
import NewStation from "../../components/network/new_station";
import { Pagination } from "../../components/common/pagination";
import ToolbarPanels from "../../components/network/toolbar_panels";
import { DIMENSIONS } from "../../types/trains";
import PageHeader from "../../components/common/page_header";
import { useAuth } from "../../utils/authcontext";

const PER_PAGE = 20;

/** The index of stations, with their coordinates. */
export default function StationsPage() {
    const [search, setSearch] = useState("");
    const [dimension, setDimension] = useState("");
    const { stations, loading, error } = useStations(search, dimension);
    const { token } = useAuth();
    const { pageItems, page, totalPages, setPage } = usePagination(
        stations,
        PER_PAGE,
    );

    return (
        <div className="information-container">
            <PageHeader
                title="Gares"
                description="Toutes les gares enregistrées, avec leurs coordonnées et leurs quais. Tout joueur peut en ajouter une."
                actions={token ? <NewStation /> : undefined}
            />
            <div className="snippet-container">
                <ToolbarPanels
                    activeFilters={dimension ? 1 : 0}
                    search={
                        <input
                            type="text"
                            placeholder="Rechercher une gare..."
                            aria-label="Rechercher une gare"
                            maxLength={60}
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                        />
                    }
                    filters={
                        <select
                            aria-label="Filtrer par dimension"
                            value={dimension}
                            onChange={(e) => setDimension(e.target.value)}
                        >
                            <option value="">Toutes les dimensions</option>
                            {Object.entries(DIMENSIONS).map(
                                ([value, label]) => (
                                    <option key={value} value={value}>
                                        {label}
                                    </option>
                                ),
                            )}
                        </select>
                    }
                />
                <div className="table-container">
                    <table className="card-table">
                        <thead>
                            <tr>
                                <th>Gare</th>
                                <th>Dimension</th>
                                <th>X</th>
                                <th>Y</th>
                                <th>Z</th>
                                <th>Quais</th>
                            </tr>
                        </thead>
                        <tbody>
                            {error ? (
                                <tr>
                                    <td colSpan={6}>{error}</td>
                                </tr>
                            ) : loading ? (
                                <tr>
                                    <td colSpan={6}>Chargement...</td>
                                </tr>
                            ) : pageItems.length === 0 ? (
                                <tr className="empty-state">
                                    <td colSpan={6}>Aucune gare trouvée.</td>
                                </tr>
                            ) : (
                                pageItems.map((station) => (
                                    <tr key={station.station_id}>
                                        <td data-label="Gare">
                                            <Link
                                                to={`/station/${station.station_id}`}
                                            >
                                                {station.name}
                                            </Link>
                                        </td>
                                        <td data-label="Dimension">
                                            {DIMENSIONS[station.dimension]}
                                        </td>
                                        <td data-label="X">{station.x}</td>
                                        <td data-label="Y">
                                            {station.y ?? "-"}
                                        </td>
                                        <td data-label="Z">{station.z}</td>
                                        <td data-label="Quais">
                                            {station.platforms.length}
                                        </td>
                                    </tr>
                                ))
                            )}
                        </tbody>
                    </table>
                </div>
                <Pagination
                    page={page}
                    totalPages={totalPages}
                    setPage={setPage}
                />
            </div>
        </div>
    );
}
