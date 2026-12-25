import json

import pytest
from django.db import connection
from django_dynamic_fixture import G

from apigateway.core.constants import BackendKindEnum
from apigateway.core.models import Backend, BackendConfig
from apigateway.tests.utils.testing import require_value


@pytest.fixture
def ai_backend(fake_stage):
    return G(Backend, gateway=fake_stage.gateway, kind=BackendKindEnum.AI.value)


def test_backend_config_model_encrypts_entire_ai_config_at_storage_boundary(fake_stage, ai_backend, ai_backend_config):
    backend_config = BackendConfig.objects.create(
        gateway=fake_stage.gateway,
        backend=ai_backend,
        stage=fake_stage,
        config=ai_backend_config,
    )

    with connection.cursor() as cursor:
        cursor.execute("SELECT config FROM core_backend_config WHERE id = %s", [backend_config.pk])
        stored_config = json.loads(require_value(cursor.fetchone())[0])

    assert set(stored_config) == {"encrypted"}
    assert isinstance(stored_config["encrypted"], str)
    assert "primary" not in json.dumps(stored_config)
    assert "Bearer secret" not in json.dumps(stored_config)
    assert BackendConfig.objects.get(pk=backend_config.pk).config == ai_backend_config


def test_backend_config_model_masks_ai_config_for_display(fake_stage, ai_backend, ai_backend_config):
    ai_backend_config["instances"][0]["auth"]["header"]["X-Organization"] = "abc"
    backend_config = BackendConfig.objects.create(
        gateway=fake_stage.gateway,
        backend=ai_backend,
        stage=fake_stage,
        config=ai_backend_config,
    )

    display_config = BackendConfig.objects.get(pk=backend_config.pk).get_config_for_display()

    assert display_config["instances"][0]["auth"]["header"] == {
        "Authorization": "Be****et",
        "X-Organization": "****",
    }
    assert display_config["instances"][0]["name"] == "primary"
    assert backend_config.config == ai_backend_config


@pytest.mark.parametrize(
    ("secret", "expected"),
    [
        ("abc", "****"),
        ("abcd", "ab****cd"),
        ("abcde", "ab****de"),
        ("abcdefgh", "ab****gh"),
        ("a" * 100, f"aa****{'a' * 2}"),
    ],
)
def test_backend_config_model_masks_header_value_by_length(
    fake_stage, ai_backend, ai_backend_config, secret, expected
):
    ai_backend_config["instances"][0]["auth"]["header"] = {"Authorization": secret}
    backend_config = BackendConfig.objects.create(
        gateway=fake_stage.gateway,
        backend=ai_backend,
        stage=fake_stage,
        config=ai_backend_config,
    )

    display_config = backend_config.get_config_for_display()

    assert display_config["instances"][0]["auth"]["header"]["Authorization"] == expected


def test_backend_config_model_keeps_standard_config_plaintext(fake_stage):
    standard_config = {
        "type": "node",
        "timeout": 30,
        "loadbalance": "roundrobin",
        "hosts": [{"scheme": "http", "host": "example.com"}],
    }
    backend = G(Backend, gateway=fake_stage.gateway, kind=BackendKindEnum.STANDARD.value)
    backend_config = BackendConfig.objects.create(
        gateway=fake_stage.gateway,
        backend=backend,
        stage=fake_stage,
        config=standard_config,
    )

    with connection.cursor() as cursor:
        cursor.execute("SELECT config FROM core_backend_config WHERE id = %s", [backend_config.pk])
        stored_config = json.loads(require_value(cursor.fetchone())[0])

    assert stored_config == standard_config
    assert BackendConfig.objects.get(pk=backend_config.pk).config == standard_config
    assert BackendConfig.objects.get(pk=backend_config.pk).get_config_for_display() == standard_config


def test_backend_config_model_uses_backend_kind_for_secret_processing(fake_stage, ai_backend_config):
    backend = G(Backend, gateway=fake_stage.gateway, kind=BackendKindEnum.STANDARD.value)
    backend_config = BackendConfig.objects.create(
        gateway=fake_stage.gateway,
        backend=backend,
        stage=fake_stage,
        config=ai_backend_config,
    )

    with connection.cursor() as cursor:
        cursor.execute("SELECT config FROM core_backend_config WHERE id = %s", [backend_config.pk])
        stored_config = json.loads(require_value(cursor.fetchone())[0])

    assert stored_config == ai_backend_config
    assert BackendConfig.objects.get(pk=backend_config.pk).config == ai_backend_config


def test_backend_config_model_reads_legacy_standard_config(fake_stage):
    standard_config = {
        "type": "node",
        "timeout": 30,
        "loadbalance": "roundrobin",
        "hosts": [{"scheme": "http", "host": "legacy.example.com"}],
    }
    backend = G(Backend, gateway=fake_stage.gateway, kind=BackendKindEnum.STANDARD.value)
    backend_config = BackendConfig.objects.create(
        gateway=fake_stage.gateway,
        backend=backend,
        stage=fake_stage,
        config={},
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE core_backend_config SET config = %s WHERE id = %s",
            [json.dumps(standard_config), backend_config.pk],
        )

    assert BackendConfig.objects.get(pk=backend_config.pk).config == standard_config


def test_model_rejects_plaintext_in_private_storage(fake_stage, ai_backend, ai_backend_config):
    backend_config = BackendConfig.objects.create(
        gateway=fake_stage.gateway,
        backend=ai_backend,
        stage=fake_stage,
        config=ai_backend_config,
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE core_backend_config SET config = %s WHERE id = %s",
            [json.dumps(ai_backend_config), backend_config.pk],
        )

    with pytest.raises(ValueError, match="failed to decrypt"):
        _ = BackendConfig.objects.get(pk=backend_config.pk).config
