from chunking import split_long, split_sections


def test_sections_follow_the_headings():
    text = "# Title\n\nIntro line\n\n## Pets\n\nDogs are welcome.\n\n## Parking\n\nBikes only."
    assert split_sections(text) == [
        ("Introduction", "Intro line"),
        ("Pets", "Dogs are welcome."),
        ("Parking", "Bikes only."),
    ]


def test_long_text_is_cut_into_small_pieces():
    pieces = split_long("\n".join(["word " * 50] * 30))
    assert len(pieces) > 1
    assert all(len(piece) <= 1000 for piece in pieces)
