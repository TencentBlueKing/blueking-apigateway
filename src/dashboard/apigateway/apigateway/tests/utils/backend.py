import pytest


@pytest.fixture
def ai_backend_config():
    return {
        "timeout": 300,
        "instances": [
            {
                "name": "primary",
                "provider": "openai",
                "weight": 0,
                "auth": {"header": {"Authorization": "Bearer secret"}},
                "options": {},
            }
        ],
    }
