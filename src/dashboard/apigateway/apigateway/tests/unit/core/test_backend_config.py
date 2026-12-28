import pytest
from django.db.models import Field

from apigateway.core.backend_config import AIBackendConfig, AIBackendInstance, StandardBackendConfig
from apigateway.core.models import BackendConfig


def test_backend_config_model_uses_private_database_field():
    assert isinstance(BackendConfig.config, property)
    field = BackendConfig._meta.get_field("_config")
    assert isinstance(field, Field)
    assert field.column == "config"


def test_ai_backend_config_rejects_empty_required_header(ai_backend_config):
    ai_backend_config["instances"][0]["auth"]["header"] = {}

    with pytest.raises(ValueError, match="Authorization header is required"):
        AIBackendConfig.model_validate(ai_backend_config)


def test_model_rejects_case_insensitive_duplicate_headers(ai_backend_config):
    ai_backend_config["instances"][0]["auth"]["header"]["authorization"] = "duplicate"

    with pytest.raises(ValueError, match="duplicate header"):
        AIBackendConfig.model_validate(ai_backend_config)


@pytest.mark.parametrize("header", ["Host", "content-length", "TRANSFER-ENCODING", "Connection"])
def test_ai_backend_config_rejects_forbidden_headers(ai_backend_config, header):
    ai_backend_config["instances"][0]["auth"]["header"][header] = "value"

    with pytest.raises(ValueError, match=f"header is forbidden: {header}"):
        AIBackendConfig.model_validate(ai_backend_config)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("instances", 0, "model_endpoint"), "https://{{env.host}}/models"),
        (("instances", 0, "name"), "{env.instance_name}"),
        (("instances", 0, "auth", "header", "Authorization"), "Bearer {{env.token}}"),
        (("instances", 0, "options", "model"), "{env.model}"),
        (("instances", 0, "options", "metadata"), {"region": "{{env.region}}"}),
    ],
)
@pytest.mark.parametrize("model_type", [AIBackendConfig, AIBackendInstance])
def test_ai_backend_config_rejects_environment_variables(ai_backend_config, path, value, model_type):
    target = ai_backend_config
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value

    data = ai_backend_config if model_type is AIBackendConfig else ai_backend_config["instances"][0]
    with pytest.raises(ValueError, match="must not contain environment variables"):
        model_type.model_validate(data)


@pytest.mark.parametrize("model_type", [AIBackendConfig, AIBackendInstance])
def test_ai_backend_config_rejects_environment_variables_in_header_names(ai_backend_config, model_type):
    ai_backend_config["instances"][0]["auth"]["header"]["{{env.header_name}}"] = "value"

    data = ai_backend_config if model_type is AIBackendConfig else ai_backend_config["instances"][0]
    with pytest.raises(ValueError, match="must not contain environment variables"):
        model_type.model_validate(data)


@pytest.mark.parametrize("patch", [{"instances": []}, {"unknown": True}, {"timeout": 0}])
def test_ai_backend_config_rejects_invalid_top_level(ai_backend_config, patch):
    with pytest.raises(ValueError):
        AIBackendConfig.model_validate(ai_backend_config | patch)


def test_ai_backend_config_preserves_additional_json_options(ai_backend_config):
    ai_backend_config["instances"][0]["options"].update(
        {"temperature": 0.7, "stream": True, "metadata": {"tags": ["production", None]}}
    )

    config = AIBackendConfig.model_validate(ai_backend_config)

    assert config.to_config() == ai_backend_config


def test_ai_backend_config_accepts_multiple_instances_and_multi_fields(ai_backend_config):
    secondary = {
        "name": "fallback",
        "provider": "openai-compatible",
        "auth": {"header": {"X-Api-Key": "secret"}},
        "override": {"endpoint": "https://llm.example.com/v1/chat/completions"},
        "model_endpoint": "https://catalog.example.com/v1/models",
    }
    value = {
        **ai_backend_config,
        "instances": [ai_backend_config["instances"][0], secondary],
        "balancer": {"algorithm": "roundrobin"},
        "fallback_strategy": ["http_429", "http_5xx"],
    }

    stored = AIBackendConfig.model_validate(value).to_config()

    assert stored["instances"][1]["weight"] == 0
    assert stored["balancer"] == {"algorithm": "roundrobin"}
    assert stored["fallback_strategy"] == ["http_429", "http_5xx"]


def test_ai_backend_config_validates_every_instance(ai_backend_config):
    invalid = dict(ai_backend_config["instances"][0])
    invalid["name"] = ""

    with pytest.raises(ValueError, match="name"):
        AIBackendConfig.model_validate(
            {**ai_backend_config, "instances": [ai_backend_config["instances"][0], invalid]}
        )


@pytest.mark.parametrize("field", ["balancer", "fallback_strategy"])
def test_ai_backend_config_rejects_multi_only_fields_for_single_instance(ai_backend_config, field):
    value = {**ai_backend_config, field: {"algorithm": "roundrobin"}}
    if field == "fallback_strategy":
        value[field] = ["http_5xx"]

    with pytest.raises(ValueError, match="require multiple instances"):
        AIBackendConfig.model_validate(value)


@pytest.mark.parametrize("timeout", [0, 301])
def test_ai_backend_config_rejects_timeout_outside_seconds_range(ai_backend_config, timeout):
    with pytest.raises(ValueError, match="timeout"):
        AIBackendConfig.model_validate({**ai_backend_config, "timeout": timeout})


