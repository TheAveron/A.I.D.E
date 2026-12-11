import { useState } from "react";
import { useSearchParams } from "react-router";

import { GoBackButton } from "../../../components/common/return";
import { useFullscreenMap } from "../../../hooks/network/fullscreen_map";
import MapViewer from "../../../components/network/map_viewer";
import {
    CURRENT_MAP_FOLDER,
    CURRENT_MAP_VARIANTS,
    getLabelFromFolder,
} from "../../../utils/maps";
import { readMapLink } from "../../../utils/maplink";

/** The current server's map: the native viewer, with the factions' overlays.
 *  A shared link (utils/maplink.ts) opens it on its dimension and position. */
function ActualMap() {
    useFullscreenMap();
    const [params, setParams] = useSearchParams();
    const shared = readMapLink(params);
    const [folder, setFolder] = useState(
        () => shared?.folder ?? CURRENT_MAP_FOLDER,
    );
    // A new link while the map is open (the site's search, "Carte" on a
    // station): the viewer starts again on it, in its dimension. Its address
    // is then forgotten (forgetLink), which must not restart the viewer.
    const sharedKey = shared
        ? `${shared.folder}|${shared.x}|${shared.z}|${shared.zoom}|${shared.name}`
        : null;
    const [linkKey, setLinkKey] = useState(sharedKey);
    if (sharedKey !== null && sharedKey !== linkKey) {
        setLinkKey(sharedKey);
        if (shared && shared.folder !== folder) setFolder(shared.folder);
    }

    // The link was read: the address goes back to the plain map, so that a
    // reload or another dimension doesn't bring the pin back
    function forgetLink() {
        if (params.size > 0) setParams({}, { replace: true });
    }

    return (
        <>
            <div id="map-header" className="column-layout">
                <GoBackButton />
                <div id="map-title">
                    <h2>{getLabelFromFolder(CURRENT_MAP_FOLDER)}</h2>
                </div>
            </div>
            {/* The switch floats over the map, outside the viewer: it stays
                there while a dimension loads, or if its export is missing */}
            <div className="map-stage">
                {/* One viewer per export: the view starts again on the new map */}
                <MapViewer
                    key={`${folder}|${linkKey ?? ""}`}
                    folder={folder}
                    shared={shared?.folder === folder ? shared : null}
                    onSharedClosed={forgetLink}
                />
                {CURRENT_MAP_VARIANTS.length > 1 && (
                    <div
                        className="map-dimensions map-float"
                        role="tablist"
                        aria-label="Dimension"
                    >
                        {CURRENT_MAP_VARIANTS.map((variant) => (
                            <button
                                key={variant.folder}
                                type="button"
                                role="tab"
                                aria-selected={variant.folder === folder}
                                className={
                                    variant.folder === folder
                                        ? "map-dimension active"
                                        : "map-dimension"
                                }
                                onClick={() => {
                                    forgetLink();
                                    setFolder(variant.folder);
                                }}
                            >
                                {variant.label}
                            </button>
                        ))}
                    </div>
                )}
            </div>
        </>
    );
}

export default ActualMap;
