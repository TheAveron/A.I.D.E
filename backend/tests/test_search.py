"""GET /search: what each kind of visitor finds, and what nobody does."""

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import documentation, search
from app.database import (Faction, Line, MapMarker, MapTerritory, Offer,
                          OfferStatus, OfferType, Schematic, Station, Train,
                          User)
from app.database.clock import utcnow


@pytest.fixture
def senv(env, tmp_path, monkeypatch):  # noqa: F811
    env.client.app.include_router(search.router)
    docs = tmp_path / "documents"
    (docs / "AgeOfSteam" / "factions" / "alpha").mkdir(parents=True)
    (docs / "AgeOfSteam" / "normes.md").write_text("# Normes du rail\n")
    (docs / "AgeOfSteam" / "factions" / "alpha" / "reglement.md").write_text(
        "# Règlement d'Alpha\n"
    )
    monkeypatch.setattr(documentation, "DOCS_DIR", docs)
    s = env.Session()
    s.add_all(
        [
            Faction(faction_id=4, name="Alphabet", is_approved=True),
            Faction(faction_id=5, name="Alpha cachée", is_approved=False),
            Faction(
                faction_id=6,
                name="Alpha ancienne [supprimée #6]",
                is_approved=True,
                deleted_at=utcnow(),
            ),
            User(user_id=70, username="alpine", hashed_password=PW_HASH),
            User(
                user_id=71,
                username="alpha_admin",
                hashed_password=PW_HASH,
                is_admin=True,
            ),
            Station(station_id=1, name="Gare Alpha", x=0, z=0),
            Line(line_id=1, code="AL", name="Alpine express"),
            Schematic(schematic_id=1, title="Alpha tower"),
        ]
    )
    s.commit()
    s.add(Train(line_id=1, number=1, common_name="Alphard", owner_user_id=1))
    s.add(
        Train(
            line_id=1,
            number=2,
            common_name="Alphaold",
            owner_user_id=1,
            retired_at=utcnow(),
        )
    )
    s.add(
        Offer(
            user_id=1,
            offer_type=OfferType.SELL,
            item_description="Alpha secret",
            currency_id=1,
            price_per_unit=1.0,
            quantity=1,
            init_quantity=1,
            status=OfferStatus.OPEN,
            is_private=True,
            allowed_user_ids=[70],
        )
    )
    s.commit()
    s.close()
    return env


def find(env, q, who=None):  # noqa: F811
    r = env.client.get("/search", params={"q": q}, headers=env.h(who) if who else {})
    assert r.status_code == 200, r.text
    return r.json()


def titles(group):
    return [h["title"] for h in group]


def test_a_visitor_finds_the_public_things_only(senv):
    out = find(senv, "alph")
    assert titles(out["factions"]) == ["Alpha", "Alphabet"]  # approved, not archived
    assert titles(out["players"]) == []  # "alpine" doesn't contain "alph"
    assert titles(out["stations"]) == ["Gare Alpha"]
    assert len(out["trains"]) == 1 and "Alphard" in out["trains"][0]["title"]
    assert out["schematics"] == []  # the gallery is for accounts
    assert "Alpha secret" not in str(out)  # offers are never searched


def test_a_player_also_finds_schematics_and_players(senv):
    out = find(senv, "alp", "alice")
    assert titles(out["schematics"]) == ["Alpha tower"]
    assert titles(out["players"]) == ["alpine"]  # admin accounts are left out
    assert titles(out["lines"]) == ["Ligne AL · Alpine express"]
    assert out["lines"][0]["link"] == "/line/AL"


def test_links_point_to_the_pages(senv):
    out = find(senv, "gare")
    assert out["stations"][0]["link"] == "/station/1"
    out = find(senv, "alphard")
    assert out["trains"][0]["link"].startswith("/train/")
    assert len(out["trains"]) == 1  # the retired one is not found


def test_documents_by_name_or_title_ignoring_accents(senv):
    out = find(senv, "reglement")
    assert [(h["title"], h["link"]) for h in out["documents"]] == [
        ("Règlement d'Alpha", "/faction/1/documents/reglement")
    ]
    out = find(senv, "RÈGLEMENT")
    assert len(out["documents"]) == 1
    out = find(senv, "normes")
    assert out["documents"][0]["link"] == "/documentation/AgeOfSteam/normes"


def test_short_or_wildcard_queries_find_nothing_much(senv):
    assert find(senv, "a")["factions"] == []
    assert find(senv, "  ")["stations"] == []
    # "%" and "_" are plain characters, not wildcards
    out = find(senv, "%%")
    assert all(out[k] == [] for k in out if k != "query")
    assert find(senv, "a_p")["factions"] == []


def test_at_most_five_per_group(senv):
    s = senv.Session()
    for i in range(8):
        s.add(Station(name=f"Terminus {i}", x=i, z=i))
    s.commit()
    s.close()
    assert len(find(senv, "terminus")["stations"]) == 5


def test_an_overlong_query_is_refused(senv):
    assert senv.client.get("/search", params={"q": "x" * 51}).status_code == 422


def test_places_of_the_current_map_open_the_map(senv):
    s = senv.Session()
    s.add_all(
        [
            MapMarker(
                faction_id=1,
                map_name="OAOS_zoom",
                label="Alpha ville",
                kind="city",
                x=120,
                z=-340,
            ),
            MapMarker(
                faction_id=1,
                map_name="NAOS_zoom",
                label="Alpha forteresse",
                kind="nether_fortress",
                x=5,
                z=6,
            ),
            # A map of the archives: not the current server
            MapMarker(
                faction_id=1,
                map_name="OCC_zoom",
                label="Alpha ancienne",
                kind="city",
                x=0,
                z=0,
            ),
            MapTerritory(
                faction_id=1,
                map_name="OAOS_zoom",
                name="Alpha land",
                points=[[0, 0], [10, 0], [10, 20], [0, 20]],
            ),
        ]
    )
    s.commit()
    s.close()
    places = find(senv, "alpha")["places"]
    assert [(h["title"], h["subtitle"]) for h in places] == [
        ("Alpha forteresse", "Point d'intérêt · Nether"),
        ("Alpha ville", "Projet"),
        ("Alpha land", "Territoire"),
    ]
    assert places[0]["link"] == "/actual?dim=nether&x=5&z=6&nom=Alpha+forteresse"
    assert places[1]["map_link"] == "/actual?x=120&z=-340&nom=Alpha+ville"
    assert places[2]["link"] == "/actual?x=5&z=10&nom=Alpha+land"


def test_a_station_also_links_to_its_place_on_the_map(senv):
    out = find(senv, "gare")
    assert out["stations"][0]["map_link"] == "/actual?x=0&z=0&nom=Gare+Alpha"
