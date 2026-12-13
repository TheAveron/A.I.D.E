"""Route planner between two stations.

The computation (`plan_route`) works on plain data, without the database, so it
can be tested on toy networks; `load_network` builds that data from the tables.

A ride is made on one line with one service: an omnibus (O) stops at every
station of the line, an express (E) only at its two ends. Freight (F) and liquid
(L) trains carry no travellers, and the maintenance line has no service, so
none of them are used. A line without any running train is taken as an
omnibus line (nobody has filled its trains in yet); a line whose trains are all
freight or liquid is left out.

The best route has the fewest transfers, then the fewest stops, then the
shortest distance (x, z). Distances are only measured between two stations of
the same dimension: a portal between worlds is a stop, not a length.
"""

import heapq
import math
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy.orm import Session

from ..database import Line, Station, Train
from ..misc import LineStatus, TrainService
from . import line_notice as crud_notice

OMNIBUS = TrainService.OMNIBUS.value
EXPRESS = TrainService.EXPRESS.value
PASSENGER_SERVICES = (OMNIBUS, EXPRESS)

# From the least to the most serious, to keep the worst notice of a line
_SEVERITY = {
    LineStatus.NORMAL: 0,
    LineStatus.DISRUPTED: 1,
    LineStatus.WORKS: 2,
    LineStatus.CLOSED: 3,
}


@dataclass(frozen=True)
class RouteStation:
    station_id: int
    name: str
    x: int
    z: int
    dimension: str = "overworld"


@dataclass(frozen=True)
class RouteLine:
    code: str
    name: Optional[str]
    color: Optional[str]
    # Station ids in the order of the line
    stops: tuple[int, ...]
    # Subset of PASSENGER_SERVICES; empty means the line carries no travellers
    services: frozenset[str] = frozenset({OMNIBUS})


@dataclass
class Leg:
    """A stretch ridden on one line, without changing train."""

    line_code: str
    service: str
    from_station_id: int
    to_station_id: int
    stops: int
    distance: float


@dataclass
class Route:
    legs: list[Leg] = field(default_factory=list)

    @property
    def transfers(self) -> int:
        return max(len(self.legs) - 1, 0)

    @property
    def stops(self) -> int:
        return sum(leg.stops for leg in self.legs)

    @property
    def distance(self) -> float:
        return sum(leg.distance for leg in self.legs)


def _distance(a: RouteStation, b: RouteStation) -> float:
    if a.dimension != b.dimension:
        return 0.0
    return math.hypot(a.x - b.x, a.z - b.z)


# A node is "being on this line, on this service, at this station"
_Node = tuple[int, str, str]
_Cost = tuple[int, int, float]


