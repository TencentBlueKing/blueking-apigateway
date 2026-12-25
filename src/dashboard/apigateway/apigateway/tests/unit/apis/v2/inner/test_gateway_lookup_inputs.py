import pytest

from apigateway.apis.v2.inner import serializers as inner_serializers


@pytest.mark.parametrize("data", [{}, {"gateway_names": ""}, {"gateway_names": ", ,"}])
def test_gateway_lookup_input_rejects_missing_or_empty_names(data):
    slz = inner_serializers.GatewayLookupInputSLZ(data=data)
    assert slz.is_valid() is False


@pytest.mark.parametrize("data", [{}, {"names": ""}, {"names": ", ,"}])
def test_released_resource_lookup_input_rejects_missing_or_empty_names(data):
    slz = inner_serializers.GatewayReleasedResourceLookupInputSLZ(data=data)
    assert slz.is_valid() is False


def test_lookup_inputs_normalize_names_and_fields():
    gateway_slz = inner_serializers.GatewayLookupInputSLZ(
        data={"gateway_names": " gateway-b,gateway-a,gateway-b ", "fields": "id,name,id"}
    )
    resource_slz = inner_serializers.GatewayReleasedResourceLookupInputSLZ(
        data={"names": " resource-b,resource-a,resource-b ", "fields": ""}
    )

    gateway_slz.is_valid(raise_exception=True)
    resource_slz.is_valid(raise_exception=True)

    assert gateway_slz.validated_data == {
        "gateway_names": ["gateway-b", "gateway-a"],
        "fields": {"id", "name"},
    }
    assert resource_slz.validated_data == {
        "names": ["resource-b", "resource-a"],
        "fields": None,
    }


@pytest.mark.parametrize(
    ("serializer_class", "data"),
    [
        (inner_serializers.GatewayLookupInputSLZ, {"gateway_names": "g1", "fields": "unknown"}),
        (inner_serializers.GatewayReleasedResourceLookupInputSLZ, {"names": "r1", "fields": "unknown"}),
    ],
)
def test_lookup_inputs_reject_invalid_values(serializer_class, data):
    assert serializer_class(data=data).is_valid() is False


@pytest.mark.parametrize(
    ("serializer_class", "field_name", "required_data"),
    [
        (inner_serializers.GatewayLookupInputSLZ, "gateway_names", {}),
        (inner_serializers.GatewayReleasedResourceLookupInputSLZ, "names", {}),
    ],
)
def test_lookup_inputs_limit_names_to_50(serializer_class, field_name, required_data):
    accepted = serializer_class(data={**required_data, field_name: ",".join(f"name-{i}" for i in range(50))})
    rejected = serializer_class(data={**required_data, field_name: ",".join(f"name-{i}" for i in range(51))})

    assert accepted.is_valid() is True
    assert rejected.is_valid() is False
