"""GET /me/dashboard: what concerns the caller, and nothing else."""

from datetime import timedelta

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import dashboard
from app.database import (Currency, JoinRequest, Line, Notification, Offer,
                          OfferStatus, OfferType, Role, Train, User)
from app.database.clock import utcnow


def _offer(**kw):
    data = dict(
        user_id=1,
        offer_type=OfferType.SELL,
        item_description="Fer",
        currency_id=1,
        price_per_unit=1.0,
        quantity=5,
        init_quantity=5,
        status=OfferStatus.OPEN,
    )
    data.update(kw)
    return Offer(**data)


@pytest.fixture
def denv(env):  # noqa: F811
    env.client.app.include_router(dashboard.router)
    s = env.Session()
    s.add(Role(role_id=70, name="Recrue", faction_id=1))
    s.commit()
    s.add(
        User(
            user_id=60,
            username="rec",
            hashed_password=PW_HASH,
            faction_id=1,
            role_id=70,
        )
    )
    s.add(Line(line_id=1, code="A"))
    s.commit()
    s.close()
    return env


def test_it_needs_an_account(denv):
    assert denv.client.get("/me/dashboard").status_code == 401


def test_open_offers_expiring_first_and_only_the_callers(denv):
    soon = utcnow() + timedelta(hours=5)
    s = denv.Session()
    s.add_all(
        [
            _offer(item_description="Sans fin"),
            _offer(item_description="Bientot", expires_at=soon),
            _offer(item_description="Loin", expires_at=utcnow() + timedelta(days=9)),
            _offer(item_description="D'un autre", user_id=2),
            _offer(item_description="Annulee", status=OfferStatus.CANCELLED),
        ]
    )
    s.commit()
    s.close()
    data = denv.client.get("/me/dashboard", headers=denv.h("alice")).json()
    names = [o["item_description"] for o in data["open_offers"]]
    assert names == ["Bientot", "Loin", "Sans fin"]
    flags = {o["item_description"]: o["expiring_soon"] for o in data["open_offers"]}
    assert flags == {"Bientot": True, "Loin": False, "Sans fin": False}


def test_an_overdue_offer_is_expired_not_listed(denv):
    s = denv.Session()
    s.add(_offer(item_description="Perimee", expires_at=utcnow() - timedelta(hours=1)))
    s.commit()
    s.close()
    data = denv.client.get("/me/dashboard", headers=denv.h("alice")).json()
    assert data["open_offers"] == []


def test_only_recently_accepted_offers(denv):
    s = denv.Session()
    s.add_all(
        [
            _offer(item_description="Recente", status=OfferStatus.CLOSED),
            _offer(
                item_description="Ancienne",
                status=OfferStatus.CLOSED,
                updated_at=utcnow() - timedelta(days=30),
            ),
        ]
    )
    s.commit()
    s.close()
    data = denv.client.get("/me/dashboard", headers=denv.h("alice")).json()
    assert [o["item_description"] for o in data["accepted_offers"]] == ["Recente"]


def test_join_requests_only_for_those_who_handle_members(denv):
    s = denv.Session()
    s.add_all(
        [
            JoinRequest(user_id=2, faction_id=1, status="PENDING"),
            JoinRequest(user_id=60, faction_id=1, status="REFUSED"),
        ]
    )
    s.commit()
    s.close()
    chief = denv.client.get("/me/dashboard", headers=denv.h("alice")).json()
    assert chief["pending_join_requests"] == 1
    recruit = denv.client.get("/me/dashboard", headers=denv.h("rec")).json()
    assert recruit["pending_join_requests"] is None
    outsider = denv.client.get("/me/dashboard", headers=denv.h("newbie")).json()
    assert outsider["pending_join_requests"] is None


def test_notifications_and_trains_are_the_callers_own(denv):
    s = denv.Session()
    s.add_all(
        [
            Notification(user_id=1, kind="offer_accepted", message="a"),
            Notification(user_id=1, kind="offer_accepted", message="b", is_read=True),
            Notification(user_id=2, kind="offer_accepted", message="c"),
            Train(line_id=1, number=1, owner_user_id=1),
            Train(line_id=1, number=2, owner_user_id=1, retired_at=utcnow()),
            Train(line_id=1, number=3, owner_user_id=2),
            Train(line_id=1, number=4, owner_faction_id=1),
        ]
    )
    s.commit()
    s.close()
    data = denv.client.get("/me/dashboard", headers=denv.h("alice")).json()
    assert data["unread_notifications"] == 1
    assert [n["message"] for n in data["notifications"]] == ["a"]
    assert data["train_count"] == 1 and len(data["trains"]) == 1
