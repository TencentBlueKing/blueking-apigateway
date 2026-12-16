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
import pytest
from opentelemetry.sdk.trace.sampling import Sampler

from apigateway.tracing.otel import setup_trace_config

pytestmark = pytest.mark.no_meta_schema


@pytest.mark.parametrize("sampler_name", ["traceidratio", "parentbased_traceidratio"])
def test_ratio_sampler_is_instantiated(mocker, monkeypatch, settings, sampler_name):
    settings.IS_LOCAL = False
    settings.OTEL_TYPE = "grpc"
    settings.OTEL_SAMPLER = sampler_name
    monkeypatch.setenv("OTEL_TRACES_SAMPLER_ARG", "0.25")
    set_provider = mocker.patch("apigateway.tracing.otel.trace.set_tracer_provider")
    mocker.patch(
        "apigateway.tracing.otel.trace.get_tracer_provider",
        side_effect=lambda: set_provider.call_args.kwargs["tracer_provider"],
    )
    mocker.patch("apigateway.tracing.otel.GrpcSpanExporter")
    mocker.patch("apigateway.tracing.otel.BatchSpanProcessor")

    setup_trace_config()

    provider = set_provider.call_args.kwargs["tracer_provider"]
    try:
        assert isinstance(provider.sampler, Sampler)
        assert "0.25" in provider.sampler.get_description()
    finally:
        provider.shutdown()
