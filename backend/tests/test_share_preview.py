"""Link previews of the map: what Discord shows for a shared position."""

from fastapi.testclient import TestClient

from app.core.share_preview import (clean_name, map_preview, preview_tags,
                                    with_tags)

PAGE = "<html><head><title>Site</title></head><body>spa</body></html>"


def test_a_position_is_described_with_its_dimension():
    title, description = map_preview({"dim": "nether", "x": "120", "z": "-340"})
    assert title == "Position X 120, Z -340 (Nether)"
    assert "Carte Age of Steam".lower() in description.lower()


def test_a_named_position_shows_its_name():
    title, description = map_preview({"x": "5", "z": "6", "nom": "Ma base"})
    assert title == "Ma base · Carte Age of Steam"
    assert description == "Position partagée : X 5, Z 6 (Overworld)"


def test_invalid_coordinates_give_the_plain_map():
    for params in (
        {"x": "1.5", "z": "2"},
        {"x": "abc", "z": "2"},
        {"x": "99999999999", "z": "2"},
        {"z": "2"},
    ):
        title, _ = map_preview(params)
        assert title == "Carte Age of Steam", params


def test_names_are_one_short_line_of_text():
    assert clean_name("  a\n\tb\x00c  ") == "a b c"
    assert len(clean_name("x" * 200)) == 60
    assert clean_name(None) == ""


def test_tags_are_escaped():
    tags = preview_tags("/actual", {"x": "1", "z": "2", "nom": '"><script>x</script>'})
    assert "<script>" not in tags
    assert "&quot;&gt;&lt;script&gt;" in tags


def test_only_the_map_has_a_preview():
    assert preview_tags("/factions", {"x": "1", "z": "2"}) == ""
    assert preview_tags("/actual/", {"x": "1", "z": "2"}) != ""
    assert with_tags(PAGE, "") == PAGE
    assert with_tags(PAGE, "<meta />").endswith(
        "<meta /></head><body>spa</body></html>"
    )
