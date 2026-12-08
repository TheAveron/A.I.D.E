"""A faction's colour and emblem (an image its leadership sends)."""

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import map_overlay
from app.crud import faction_emblem
from app.database import AuditLog, FactionEmblem, Role, User

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 64
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
SQUARE = [[0, 0], [100, 0], [100, 100], [0, 100]]


@pytest.fixture
def fenv(env):  # noqa: F811
    """alice leads Alpha (manage_roles); bob is an Alpha member without it;
    root is an admin; newbie is in "Sans Faction"."""
    env.client.app.include_router(map_overlay.router)
    s = env.Session()
    s.get(Role, 1).manage_territory = True
    s.add(Role(role_id=30, name="Membre", faction_id=1))
    s.commit()
    s.add_all(
        [
            User(
                user_id=3,
                username="bob",
                hashed_password=PW_HASH,
                faction_id=1,
                role_id=30,
            ),
            User(user_id=40, username="root", hashed_password=PW_HASH, is_admin=True),
        ]
    )
    s.commit()
    s.close()
    return env


def _send(env, data, who="alice", faction_id=1, name="emblem.png"):
    return env.client.put(
        f"/factions/emblem/{faction_id}",
        files={"emblem": (name, data, "image/png")},
        headers=env.h(who),
    )


def _detail(env, faction_id=1):
    return env.client.get(f"/factions/detail/{faction_id}").json()


# ---- colour ----


class TestColor:
    def test_the_leadership_sets_and_clears_the_colour(self, fenv):
        r = fenv.client.put(
            "/factions/update/1", json={"color": "#A1B2C3"}, headers=fenv.h("alice")
        )
        assert r.status_code == 202, r.text
        assert r.json()["color"] == "#a1b2c3"
        r = fenv.client.put(
            "/factions/update/1", json={"color": ""}, headers=fenv.h("alice")
        )
        assert r.status_code == 202
        assert _detail(fenv)["color"] is None

    @pytest.mark.parametrize("bad", ["red", "#abc", "#12345g", "a1b2c3", "#1234567"])
    def test_anything_but_rrggbb_is_a_422(self, fenv, bad):
        r = fenv.client.put(
            "/factions/update/1", json={"color": bad}, headers=fenv.h("alice")
        )
        assert r.status_code == 422

    def test_a_member_without_manage_roles_cannot(self, fenv):
        r = fenv.client.put(
            "/factions/update/1", json={"color": "#123456"}, headers=fenv.h("bob")
        )
        assert r.status_code == 403
        assert _detail(fenv)["color"] is None

    def test_uncoloured_territories_carry_the_faction_colour(self, fenv):
        r = fenv.client.put(
            "/factions/update/1", json={"color": "#123456"}, headers=fenv.h("alice")
        )
        assert r.status_code == 202
        body = {
            "map_name": "OAOS_zoom",
            "faction_id": 1,
            "name": "Capitale",
            "points": SQUARE,
        }
        r = fenv.client.post("/map/territories", json=body, headers=fenv.h("alice"))
        assert r.status_code == 201, r.text
        assert r.json()["color"] is None
        assert r.json()["faction_color"] == "#123456"


# ---- emblem ----


class TestEmblem:
    @pytest.mark.parametrize(
        "data,media_type",
        [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")],
    )
    def test_an_image_is_stored_and_served_with_its_real_type(
        self, fenv, data, media_type
    ):
        # The browser's name and type are ignored: the bytes decide
        r = _send(fenv, data, name="emblem.svg")
        assert r.status_code == 200, r.text
        url = r.json()["emblem_url"]
        assert url.startswith("/factions/emblem/1?v=")
        assert _detail(fenv)["emblem_url"] == url

        r = fenv.client.get(url)  # public, like the factions
        assert r.status_code == 200
        assert r.content == data
        assert r.headers["content-type"] == media_type
        assert r.headers["x-content-type-options"] == "nosniff"
        assert "sandbox" in r.headers["content-security-policy"]

    def test_a_new_image_gets_a_new_address(self, fenv):
        first = _send(fenv, PNG).json()["emblem_url"]
        second = _send(fenv, JPEG).json()["emblem_url"]
        assert first != second
        r = fenv.client.get(second)
        assert r.content == JPEG
        s = fenv.Session()
        assert s.query(FactionEmblem).count() == 1
        s.close()

    @pytest.mark.parametrize(
        "data", [SVG, b"GIF89a" + b"\x00" * 32, b"", b"<html></html>"]
    )
    def test_anything_but_png_jpeg_or_webp_is_refused(self, fenv, data):
        r = _send(fenv, data)
        assert r.status_code == 400
        assert _detail(fenv)["emblem_url"] is None

    def test_a_too_large_image_is_a_413(self, fenv):
        data = PNG + b"\x00" * faction_emblem.MAX_EMBLEM_BYTES
        r = _send(fenv, data)
        assert r.status_code == 413
        assert _detail(fenv)["emblem_url"] is None

    def test_no_emblem_is_a_404(self, fenv):
        assert fenv.client.get("/factions/emblem/1").status_code == 404

    @pytest.mark.parametrize("who", ["bob", "newbie", "root"])
    def test_only_the_faction_leadership_sends_one(self, fenv, who):
        # an admin moderates (removes), but does not dress up a faction
        assert _send(fenv, PNG, who=who).status_code == 403

    def test_manage_roles_elsewhere_gives_nothing_here(self, fenv):
        # alice leads Alpha, not "Sans Faction"
        assert _send(fenv, PNG, faction_id=3).status_code == 403

    def test_the_leadership_removes_it_without_audit(self, fenv):
        _send(fenv, PNG)
        r = fenv.client.delete("/factions/emblem/1", headers=fenv.h("alice"))
        assert r.status_code == 200
        assert r.json()["emblem_url"] is None
        assert fenv.client.get("/factions/emblem/1").status_code == 404
        s = fenv.Session()
        assert s.query(FactionEmblem).count() == 0
        assert s.query(AuditLog).count() == 0
        s.close()

    def test_an_admin_removes_it_and_it_is_audited(self, fenv):
        _send(fenv, PNG)
        r = fenv.client.delete("/factions/emblem/1", headers=fenv.h("root"))
        assert r.status_code == 200
        assert _detail(fenv)["emblem_url"] is None
        s = fenv.Session()
        entry = s.query(AuditLog).one()
        assert (entry.action, entry.target_type, entry.target_id) == (
            "faction_emblem_removed",
            "faction",
            1,
        )
        s.close()

    def test_a_member_cannot_remove_it(self, fenv):
        _send(fenv, PNG)
        r = fenv.client.delete("/factions/emblem/1", headers=fenv.h("bob"))
        assert r.status_code == 403
        assert _detail(fenv)["emblem_url"] is not None

    def test_an_unknown_faction_is_a_404(self, fenv):
        assert _send(fenv, PNG, faction_id=999).status_code == 404
        r = fenv.client.delete("/factions/emblem/999", headers=fenv.h("root"))
        assert r.status_code == 404

    def test_archiving_the_faction_drops_its_emblem(self, fenv):
        _send(fenv, PNG)
        r = fenv.client.delete("/factions/delete/1", headers=fenv.h("alice"))
        assert r.status_code == 204, r.text
        assert fenv.client.get("/factions/emblem/1").status_code == 404
        s = fenv.Session()
        assert s.query(FactionEmblem).count() == 0
        s.close()
