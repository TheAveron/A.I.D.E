"""A delivery address on the market: the buyer of a sell offer picks one of
their package addresses, a buy offer carries its author's; the seller sees
it on the transaction and in the notification."""

from app.database import (AddressCode, MapTerritory, Notification, Offer,
                          Transaction)

SQUARE = [[0, 0], [100, 0], [100, 100], [0, 100]]

SELL = {
    "offer_type": "SELL",
    "item_description": "rails",
    "currency_name": "Diamant",
    "price_per_unit": 2,
    "quantity": 10,
    "user_id": 1,
}
BUY = {**SELL, "offer_type": "BUY", "user_id": 2}


def _codes(env):
    """06: newbie's own territory; 07: the Alpha faction; 08: somebody else."""
    s = env.Session()
    s.add(
        MapTerritory(
            territory_id=1, map_name="OAOS_zoom", name="Ferme", user_id=2, points=SQUARE
        )
    )
    s.commit()
    s.add_all(
        [
            AddressCode(code="06", territory_id=1),
            AddressCode(code="07", faction_id=1),
            AddressCode(code="08", holder_name="Autre"),
        ]
    )
    s.commit()
    s.close()


def _create(env, who, body):
    return env.client.post("/offers/create", json=body, headers=env.h(who))


def _accept(env, who, offer_id, **body):
    return env.client.post(f"/offers/accept/{offer_id}", json=body, headers=env.h(who))


def _transaction(env, offer_id):
    s = env.Session()
    try:
        return s.query(Transaction).filter_by(offer_id=offer_id).one().delivery_address
    finally:
        s.close()


def test_the_buyer_of_a_sell_offer_gives_an_address(env):
    _codes(env)
    oid = _create(env, "alice", SELL).json()["offer_id"]

    r = _accept(
        env, "newbie", oid, buyer_user_id=2, quantity=3, delivery_address="06-gare"
    )
    assert r.status_code == 202, r.text
    assert r.json()["delivery_address"] == "06-gare"
    assert _transaction(env, oid) == "06-gare"

    s = env.Session()
    note = s.query(Notification).filter_by(user_id=1).one()
    s.close()
    assert "à livrer à 06-gare" in note.message


def test_the_address_is_optional(env):
    _codes(env)
    oid = _create(env, "alice", SELL).json()["offer_id"]
    r = _accept(env, "newbie", oid, buyer_user_id=2, quantity=1, delivery_address=" ")
    assert r.status_code == 202, r.text
    assert _transaction(env, oid) is None


def test_only_the_buyers_codes(env):
    _codes(env)
    oid = _create(env, "alice", SELL).json()["offer_id"]
    # Another player's code, the faction's code for a personal purchase
    for address in ("08", "07-depot"):
        r = _accept(
            env, "newbie", oid, buyer_user_id=2, quantity=1, delivery_address=address
        )
        assert r.status_code == 400, address
    # Not an address at all
    r = _accept(env, "newbie", oid, buyer_user_id=2, quantity=1, delivery_address="6")
    assert r.status_code == 422
    assert _accept(env, "newbie", oid, buyer_user_id=2, quantity=1).status_code == 202


def test_a_faction_buys_with_its_codes(env):
    _codes(env)
    s = env.Session()
    s.add(
        Offer(
            offer_id=50,
            user_id=2,
            offer_type="SELL",
            item_description="bois",
            currency_id=1,
            price_per_unit=1,
            quantity=5,
            init_quantity=5,
            status="OPEN",
        )
    )
    s.commit()
    s.close()
    r = _accept(env, "alice", 50, buyer_faction_id=1, quantity=1, delivery_address="06")
    assert r.status_code == 400
    r = _accept(env, "alice", 50, buyer_faction_id=1, quantity=1, delivery_address="07")
    assert r.status_code == 202, r.text
    assert _transaction(env, 50) == "07"


def test_a_buy_offer_carries_its_authors_address(env):
    _codes(env)
    r = _create(env, "newbie", {**BUY, "delivery_address": "06-entrepot"})
    assert r.status_code == 201, r.text
    offer = r.json()
    assert offer["delivery_address"] == "06-entrepot"

    # The seller doesn't choose it
    r = _accept(
        env,
        "alice",
        offer["offer_id"],
        buyer_user_id=1,
        quantity=1,
        delivery_address="07",
    )
    assert r.status_code == 400
    r = _accept(env, "alice", offer["offer_id"], buyer_user_id=1, quantity=1)
    assert r.status_code == 202, r.text
    assert r.json()["delivery_address"] == "06-entrepot"
    assert _transaction(env, offer["offer_id"]) == "06-entrepot"


def test_the_author_of_a_buy_offer_uses_their_codes(env):
    _codes(env)
    assert _create(env, "newbie", {**BUY, "delivery_address": "08"}).status_code == 400
    # A sell offer has none
    r = _create(env, "alice", {**SELL, "delivery_address": "07"})
    assert r.status_code == 400


def test_changing_the_address_of_a_buy_offer(env):
    _codes(env)
    oid = _create(env, "newbie", BUY).json()["offer_id"]
    url = f"/offers/update/{oid}"

    r = env.client.put(url, json={"delivery_address": "08"}, headers=env.h("newbie"))
    assert r.status_code == 400
    r = env.client.put(url, json={"delivery_address": "06"}, headers=env.h("newbie"))
    assert r.status_code == 202, r.text
    assert r.json()["delivery_address"] == "06"
    r = env.client.put(url, json={"delivery_address": None}, headers=env.h("newbie"))
    assert r.status_code == 202, r.text
    assert r.json()["delivery_address"] is None

    sell = _create(env, "alice", SELL).json()["offer_id"]
    r = env.client.put(
        f"/offers/update/{sell}",
        json={"delivery_address": "07"},
        headers=env.h("alice"),
    )
    assert r.status_code == 400