def test_ai_backend_config_defaults_optional_instance_fields(ai_backend_config):
    ai_backend_config.pop("timeout")
    instance = ai_backend_config["instances"][0]
    instance.pop("weight")
    instance.pop("options")

    stored = AIBackendConfig.model_validate(ai_backend_config).to_config()

    assert stored["timeout"] == 300
    assert stored["instances"][0]["weight"] == 0
    assert "options" not in stored["instances"][0]


def test_backend_config_optional_fields_reject_explicit_null(ai_backend_config):
    ai_backend_config["instances"][0]["auth"] = None
    standard_backend_config = {
        "type": "node",
        "timeout": 30,
        "loadbalance": "roundrobin",
        "hosts": [{"scheme": "http", "host": "example.com", "weight": None}],
    }

    with pytest.raises(ValueError):
        AIBackendConfig.model_validate(ai_backend_config)
    with pytest.raises(ValueError):
        StandardBackendConfig.model_validate(standard_backend_config)


@pytest.mark.parametrize(
    ("auth", "expected"),
    [
        (None, None),
        ({}, {}),
        ({"header": {}}, {"header": {}}),
    ],
)
def test_ai_backend_config_preserves_empty_auth_shape(ai_backend_config, auth, expected):
    instance = ai_backend_config["instances"][0]
    instance["provider"] = "openai-compatible"
    instance["override"] = {"endpoint": "https://example.com/v1"}
    instance["model_endpoint"] = "https://example.com/models"
    if auth is None:
        instance.pop("auth")
    else:
        instance["auth"] = auth

    stored = AIBackendConfig.model_validate(ai_backend_config).to_config()

    assert stored["instances"][0].get("auth") == expected


@pytest.mark.parametrize(
    ("provider", "override", "error"),
    [
        ("openai", {"endpoint": "https://example.com/v1"}, "override is not allowed"),
        ("openai-compatible", None, "override.endpoint is required"),
    ],
)
def test_ai_backend_config_validates_provider_contract(ai_backend_config, provider, override, error):
    instance = ai_backend_config["instances"][0]
    instance["provider"] = provider
    if override is None:
        instance.pop("override", None)
    else:
        instance["override"] = override

    with pytest.raises(ValueError, match=error):
        AIBackendConfig.model_validate(ai_backend_config)


def test_standard_config_is_validated_without_secret_processing():
    config = {
        "type": "node",
        "timeout": 30,
        "loadbalance": "roundrobin",
        "hosts": [{"scheme": "http", "host": "example.com"}],
    }

    model = StandardBackendConfig.model_validate(config)
    assert model.to_config() == config


@pytest.mark.parametrize(
    ("endpoint", "error"),
    [
        ("ftp://example.com/v1", "scheme must be http or https"),
        ("https://", "hostname is required"),
        ("https://user:pass@example.com/v1", "userinfo is not allowed"),
        ("https://127.0.0.1/v1", "host is forbidden"),
    ],
)
def test_ai_backend_config_validates_override_endpoint(ai_backend_config, endpoint, error):
    instance = ai_backend_config["instances"][0]
    instance["provider"] = "openai-compatible"
    instance["override"] = {"endpoint": endpoint}
    instance["model_endpoint"] = "https://example.com/models"

    with pytest.raises(ValueError, match=error):
        AIBackendConfig.model_validate(ai_backend_config)


def test_ai_backend_config_checks_normalized_port(ai_backend_config, settings):
    settings.FORBIDDEN_HOSTS = ["example.com:8443"]
    instance = ai_backend_config["instances"][0]
    instance["provider"] = "openai-compatible"
    instance["override"] = {"endpoint": "https://example.com:08443/v1"}
    instance["model_endpoint"] = "https://example.com/models"

    with pytest.raises(ValueError, match="port is forbidden"):
        AIBackendConfig.model_validate(ai_backend_config)


@pytest.mark.parametrize("host", ["example.com", "[fd00::1]"])
def test_ai_backend_config_rejects_forbidden_override_endpoint_port(ai_backend_config, settings, host):
    settings.FORBIDDEN_PORTS = [22]
    instance = ai_backend_config["instances"][0]
    instance["provider"] = "openai-compatible"
    instance["override"] = {"endpoint": f"https://{host}:22/v1"}
    instance["model_endpoint"] = "https://example.com/models"

    with pytest.raises(ValueError, match="port is forbidden"):
        AIBackendConfig.model_validate(ai_backend_config)


def test_ai_backend_config_accepts_legacy_openai_compatible_without_model_endpoint(ai_backend_config):
    instance = ai_backend_config["instances"][0]
    instance["provider"] = "openai-compatible"
    instance["override"] = {"endpoint": "https://example.com/v1"}

    stored = AIBackendConfig.model_validate(ai_backend_config).to_config()

    assert "model_endpoint" not in stored["instances"][0]


def test_ai_backend_config_rejects_forbidden_model_endpoint_port(ai_backend_config, settings):
    settings.FORBIDDEN_PORTS = [22]
    instance = ai_backend_config["instances"][0]
    instance["provider"] = "openai-compatible"
    instance["override"] = {"endpoint": "https://example.com/v1"}
    instance["model_endpoint"] = "https://example.com:22/models"

    with pytest.raises(ValueError, match="port is forbidden"):
        AIBackendConfig.model_validate(ai_backend_config)


def test_ai_backend_config_rejects_environment_variables_in_global_routing(ai_backend_config):
    ai_backend_config["balancer"] = {"algorithm": "chash", "hash_on": "vars", "key": "{env.hash_key}"}
    with pytest.raises(ValueError, match="must not contain environment variables"):
        AIBackendConfig.model_validate(ai_backend_config)
