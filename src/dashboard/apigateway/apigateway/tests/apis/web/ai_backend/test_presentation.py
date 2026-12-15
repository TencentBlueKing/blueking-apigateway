import logging

import pytest
from rest_framework.exceptions import ValidationError

from apigateway.apis.web.ai_backend import serialize_ai_backend_config_for_web
from apigateway.core.constants import BackendKindEnum
from apigateway.core.models import Backend, BackendConfig


def test_serialize_ai_backend_config_for_web():
    backend_config = BackendConfig(id=42, backend=Backend(kind=BackendKindEnum.AI.value))
    backend_config.config = {
        "timeout": 300,
        "instances": [
            {
                "name": "primary",
                "provider": "openai",
                "auth": {"header": {"Authorization": "Bearer secret"}},
            }
        ],
    }

    result = serialize_ai_backend_config_for_web(backend_config)
    assert result["timeout"] == 300
    assert result["instances"] == [
        {
            "name": "primary",
            "priority": 10,
            "provider": "openai",
            "endpoint": "https://api.openai.com/v1/chat/completions",
            "model_endpoint": "https://api.openai.com/v1/models",
            "api_key": "se****et",
            "auth_header": None,
            "model": None,
            "model_options": {},
        }
    ]


@pytest.mark.parametrize(
    "config",
    [
        {"instances": []},
        {
            "instances": [
                {
                    "name": "primary",
                    "provider": "openai-compatible",
                    "auth": {"header": {"X-Api-Key": "secret", "X-Tenant": "tenant"}},
                    "override": {"endpoint": "https://llm.example.com/v1/chat/completions"},
                }
            ]
        },
    ],
)
def test_serialize_ai_backend_config_for_web_maps_expected_errors(config, caplog):
    backend_config = BackendConfig(id=42, backend=Backend(kind=BackendKindEnum.AI.value))
    backend_config.config = config

    with caplog.at_level(logging.ERROR), pytest.raises(ValidationError) as exc_info:
        serialize_ai_backend_config_for_web(backend_config, error_field="configs")

    detail = exc_info.value.detail
    assert isinstance(detail, dict)
    assert "configs" in detail
    assert str(detail.get("configs")) == "已有模型服务配置无法通过 Web 接口编辑。"
    assert "backend_config_id=42" in caplog.text
