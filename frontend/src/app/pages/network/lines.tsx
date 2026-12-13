import { Link } from "react-router";

import { useLineNotices } from "../../hooks/network/linenotices";
import { useLines } from "../../hooks/network/trains";
import { useTrainRights } from "../../hooks/network/trainrights";
import LineStatusBadge from "../../components/network/line_status_badge";
import LineSwatch from "../../components/network/line_swatch";
import NewLine from "../../components/network/new_line";
import PageHeader from "../../components/common/page_header";
import { lineStatus } from "../../utils/linestatus";

/** All the lines, with their two ends. */
export default function LinesPage() {
    const { lines, loading, error } = useLines();
    const { notices } = useLineNotices();
    const rights = useTrainRights();
    const canCreate = rights.isTrainAdmin || rights.ownerFactionId !== null;

    return (
        <div className="information-container">
            <PageHeader
                title="Lignes"
                description="Les lignes du réseau, de terminus à terminus, avec le nombre de gares desservies."
                actions={canCreate && <NewLine />}
            />
            <div className="snippet-container">
                <div className="table-container">
                    <table className="card-table">
                        <thead>
                            <tr>
                                <th>Ligne</th>
                                <th>Nom</th>
                                <th>De</th>
                                <th>À</th>
                                <th>Gares</th>
                                <th>État</th>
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
                            ) : lines.length === 0 ? (
                                <tr className="empty-state">
                                    <td colSpan={6}>
                                        Aucune ligne pour l&apos;instant.
                                    </td>
                                </tr>
                            ) : (
                                lines.map((line) => {
                                    const first = line.stops[0]?.station;
                                    const last =
                                        line.stops[line.stops.length - 1]
                                            ?.station;
                                    return (
                                        <tr key={line.code}>
                                            <td data-label="Ligne">
                                                <Link to={`/line/${line.code}`}>
                                                    <LineSwatch
                                                        code={line.code}
                                                        color={line.color}
                                                    />
                                                </Link>
                                            </td>
                                            <td data-label="Nom">
                                                {line.name ?? "-"}
                                            </td>
                                            <td data-label="De">
                                                {first?.name ?? "-"}
                                            </td>
                                            <td data-label="À">
                                                {line.stops.length > 1
                                                    ? last?.name
                                                    : "-"}
                                            </td>
                                            <td data-label="Gares">
                                                {
                                                    new Set(
                                                        line.stops.map(
                                                            (s) =>
                                                                s.station
                                                                    .station_id,
                                                        ),
                                                    ).size
                                                }
                                            </td>
                                            <td data-label="État">
                                                <LineStatusBadge
                                                    status={lineStatus(
                                                        notices,
                                                        line.code,
                                                    )}
                                                />
                                            </td>
                                        </tr>
                                    );
                                })
                            )}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    );
}
