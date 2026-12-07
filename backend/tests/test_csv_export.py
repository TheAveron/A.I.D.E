"""CSV exports of transactions and offer history: same scope as the lists,
spreadsheet-safe cells."""

import csv
import io
from datetime import datetime

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import transactions
from app.core.csvexport import safe_cell
from app.database import Offer, OfferHistory, Transaction, User
from app.misc import OfferAction, OfferStatus, OfferType

EVIL = '=HYPERLINK("http://evil.example","clic")'


@pytest.fixture
def xenv(env):  # noqa: F811
    env.client.app.include_router(transactions.router)
    s = env.Session()
    s.add_all(
        [
            # Alpha member without a role: no view_transactions
            User(user_id=3, username="bob", hashed_password=PW_HASH, faction_id=1),
            User(user_id=4, username="stranger", hashed_password=PW_HASH),
        ]
    )
    s.add_all(
        [
            Offer(
                offer_id=1,
                offer_type=OfferType.SELL,
                item_description=EVIL,
                currency_id=1,
                price_per_unit=12.5,
                quantity=0,
                init_quantity=1,
                status=OfferStatus.CLOSED,
                user_id=1,
            ),
            Offer(
                offer_id=2,
                offer_type=OfferType.BUY,
                item_description="Planches, chêne",
                currency_id=1,
                price_per_unit=1,
                quantity=0,
                init_quantity=3,
                status=OfferStatus.CLOSED,
                faction_id=1,
            ),
        ]
    )
    s.commit()
    s.add_all(
        [
            Transaction(
                transaction_id=1,
                offer_id=1,
                buyer_user_id=2,
                amount=12.5,
                quantity=1,
                currency_id=1,
                timestamp=datetime(2026, 1, 1, 10, 0),
            ),
            Transaction(
                transaction_id=2,
                offer_id=2,
                buyer_faction_id=3,
                amount=3,
                quantity=3,
                currency_id=1,
                timestamp=datetime(2026, 1, 2, 10, 0),
                cancelled_at=datetime(2026, 1, 3, 9, 30),
                cancel_reason="-1 erreur de saisie",
            ),
            OfferHistory(
                history_id=1,
                offer_id=1,
                actor_user_id=1,
                action=OfferAction.CREATED,
                notes="@note",
                timestamp=datetime(2026, 1, 1, 9, 0),
            ),
            OfferHistory(
                history_id=2,
                offer_id=2,
                actor_faction_id=1,
                action=OfferAction.CREATED,
                timestamp=datetime(2026, 1, 2, 9, 0),
            ),
            OfferHistory(
                history_id=3,
                offer_id=1,
                actor_user_id=2,
                action=OfferAction.ACCEPTED,
                notes="Transaction 1 created",
                timestamp=datetime(2026, 1, 1, 10, 0),
            ),
        ]
    )
    s.commit()
    s.close()
    return env


def read(response):
    assert response.status_code == 200, response.text
    text = response.content.decode("utf-8")
    assert text.startswith("﻿")  # Excel reads accents only with a BOM
    rows = list(csv.reader(io.StringIO(text[1:]), delimiter=";"))
    return rows[0], rows[1:]


def first_column(response):
    return [int(row[0]) for row in read(response)[1]]


def test_anonymous_is_refused(xenv):
    assert xenv.client.get("/transactions/export").status_code == 401
    assert xenv.client.get("/history/export").status_code == 401


def test_transactions_csv_is_a_download(xenv):
    r = xenv.client.get("/transactions/export", headers=xenv.h("alice"))
    assert r.headers["content-type"].startswith("text/csv")
    disposition = r.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert 'filename="transactions_' in disposition
    assert r.headers["cache-control"] == "no-store"

    header, rows = read(r)
    assert header[:3] == ["Transaction", "Date (UTC)", "Offre"]
    assert len(rows) == 2


def test_transactions_csv_content(xenv):
    r = xenv.client.get("/transactions/export", headers=xenv.h("alice"))
    header, rows = read(r)
    newest = dict(zip(header, rows[0]))
    oldest = dict(zip(header, rows[1]))

    assert newest["Transaction"] == "2"
    assert newest["Type d'offre"] == "Achat"
    assert newest["Objet"] == "Planches, chêne"
    assert newest["Créateur"] == "Alpha (faction)"
    assert newest["Acceptant"] == "Sans Faction (faction)"
    assert newest["Quantité"] == "3"
    assert newest["Montant"] == "3,00"  # decimal comma for a French Excel
    assert newest["Monnaie"] == "Diamant"
    assert newest["Annulée le (UTC)"] == "2026-01-03 09:30:00"
    # A reason starting with "-" would be a formula
    assert newest["Motif d'annulation"] == "'-1 erreur de saisie"

    assert oldest["Date (UTC)"] == "2026-01-01 10:00:00"
    assert oldest["Type d'offre"] == "Vente"
    assert oldest["Créateur"] == "alice"
    assert oldest["Acceptant"] == "newbie"
    assert oldest["Montant"] == "12,50"
    assert oldest["Annulée le (UTC)"] == ""


