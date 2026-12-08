import { Link } from "react-router";

import { useTrains } from "../../hooks/network/trains";
import { schematicsUrl } from "../../hooks/schematics/schematics";
import { useApiGet } from "../../utils/useapiget";
import { getLabelFromFolder } from "../../utils/maps";
import type { MarkerType } from "../../types/map";
import type { SchematicSummaryType } from "../../types/schematics";

/** What a player built: their trains, schematics and projects ("Ville / Projet" markers). */
export default function UserCreations({ userId }: { userId: number }) {
    const trains = useTrains({ ownerUserId: userId });
    const schematics = useApiGet<SchematicSummaryType[]>(
        schematicsUrl({ authorUserId: userId }),
        "Erreur lors du chargement des schematics",
    );
    const projects = useApiGet<MarkerType[]>(
        `/users/${userId}/projects`,
        "Erreur lors du chargement des projets",
    );

    const loading = trains.loading || schematics.loading || projects.loading;
    const errors = [trains.error, schematics.error, projects.error].filter(
        Boolean,
    );
    const schematicList = schematics.data ?? [];
    const projectList = projects.data ?? [];
    const empty =
        trains.trains.length === 0 &&
        schematicList.length === 0 &&
        projectList.length === 0;

    return (
        <div className="snippet-container creations-container">
            <h2>Réalisations</h2>
            {errors.map((e) => (
                <p role="alert" key={e}>
                    {e}
                </p>
            ))}
            {loading ? (
                <p>Chargement...</p>
            ) : empty ? (
                errors.length === 0 && (
                    <p>Aucune réalisation pour l&apos;instant.</p>
                )
            ) : (
                <>
                    {trains.trains.length > 0 && (
                        <>
                            <h3>Trains ({trains.trains.length})</h3>
                            <ul>
                                {trains.trains.map((t) => (
                                    <li key={t.train_id}>
                                        <Link to={`/train/${t.train_id}`}>
                                            {t.display_name}
                                        </Link>
                                    </li>
                                ))}
                            </ul>
                        </>
                    )}
                    {schematicList.length > 0 && (
                        <>
                            <h3>Schematics ({schematicList.length})</h3>
                            <ul>
                                {schematicList.map((s) => (
                                    <li key={s.schematic_id}>
                                        <Link
                                            to={`/schematique/${s.schematic_id}`}
                                        >
                                            {s.title}
                                        </Link>
                                    </li>
                                ))}
                            </ul>
                        </>
                    )}
                    {projectList.length > 0 && (
                        <>
                            <h3>Projets ({projectList.length})</h3>
                            <ul>
                                {projectList.map((p) => (
                                    <li key={p.marker_id}>
                                        {p.label}{" "}
                                        <small>
                                            ({getLabelFromFolder(p.map_name)}, x{" "}
                                            {p.x}, z {p.z})
                                        </small>
                                    </li>
                                ))}
                            </ul>
                        </>
                    )}
                </>
            )}
        </div>
    );
}
