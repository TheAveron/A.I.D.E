"""Server-wide capabilities (core/permissions.py): the role x capability
matrix, and who each staff route lets through.

These tables are the reference: changing what a role allows means changing
them on purpose, in the same commit.
"""

import pytest
from conftest import PW_HASH

from app.api import address_codes, admin, admin_market, discord, global_roles
from app.core import permissions
from app.core.permissions import ROLE_CAPABILITIES, Capability
from app.database import GlobalRole, User

C = Capability

EXPECTED_MATRIX = {
    "admin": {
        C.MANAGE_ACCOUNTS,
        C.MANAGE_ROLES,
        C.DELETE_FACTIONS,
        C.MANAGE_BOT_KEY,
        C.VIEW_FULL_AUDIT,
        C.APPROVE_FACTIONS,
        C.MODERATE_MARKET,
        C.MANAGE_ADDRESS_CODES,
        C.REVIEW_SCHEMATICS,
        C.MANAGE_ANNOUNCEMENTS,
        C.MANAGE_MAP,
        C.MODERATE_SCHEMATICS,
        C.MODERATE_PROFILES,
    },
    "train_admin": {C.MANAGE_NETWORK, C.REVIEW_SCHEMATICS},
    "money_admin": {C.MANAGE_CURRENCIES},
    "discord_admin": {C.MANAGE_DISCORD},
}


def test_the_matrix_is_frozen():
    assert {role: set(caps) for role, caps in ROLE_CAPABILITIES.items()} == (
        EXPECTED_MATRIX
    )


def test_every_capability_belongs_to_a_role():
    granted = set().union(*ROLE_CAPABILITIES.values())
    assert granted == set(Capability)


def _user(*roles):
    user = User(username="x")
    for role in roles:
        user.global_roles.append(GlobalRole(role=role))
    return user


def test_capabilities_add_up_and_unknown_roles_grant_nothing():
    assert permissions.capabilities_of(None) == frozenset()
    assert permissions.capabilities_of(_user()) == frozenset()
    assert permissions.capabilities_of(_user("moderator")) == frozenset()
    both = permissions.capabilities_of(_user("train_admin", "money_admin"))
    assert both == {C.MANAGE_NETWORK, C.REVIEW_SCHEMATICS, C.MANAGE_CURRENCIES}
    assert permissions.can(_user("money_admin"), C.MANAGE_CURRENCIES)
    assert not permissions.can(_user("money_admin"), C.MODERATE_MARKET)
    assert not permissions.can(None, C.MANAGE_CURRENCIES)
    assert permissions.roles_granting(C.REVIEW_SCHEMATICS) == ["admin", "train_admin"]


# ------------------------------------------------------------------- routes

# One account per role, each holding that role alone, and a player
ROLE_ACCOUNTS = {
    "admin": "u_admin",
    "train_admin": "u_train",
    "money_admin": "u_money",
    "discord_admin": "u_discord",
}
STAFF = set(ROLE_ACCOUNTS)


@pytest.fixture
def penv(env):
    for module in (admin, admin_market, global_roles, address_codes, discord):
        env.client.app.include_router(module.router)
    s = env.Session()
    for i, (role, name) in enumerate(ROLE_ACCOUNTS.items()):
        user = User(user_id=60 + i, username=name, hashed_password=PW_HASH)
        user.global_roles.append(GlobalRole(role=role))
        s.add(user)
    s.commit()
    s.close()
    return env


# (method, path, roles let through). Anything else gets a 403, and nobody
# logged in a 401. A route that lets somebody through may still answer 404
# or 422 here: only the permission is tested.
ROUTES = [
    ("GET", "/admin/audit", STAFF),
    ("GET", "/admin/overview", STAFF),
    ("GET", "/admin/users", {"admin"}),
    ("POST", "/admin/users/2/password", {"admin"}),
    ("DELETE", "/admin/users/2/discord", {"admin"}),
    ("DELETE", "/admin/users/2/profile", {"admin"}),
    ("POST", "/admin/users/2/detach", {"admin"}),
    ("GET", "/admin/users/2/state", {"admin"}),
    ("GET", "/admin/factions", {"admin"}),
    ("GET", "/admin/factions/1/state", {"admin"}),
    ("GET", "/admin/offers", {"admin"}),
    ("POST", "/admin/offers/999/cancel", {"admin"}),
    ("GET", "/admin/transactions", {"admin"}),
    ("POST", "/admin/transactions/999/cancel", {"admin"}),
    ("GET", "/admin/currencies", {"admin", "money_admin"}),
    ("POST", "/admin/currencies", {"admin", "money_admin"}),
    ("PUT", "/admin/currencies/999", {"admin", "money_admin"}),
    ("DELETE", "/admin/currencies/999", {"admin", "money_admin"}),
    ("GET", "/global-roles", {"admin"}),
    ("PUT", "/global-roles/2/train_admin", {"admin"}),
    ("DELETE", "/global-roles/2/train_admin", {"admin"}),
    ("GET", "/address-codes/next", {"admin"}),
    ("GET", "/address-codes/places", {"admin"}),
    ("POST", "/address-codes", {"admin"}),
    ("PUT", "/address-codes/999", {"admin"}),
    ("DELETE", "/address-codes/999", {"admin"}),
    ("GET", "/address-codes/requests", {"admin"}),
    ("POST", "/address-codes/requests/999/accept", {"admin"}),
    ("POST", "/address-codes/requests/999/refuse", {"admin"}),
    ("GET", "/discord/settings", {"discord_admin"}),
    ("POST", "/discord/bot-key", {"admin"}),
    ("PUT", "/discord/feeds/line_notices", {"discord_admin"}),
    ("POST", "/discord/feeds/line_notices/test", {"discord_admin"}),
    ("PUT", "/discord/factions/1/channel", {"discord_admin"}),
    ("POST", "/discord/outbox/999/retry", {"discord_admin"}),
]


