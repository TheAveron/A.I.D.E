import { Link, useParams } from "react-router";

import { useLines, useTrains } from "../../hooks/network/trains";
import { useTrainRights } from "../../hooks/network/trainrights";
import LineNoticeForm from "../../components/network/line_notice_form";
import LineNotices from "../../components/network/line_notices";
import LineStatusBadge from "../../components/network/line_status_badge";
import { useLineNoticesOf } from "../../hooks/network/linenotices";
import { lineStatus } from "../../utils/linestatus";
import LineEditor from "../../components/network/line_editor";
import LinePlatformsEditor from "../../components/network/line_platforms_editor";
import LineStopsEditor from "../../components/network/line_stops_editor";
import PageHeader from "../../components/common/page_header";
import FormDialog from "../../components/common/form_dialog";
import { readableOn } from "../../utils/mapcolors";
import { MAINTENANCE_LINE, SERVICE_NAMES } from "../../utils/trains";
import Factionname from "../../components/factions/factionname";
import FollowButton from "../../components/follows/follow_button";
import { useAuth } from "../../utils/authcontext";

/**
 * One line: its state, its stations in order and its trains. Those who may
 * change it publish notices and edit it from the header, in dialogs.
 */
export default function LinePage() {
    const { code } = useParams();
    const { lines, loading, error, refresh } = useLines();
    const { trains } = useTrains({ line: code }, !!code);
    const { notices, refresh: refreshNotices } = useLineNoticesOf(code);
    const rights = useTrainRights();
    // The trains' pages are for players: a visitor reads their names only
    const { token } = useAuth();

    if (error) return <p role="alert">{error}</p>;
    if (loading) return <p>Chargement...</p>;

    const line = lines.find((l) => l.code === code?.toUpperCase());
    if (!line) {
        return (
            <div className="information-container">
                <div className="snippet-container">
                    <p>Cette ligne n&apos;existe pas.</p>
                    <Link className="button" to="/lines">
                        Toutes les lignes
                    </Link>
                </div>
            </div>
        );
    }

    const isMaintenance = line.code === MAINTENANCE_LINE;
    const canManage =
        !isMaintenance &&
        (rights.isTrainAdmin ||
            (line.owner_faction_id !== null &&
                line.owner_faction_id === rights.factionId));

    return (
        <div className="information-container line-page">
            <PageHeader
                title={line.name ?? `Ligne ${line.code}`}
                icon={
                    <span
                        className="line-page-badge"
                        style={{
                            background: line.color ?? undefined,
                            color: line.color
                                ? readableOn(line.color)
                                : undefined,
                        }}
                        aria-hidden="true"
                    >
                        {line.code}
                    </span>
                }
                description={
                    <span className="line-page-facts">
                        {!isMaintenance && (
                            <LineStatusBadge
                                status={lineStatus(notices, line.code)}
                            />
                        )}
                        {line.owner_faction_id && (
                            <span>
                                Gérée par{" "}
                                <Link to={`/faction/${line.owner_faction_id}`}>
                                    <Factionname
                                        factionId={String(
                                            line.owner_faction_id,
                                        )}
                                    />
                                </Link>
                            </span>
                        )}
                    </span>
                }
                actions={
                    !isMaintenance ? (
                        <>
                            <FollowButton target="line" targetKey={line.code} />
                            {canManage && (
                                <>
                                    <LineNoticeForm
                                        code={line.code}
                                        onChanged={refreshNotices}
                                    />
                                    <FormDialog
                                        label="Modifier la ligne"
                                        title={`Modifier la ligne ${line.code}`}
                                        buttonClassName="button button-quiet"
                                    >
                                        {(close) => (
                                            <LineEditor
                                                line={line}
                                                onChanged={refresh}
                                                onClose={close}
                                            />
                                        )}
                                    </FormDialog>
                                    <FormDialog
                                        label="Quais"
                                        title={`Quais de la ligne ${line.code}`}
                                        buttonClassName="button button-quiet"
                                    >
                                        {(close) => (
                                            <LinePlatformsEditor
                                                line={line}
                                                onChanged={refresh}
                                                close={close}
                                            />
                                        )}
                                    </FormDialog>
                                </>
                            )}
                        </>
                    ) : undefined
                }
            />

            {line.description && (
                <p className="line-page-description">{line.description}</p>
            )}

            {!isMaintenance && notices.length > 0 && (
                <div className="snippet-container line-notices-container">
                    <h2>État de la ligne</h2>
                    <LineNotices
                        notices={notices}
                        canManage={canManage}
                        onChanged={refreshNotices}
                    />
                </div>
            )}

            {!isMaintenance && (
                <LineStopsEditor
                    key={line.stops.map((s) => s.station.station_id).join(",")}
                    code={line.code}
                    lineStops={line.stops}
                    canManage={canManage}
                    onChanged={refresh}
                />
            )}

            <div className="snippet-container line-trains-container">
                <h2>Trains de la ligne</h2>
                {trains.length === 0 ? (
                    <p className="empty-state">Aucun train en service.</p>
                ) : (
                    <ul>
                        {trains.map((t) => (
                            <li key={t.train_id}>
                                {token ? (
                                    <Link to={`/train/${t.train_id}`}>
                                        {t.display_name}
                                    </Link>
                                ) : (
                                    t.display_name
                                )}
                                {t.service && (
                                    <small> ({SERVICE_NAMES[t.service]})</small>
                                )}
                            </li>
                        ))}
                    </ul>
                )}
            </div>
        </div>
    );
}
