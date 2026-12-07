"""The enriched player profile: declared Minecraft name, bio, projects."""

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import admin
from app.database import AuditLog, MapMarker, User


@pytest.fixture
def penv(env):  # noqa: F811
    """env + the admin router and an admin ("root")."""
    env.client.app.include_router(admin.router)
    s = env.Session()
    s.add(User(user_id=40, username="root", hashed_password=PW_HASH, is_admin=True))
    s.commit()
    s.close()
    env.patch = lambda who="alice", **body: env.client.patch(
        "/users/me/profile", json=body, headers=env.h(who)
    )
    return env


def test_profile_needs_an_account(penv):
    r = penv.client.patch("/users/me/profile", json={"bio": "Salut"})
    assert r.status_code == 401


def test_set_and_show_the_profile(penv):
    r = penv.patch(mc_username="Alice_42", bio="  Bâtisseuse de gares.  ")
    assert r.status_code == 200, r.text
    assert r.json()["mc_username"] == "Alice_42"
    assert r.json()["bio"] == "Bâtisseuse de gares."

    public = penv.client.get("/users/detail/1").json()
    assert public["mc_username"] == "Alice_42"
    assert public["bio"] == "Bâtisseuse de gares."
    assert "email" not in public


def test_fields_left_out_are_kept_and_empty_ones_cleared(penv):
    r = penv.patch(mc_username="Alice_42", bio="Bio")
    assert r.status_code == 200
    r = penv.patch(bio="Autre")
    assert r.json()["mc_username"] == "Alice_42"
    r = penv.patch(mc_username="", bio=None)
    assert r.status_code == 200, r.text
    assert r.json()["mc_username"] is None
    assert r.json()["bio"] is None


@pytest.mark.parametrize("name", ["ab", "a" * 17, "Alice 42", "Alicé", "<b>"])
def test_invalid_minecraft_names_are_refused(penv, name):
    r = penv.patch(mc_username=name)
    assert r.status_code == 422


def test_bio_length_is_capped(penv):
    r = penv.patch(bio="x" * 1001)
    assert r.status_code == 422
    r = penv.patch(bio="x" * 1000)
    assert r.status_code == 200


def test_profile_only_changes_the_callers_account(penv):
    r = penv.patch(who="newbie", bio="Moi")
    assert r.status_code == 200
    assert penv.client.get("/users/detail/1").json()["bio"] is None


def test_projects_list_only_the_players_city_markers(penv):
    s = penv.Session()
    s.add_all(
        [
            MapMarker(
                marker_id=1,
                map_name="m",
                user_id=1,
                label="Ville",
                kind="city",
                x=1,
                z=2,
            ),
            MapMarker(
                marker_id=2,
                map_name="m",
                user_id=1,
                label="Mine",
                kind="mine",
                x=0,
                z=0,
            ),
            MapMarker(
                marker_id=3,
                map_name="m",
                user_id=2,
                label="Autre",
                kind="city",
                x=0,
                z=0,
            ),
            MapMarker(
                marker_id=4,
                map_name="m",
                faction_id=1,
                label="Faction",
                kind="city",
                x=0,
                z=0,
            ),
        ]
    )
    s.commit()
    s.close()
    r = penv.client.get("/users/1/projects")
    assert r.status_code == 200
    assert [m["label"] for m in r.json()] == ["Ville"]
    r = penv.client.get("/users/999/projects")
    assert r.status_code == 404


def test_admin_clears_a_profile_and_it_is_logged(penv):
    penv.patch(mc_username="Alice_42", bio="Texte à modérer")
    r = penv.client.delete("/admin/users/1/profile", headers=penv.h("newbie"))
    assert r.status_code == 403
    r = penv.client.delete("/admin/users/1/profile", headers=penv.h("root"))
    assert r.status_code == 204
    public = penv.client.get("/users/detail/1").json()
    assert public["mc_username"] is None and public["bio"] is None
    s = penv.Session()
    actions = [a.action for a in s.query(AuditLog).all()]
    s.close()
    assert actions == ["profile_cleared"]
