import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router";
import OlMap from "ol/Map";
import View from "ol/View";
import Feature from "ol/Feature";
import TileLayer from "ol/layer/Tile";
import VectorLayer from "ol/layer/Vector";
import VectorSource from "ol/source/Vector";
import XYZ from "ol/source/XYZ";
import MousePosition from "ol/control/MousePosition";
import { LineString, Point, Polygon } from "ol/geom";
import {
    Circle as CircleStyle,
    Fill,
    Icon,
    Stroke,
    Style,
    Text,
} from "ol/style";
import type { FeatureLike } from "ol/Feature";
import { containsCoordinate } from "ol/extent";

import { MARKER_KINDS, toNetherCoords } from "../../types/map";
import type { MarkerKind } from "../../types/map";
import { DIMENSIONS } from "../../types/trains";
import { factionColor, territoryColor, withAlpha } from "../../utils/mapcolors";
import { iconUrl } from "../../utils/mapicons";
import { buildGeometry } from "../../utils/unmined";
import type { MapGeometry, UnminedData } from "../../utils/unmined";
import { useMapOverlay, useUnminedData } from "../../hooks/network/map";
import { useSavedMapDisplay } from "../../hooks/network/mapdisplay";
import {
    cleanName,
    dimensionOfFolder,
    distance,
    formatBlocks,
    pathLength,
} from "../../utils/maplink";
import type { SharedPosition } from "../../utils/maplink";
import MapEditor, { type EntityRef } from "./map_editor";
import { MeasureCard, ShareActions } from "./map_share";
import MapSearch, { type MapSearchHit } from "./map_search";
import { rankByName } from "../../utils/mapsearch";

export interface Selection {
    entity: EntityRef | null;
    stationId: number | null;
    /** The icon shown in the card, if the element has one. */
    iconKind: MarkerKind | null;
    title: string;
    kind: string;
    lines: string[];
    /** Where it is, in blocks: what a link to it points to */
    position: [number, number] | null;
    /** A plain position clicked on the map (a temporary pin shows it) */
    pin: boolean;
    /** The pin of a link that opened the map */
    shared: boolean;
}

type Block = [number, number];

/* A pin, drawn once: a white-ringed red drop pointing at the position */
const PIN_SVG =
    "data:image/svg+xml;charset=utf-8," +
    encodeURIComponent(
        '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="40" viewBox="0 0 28 40">' +
            '<path d="M14 1C6.8 1 1 6.8 1 14c0 9.6 13 25 13 25s13-15.4 13-25C27 6.8 21.2 1 14 1z" fill="#e53935" stroke="#fff" stroke-width="2"/>' +
            '<circle cx="14" cy="14" r="5" fill="#fff"/></svg>',
    );

function pinStyle(text: string, faded = false) {
    return new Style({
        image: new Icon({
            src: PIN_SVG,
            anchor: [0.5, 1],
            width: 28,
            height: 40,
            opacity: faded ? 0.75 : 1,
        }),
        text: text
            ? new Text({
                  text,
                  offsetY: -48,
                  font: "600 13px sans-serif",
                  fill: new Fill({ color: "#fff" }),
                  stroke: new Stroke({ color: "rgba(0,0,0,0.85)", width: 3 }),
              })
            : undefined,
    });
}

const MEASURE_LINE = [
    new Style({
        stroke: new Stroke({ color: "rgba(0,0,0,0.75)", width: 5 }),
    }),
    new Style({
        stroke: new Stroke({ color: "#fff", width: 2.5, lineDash: [8, 6] }),
    }),
];

function measurePointStyle(text?: string) {
    return new Style({
        image: new CircleStyle({
            radius: 5,
            fill: new Fill({ color: "#fff" }),
            stroke: new Stroke({ color: "#000", width: 2 }),
        }),
        text: text
            ? new Text({
                  text,
                  offsetY: -16,
                  font: "700 13px sans-serif",
                  fill: new Fill({ color: "#fff" }),
                  stroke: new Stroke({ color: "rgba(0,0,0,0.9)", width: 3.5 }),
              })
            : undefined,
    });
}

function positionSelection(block: Block): Selection {
    const [x, z] = [Math.round(block[0]), Math.round(block[1])];
    return {
        entity: null,
        stationId: null,
        iconKind: null,
        title: `X ${x}   Z ${z}`,
        kind: "Position",
        lines: [],
        position: [x, z],
        pin: true,
        shared: false,
    };
}

/** The card of a thing of the map (clicked or found), at `where`. */
function featureSelection(feature: FeatureLike, where: Block): Selection {
    const entity = feature.get("entity") as EntityRef["type"] | undefined;
    return {
        entity: entity
            ? { type: entity, id: feature.get("entityId") as number }
            : null,
        stationId: (feature.get("stationId") as number) ?? null,
        iconKind: (feature.get("markerKind") as MarkerKind) ?? null,
        title: feature.get("title") as string,
        kind: feature.get("kindLabel") as string,
        lines: (feature.get("details") as string[]) ?? [],
        position: [Math.round(where[0]), Math.round(where[1])],
        pin: false,
        shared: false,
    };
}

