"""State of the lines: notices (disruption, works, closure)."""

from datetime import timedelta

import pytest
from test_hardening import env  # noqa: F401  (pytest fixture, used by tenv)
from test_trains import tenv  # noqa: F401  (pytest fixture)

from app.api import admin, line_notices
from app.database.clock import utcnow


def _iso(delta):
    return (utcnow() + delta).isoformat() + "Z"


@pytest.fixture
def nenv(tenv):  # noqa: F811
    """tenv + the notices and admin routers; line A is looked after by Alpha
    (faction 1), line B has no faction."""
    tenv.client.app.include_router(line_notices.router)
    tenv.client.app.include_router(admin.router)
    r = tenv.line("A", owner_faction_id=1)
    assert r.status_code == 201, r.text
    r = tenv.line("B")
    assert r.status_code == 201, r.text

    def notice(code="A", who="mina", **kw):
        body = {"status": "DISRUPTED", "message": "Signal failure"}
        body.update(kw)
        return tenv.client.post(
            f"/lines/{code}/notices", json=body, headers=tenv.h(who)
        )

    tenv.notice = notice
    return tenv


def _audit(env):
    r = env.client.get("/admin/audit", headers=env.h("rails"))
    assert r.status_code == 200, r.text
    return [(e["action"], e["target_name"], e["detail"]) for e in r.json()]


def test_notices_are_public_to_read(nenv):
    assert nenv.notice().status_code == 201
    r = nenv.client.get("/line-notices")
    assert r.status_code == 200
    (n,) = r.json()
    assert n["line_code"] == "A" and n["status"] == "DISRUPTED"
    assert n["active"] is True and n["author_name"] == "mina"
    r = nenv.client.get("/lines/A/notices")
    assert [x["notice_id"] for x in r.json()] == [n["notice_id"]]
    assert nenv.client.get("/lines/B/notices").json() == []
    assert nenv.client.get("/lines/Y/notices").status_code == 404


def test_who_can_write_a_notice(nenv):
    assert nenv.client.post("/lines/A/notices", json={}).status_code == 401
    assert nenv.notice(who="rory").status_code == 403  # no manage_trains
    assert nenv.notice(who="newbie").status_code == 403
    assert nenv.notice(who="root").status_code == 403  # admin is not train admin
    assert nenv.notice(who="mina").status_code == 201  # holds manage_trains
    assert nenv.notice(who="rails").status_code == 201  # train admin
    # mina does not run line B
    assert nenv.notice("B", who="mina").status_code == 403
    assert nenv.notice("B", who="rails").status_code == 201


def test_notice_validation(nenv):
    assert nenv.notice(status="BROKEN").status_code == 422
    assert nenv.notice(message="   ").status_code == 422
    assert nenv.notice(message="x" * 1001).status_code == 422
    r = nenv.notice(
        starts_at=_iso(timedelta(hours=2)), ends_at=_iso(timedelta(hours=1))
    )
    assert r.status_code == 422
    assert nenv.notice(status="NORMAL").status_code == 201


def test_active_upcoming_and_over(nenv):
    past = nenv.notice(
        starts_at=_iso(-timedelta(hours=3)), ends_at=_iso(-timedelta(hours=1))
    ).json()
    soon = nenv.notice(
        status="WORKS", starts_at=_iso(timedelta(days=1)), message="Night works"
    ).json()
    now = nenv.notice(status="CLOSED", message="Flooded").json()
    assert past["active"] is False and soon["active"] is False
    assert now["active"] is True

    shown = nenv.client.get("/line-notices").json()
    assert [n["notice_id"] for n in shown] == [now["notice_id"], soon["notice_id"]] or [
        n["notice_id"] for n in shown
    ] == [soon["notice_id"], now["notice_id"]]
    assert past["notice_id"] not in [n["notice_id"] for n in shown]

    history = nenv.client.get("/line-notices", params={"history": True}).json()
    assert {n["notice_id"] for n in history} == {
        past["notice_id"],
        soon["notice_id"],
        now["notice_id"],
    }


def test_edit_and_close(nenv):
    n = nenv.notice().json()
    url = f"/lines/A/notices/{n['notice_id']}"
    r = nenv.client.put(
        url, json={"status": "CLOSED", "message": "Bridge down"}, headers=nenv.h("mina")
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "CLOSED" and r.json()["message"] == "Bridge down"
    assert nenv.client.put(url, json={}, headers=nenv.h("rory")).status_code == 403
    assert (
        nenv.client.put(url, json={"message": None}, headers=nenv.h("mina")).status_code
        == 422
    )
    # the end cannot precede the (unchanged) start
    r = nenv.client.put(
        url, json={"ends_at": _iso(-timedelta(days=1))}, headers=nenv.h("mina")
    )
    assert r.status_code == 422

    assert nenv.client.post(url + "/close", headers=nenv.h("rory")).status_code == 403
    r = nenv.client.post(url + "/close", headers=nenv.h("mina"))
    assert r.status_code == 200 and r.json()["active"] is False
    assert r.json()["closed_at"] is not None
    assert nenv.client.post(url + "/close", headers=nenv.h("mina")).status_code == 409
    assert (
        nenv.client.put(url, json={"message": "x"}, headers=nenv.h("mina")).status_code
        == 409
    )
    assert nenv.client.get("/line-notices").json() == []
    assert len(nenv.client.get("/lines/A/notices?history=true").json()) == 1


def test_a_notice_belongs_to_its_line(nenv):
    n = nenv.notice().json()
    r = nenv.client.post(
        f"/lines/B/notices/{n['notice_id']}/close", headers=nenv.h("rails")
    )
    assert r.status_code == 404


def test_audit_only_when_acting_on_somebody_elses_line(nenv):
    nenv.notice(who="mina")  # the faction's own line: no trace
    assert _audit(nenv) == []
    r = nenv.notice(who="rails", status="WORKS")  # a train admin on Alpha's line
    nid = r.json()["notice_id"]
    nenv.client.post(f"/lines/A/notices/{nid}/close", headers=nenv.h("rails"))
    entries = _audit(nenv)
    assert [(a, t) for a, t, _ in entries] == [
        ("line_notice_changed", "A"),
        ("line_notice_changed", "A"),
    ]
    assert {d for _, _, d in entries} == {
        "Avis publié (travaux)",
        "Avis clos (travaux)",
    }


def test_deleting_a_line_deletes_its_notices(nenv):
    nenv.notice("B", who="rails")
    r = nenv.client.delete("/lines/B", headers=nenv.h("rails"))
    assert r.status_code == 204
    assert nenv.client.get("/line-notices").json() == []
