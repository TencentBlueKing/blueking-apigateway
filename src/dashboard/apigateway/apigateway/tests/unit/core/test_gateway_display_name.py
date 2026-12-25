import pytest
from django.core.exceptions import ValidationError

from apigateway.core.gateway_name import normalize_display_name, normalize_display_name_en


@pytest.mark.parametrize("value", [None, "", "  "])
def test_creation_defaults(value):
    assert normalize_display_name(value, name="gateway-name") == "gateway-name"
    assert normalize_display_name_en(value) is None


@pytest.mark.parametrize("value", ["中文", "Name_1", "1Name", "Name!", "Name\nOther"])
def test_english_characters(value):
    with pytest.raises(ValidationError) as exc:
        normalize_display_name_en(value)
    assert exc.value.code == "invalid"


def test_blank_display_name_uses_name():
    assert normalize_display_name(" ", name="gateway-name") == "gateway-name"


def test_display_names_are_trimmed():
    assert normalize_display_name(" ", name="\t gateway-name \u3000") == "gateway-name"
    assert normalize_display_name("\t New  Name \u3000", name="gateway-name") == "New  Name"
    assert normalize_display_name_en(" English ") == "English"
