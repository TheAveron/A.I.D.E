"""The history of the faction documents: versions, diff, restores."""

from test_faction_events import _feed, fenv  # noqa: F401  (pytest fixture)
from test_hardening import env  # noqa: F401  (pytest fixture)

from app.api import documentation
from app.database import FactionDocumentVersion, Role


def _create(env, title="Règlement", content="Soyez sages.", who="alice"):  # noqa: F811
    r = env.client.post(
        "/documents/create",
        json={"title": title, "content": content},
        headers=env.h(who),
    )
    assert r.status_code == 201, r.text


def _save(env, doc, title, content, who="alice"):  # noqa: F811
    r = env.client.put(
        f"/documents/faction/1/{doc}",
        json={"title": title, "content": content},
        headers=env.h(who),
    )
    assert r.status_code == 200, r.text


def _history(env, doc, who="alice"):  # noqa: F811
    r = env.client.get(f"/documents/faction/1/{doc}/versions", headers=env.h(who))
    assert r.status_code == 200, r.text
    return r.json()


def _file(doc, faction="alpha"):
    path = documentation._faction_root() / faction / f"{doc}.md"
    return path.read_text(encoding="utf-8")


def test_versions_follow_saves_and_renames(fenv):  # noqa: F811
    _create(fenv)
    _save(fenv, "reglement", "Règlement", "Soyez sages.\nPas de grief.")
    # the same text again: no new version
    _save(fenv, "reglement", "Règlement", "Soyez sages.\nPas de grief.")
    _save(fenv, "reglement", "Règlement intérieur", "Soyez sages.\nPas de grief.")

    history = _history(fenv, "reglement_interieur")
    assert history["title"] == "Règlement intérieur"
    assert [(v["number"], v["action"], v["title"]) for v in history["versions"]] == [
        (3, "edited", "Règlement intérieur"),
        (2, "edited", "Règlement"),
        (1, "created", "Règlement"),
    ]
    assert {v["author_name"] for v in history["versions"]} == {"alice"}

    r = fenv.client.get(
        "/documents/faction/1/reglement_interieur/versions/1", headers=fenv.h("alice")
    )
    assert r.status_code == 200, r.text
    assert r.json()["content"] == "Soyez sages."

    r = fenv.client.get(
        "/documents/faction/1/reglement_interieur/versions/9", headers=fenv.h("alice")
    )
    assert r.status_code == 404


