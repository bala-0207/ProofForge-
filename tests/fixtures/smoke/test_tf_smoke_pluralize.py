def test_r1_singular():
    from click.utils import pluralize

    assert pluralize(1, "file") == "1 file"


def test_r1_plural():
    from click.utils import pluralize

    assert pluralize(0, "file") == "0 files"
    assert pluralize(3, "file") == "3 files"
