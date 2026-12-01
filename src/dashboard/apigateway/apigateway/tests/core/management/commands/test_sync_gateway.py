import pytest
from django.core.management import CommandError, call_command

from apigateway.core.models import Gateway


def test_sync_gateway_reports_invalid_name():
    name = "bkai-normal"
    with pytest.raises(CommandError, match="前缀【bkai-】仅供 AI 网关使用。"):
        call_command("sync_gateway", name=name)

    assert not Gateway.objects.filter(name=name).exists()