def test_diff(fenv):  # noqa: F811
    _create(fenv, content="a\nb\nc")
    _save(fenv, "reglement", "Règlement", "a\nB\nc\nd")

    r = fenv.client.get(
        "/documents/faction/1/reglement/versions/2/diff", headers=fenv.h("alice")
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["against"] == 1
    changed = [(line["op"], line["text"]) for line in body["lines"]]
    assert changed == [
        ("equal", "# Règlement"),
        ("equal", ""),
        ("equal", "a"),
        ("delete", "b"),
        ("insert", "B"),
        ("equal", "c"),
        ("insert", "d"),
    ]

    # the first version: everything is new
    r = fenv.client.get(
        "/documents/faction/1/reglement/versions/1/diff", headers=fenv.h("alice")
    )
    body = r.json()
    assert body["against"] is None
    assert {line["op"] for line in body["lines"]} == {"insert"}

    # against any other version
    r = fenv.client.get(
        "/documents/faction/1/reglement/versions/1/diff",
        params={"against": 2},
        headers=fenv.h("alice"),
    )
    assert ("insert", "b") in [(line["op"], line["text"]) for line in r.json()["lines"]]


def test_history_is_for_members_only(fenv):  # noqa: F811
    _create(fenv)
    # the document itself stays public
    r = fenv.client.get("/documents/faction/1/reglement")
    assert r.status_code == 200
    # its history is not
    r = fenv.client.get("/documents/faction/1/reglement/versions")
    assert r.status_code == 401
    for path in ("versions", "versions/1", "versions/1/diff"):
        r = fenv.client.get(
            f"/documents/faction/1/reglement/{path}", headers=fenv.h("bob")
        )
        assert r.status_code == 403, path
    r = fenv.client.get("/documents/deleted/faction/1", headers=fenv.h("bob"))
    assert r.status_code == 403
    # an administrator is not a member either
    r = fenv.client.get(
        "/documents/faction/1/reglement/versions", headers=fenv.h("root")
    )
    assert r.status_code == 403
    # a plain member reads it
    assert len(_history(fenv, "reglement", who="rory")["versions"]) == 1


def test_restore_a_version(fenv):  # noqa: F811
    _create(fenv, content="Première version")
    _save(fenv, "reglement", "Statuts", "Deuxième version")

    # restoring needs manage_docs
    r = fenv.client.post(
        "/documents/faction/1/statuts/versions/1/restore", headers=fenv.h("rory")
    )
    assert r.status_code == 403

    r = fenv.client.post(
        "/documents/faction/1/statuts/versions/1/restore", headers=fenv.h("alice")
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"doc_name": "reglement", "title": "Règlement"}
    # the title came back too, so did the file name
    assert _file("reglement") == "# Règlement\n\nPremière version"
    assert not (documentation._faction_root() / "alpha" / "statuts.md").exists()

    versions = _history(fenv, "reglement")["versions"]
    assert [(v["number"], v["action"], v["restored_from"]) for v in versions] == [
        (3, "restored", 1),
        (2, "edited", None),
        (1, "created", None),
    ]
    # the current text can't be restored over itself
    r = fenv.client.post(
        "/documents/faction/1/reglement/versions/1/restore", headers=fenv.h("alice")
    )
    assert r.status_code == 400

    assert [(e["kind"], e["detail"]) for e in _feed(fenv)][0] == (
        "document_restored",
        "1",
    )


def test_restore_refuses_a_taken_name(fenv):  # noqa: F811
    _create(fenv, title="Statuts", content="v1")
    _save(fenv, "statuts", "Règles", "v2")
    _create(fenv, title="Statuts", content="un autre")

    r = fenv.client.post(
        "/documents/faction/1/regles/versions/1/restore", headers=fenv.h("alice")
    )
    assert r.status_code == 409
    assert _file("regles") == "# Règles\n\nv2"
    assert len(_history(fenv, "regles")["versions"]) == 2


def test_deleted_documents_can_come_back(fenv):  # noqa: F811
    _create(fenv, content="v1")
    _save(fenv, "reglement", "Règlement", "v2")
    r = fenv.client.delete("/documents/faction/1/reglement", headers=fenv.h("alice"))
    assert r.status_code == 204

    r = fenv.client.get("/documents/deleted/faction/1", headers=fenv.h("rory"))
    assert r.status_code == 200
    [deleted] = r.json()
    assert deleted["title"] == "Règlement"
    assert deleted["deleted_by_name"] == "alice"

    # a new document may take the name: it has a history of its own
    _create(fenv, content="tout autre chose")
    assert len(_history(fenv, "reglement")["versions"]) == 1
    url = f"/documents/deleted/faction/1/{deleted['document_id']}/restore"
    r = fenv.client.post(url, headers=fenv.h("alice"))
    assert r.status_code == 409
    r = fenv.client.delete("/documents/faction/1/reglement", headers=fenv.h("alice"))
    assert r.status_code == 204

    r = fenv.client.post(url, headers=fenv.h("rory"))
    assert r.status_code == 403
    r = fenv.client.post(url, headers=fenv.h("alice"))
    assert r.status_code == 200, r.text
    assert _file("reglement") == "# Règlement\n\nv2"
    versions = _history(fenv, "reglement")["versions"]
    assert [(v["action"], v["restored_from"]) for v in versions] == [
        ("restored", 2),
        ("edited", None),
        ("created", None),
    ]
    r = fenv.client.get("/documents/deleted/faction/1", headers=fenv.h("alice"))
    assert [d["title"] for d in r.json()] == ["Règlement"]  # the other one
    assert r.json()[0]["document_id"] != deleted["document_id"]

    # another faction's deleted document is not found from here
    s = fenv.Session()
    s.get(Role, 40).manage_docs = True
    s.commit()
    s.close()
    r = fenv.client.post(
        f"/documents/deleted/faction/2/{deleted['document_id']}/restore",
        headers=fenv.h("bob"),
    )
    assert r.status_code == 404


def test_documents_written_before_the_history(fenv):  # noqa: F811
    folder = documentation._faction_root() / "alpha"
    folder.mkdir(parents=True)
    (folder / "ancien.md").write_text("# Ancien\n\nD'avant.", encoding="utf-8")

    versions = _history(fenv, "ancien")["versions"]
    assert [(v["number"], v["action"], v["author_name"]) for v in versions] == [
        (1, "imported", None)
    ]
    # changed by hand on the server: imported again before the next save
    (folder / "ancien.md").write_text("# Ancien\n\nRetouché.", encoding="utf-8")
    _save(fenv, "ancien", "Ancien", "Par le site.")
    versions = _history(fenv, "ancien")["versions"]
    assert [(v["action"], v["author_name"]) for v in versions] == [
        ("edited", "alice"),
        ("imported", None),
        ("imported", None),
    ]

    # deleting a document never seen by the history still keeps its text
    (folder / "jamais.md").write_text("# Jamais\n\nVu.", encoding="utf-8")
    r = fenv.client.delete("/documents/faction/1/jamais", headers=fenv.h("alice"))
    assert r.status_code == 204
    s = fenv.Session()
    kept = s.query(FactionDocumentVersion).filter_by(title="Jamais").one()
    assert kept.content == "Vu."
    s.close()


def test_history_follows_a_faction_rename(fenv):  # noqa: F811
    _create(fenv, content="v1")
    _save(fenv, "reglement", "Règlement", "v2")
    r = fenv.client.put(
        "/factions/update/1", json={"name": "Gamma"}, headers=fenv.h("alice")
    )
    assert r.status_code == 202, r.text
    assert len(_history(fenv, "reglement")["versions"]) == 2
