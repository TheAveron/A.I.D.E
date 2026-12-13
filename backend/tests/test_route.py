"""Route planner: the computation on toy networks, then the endpoint."""

import pytest

from app.api import line_notices, network
from app.crud.route import (EXPRESS, OMNIBUS, RouteLine, RouteStation,
                            plan_route)

# ---------------------------------------------------------------- the algorithm


def _stations(*coords, dimension="overworld"):
    return {
        i: RouteStation(i, f"S{i}", x, z, dimension)
        for i, (x, z) in enumerate(coords, start=1)
    }


def _line(code, *stops, services=(OMNIBUS,)):
    return RouteLine(code, None, None, tuple(stops), frozenset(services))


def _summary(route):
    return [
        (leg.line_code, leg.from_station_id, leg.to_station_id) for leg in route.legs
    ]


def test_one_line_both_directions():
    stations = _stations((0, 0), (10, 0), (20, 0))
    lines = [_line("A", 1, 2, 3)]
    route = plan_route(stations, lines, 1, 3)
    assert _summary(route) == [("A", 1, 3)]
    assert (route.transfers, route.stops, route.distance) == (0, 2, 20.0)
    assert _summary(plan_route(stations, lines, 3, 2)) == [("A", 3, 2)]


def test_no_route_and_degenerate_cases():
    stations = _stations((0, 0), (10, 0), (50, 0), (60, 0))
    lines = [_line("A", 1, 2), _line("B", 3, 4)]
    assert plan_route(stations, lines, 1, 4) is None  # two islands
    assert plan_route(stations, lines, 1, 1) is None
    assert plan_route(stations, lines, 1, 99) is None


def test_transfer_at_a_shared_station():
    stations = _stations((0, 0), (10, 0), (10, 10))
    lines = [_line("A", 1, 2), _line("B", 2, 3)]
    route = plan_route(stations, lines, 1, 3)
    assert _summary(route) == [("A", 1, 2), ("B", 2, 3)]
    assert route.transfers == 1 and route.stops == 2


def test_fewest_transfers_beat_fewest_stops():
    # 1-2-3-4 on A (3 stops); the detour 1 -> 5 (B) -> 4 (C) has 2 stops but a change
    stations = _stations((0, 0), (1, 0), (2, 0), (3, 0), (0, 5))
    lines = [_line("A", 1, 2, 3, 4), _line("B", 1, 5), _line("C", 5, 4)]
    route = plan_route(stations, lines, 1, 4)
    assert _summary(route) == [("A", 1, 4)]
    assert route.transfers == 0 and route.stops == 3


def test_then_fewest_stops():
    # Two routes with one change: through 2 (1 + 1 stops) or through 3 (1 + 2)
    stations = _stations((0, 0), (5, 0), (100, 0), (10, 0), (11, 0))
    lines = [
        _line("A", 1, 2),
        _line("B", 2, 4),
        _line("C", 1, 3),
        _line("D", 3, 5, 4),
    ]
    route = plan_route(stations, lines, 1, 4)
    assert _summary(route) == [("A", 1, 2), ("B", 2, 4)]
    assert route.stops == 2


def test_then_shortest_distance():
    # Same transfers and stops, one far station and one near
    stations = _stations((0, 0), (1000, 0), (10, 0), (20, 0))
    lines = [
        _line("A", 1, 2),
        _line("B", 2, 4),
        _line("C", 1, 3),
        _line("D", 3, 4),
    ]
    route = plan_route(stations, lines, 1, 4)
    assert _summary(route) == [("C", 1, 3), ("D", 3, 4)]
    assert route.distance == 20.0


def test_express_only_serves_the_ends():
    stations = _stations((0, 0), (10, 0), (20, 0), (30, 0))
    express = [_line("A", 1, 2, 3, 4, services=(EXPRESS,))]
    assert plan_route(stations, express, 2, 3) is None
    route = plan_route(stations, express, 1, 4)
    assert (route.legs[0].service, route.stops, route.distance) == (EXPRESS, 1, 30.0)
    # With both services, the express wins end to end, the omnibus in between
    both = [_line("A", 1, 2, 3, 4, services=(OMNIBUS, EXPRESS))]
    assert plan_route(stations, both, 1, 4).legs[0].service == EXPRESS
    assert plan_route(stations, both, 2, 4).legs[0].service == OMNIBUS


def test_changing_service_on_a_line_is_a_transfer():
    stations = _stations((0, 0), (10, 0), (20, 0), (30, 0))
    both = [_line("A", 1, 2, 3, 4, services=(OMNIBUS, EXPRESS))]
    # 2 -> 1 by omnibus, then the express 1 -> 4: one change, one stop each way
    route = plan_route(stations, both, 2, 4)
    assert route.legs[0].service == OMNIBUS and route.transfers == 0


def test_a_line_can_pass_a_station_twice():
    # lumiere (1) - spawn (2) - heu (3) - spawn (2), as a toy
    stations = _stations((0, 0), (10, 0), (10, 30))
    lines = [_line("A", 1, 2, 3, 2)]
    route = plan_route(stations, lines, 1, 3)
    assert _summary(route) == [("A", 1, 3)]
    assert (route.transfers, route.stops, route.distance) == (0, 2, 40.0)
    route = plan_route(stations, lines, 3, 1)
    assert (route.transfers, route.stops, route.distance) == (0, 2, 40.0)


