from app.workers.jobs import normalize_feature, normalize_title_artist


def test_normalize_feature_clamps_values() -> None:
    assert normalize_feature(-0.5) == 0.0
    assert normalize_feature(0.42) == 0.42
    assert normalize_feature(1.5) == 1.0


def test_normalize_title_and_artist() -> None:
    title, artist = normalize_title_artist("  Song   Title  ", " The   Artist ")

    assert title == "song title"
    assert artist == "the artist"