@pytest.mark.parametrize(
    "method,path,allowed", ROUTES, ids=[f"{m} {p}" for m, p, _ in ROUTES]
)
def test_who_each_staff_route_lets_through(penv, method, path, allowed):
    def call(name=None):
        headers = penv.h(name) if name else {}
        return penv.client.request(method, path, headers=headers, json={})

    r = call()
    assert r.status_code == 401, r.text
    r = call("newbie")
    assert r.status_code == 403, r.text
    for role, name in ROLE_ACCOUNTS.items():
        r = call(name)
        if role in allowed:
            assert r.status_code != 403, (role, r.text)
        else:
            assert r.status_code == 403, (role, r.status_code, r.text)


# ------------------------------------------- checks made inside the routes


def test_only_faction_approvers_approve(penv):
    for name in ("u_train", "u_money", "u_discord", "alice"):
        r = penv.client.put(
            "/factions/update/1", json={"is_approved": False}, headers=penv.h(name)
        )
        assert r.status_code == 403, (name, r.text)
    r = penv.client.put(
        "/factions/update/1", json={"is_approved": False}, headers=penv.h("u_admin")
    )
    assert r.status_code == 202, r.text


def test_only_faction_approvers_read_another_factions_approval(penv):
    for name in ("u_train", "u_money", "u_discord", "newbie"):
        r = penv.client.get("/factions/1/approval", headers=penv.h(name))
        assert r.status_code == 403, (name, r.text)
    r = penv.client.get("/factions/1/approval", headers=penv.h("u_admin"))
    assert r.status_code == 200, r.text


def test_only_faction_deleters_delete_somebody_elses_faction(penv):
    for name in ("u_train", "u_money", "u_discord", "newbie"):
        r = penv.client.delete("/factions/delete/1", headers=penv.h(name))
        assert r.status_code == 403, (name, r.text)


def test_only_profile_moderators_remove_somebody_elses_emblem(penv):
    for name in ("u_train", "u_money", "u_discord", "newbie"):
        r = penv.client.delete("/factions/emblem/1", headers=penv.h(name))
        assert r.status_code == 403, (name, r.text)


def test_the_new_faction_notice_goes_to_the_approvers_only(penv):
    from app.database import Notification

    r = penv.client.post(
        "/factions/create", json={"name": "Gamma"}, headers=penv.h("newbie")
    )
    assert r.status_code in (200, 201), r.text
    s = penv.Session()
    told = {n.user_id for n in s.query(Notification).filter_by(kind="faction_pending")}
    s.close()
    assert told == {60}  # u_admin


def test_staff_notification_settings_follow_the_capability(penv):
    from app.api import notifications

    penv.client.app.include_router(notifications.router)

    def kinds(name):
        r = penv.client.get("/notifications/settings", headers=penv.h(name))
        assert r.status_code == 200, r.text
        return {k["kind"] for k in r.json()["settings"]}

    assert "faction_pending" in kinds("u_admin")
    for name in ("u_train", "u_money", "u_discord", "newbie"):
        assert "faction_pending" not in kinds(name)
        r = penv.client.put(
            "/notifications/settings/faction_pending",
            json={"site": False},
            headers=penv.h(name),
        )
        assert r.status_code == 404, (name, r.text)


def test_me_lists_the_capabilities(penv):
    r = penv.client.get("/users/me", headers=penv.h("u_train"))
    assert r.status_code == 200, r.text
    assert r.json()["capabilities"] == ["manage_network", "review_schematics"]
    r = penv.client.get("/users/me", headers=penv.h("newbie"))
    assert r.json()["capabilities"] == []