function sharedSelection(shared: SharedPosition): Selection {
    return {
        entity: null,
        stationId: null,
        iconKind: null,
        title: shared.name || "Position partagée",
        kind: shared.name ? "Position partagée" : "Lien reçu",
        lines: [`X ${shared.x}   Z ${shared.z}`],
        position: [shared.x, shared.z],
        pin: false,
        shared: true,
    };
}

const LEGEND_KEY = "aide.map.legendOpen";

/** The legend starts as the viewer left it; folded on a small screen. */
function initialLegendOpen(): boolean {
    try {
        const saved = localStorage.getItem(LEGEND_KEY);
        if (saved !== null) return saved === "1";
    } catch {
        // No storage (private window...): the default below
    }
    return !window.matchMedia("(max-width: 800px)").matches;
}

type LayerKey = "territories" | "stations" | "markers" | "players";

const LAYER_LABELS: Record<LayerKey, string> = {
    territories: "Territoires",
    stations: "Gares",
    markers: "Points d'intérêt",
    players: "Joueurs en ligne",
};

const Z_INDEX: Record<LayerKey, number> = {
    territories: 10,
    stations: 30,
    markers: 40,
    players: 50,
};

function labelStyle(text: string, color = "#fff") {
    return new Text({
        text,
        offsetY: -14,
        font: "600 12px sans-serif",
        fill: new Fill({ color }),
        stroke: new Stroke({ color: "rgba(0,0,0,0.85)", width: 3 }),
    });
}

const ICON_SIZE = { station: 32, other: 40 };
const iconCache = new Map<string, Icon>();

const dotCache = new Map<string, CircleStyle>();

function pointDot(color: string): CircleStyle {
    let circle = dotCache.get(color);
    if (!circle) {
        circle = new CircleStyle({
            radius: 10,
            fill: new Fill({ color }),
            stroke: new Stroke({ color: "#1b1b1b", width: 3 }),
        });
        dotCache.set(color, circle);
    }
    return circle;
}

/* The icon of a kind and colour (built once: the image is loaded once), with
   a label. An explored structure is faded: nothing left to take there. */
function iconStyle(
    kind: MarkerKind,
    text: string,
    color?: string,
    explored = false,
) {
    if (kind === "generic" && color) {
        // A generic point with a chosen colour: a dot like generic.svg
        return new Style({
            image: pointDot(color),
            text: new Text({
                text,
                offsetY: 22,
                font: "600 12px sans-serif",
                fill: new Fill({ color: "#fff" }),
                stroke: new Stroke({ color: "rgba(0,0,0,0.85)", width: 3 }),
            }),
        });
    }
    const key = `${kind}:${color ?? ""}:${explored ? "x" : ""}`;
    let icon = iconCache.get(key);
    if (!icon) {
        const size = kind === "station" ? ICON_SIZE.station : ICON_SIZE.other;
        icon = new Icon({
            src: iconUrl(kind),
            width: size,
            height: size,
            color,
            opacity: explored ? 0.45 : 1,
        });
        iconCache.set(key, icon);
    }
    return new Style({
        image: icon,
        text: new Text({
            text,
            offsetY: kind === "station" ? 26 : 30,
            font: "600 12px sans-serif",
            fill: new Fill({ color: "#fff" }),
            stroke: new Stroke({ color: "rgba(0,0,0,0.85)", width: 3 }),
        }),
    });
}

function dot(color: string, radius: number, text?: string) {
    return new Style({
        image: new CircleStyle({
            radius,
            fill: new Fill({ color }),
            stroke: new Stroke({ color: "#000", width: 1.5 }),
        }),
        text: text ? labelStyle(text) : undefined,
    });
}

