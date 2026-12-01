from typing import TYPE_CHECKING

from apigateway.apis.validation import as_drf_validation_error
from apigateway.biz.stage import StageBackendConfigError, StageSyncHandler
from apigateway.core.constants import BackendKindEnum

if TYPE_CHECKING:
    from apigateway.core.models import Stage


def upsert_stage_backend_configs(stage: Stage, data: dict, username: str) -> None:
    for field, kind in (("backends", BackendKindEnum.STANDARD.value), ("ai_backends", BackendKindEnum.AI.value)):
        with as_drf_validation_error(StageBackendConfigError, field):
            StageSyncHandler.upsert_backend_configs(
                stage=stage,
                backend_items=data.get(field, []),
                kind=kind,
                username=username,
            )