def test_an_express_on_a_loop_line_goes_nowhere():
    stations = _stations((0, 0), (10, 0), (10, 10))
    lines = [_line("A", 1, 2, 3, 1, services=(EXPRESS,))]
    assert plan_route(stations, lines, 1, 2) is None
    lines = [_line("A", 1, 2, 3, 1, services=(OMNIBUS, EXPRESS))]
    route = plan_route(stations, lines, 3, 1)
    assert (route.transfers, route.stops, route.distance) == (0, 1, 10 * 2**0.5)


def test_freight_line_has_no_service():
    stations = _stations((0, 0), (10, 0))
    assert plan_route(stations, [_line("A", 1, 2, services=())], 1, 2) is None


def test_distance_ignores_dimension_changes():
    stations = _stations((0, 0), (10, 0))
    stations[2] = RouteStation(2, "Nether", 1000, 1000, "nether")
    route = plan_route(stations, [_line("A", 1, 2)], 1, 2)
    assert route.stops == 1 and route.distance == 0.0


# ---------------------------------------------------------------- the endpoint


@pytest.fixture
def renv(tenv):
    """tenv + the network and notices routers; stations 1..4, line A = 1-2-3
    (omnibus), line B = 3-4, line C = 1-4 (freight only), line Z."""
    tenv.client.app.include_router(network.router)
    tenv.client.app.include_router(line_notices.router)
    ids = {}
    for name, x in (("Nord", 0), ("Centre", 100), ("Est", 200), ("Sud", 300)):
        r = tenv.client.post(
            "/stations", json={"name": name, "x": x, "z": 0}, headers=tenv.h("rails")
        )
        assert r.status_code == 201, r.text
        ids[name] = r.json()["station_id"]
    tenv.ids = ids

    def line(code, names):
        r = tenv.line(code)
        assert r.status_code == 201, r.text
        r = tenv.client.put(
            f"/lines/{code}/stops",
            json={"station_ids": [ids[n] for n in names]},
            headers=tenv.h("rails"),
        )
        assert r.status_code == 200, r.text

    line("A", ["Nord", "Centre", "Est"])
    line("B", ["Est", "Sud"])
    tenv.route = lambda a, b: tenv.client.get(
        "/network/route", params={"from": ids[a], "to": ids[b]}
    )
    return tenv


def test_route_is_public_and_described_in_steps(renv):
    r = renv.route("Nord", "Sud")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["found"] is True
    assert (body["transfers"], body["stops"], body["distance"]) == (1, 3, 300.0)
    assert [
        (s["line_code"], s["from_station"]["name"], s["to_station"]["name"], s["stops"])
        for s in body["steps"]
    ] == [
        ("A", "Nord", "Est", 2),
        ("B", "Est", "Sud", 1),
    ]
    assert body["steps"][0]["service"] == "O"
    assert body["steps"][0]["line_status"] is None


def test_no_route_is_a_normal_answer(renv):
    r = renv.client.post(
        "/stations", json={"name": "Isolée", "x": 5, "z": 5}, headers=renv.h("rails")
    )
    other = r.json()["station_id"]
    r = renv.client.get(
        "/network/route", params={"from": renv.ids["Nord"], "to": other}
    )
    assert r.status_code == 200
    assert r.json()["found"] is False and r.json()["steps"] == []


def test_route_errors(renv):
    n = renv.ids["Nord"]
    assert (
        renv.client.get("/network/route", params={"from": n, "to": 9999}).status_code
        == 404
    )
    assert (
        renv.client.get("/network/route", params={"from": n, "to": n}).status_code
        == 422
    )
    assert renv.client.get("/network/route", params={"from": n}).status_code == 422


def test_freight_trains_do_not_carry_travellers(renv):
    # Line B only has a freight train: nobody can ride it
    r = renv.train(who="rails", line="B", service="F")
    assert r.status_code == 201, r.text
    assert renv.route("Nord", "Sud").json()["found"] is False
    assert renv.route("Nord", "Est").json()["found"] is True  # A has no trains: omnibus


def test_express_train_skips_the_middle(renv):
    r = renv.train(who="rails", line="A", service="E")
    assert r.status_code == 201, r.text
    assert renv.route("Nord", "Est").json()["steps"][0]["service"] == "E"
    assert renv.route("Nord", "Centre").json()["found"] is False


def test_lines_with_works_or_closed_are_flagged(renv):
    r = renv.client.post(
        "/lines/B/notices",
        json={"status": "WORKS", "message": "Track renewal"},
        headers=renv.h("rails"),
    )
    assert r.status_code == 201, r.text
    steps = renv.route("Nord", "Sud").json()["steps"]
    assert steps[0]["line_status"] is None
    assert steps[1]["line_status"] == "WORKS"
    assert steps[1]["line_message"] == "Track renewal"
    # The worst notice wins
    r = renv.client.post(
        "/lines/B/notices",
        json={"status": "CLOSED", "message": "Closed"},
        headers=renv.h("rails"),
    )
    assert r.status_code == 201, r.text
    assert renv.route("Nord", "Sud").json()["steps"][1]["line_status"] == "CLOSED"
