"""Link previews of the map: what Discord shows for a shared position."""

from app.core.share_preview import (Preview, clean_name, map_preview,
                                    preview_tags, with_tags)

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
    title, description = map_preview(
        {"x": "1", "z": "2", "nom": '"><script>x</script>'}
    )
    tags = preview_tags(Preview(title, description, url="/actual"), "https://a.b")
    assert "<script>" not in tags
    assert "&quot;&gt;&lt;script&gt;" in tags


def test_tags_carry_the_url_image_and_colour():
    tags = preview_tags(
        Preview("T", "D", url="/line/A", image="/i.png", color="#ff8800"),
        "https://a.b",
    )
    assert '<meta property="og:url" content="https://a.b/line/A" />' in tags
    assert '<meta property="og:image" content="https://a.b/i.png" />' in tags
    assert '<meta name="twitter:card" content="summary" />' in tags
    assert '<meta name="theme-color" content="#ff8800" />' in tags
    # A colour that is not one falls back to the site's
    tags = preview_tags(Preview("T", "D", color='red" onload="x'), "https://a.b")
    assert '<meta name="theme-color" content="#5cff80" />' in tags


def test_tags_go_at_the_end_of_the_head():
    assert with_tags(PAGE, "") == PAGE
    assert with_tags(PAGE, "<meta />").endswith(
        "<meta /></head><body>spa</body></html>"
    )