def test_formulas_are_neutralised(xenv):
    r = xenv.client.get("/transactions/export?offer_id=1", headers=xenv.h("alice"))
    header, rows = read(r)
    assert dict(zip(header, rows[0]))["Objet"] == "'" + EVIL


@pytest.mark.parametrize("who", ["alice", "newbie", "bob", "stranger"])
def test_transactions_export_has_the_list_scope(xenv, who):
    h = xenv.h(who)
    listed = [
        t["transaction_id"]
        for t in xenv.client.get("/transactions/?limit=500", headers=h).json()
    ]
    assert first_column(xenv.client.get("/transactions/export", headers=h)) == listed


def test_who_sees_which_transactions(xenv):
    get = lambda who: first_column(  # noqa: E731
        xenv.client.get("/transactions/export", headers=xenv.h(who))
    )
    assert get("alice") == [2, 1]  # sold #1, Alpha's #2 (view_transactions)
    # bought #1; Sans Faction bought #2 and newbie's role may see it
    assert get("newbie") == [2, 1]
    assert get("bob") == []  # Alpha member without view_transactions
    assert get("stranger") == []


def test_transaction_filters_narrow_but_never_widen(xenv):
    get = lambda who, q: first_column(  # noqa: E731
        xenv.client.get(f"/transactions/export?{q}", headers=xenv.h(who))
    )
    assert get("alice", "faction_id=1") == [2]
    assert get("alice", "user_id=2") == [1]
    assert get("stranger", "user_id=1") == []
    assert get("bob", "faction_id=1") == []


def test_history_csv(xenv):
    r = xenv.client.get("/history/export", headers=xenv.h("alice"))
    assert 'filename="historique_offres_' in r.headers["content-disposition"]
    header, rows = read(r)
    assert header == [
        "Entrée",
        "Date (UTC)",
        "Offre",
        "Objet",
        "Action",
        "Auteur",
        "Notes",
    ]
    by_id = {row[0]: dict(zip(header, row)) for row in rows}
    assert [row[0] for row in rows] == ["2", "3", "1"]  # newest first

    assert by_id["1"]["Action"] == "Création"
    assert by_id["1"]["Auteur"] == "alice"
    assert by_id["1"]["Objet"] == "'" + EVIL
    assert by_id["1"]["Notes"] == "'@note"
    assert by_id["2"]["Auteur"] == "Alpha (faction)"
    assert by_id["3"]["Action"] == "Acceptation"


@pytest.mark.parametrize("who", ["alice", "newbie", "bob", "stranger"])
def test_history_export_has_the_list_scope(xenv, who):
    h = xenv.h(who)
    listed = [
        e["history_id"] for e in xenv.client.get("/history?limit=500", headers=h).json()
    ]
    assert first_column(xenv.client.get("/history/export", headers=h)) == listed


def test_history_filters(xenv):
    get = lambda q: first_column(  # noqa: E731
        xenv.client.get(f"/history/export?{q}", headers=xenv.h("alice"))
    )
    assert get("actor_faction_id=1") == [2]
    assert get("offer_id=1") == [3, 1]


@pytest.mark.parametrize(
    "value, expected",
    [
        ("=1+1", "'=1+1"),
        ("+33", "'+33"),
        ("-2", "'-2"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\t=1", "'\t=1"),
        ("\r=1", "'\r=1"),
        ("Planches", "Planches"),
        ("a=b", "a=b"),
        ("", ""),
        (-2, -2),  # numbers are not text a spreadsheet could misread
        (12.5, 12.5),
        (None, None),
    ],
)
def test_safe_cell(value, expected):
    assert safe_cell(value) == expected


def test_cells_are_separated_by_semicolons(xenv):
    # A French Excel splits a CSV on ";" only; the BOM makes it read UTF-8
    r = xenv.client.get("/transactions/export?offer_id=2", headers=xenv.h("alice"))
    lines = r.content.decode("utf-8").splitlines()
    assert lines[0].startswith("\ufeffTransaction;Date (UTC);Offre;")
    # A comma inside a cell needs no quoting, ";" would
    assert ";Planches, chêne;" in lines[1]
    assert ";3,00;" in lines[1]


def test_decimal_cell():
    from decimal import Decimal

    from app.core.csvexport import decimal_cell

    assert decimal_cell(Decimal("12.50")) == "12,50"
    assert decimal_cell(3) == "3"
    assert decimal_cell(None) == ""
