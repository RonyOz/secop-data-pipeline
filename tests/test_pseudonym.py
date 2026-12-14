import pytest

from secop.pseudonym import make_pseudonymizer

KEY = "k" * 32


def test_is_stable_and_depends_on_the_key():
    first = make_pseudonymizer(KEY)("1000000001")
    assert first == make_pseudonymizer(KEY)("1000000001")
    assert first != make_pseudonymizer("z" * 32)("1000000001")
    assert first != make_pseudonymizer(KEY)("1000000002")


@pytest.mark.parametrize("key", [None, "", "corta"])
def test_rejects_missing_or_weak_key(key):
    with pytest.raises(ValueError, match="SECOP_HMAC_KEY"):
        make_pseudonymizer(key)
