#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#

import logging
import os

from django.conf import settings
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter as GrpcSpanExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter as HttpSpanExporter
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import _KNOWN_SAMPLERS, Sampler

from .constants import OTELTypeEnum
from .instrumentor import BKAppInstrumentor

logger = logging.getLogger(__name__)


def _configured_sampler() -> Sampler:
    sampler = _KNOWN_SAMPLERS[settings.OTEL_SAMPLER]
    if isinstance(sampler, Sampler):
        return sampler

    # OpenTelemetry stores the ratio-based samplers as factories.
    try:
        ratio = float(os.getenv("OTEL_TRACES_SAMPLER_ARG", "1.0"))
    except ValueError:
        logger.warning("Invalid OTEL_TRACES_SAMPLER_ARG, using 1.0")
        ratio = 1.0
    return sampler(ratio)


def setup_trace_config():
    if settings.IS_LOCAL:
        provider = TracerProvider(resource=Resource.create({SERVICE_NAME: settings.OTEL_SERVICE_NAME}))
    else:
        provider = TracerProvider(
            resource=Resource.create(
                {
                    "service.name": settings.OTEL_SERVICE_NAME,
                    "bk.data.token": settings.OTEL_DATA_TOKEN,
                },
            ),
            sampler=_configured_sampler(),
        )
    trace.set_tracer_provider(tracer_provider=provider)

    # OpenTelemetry only accepts the first provider registration.
    active_provider = trace.get_tracer_provider()
    if active_provider is not provider:
        provider.shutdown()
    if not isinstance(active_provider, TracerProvider):
        logger.warning("The active OpenTelemetry provider does not support SDK span processors")
        return

    if settings.IS_LOCAL:
        # Local environment uses jaeger as trace service.
        exporter = GrpcSpanExporter(endpoint="localhost:4317", insecure=True)
    elif OTELTypeEnum.GRPC.value == settings.OTEL_TYPE:  # noqa: SIM300
        exporter = GrpcSpanExporter(endpoint=settings.OTEL_GRPC_HOST, insecure=True)
    elif OTELTypeEnum.HTTP.value == settings.OTEL_TYPE:  # noqa: SIM300
        exporter = HttpSpanExporter(endpoint=settings.OTEL_HTTP_URL, timeout=settings.OTEL_HTTP_TIMEOUT)
    else:
        raise ValueError(f"Unknown settings OTEL_TYPE: {settings.OTEL_TYPE}")

    active_provider.add_span_processor(BatchSpanProcessor(exporter))


def setup_by_settings():
    if getattr(settings, "ENABLE_OTEL_TRACE", False):
        setup_trace_config()
        BKAppInstrumentor().instrument()
