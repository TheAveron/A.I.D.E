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
from app.database import GlobalRole, GlobalRoleName, User

C = Capability

EXPECTED_MATRIX = {
    # root
    "admin": set(Capability),
    "money_admin": {C.APPROVE_FACTIONS, C.MODERATE_MARKET, C.MANAGE_CURRENCIES},
    "train_admin": {C.MANAGE_NETWORK, C.MANAGE_ADDRESS_CODES, C.REVIEW_SCHEMATICS},
    "community_admin": {
        C.MANAGE_ANNOUNCEMENTS,
        C.MANAGE_MAP,
        C.MODERATE_SCHEMATICS,
        C.MODERATE_PROFILES,
    },
    "discord_admin": {C.MANAGE_DISCORD},
}

# Only the admin holds these
ROOT_ONLY = {
    C.MANAGE_ACCOUNTS,
    C.MANAGE_ROLES,
    C.DELETE_FACTIONS,
    C.MANAGE_BOT_KEY,
    C.VIEW_FULL_AUDIT,
}

# What each role allowed before the categories (2.0.0): nobody loses a right
BEFORE_CATEGORIES = {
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


def test_nobody_loses_a_right():
    for role, before in BEFORE_CATEGORIES.items():
        assert before <= ROLE_CAPABILITIES[role], role


def test_each_capability_has_one_category_and_root_only_is_the_admins():
    categories = [c for c in permissions.CATEGORIES if c.role != "admin"]
    seen = [cap for c in categories for cap in c.capabilities]
    assert len(seen) == len(set(seen))
    assert set(Capability) - set(seen) == ROOT_ONLY
    admin = next(c for c in permissions.CATEGORIES if c.role == "admin")
    assert admin.capabilities == ROOT_ONLY
    assert {c.role for c in permissions.CATEGORIES} == {r.value for r in GlobalRoleName}


def test_every_audit_action_belongs_to_a_category_or_to_root():
    from app.crud.audit import AUDIT_SCOPES, AuditAction

    scoped = set().union(*AUDIT_SCOPES.values())
    root_only = {
        AuditAction.ROLE_GRANTED,
        AuditAction.ROLE_REVOKED,
        AuditAction.PASSWORD_RESET,
        AuditAction.USER_REMOVED_FROM_FACTION,
        AuditAction.DISCORD_UNLINKED,
        AuditAction.FACTION_DELETED,
    }
    assert scoped | root_only == set(AuditAction)
    assert not scoped & root_only
    assert not set(AUDIT_SCOPES) & ROOT_ONLY


def _user(*roles):
    user = User(username="x")
    for role in roles:
        user.global_roles.append(GlobalRole(role=role))
    return user


def test_capabilities_add_up_and_unknown_roles_grant_nothing():
    assert permissions.capabilities_of(None) == frozenset()
    assert permissions.capabilities_of(_user()) == frozenset()
    assert permissions.capabilities_of(_user("moderator")) == frozenset()
    both = permissions.capabilities_of(_user("discord_admin", "money_admin"))
    assert both == {
        C.MANAGE_DISCORD,
        C.APPROVE_FACTIONS,
        C.MODERATE_MARKET,
        C.MANAGE_CURRENCIES,
    }
    assert permissions.can(_user("money_admin"), C.MODERATE_MARKET)
    assert not permissions.can(_user("money_admin"), C.MANAGE_ACCOUNTS)
    assert not permissions.can(None, C.MANAGE_CURRENCIES)
    assert permissions.roles_granting(C.REVIEW_SCHEMATICS) == ["admin", "train_admin"]
    assert permissions.roles_granting(C.MANAGE_ROLES) == ["admin"]


# ------------------------------------------------------------------- routes

# One account per role, each holding that role alone, and a player
ROLE_ACCOUNTS = {
    "admin": "u_admin",
    "train_admin": "u_train",
    "money_admin": "u_money",
    "discord_admin": "u_discord",
    "community_admin": "u_community",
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
ROOT = {"admin"}
ECONOMY = {"admin", "money_admin"}
NETWORK = {"admin", "train_admin"}
COMMUNITY = {"admin", "community_admin"}
DISCORD = {"admin", "discord_admin"}
ROUTES = [
    ("GET", "/admin/audit", STAFF),
    ("GET", "/admin/overview", STAFF),
    ("GET", "/admin/users", ROOT),
    ("POST", "/admin/users/2/password", ROOT),
    ("DELETE", "/admin/users/2/discord", ROOT),
    ("DELETE", "/admin/users/2/profile", COMMUNITY),
    ("POST", "/admin/users/2/detach", ROOT),
    ("GET", "/admin/users/2/state", ROOT),
    ("GET", "/admin/factions", ECONOMY),
    ("GET", "/admin/factions/1/state", ECONOMY),
    ("GET", "/admin/offers", ECONOMY),
    ("POST", "/admin/offers/999/cancel", ECONOMY),
    ("GET", "/admin/transactions", ECONOMY),
    ("POST", "/admin/transactions/999/cancel", ECONOMY),
    ("GET", "/admin/currencies", ECONOMY),
    ("POST", "/admin/currencies", ECONOMY),
    ("PUT", "/admin/currencies/999", ECONOMY),
    ("DELETE", "/admin/currencies/999", ECONOMY),
    ("GET", "/global-roles", ROOT),
    ("GET", "/global-roles/categories", STAFF),
    ("PUT", "/global-roles/2/train_admin", ROOT),
    ("DELETE", "/global-roles/2/train_admin", ROOT),
    ("GET", "/address-codes/next", NETWORK),
    ("GET", "/address-codes/places", NETWORK),
    ("POST", "/address-codes", NETWORK),
    ("PUT", "/address-codes/999", NETWORK),
    ("DELETE", "/address-codes/999", NETWORK),
    ("GET", "/address-codes/requests", NETWORK),
    ("POST", "/address-codes/requests/999/accept", NETWORK),
    ("POST", "/address-codes/requests/999/refuse", NETWORK),
    ("GET", "/discord/settings", DISCORD),
    ("POST", "/discord/bot-key", ROOT),
    ("PUT", "/discord/feeds/line_notices", DISCORD),
    ("POST", "/discord/feeds/line_notices/test", DISCORD),
    ("PUT", "/discord/factions/1/channel", DISCORD),
    ("POST", "/discord/outbox/999/retry", DISCORD),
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
    for name in ("u_train", "u_community", "u_discord", "alice"):
        r = penv.client.put(
            "/factions/update/1", json={"is_approved": False}, headers=penv.h(name)
        )
        assert r.status_code == 403, (name, r.text)
    for name in ("u_money", "u_admin"):
        r = penv.client.put(
            "/factions/update/1", json={"is_approved": False}, headers=penv.h(name)
        )
        assert r.status_code == 202, (name, r.text)


def test_only_faction_approvers_read_another_factions_approval(penv):
    for name in ("u_train", "u_community", "u_discord", "newbie"):
        r = penv.client.get("/factions/1/approval", headers=penv.h(name))
        assert r.status_code == 403, (name, r.text)
    for name in ("u_money", "u_admin"):
        r = penv.client.get("/factions/1/approval", headers=penv.h(name))
        assert r.status_code == 200, (name, r.text)


def test_only_the_admin_deletes_somebody_elses_faction(penv):
    for name in ("u_train", "u_money", "u_community", "u_discord", "newbie"):
        r = penv.client.delete("/factions/delete/1", headers=penv.h(name))
        assert r.status_code == 403, (name, r.text)


def test_only_profile_moderators_remove_somebody_elses_emblem(penv):
    for name in ("u_train", "u_money", "u_discord", "newbie"):
        r = penv.client.delete("/factions/emblem/1", headers=penv.h(name))
        assert r.status_code == 403, (name, r.text)
    for name in ("u_community", "u_admin"):
        r = penv.client.delete("/factions/emblem/1", headers=penv.h(name))
        assert r.status_code != 403, (name, r.text)


def test_the_new_faction_notice_goes_to_the_approvers_only(penv):
    from app.database import Notification

    r = penv.client.post(
        "/factions/create", json={"name": "Gamma"}, headers=penv.h("newbie")
    )
    assert r.status_code in (200, 201), r.text
    s = penv.Session()
    told = {n.user_id for n in s.query(Notification).filter_by(kind="faction_pending")}
    s.close()
    assert told == {60, 62}  # u_admin, u_money


def test_staff_notification_settings_follow_the_capability(penv):
    from app.api import notifications

    penv.client.app.include_router(notifications.router)

    def kinds(name):
        r = penv.client.get("/notifications/settings", headers=penv.h(name))
        assert r.status_code == 200, r.text
        return {k["kind"] for k in r.json()["settings"]}

    assert "faction_pending" in kinds("u_admin")
    assert "faction_pending" in kinds("u_money")
    for name in ("u_train", "u_community", "u_discord", "newbie"):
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
    assert r.json()["capabilities"] == [
        "manage_address_codes",
        "manage_network",
        "review_schematics",
    ]
    r = penv.client.get("/users/me", headers=penv.h("u_admin"))
    assert r.json()["capabilities"] == sorted(c.value for c in Capability)
    r = penv.client.get("/users/me", headers=penv.h("newbie"))
    assert r.json()["capabilities"] == []


# ------------------------------------------------------------- audit trail


def test_each_category_reads_its_part_of_the_trail(penv):
    from app.crud import audit

    s = penv.Session()
    actor = s.get(User, 60)
    for action in audit.AuditAction.__members__.values():
        audit.record(s, actor, action, "user", 2, "newbie")
    s.commit()
    s.close()

    def actions(name):
        r = penv.client.get("/admin/audit", params={"limit": 200}, headers=penv.h(name))
        assert r.status_code == 200, r.text
        return {e["action"] for e in r.json()}

    assert actions("u_admin") == {a.value for a in audit.AuditAction}
    for role, name in ROLE_ACCOUNTS.items():
        if role == "admin":
            continue
        expected = set(audit.visible_actions(ROLE_CAPABILITIES[role]))
        assert actions(name) == expected, role
        assert "role_granted" not in expected
        assert "password_reset" not in expected
    assert "faction_approved" in actions("u_money")
    assert "profile_cleared" in actions("u_community")
    assert "address_code_freed" in actions("u_train")
    assert "discord_bot_key_changed" in actions("u_discord")


def test_the_trail_filters_by_category(penv):
    from app.crud import audit

    s = penv.Session()
    actor = s.get(User, 60)
    for action in audit.AuditAction.__members__.values():
        audit.record(s, actor, action, "user", 2, "newbie")
    s.commit()
    s.close()

    def actions(name, category):
        r = penv.client.get(
            "/admin/audit",
            params={"limit": 200, "category": category},
            headers=penv.h(name),
        )
        assert r.status_code == 200, r.text
        return {e["action"] for e in r.json()}

    assert actions("u_admin", "admin") == set(audit.root_actions())
    assert "role_granted" in audit.root_actions()
    assert actions("u_admin", "money_admin") == set(
        audit.visible_actions(ROLE_CAPABILITIES["money_admin"])
    )
    # A category never widens what one reads
    assert actions("u_money", "admin") == set()
    assert actions("u_money", "train_admin") == set()
    r = penv.client.get(
        "/admin/audit", params={"category": "nope"}, headers=penv.h("u_admin")
    )
    assert r.status_code == 422


def test_the_categories_describe_each_role(penv):
    r = penv.client.get("/global-roles/categories", headers=penv.h("u_discord"))
    assert r.status_code == 200, r.text
    rows = r.json()
    assert [c["role"] for c in rows] == [
        "admin",
        "money_admin",
        "train_admin",
        "community_admin",
        "discord_admin",
    ]
    assert [c["label"] for c in rows] == [
        "Comptes et rôles",
        "Économie",
        "Réseau",
        "Communauté",
        "Discord",
    ]
    assert [c["root"] for c in rows] == [True, False, False, False, False]
    assert rows[1]["capabilities"] == [
        "approve_factions",
        "manage_currencies",
        "moderate_market",
    ]
    assert all(c["description"] for c in rows)


# ------------------------------------------------------------- staff alerts


@pytest.fixture
def alerts(penv):
    """penv with the team's alert channel set up; alerts() lists what was
    queued for it."""
    from app.database import DiscordFeedChannel, DiscordOutbox

    s = penv.Session()
    s.add(DiscordFeedChannel(feed="staff_alerts", channel_id="555", enabled=True))
    s.commit()
    s.close()

    def queued():
        s = penv.Session()
        rows = s.query(DiscordOutbox).filter_by(feed="staff_alerts").all()
        out = [(r.channel_id, r.payload["title"], r.payload["text"]) for r in rows]
        s.close()
        return out

    penv.alerts = queued
    return penv


def test_a_role_given_or_taken_back_is_announced_to_the_team(alerts):
    r = alerts.client.put(
        "/global-roles/2/community_admin", headers=alerts.h("u_admin")
    )
    assert r.status_code == 200, r.text
    r = alerts.client.put(
        "/global-roles/2/community_admin", headers=alerts.h("u_admin")
    )
    assert r.status_code == 200, r.text  # again: nothing new
    r = alerts.client.delete(
        "/global-roles/2/community_admin", headers=alerts.h("u_admin")
    )
    assert r.status_code == 204, r.text
    assert alerts.alerts() == [
        (
            "555",
            "Rôle donné : Communauté",
            "newbie reçoit le rôle Communauté (community_admin) de u_admin.",
        ),
        (
            "555",
            "Rôle retiré : Communauté",
            "u_admin retire le rôle Communauté (community_admin) à newbie.",
        ),
    ]


def test_a_password_reset_is_announced_to_the_team(alerts):
    r = alerts.client.post(
        "/admin/users/2/password",
        json={"new_password": "a-new-password-1"},
        headers=alerts.h("u_admin"),
    )
    assert r.status_code == 204, r.text
    assert alerts.alerts() == [
        (
            "555",
            "Mot de passe réinitialisé",
            "u_admin a réinitialisé le mot de passe de newbie.",
        )
    ]


def test_a_refused_change_is_not_announced(alerts):
    r = alerts.client.put("/global-roles/2/admin", headers=alerts.h("u_money"))
    assert r.status_code == 403, r.text
    r = alerts.client.post(
        "/admin/users/2/password",
        json={"new_password": "a-new-password-1"},
        headers=alerts.h("u_community"),
    )
    assert r.status_code == 403, r.text
    assert alerts.alerts() == []


def test_without_a_channel_nothing_is_queued(penv):
    from app.database import DiscordOutbox

    r = penv.client.put("/global-roles/2/money_admin", headers=penv.h("u_admin"))
    assert r.status_code == 200, r.text
    s = penv.Session()
    assert s.query(DiscordOutbox).count() == 0
    s.close()