function MapCanvas({
    folder,
    unmined,
    shared,
    onSharedClosed,
}: {
    folder: string;
    unmined: UnminedData;
    shared: SharedPosition | null;
    onSharedClosed?: () => void;
}) {
    const overlay = useMapOverlay(folder);
    const container = useRef<HTMLDivElement>(null);
    const mapRef = useRef<OlMap | null>(null);
    const geometryRef = useRef<MapGeometry | null>(null);
    const layers = useRef<Record<LayerKey, VectorLayer<VectorSource>> | null>(
        null,
    );
    // null: the players' own territories
    const hiddenFactions = useRef<Set<number | null>>(new Set());
    const hiddenKinds = useRef<Set<MarkerKind>>(new Set());
    // Set by the editor: a drawing in progress ignores clicks, and a pick
    // takes the next click as coordinates.
    const busyRef = useRef(false);
    const pickRef = useRef<((block: [number, number]) => void) | null>(null);
    const [mapState, setMapState] = useState<{
        map: OlMap;
        geometry: MapGeometry;
        layers: Record<LayerKey, VectorLayer<VectorSource>>;
    } | null>(null);

    const [visible, setVisible] = useState<Record<LayerKey, boolean>>({
        territories: true,
        stations: true,
        markers: true,
        players: true,
    });
    const [hidden, setHidden] = useState<(number | null)[]>([]);
    const [hiddenKindList, setHiddenKindList] = useState<MarkerKind[]>([]);
    const [selection, setSelection] = useState<Selection | null>(() =>
        shared ? sharedSelection(shared) : null,
    );
    // Read by the map's click handler, set once per map
    const selectionRef = useRef<Selection | null>(null);
    // The position of the link that opened the map: kept until its card is
    // closed, whatever else is selected meanwhile
    const [sharedPin, setSharedPin] = useState<SharedPosition | null>(
        shared,
    );
    const sharedRead = useRef(false);
    // The points of a distance being measured; null: not measuring
    const [measure, setMeasure] = useState<Block[] | null>(null);
    const measuringRef = useRef(false);
    const pinLayer = useRef<VectorLayer<VectorSource> | null>(null);
    const measureLayer = useRef<VectorLayer<VectorSource> | null>(null);
    const dimension = dimensionOfFolder(folder);
    const [coords, setCoords] = useState({ x: "", z: "" });
    const [goError, setGoError] = useState<string | null>(null);
    const [gotoOpen, setGotoOpen] = useState(false);
    const [legendOpen, setLegendOpen] = useState(initialLegendOpen);

    // What was shown last time: put back once known, then saved on each
    // change, silently (hooks/network/mapdisplay.tsx)
    const saved = useSavedMapDisplay();
    // Put back during render, once, as soon as it is known: an effect would
    // first draw the defaults for one frame.
    const [restored, setRestored] = useState(false);
    if (saved.ready && !restored) {
        const d = saved.initial;
        if (d) {
            setVisible({
                territories: !d.hidden_layers.includes("territories"),
                stations: !d.hidden_layers.includes("stations"),
                markers: !d.hidden_layers.includes("markers"),
                players: !d.hidden_layers.includes("players"),
            });
            setHidden(d.hidden_factions);
            setHiddenKindList(d.hidden_kinds as MarkerKind[]);
        }
        setRestored(true);
    }
    const { save } = saved;
    useEffect(() => {
        // Not before it was put back: the defaults would replace it
        if (!restored) return;
        save({
            hidden_layers: (Object.keys(visible) as LayerKey[]).filter(
                (key) => !visible[key],
            ),
            hidden_kinds: hiddenKindList,
            hidden_factions: hidden,
        });
    }, [restored, visible, hidden, hiddenKindList, save]);

    function toggleLegend() {
        setLegendOpen((open) => {
            try {
                localStorage.setItem(LEGEND_KEY, open ? "0" : "1");
            } catch {
                // Not remembered, still toggled
            }
            return !open;
        });
    }

    // The map itself: tiles and empty layers, created once per export.
    useEffect(() => {
        if (!container.current) return;
        const geometry = buildGeometry(
            folder,
            unmined.properties,
            unmined.regions,
        );
        geometryRef.current = geometry;
        const props = unmined.properties;

        const tiles = new TileLayer({
            source: new XYZ({
                projection: geometry.projection,
                tileGrid: geometry.tileGrid,
                tilePixelRatio: geometry.pixelRatio,
                tileSize: 256 / geometry.pixelRatio,
                tileUrlFunction: (coordinate) =>
                    geometry.tileUrl(
                        coordinate[0],
                        coordinate[1],
                        coordinate[2],
                    ),
            }),
        });

        const make = (key: LayerKey) =>
            new VectorLayer({
                source: new VectorSource(),
                zIndex: Z_INDEX[key],
            });
        const vectors: Record<LayerKey, VectorLayer<VectorSource>> = {
            territories: make("territories"),
            stations: make("stations"),
            markers: make("markers"),
            players: make("players"),
        };
        layers.current = vectors;
        const pins = new VectorLayer({
            source: new VectorSource(),
            zIndex: 70,
            style: (feature: FeatureLike) =>
                pinStyle(
                    feature.get("label") as string,
                    feature.get("temporary") === true,
                ),
        });
        const measured = new VectorLayer({
            source: new VectorSource(),
            zIndex: 80,
            style: (feature: FeatureLike) =>
                feature.getGeometry()?.getType() === "LineString"
                    ? MEASURE_LINE
                    : measurePointStyle(feature.get("label") as string),
        });
        pinLayer.current = pins;
        measureLayer.current = measured;

        vectors.territories.setStyle((feature: FeatureLike) => {
            const factionId = feature.get("factionId") as number | null;
            if (hiddenFactions.current.has(factionId)) return undefined;
            const color = feature.get("color") as string;
            return new Style({
                fill: new Fill({ color: withAlpha(color, 0.22) }),
                stroke: new Stroke({ color, width: 2.5 }),
                text: new Text({
                    text: feature.get("title") as string,
                    font: "600 13px sans-serif",
                    fill: new Fill({ color: "#fff" }),
                    stroke: new Stroke({ color: "rgba(0,0,0,0.85)", width: 3 }),
                    overflow: true,
                }),
            });
        });
        // Stations and points of interest share the kinds' icons and can be hidden kind by kind from the legend.
        const kindStyle = (feature: FeatureLike) => {
            const kind = feature.get("markerKind") as MarkerKind;
            if (hiddenKinds.current.has(kind)) return undefined;
            return iconStyle(
                kind,
                feature.get("title") as string,
                feature.get("color") as string | undefined,
                feature.get("explored") === true,
            );
        };
        vectors.stations.setStyle(kindStyle);
        vectors.markers.setStyle(kindStyle);
        // The icons are pixel art (often 16x16 textures): scale them without smoothing so that they stay crisp.
        for (const layer of [vectors.stations, vectors.markers]) {
            layer.on("prerender", (event) => {
                const context = event.context as CanvasRenderingContext2D;
                context.imageSmoothingEnabled = false;
            });
        }
        vectors.players.setStyle((feature: FeatureLike) =>
            dot("#e53935", 5, feature.get("title") as string),
        );

        const center = geometry.toView([props.centerX, props.centerZ]);
        const map = new OlMap({
            target: container.current,
            layers: [tiles, ...Object.values(vectors), pins, measured],
            controls: [],
            view: new View({
                projection: geometry.projection,
                center,
                extent: geometry.extent,
                resolutions: geometry.resolutions,
                maxZoom: geometry.zoomLevels,
                zoom: Math.min(
                    Math.max(geometry.defaultZoom, 0),
                    geometry.zoomLevels,
                ),
                constrainResolution: true,
                showFullExtent: true,
                constrainOnlyCenter: true,
                enableRotation: false,
            }),
        });
        map.addControl(
            new MousePosition({
                className: "map-mouse-position",
                coordinateFormat: (c) => {
                    if (!c) return "";
                    const [x, z] = geometry.toBlocks(c);
                    return `X ${Math.round(x)}   Z ${Math.round(z)}`;
                },
            }),
        );

        map.on("singleclick", (event) => {
            // While a point is being placed, every click moves it
            if (pickRef.current) {
                pickRef.current(geometry.toBlocks(event.coordinate));
                return;
            }
            if (busyRef.current) return;
            const block = geometry.toBlocks(event.coordinate);
            // Measuring: every click is a point of the path
            if (measuringRef.current) {
                setMeasure((points) => [...(points ?? []), block]);
                return;
            }
            const feature = map.forEachFeatureAtPixel(
                event.pixel,
                // The temporary pin is the clicked position, not a thing
                (f) => (f.get("temporary") ? undefined : f),
                { hitTolerance: 6, layerFilter: (l) => l !== measured },
            );
            if (!feature) {
                // A first click closes what is open; on the bare map, it
                // shows the position (to share it, to measure from it)
                const current = selectionRef.current;
                setSelection(
                    current && !current.pin ? null : positionSelection(block),
                );
                return;
            }
            if (feature.get("sharedPin")) {
                setSelection(feature.get("selection") as Selection);
                return;
            }
            const geom = feature.getGeometry();
            const where =
                geom instanceof Point
                    ? geometry.toBlocks(geom.getCoordinates())
                    : block;
            setSelection(featureSelection(feature, where));
        });

        mapRef.current = map;
        setMapState({ map, geometry, layers: vectors });
        return () => {
            setMapState(null);
            map.setTarget(undefined);
            map.dispose();
            mapRef.current = null;
            layers.current = null;
            pinLayer.current = null;
            measureLayer.current = null;
        };
    }, [folder, unmined]);

    useEffect(() => {
        selectionRef.current = selection;
    }, [selection]);

    useEffect(() => {
        measuringRef.current = measure !== null;
    }, [measure]);

    // The link that opened the map: its pin and card are there from the
    // start, the view goes to it once the map is
    useEffect(() => {
        if (!mapState || sharedRead.current) return;
        sharedRead.current = true;
        if (!shared) return;
        const view = mapState.map.getView();
        if (shared.zoom !== null) {
            view.setZoom(
                Math.min(Math.max(shared.zoom, 0), mapState.geometry.zoomLevels),
            );
        }
        const target = mapState.geometry.toView([shared.x, shared.z]);
        const size = mapState.map.getSize();
        // On a phone the card covers the top of the map: the pin goes below
        if (size && window.matchMedia("(max-width: 800px)").matches) {
            view.centerOn(target, size, [size[0] / 2, size[1] * 0.75]);
        } else {
            view.setCenter(target);
        }
    }, [mapState, shared]);

    // The pins: the link's, and the position clicked
    useEffect(() => {
        const geometry = geometryRef.current;
        const source = pinLayer.current?.getSource();
        if (!geometry || !source) return;
        source.clear();
        if (sharedPin) {
            source.addFeature(
                new Feature({
                    geometry: new Point(
                        geometry.toView([sharedPin.x, sharedPin.z]),
                    ),
                    label: sharedPin.name,
                    sharedPin: true,
                    selection: sharedSelection(sharedPin),
                }),
            );
        }
        if (selection?.pin && selection.position) {
            source.addFeature(
                new Feature({
                    geometry: new Point(geometry.toView(selection.position)),
                    label: "",
                    temporary: true,
                }),
            );
        }
    }, [sharedPin, selection, mapState]);

    // The path measured, its length written at its end
    useEffect(() => {
        const geometry = geometryRef.current;
        const source = measureLayer.current?.getSource();
        if (!geometry || !source) return;
        source.clear();
        if (!measure || measure.length === 0) return;
        const coords = measure.map((p) => geometry.toView(p));
        if (coords.length > 1) {
            source.addFeature(new Feature({ geometry: new LineString(coords) }));
        }
        coords.forEach((c, i) => {
            const last = i === coords.length - 1 && coords.length > 1;
            source.addFeature(
                new Feature({
                    geometry: new Point(c),
                    label: last ? formatBlocks(pathLength(measure)) : undefined,
                }),
            );
        });
    }, [measure, mapState]);

    // Escape stops measuring
    useEffect(() => {
        if (measure === null) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === "Escape") setMeasure(null);
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [measure]);

    // The crosshair while measuring
    useEffect(() => {
        container.current?.classList.toggle("map-picking", measure !== null);
    }, [measure]);

    function closeSelection() {
        if (selection?.shared) {
            setSharedPin(null);
            onSharedClosed?.();
        }
        setSelection(null);
    }

    function startMeasure(from: Block | null) {
        setSelection(from ? null : selection);
        setMeasure(from ? [from] : []);
    }

    // Territories
    useEffect(() => {
        const geometry = geometryRef.current;
        const source = layers.current?.territories.getSource();
        if (!geometry || !source) return;
        source.clear();
        source.addFeatures(
            overlay.territories.map((t) => {
                const ring = t.points.map((p) => geometry.toView(p));
                ring.push(ring[0]);
                const owner =
                    t.faction_id !== null
                        ? `Faction : ${t.faction_name ?? `n°${t.faction_id}`}`
                        : `Joueur : ${t.owner_name ?? "?"}`;
                return new Feature({
                    geometry: new Polygon([ring]),
                    title: t.name,
                    kindLabel: "Territoire",
                    entity: "territory",
                    entityId: t.territory_id,
                    factionId: t.faction_id,
                    color: territoryColor(t),
                    details: [owner, ...(t.description ? [t.description] : [])],
                });
            }),
        );
    }, [overlay.territories, unmined, folder]);

    // Stations (the lines are drawn on the network page, not here)
    useEffect(() => {
        const geometry = geometryRef.current;
        const stationSource = layers.current?.stations.getSource();
        if (!geometry || !stationSource) return;
        stationSource.clear();
        stationSource.addFeatures(
            overlay.stations.map((s) => {
                const served = overlay.lines
                    .filter((l) =>
                        l.stops.some(
                            (st) => st.station.station_id === s.station_id,
                        ),
                    )
                    .map((l) => l.code);
                return new Feature({
                    geometry: new Point(geometry.toView([s.x, s.z])),
                    title: s.name,
                    kindLabel: MARKER_KINDS.station,
                    markerKind: "station",
                    stationId: s.station_id,
                    details: [
                        `X ${s.x}   Z ${s.z}`,
                        ...(served.length
                            ? [`Lignes : ${served.join(", ")}`]
                            : []),
                        ...(s.description ? [s.description] : []),
                    ],
                });
            }),
        );
    }, [overlay.lines, overlay.stations, unmined, folder]);

    // Points of interest
    useEffect(() => {
        const geometry = geometryRef.current;
        const source = layers.current?.markers.getSource();
        if (!geometry || !source) return;
        source.clear();
        const colors = new Map<number, string | null>(
            overlay.territories
                .filter((t) => t.faction_id !== null)
                .map((t) => [t.faction_id as number, t.faction_color ?? t.color]),
        );
        source.addFeatures(
            overlay.markers.map(
                (m) =>
                    new Feature({
                        geometry: new Point(geometry.toView([m.x, m.z])),
                        title: m.label,
                        entity: "marker",
                        entityId: m.marker_id,
                        color:
                            m.kind === "city" && m.faction_id != null
                                ? factionColor(
                                      m.faction_id,
                                      colors.get(m.faction_id),
                                  )
                                : m.kind === "generic"
                                  ? (m.color ?? undefined)
                                  : undefined,
                        markerKind: m.kind,
                        explored: m.explored,
                        kindLabel: MARKER_KINDS[m.kind] ?? "Point d'intérêt",
                        details: [
                            `X ${m.x}   Z ${m.z}`,
                            ...(m.owner_name && m.kind !== "spawn"
                                ? [`Par : ${m.owner_name}`]
                                : []),
                            ...(m.description ? [m.description] : []),
                        ],
                    }),
            ),
        );
        // In the Nether: the Overworld's projects where their portal would
        // be. Read only here, they are changed on the Overworld map.
        source.addFeatures(
            overlay.overworldProjects.map((m) => {
                const [nx, nz] = toNetherCoords(m.x, m.z);
                return new Feature({
                    geometry: new Point(geometry.toView([nx, nz])),
                    title: m.label,
                    color:
                        m.faction_id != null
                            ? factionColor(
                                  m.faction_id,
                                  colors.get(m.faction_id),
                              )
                            : undefined,
                    markerKind: m.kind,
                    kindLabel: `${MARKER_KINDS.city} (Overworld)`,
                    details: [
                        `Nether : X ${nx}   Z ${nz}`,
                        `Overworld : X ${m.x}   Z ${m.z}`,
                        ...(m.owner_name ? [`Par : ${m.owner_name}`] : []),
                        ...(m.description ? [m.description] : []),
                    ],
                });
            }),
        );
    }, [
        overlay.markers,
        overlay.overworldProjects,
        overlay.territories,
        unmined,
        folder,
    ]);

    // Online players, as written by the last export
    useEffect(() => {
        const geometry = geometryRef.current;
        const source = layers.current?.players.getSource();
        if (!geometry || !source) return;
        source.clear();
        source.addFeatures(
            unmined.players.map(
                (p) =>
                    new Feature({
                        geometry: new Point(geometry.toView([p.x, p.z])),
                        title: p.name,
                        kindLabel: "Joueur",
                        details: [
                            `X ${Math.round(p.x)}   Z ${Math.round(p.z)}`,
                        ],
                    }),
            ),
        );
    }, [unmined, folder]);

    // A link to a thing of the map (the site's search, "Carte" on a
    // station): once the overlay is drawn, the thing's own card replaces the
    // pin, which would only repeat its name over it
    const sharedMatched = useRef(false);
    useEffect(() => {
        const vectors = layers.current;
        const geometry = geometryRef.current;
        if (sharedMatched.current || !sharedPin?.name || !vectors || !geometry) {
            return;
        }
        const at = geometry.toView([sharedPin.x, sharedPin.z]);
        for (const key of ["stations", "markers", "territories"] as const) {
            for (const feature of vectors[key].getSource()?.getFeatures() ??
                []) {
                if (feature.get("title") !== sharedPin.name) continue;
                const geom = feature.getGeometry();
                let where: Block | null = null;
                if (geom instanceof Point) {
                    const block = geometry.toBlocks(geom.getCoordinates());
                    if (distance(block, [sharedPin.x, sharedPin.z]) <= 2) {
                        where = block;
                    }
                } else if (
                    geom instanceof Polygon &&
                    containsCoordinate(geom.getExtent(), at)
                ) {
                    where = [sharedPin.x, sharedPin.z];
                }
                if (!where) continue;
                sharedMatched.current = true;
                setSharedPin(null);
                setSelection(featureSelection(feature, where));
                onSharedClosed?.();
                return;
            }
        }
    }, [
        sharedPin,
        onSharedClosed,
        overlay.territories,
        overlay.stations,
        overlay.markers,
        overlay.overworldProjects,
        unmined,
        folder,
    ]);

    useEffect(() => {
        if (!layers.current) return;
        for (const key of Object.keys(visible) as LayerKey[]) {
            layers.current[key].setVisible(visible[key]);
        }
    }, [visible, unmined, folder]);

    useEffect(() => {
        hiddenFactions.current = new Set(hidden);
        layers.current?.territories.changed();
    }, [hidden]);

    useEffect(() => {
        hiddenKinds.current = new Set(hiddenKindList);
        layers.current?.stations.changed();
        layers.current?.markers.changed();
    }, [hiddenKindList]);

    // The kinds of the points on the map, in the order of the list of kinds.
    // Stations are not among them: their own layer ("Gares") shows or hides
    // them.
    const kinds = useMemo(() => {
        const present = new Set<MarkerKind>(
            [...overlay.markers, ...overlay.overworldProjects].map(
                (m) => m.kind,
            ),
        );
        return (Object.keys(MARKER_KINDS) as MarkerKind[]).filter((k) =>
            present.has(k),
        );
    }, [overlay.markers, overlay.overworldProjects]);

    // The owners of territories: each faction, and the players as one entry
    // (null), last
    const factions = useMemo(() => {
        const seen = new Map<number | null, { name: string; color: string }>();
        for (const t of overlay.territories) {
            if (!seen.has(t.faction_id)) {
                seen.set(t.faction_id, {
                    name:
                        t.faction_id === null
                            ? "Territoires des joueurs"
                            : (t.faction_name ?? `Faction ${t.faction_id}`),
                    color: territoryColor(t),
                });
            }
        }
        return [...seen.entries()].sort((a, b) =>
            a[0] === null
                ? 1
                : b[0] === null
                  ? -1
                  : a[1].name.localeCompare(b[1].name),
        );
    }, [overlay.territories]);

    function goTo(event: FormEvent) {
        event.preventDefault();
        const geometry = geometryRef.current;
        const map = mapRef.current;
        const x = Number(coords.x);
        const z = Number(coords.z);
        if (
            !geometry ||
            !map ||
            coords.x.trim() === "" ||
            coords.z.trim() === "" ||
            !Number.isFinite(x) ||
            !Number.isFinite(z)
        ) {
            setGoError("Entrez deux nombres.");
            return;
        }
        setGoError(null);
        setGotoOpen(false);
        map.getView().animate({
            center: geometry.toView([x, z]),
            duration: 400,
        });
    }

    // The search of the map: what its layers hold, whether shown or not
    function findOnMap(text: string): MapSearchHit[] {
        const vectors = layers.current;
        const geometry = geometryRef.current;
        const map = mapRef.current;
        if (!vectors || !geometry || !map) return [];
        const found: (MapSearchHit & { title: string })[] = [];
        for (const key of Object.keys(vectors) as LayerKey[]) {
            for (const feature of vectors[key].getSource()?.getFeatures() ??
                []) {
                const title = feature.get("title") as string | undefined;
                if (!title) continue;
                found.push({
                    key: `${key}:${feature.getId() ?? ""}:${found.length}`,
                    title,
                    kind: (feature.get("kindLabel") as string) ?? "",
                    pick: () => goToFeature(key, feature),
                });
            }
        }
        return rankByName(found, text);
    }

    function goToFeature(key: LayerKey, feature: Feature) {
        const geometry = geometryRef.current;
        const map = mapRef.current;
        const geom = feature.getGeometry();
        if (!geometry || !map || !geom) return;
        const view = map.getView();
        const target =
            geom instanceof Polygon
                ? geom.getInteriorPoint().getCoordinates().slice(0, 2)
                : geom instanceof Point
                  ? geom.getCoordinates()
                  : null;
        if (!target) return;
        // Its layer may be hidden: what was asked for is shown
        setVisible((v) => (v[key] ? v : { ...v, [key]: true }));
        setMeasure(null);
        setSelection(featureSelection(feature, geometry.toBlocks(target)));
        const zoom = Math.max(
            view.getZoom() ?? 0,
            Math.max(geometry.zoomLevels - 3, 0),
        );
        view.animate({ center: target, zoom, duration: 400 });
    }

    function toggleKind(kind: MarkerKind) {
        setHiddenKindList((current) =>
            current.includes(kind)
                ? current.filter((k) => k !== kind)
                : [...current, kind],
        );
    }

    function toggleFaction(id: number | null) {
        setHidden((current) =>
            current.includes(id)
                ? current.filter((f) => f !== id)
                : [...current, id],
        );
    }

    // Going to coordinates is rare: a small button, opened into a form
    const gotoControl = gotoOpen ? (
        <form
            className="map-goto"
            onSubmit={goTo}
            onKeyDown={(e) => {
                if (e.key === "Escape") setGotoOpen(false);
            }}
        >
            <input
                type="text"
                inputMode="numeric"
                placeholder="X"
                aria-label="Aller à X"
                autoFocus
                value={coords.x}
                onChange={(e) => setCoords({ ...coords, x: e.target.value })}
            />
            <input
                type="text"
                inputMode="numeric"
                placeholder="Z"
                aria-label="Aller à Z"
                value={coords.z}
                onChange={(e) => setCoords({ ...coords, z: e.target.value })}
            />
            <button type="submit" className="map-icon-button" title="Aller">
                →
            </button>
            <button
                type="button"
                className="map-close"
                aria-label="Fermer"
                onClick={() => {
                    setGotoOpen(false);
                    setGoError(null);
                }}
            >
                ×
            </button>
            {goError && <p className="map-error">{goError}</p>}
        </form>
    ) : (
        <button
            type="button"
            className="map-icon-button"
            title="Aller aux coordonnées"
            aria-label="Aller aux coordonnées"
            onClick={() => setGotoOpen(true)}
        >
            ⌖
        </button>
    );

    const measureButton = (
        <button
            type="button"
            className="map-icon-button"
            title="Mesurer une distance"
            aria-label="Mesurer une distance"
            aria-pressed={measure !== null}
            onClick={() =>
                measure === null ? startMeasure(null) : setMeasure(null)
            }
        >
            📏
        </button>
    );

    const shareActions = selection?.position && (
        <ShareActions
            key={`${selection.title}:${selection.position.join(",")}`}
            position={{
                folder,
                x: selection.position[0],
                z: selection.position[1],
            }}
            defaultName={
                selection.pin
                    ? ""
                    : selection.shared
                      ? (sharedPin?.name ?? "")
                      : cleanName(selection.title)
            }
            nameEditable={selection.pin || selection.shared}
            currentZoom={() => {
                const zoom = mapRef.current?.getView().getZoom();
                return zoom === undefined ? null : Math.round(zoom);
            }}
            onMeasureFrom={() => startMeasure(selection.position)}
        />
    );

    return (
        <div className="map-viewer">
            <div
                ref={container}
                className="map-canvas"
                style={{ background: unmined.properties.background || "#000" }}
                aria-label="Carte du serveur"
            />

            {/* Left: where to go, what to add, what is selected */}
            <div className="map-left">
                {mapState && (
                    <MapEditor
                        folder={folder}
                        map={mapState.map}
                        geometry={mapState.geometry}
                        territories={overlay.territories}
                        markers={overlay.markers}
                        selection={measure === null ? selection : null}
                        onCloseSelection={closeSelection}
                        busyRef={busyRef}
                        pickRef={pickRef}
                        onRefresh={overlay.refresh}
                        onChanged={() => {
                            setSelection(null);
                            overlay.refresh();
                        }}
                        leading={
                            <>
                                <MapSearch find={findOnMap} />
                                {gotoControl}
                                {measureButton}
                            </>
                        }
                        cardExtra={shareActions}
                    />
                )}
                {measure !== null && (
                    <MeasureCard
                        points={measure}
                        dimension={dimension}
                        onUndo={() =>
                            setMeasure((points) => (points ?? []).slice(0, -1))
                        }
                        onClose={() => setMeasure(null)}
                    />
                )}
            </div>

            {/* Right: what is shown, folded into a button when not needed */}
            <aside
                className={`map-float map-legend${legendOpen ? " open" : ""}`}
                aria-label="Légende de la carte"
            >
                <button
                    type="button"
                    className="map-legend-toggle"
                    aria-expanded={legendOpen}
                    onClick={toggleLegend}
                >
                    <span aria-hidden="true">☰</span> Légende
                </button>

                {legendOpen && (
                    <div className="map-legend-body">
                        <details open>
                            <summary>Calques</summary>
                            <ul className="map-layers">
                                {(Object.keys(LAYER_LABELS) as LayerKey[]).map(
                                    (key) => (
                                        <li key={key}>
                                            <label>
                                                <input
                                                    type="checkbox"
                                                    checked={visible[key]}
                                                    onChange={() =>
                                                        setVisible((v) => ({
                                                            ...v,
                                                            [key]: !v[key],
                                                        }))
                                                    }
                                                />
                                                {LAYER_LABELS[key]}
                                            </label>
                                        </li>
                                    ),
                                )}
                            </ul>
                        </details>

                        {kinds.length > 0 && (
                            <details open>
                                <summary>Types de points</summary>
                                <div className="map-kind-chips">
                                    {kinds.map((kind) => {
                                        const shown =
                                            !hiddenKindList.includes(kind);
                                        return (
                                            <button
                                                key={kind}
                                                type="button"
                                                className="map-chip"
                                                aria-pressed={shown}
                                                title={
                                                    shown
                                                        ? "Cliquer pour masquer"
                                                        : "Cliquer pour afficher"
                                                }
                                                onClick={() => toggleKind(kind)}
                                            >
                                                <img
                                                    className="map-kind-icon"
                                                    src={iconUrl(kind)}
                                                    alt=""
                                                />
                                                {MARKER_KINDS[kind]}
                                            </button>
                                        );
                                    })}
                                </div>
                            </details>
                        )}

                        {factions.length > 0 && (
                            <details>
                                <summary>
                                    Propriétaires ({factions.length})
                                </summary>
                                <ul className="map-layers">
                                    {factions.map(([id, f]) => (
                                        <li key={id ?? "players"}>
                                            <label>
                                                <input
                                                    type="checkbox"
                                                    checked={
                                                        !hidden.includes(id)
                                                    }
                                                    onChange={() =>
                                                        toggleFaction(id)
                                                    }
                                                />
                                                <span
                                                    className="map-swatch"
                                                    style={{
                                                        background: f.color,
                                                    }}
                                                />
                                                {f.name}
                                            </label>
                                        </li>
                                    ))}
                                </ul>
                            </details>
                        )}

                        <p className="map-hint">
                            {DIMENSIONS[overlay.dimension]} ·{" "}
                            <Link to="/network">Lignes de train</Link>
                        </p>
                    </div>
                )}
            </aside>

            {overlay.errors.length > 0 && (
                <p className="map-float map-errors map-error" role="alert">
                    {overlay.errors.join(" - ")}
                </p>
            )}
        </div>
    );
}

export default function MapViewer({
    folder,
    shared = null,
    onSharedClosed,
}: {
    folder: string;
    /** The position of the link that opened the map, if any */
    shared?: SharedPosition | null;
    onSharedClosed?: () => void;
}) {
    const { unmined, error, loading } = useUnminedData(folder);

    if (loading) return <p className="map-status">Chargement de la carte...</p>;
    if (error || !unmined) {
        return (
            <p className="map-status map-error">
                {error ?? "Carte indisponible."}
            </p>
        );
    }
    return (
        <MapCanvas
            folder={folder}
            unmined={unmined}
            shared={shared}
            onSharedClosed={onSharedClosed}
        />
    );
}