def plan_route(
    stations: dict[int, RouteStation],
    lines: list[RouteLine],
    origin: int,
    destination: int,
) -> Optional[Route]:
    """The best route, or None when there is no way (or both ends are the same)."""
    if origin == destination or origin not in stations or destination not in stations:
        return None

    # edges[node] = [(next node, stops, distance)] along the line
    edges: dict[_Node, list[tuple[_Node, int, float]]] = {}
    nodes_at: dict[int, list[_Node]] = {}

    def add_node(node: _Node) -> None:
        edges.setdefault(node, [])
        nodes_at.setdefault(node[0], []).append(node)

    for line in lines:
        stops = [s for s in line.stops if s in stations]
        if len(stops) < 2:
            continue
        for service in sorted(line.services & set(PASSENGER_SERVICES)):
            # Places in the line's order: a station the line passes twice
            # (A - B - C - B) is served at each pass, by the same node
            served = (
                list(range(len(stops))) if service == OMNIBUS else [0, len(stops) - 1]
            )
            for i in served:
                add_node((stops[i], line.code, service))
            # Along the line, a stop at a time (the express has only one hop).
            # The distance is that of the line between the two, not as the crow
            # flies, so both services measure the same ride.
            for i, j in zip(served, served[1:]):
                if stops[i] == stops[j]:
                    continue  # an express on a loop line goes nowhere
                length = sum(
                    _distance(stations[stops[k]], stations[stops[k + 1]])
                    for k in range(i, j)
                )
                na, nb = (stops[i], line.code, service), (stops[j], line.code, service)
                edges[na].append((nb, 1, length))
                edges[nb].append((na, 1, length))

    # Dijkstra on (transfers, stops, distance), compared in that order. Boarding
    # at the origin is free; changing node at one station is a transfer.
    best: dict[_Node, _Cost] = {}
    # How each node was reached: the node before and the length ridden
    came_from: dict[_Node, Optional[tuple[_Node, float]]] = {}
    queue: list[tuple[_Cost, _Node]] = []
    for node in nodes_at.get(origin, []):
        best[node] = (0, 0, 0.0)
        came_from[node] = None
        heapq.heappush(queue, ((0, 0, 0.0), node))

    reached: Optional[_Node] = None
    while queue:
        cost, node = heapq.heappop(queue)
        if cost > best.get(node, cost):
            continue
        if node[0] == destination:
            reached = node
            break
        transfers, stops, distance = cost
        moves = [
            (nxt, (transfers, stops + n, distance + d), d) for nxt, n, d in edges[node]
        ]
        moves += [
            (other, (transfers + 1, stops, distance), 0.0)
            for other in nodes_at[node[0]]
            if other != node
        ]
        for nxt, new_cost, length in moves:
            if nxt not in best or new_cost < best[nxt]:
                best[nxt] = new_cost
                came_from[nxt] = (node, length)
                heapq.heappush(queue, (new_cost, nxt))

    if reached is None:
        return None

    # Each node with the length ridden to reach it
    path: list[tuple[_Node, float]] = []
    node: Optional[_Node] = reached
    while node is not None:
        step = came_from[node]
        path.append((node, step[1] if step else 0.0))
        node = step[0] if step else None
    path.reverse()

    # Group the consecutive nodes of the same line and service into legs
    route = Route()
    for ((station, code, service), length), (
        (prev_station, prev_code, prev_service),
        _,
    ) in zip(path[1:], path):
        if (code, service) == (prev_code, prev_service):
            if route.legs and (
                route.legs[-1].line_code,
                route.legs[-1].service,
                route.legs[-1].to_station_id,
            ) == (code, service, prev_station):
                leg = route.legs[-1]
                leg.to_station_id = station
                leg.stops += 1
                leg.distance += length
            else:
                route.legs.append(Leg(code, service, prev_station, station, 1, length))
    return route


# ---- from the database ----


def load_network(db: Session) -> tuple[dict[int, RouteStation], list[RouteLine]]:
    stations = {
        s.station_id: RouteStation(s.station_id, s.name, s.x, s.z, s.dimension)
        for s in db.query(Station).all()
    }
    services: dict[int, set[str]] = {}
    for line_id, service in (
        db.query(Train.line_id, Train.service).filter(Train.retired_at.is_(None)).all()
    ):
        services.setdefault(line_id, set())
        if service in PASSENGER_SERVICES:
            services[line_id].add(service)
    lines = []
    for line in db.query(Line).order_by(Line.code).all():
        if line.code == "Z":  # maintenance: no passengers
            continue
        if line.line_id in services:
            line_services = frozenset(services[line.line_id])
        else:
            line_services = frozenset({OMNIBUS})
        lines.append(
            RouteLine(
                line.code,
                line.name,
                line.color,
                tuple(stop.station_id for stop in line.stops),
                line_services,
            )
        )
    return stations, lines


def worst_notices(db: Session) -> dict[str, tuple[LineStatus, str]]:
    """The most serious notice in force for each line that is not running normally."""
    worst: dict[str, tuple[LineStatus, str]] = {}
    for notice in crud_notice.list_notices(db):
        if not notice.active or notice.status == LineStatus.NORMAL:
            continue
        known = worst.get(notice.line_code)
        if known is None or _SEVERITY[notice.status] > _SEVERITY[known[0]]:
            worst[notice.line_code] = (notice.status, notice.message)
    return worst
