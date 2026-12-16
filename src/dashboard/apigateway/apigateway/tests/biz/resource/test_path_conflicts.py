# -*- coding: utf-8 -*-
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

from apigateway.biz.resource import find_resource_path_conflicts, path_conflicts
from apigateway.tests.utils.testing import require_value

pytestmark = pytest.mark.no_meta_schema


@pytest.mark.parametrize("count", [199, 200, 201])
@pytest.mark.parametrize("literal", [False, True])
def test_conflict_group_limit(count, literal):
    resources = [
        {"id": index * 2 + side, "method": "GET", "path": f"/x/{index}/{{parent}}/" + suffix}
        for index in range(count)
        for side, suffix in enumerate(["batch" if literal else "{left}", "{right}"])
    ]
    groups, truncated = find_resource_path_conflicts(resources)
    assert len(groups) == min(count, 200)
    assert truncated is (count > 200)


@pytest.mark.parametrize("single", [False, True])
def test_dense_resources_form_one_group(single):
    resources = [{"id": index, "method": "GET", "path": f"/x/{{p{index}}}"} for index in range(2000)]
    candidate = resources.pop() if single else None
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert truncated is False
    assert len(groups) == 1
    assert groups[0]["method"] == "GET"
    assert len(groups[0]["resources"]) == 50
    assert groups[0]["resources_truncated"] is True
    if single:
        assert any(item["id"] == require_value(candidate)["id"] for item in groups[0]["resources"])


@pytest.mark.parametrize("single", [False, True])
@pytest.mark.parametrize("literal", [False, True])
def test_any_expands_without_mixing_concrete_methods(single, literal):
    resources = [
        {"id": 1, "method": "GET", "path": "/x/{parent}/batch" if literal else "/x/{parent}/{get}"},
        {"id": 2, "method": "POST", "path": "/x/{parent}/batch" if literal else "/x/{parent}/{post}"},
    ]
    candidate = {"id": 3, "method": "ANY", "path": "/x/{parent}/{any}"}
    if not single:
        resources.append(candidate)
        candidate = None
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert truncated is False
    assert {group["method"]: {item["id"] for item in group["resources"]} for group in groups} == {
        "GET": {1, 3},
        "POST": {2, 3},
    }
    assert all(item["method"] == "ANY" for group in groups for item in group["resources"] if item["id"] == 3)


@pytest.mark.parametrize("single", [False, True])
def test_any_against_any_has_one_group(single):
    resources = [{"id": 1, "method": "ANY", "path": "/x/{first}"}]
    candidate = {"id": 2, "method": "ANY", "path": "/x/{second}"}
    if not single:
        resources.append(candidate)
        candidate = None
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert truncated is False
    assert len(groups) == 1
    assert groups[0]["method"] == "ANY"
    assert all(len(group["resources"]) == 2 for group in groups)


def test_literal_candidate_only_returns_overlapping_resources():
    resources = [
        {"id": 1, "method": "GET", "path": "/x/{parent}/batch"},
        {"id": 2, "method": "GET", "path": "/x/{parent}/other"},
        {"id": 3, "method": "GET", "path": "/x/{parent}/{id}"},
    ]
    candidate = {"id": 4, "method": "GET", "path": "/x/{parent}/batch"}
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert truncated is False
    assert {group["type"]: {item["id"] for item in group["resources"]} for group in groups} == {
        "normalized_path": {1, 4},
        "literal_parameter": {3, 4},
    }


def test_different_methods_do_not_conflict():
    resources = [{"id": index, "method": "POST", "path": f"/x/{{p{index}}}"} for index in range(201)]
    candidate = {"method": "GET", "path": "/x/{candidate}"}
    assert find_resource_path_conflicts(resources, candidate) == ([], False)


@pytest.mark.parametrize(
    "normalized_count,literal_count,expected_normalized,expected_literal,truncated",
    [(201, 1, 199, 1, True), (1, 201, 1, 199, True), (101, 101, 100, 100, True), (100, 100, 100, 100, False)],
)
def test_group_limit_preserves_both_overlap_types(
    normalized_count, literal_count, expected_normalized, expected_literal, truncated
):
    resources = [
        {"method": "GET", "path": f"/normalized/{index}/" + suffix}
        for index in range(normalized_count)
        for suffix in ["{left}", "{right}"]
    ] + [
        {"method": "GET", "path": f"/literal/{index}/{{parent}}/" + suffix}
        for index in range(literal_count)
        for suffix in ["batch", "{id}"]
    ]
    groups, actual_truncated = find_resource_path_conflicts(resources)
    assert len(groups) == 200
    assert actual_truncated is truncated
    assert sum(group["type"] == "normalized_path" for group in groups) == expected_normalized
    assert sum(group["type"] == "literal_parameter" for group in groups) == expected_literal


@pytest.mark.parametrize("single", [False, True])
@pytest.mark.parametrize(
    "left,right,expected_path",
    [
        ("/", "///", "/"),
        ("/{env.region}/x/{id}", "/{env.region}/x/{name}", "/{env.region}/x/{}"),
        ("/{env.region}/x/{id}", "/{env.other}/x/{name}", None),
        ("/x/{env.name}", "/x/{parent}/{id}", None),
        ("/x/{env.name}", "/x/{parent}/batch", None),
        ("/x/batch/list", "/x/{id}/list", None),
    ],
)
def test_supported_rules_preserve_environment_references(single, left, right, expected_path):
    resources = [{"id": 1, "method": "GET", "path": left}]
    candidate = {"id": 2, "method": "GET", "path": right}
    if not single:
        resources.append(candidate)
        candidate = None
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert truncated is False
    if expected_path is None:
        assert groups == []
    else:
        assert len(groups) == 1
        assert {resource["normalized_path"] for resource in groups[0]["resources"]} == {expected_path}


@pytest.mark.parametrize("single", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "left,right,overlap",
    [
        ("/a/{id}/fixed/detail", "/a/{id}/{kind}/detail", True),
        ("/a/{id}/fixed/{x}", "/a/{id}/{y}/fixed", True),
        ("/a/{x}/fixed", "/a/fixed/{y}", True),
        ("/a/fixed", "/a/{id}", False),
        ("/a/fixed/detail", "/a/{id}/detail", False),
        ("/a/{id}/fixed/detail", "/a/{id}/{kind}/other", False),
        ("/a/{id}/fixed", "/a/{id}/fixed/{tail}", False),
        ("/a/{id}/", "/a//{other}", False),
    ],
)
def test_parameter_overlap_at_any_segment(single, reverse, left, right, overlap):
    paths = [right, left] if reverse else [left, right]
    resources = [{"id": index, "method": "GET", "path": path} for index, path in enumerate(paths)]
    candidate = resources.pop() if single else None
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert truncated is False
    assert bool(groups) is overlap
    if overlap:
        assert len(groups) == 1
        assert groups[0]["type"] == "literal_parameter"
        assert {item["id"] for item in groups[0]["resources"]} == {0, 1}


@pytest.mark.parametrize("single", [False, True])
@pytest.mark.parametrize("count", [49, 50, 51])
def test_group_resource_limit_boundary(single, count):
    resources = [{"id": index, "method": "GET", "path": f"/x/{{p{index}}}"} for index in range(count)]
    candidate = resources.pop() if single else None
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert truncated is False
    assert len(groups[0]["resources"]) == min(count, 50)
    assert groups[0]["resources_truncated"] is (count > 50)


@pytest.mark.parametrize("single", [False, True])
def test_overlap_limit_preserves_anchor_and_a_different_pattern(single):
    resources = [{"id": index, "method": "GET", "path": f"/x/{{p{index}}}/{{tail}}"} for index in range(100)]
    resources += [{"id": 100 + index, "method": "GET", "path": f"/x/{{parent}}/v{index}"} for index in range(100)]
    candidate = {"id": None, "method": "GET", "path": "/x/{candidate}/{tail}"} if single else None
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert truncated is False
    overlap = next(group for group in groups if group["type"] == "literal_parameter")
    assert len(overlap["resources"]) == 50
    assert overlap["resources_truncated"] is True
    assert len({item["normalized_path"] for item in overlap["resources"]}) >= 2
    if single:
        assert overlap["resources"][0]["id"] is None


def test_cross_overlap_work_stops_after_result_limits(monkeypatch):
    resources = [{"method": "GET", "path": f"/{{p}}/x{index}"} for index in range(400)]
    resources += [{"method": "GET", "path": f"/y{index}/{{p}}"} for index in range(400)]
    original = path_conflicts._overlapping_paths
    visits = 0

    def counted(*args):
        nonlocal visits
        for path in original(*args):
            visits += 1
            assert visits <= 201 * 51, "enumerated overlaps beyond the response limits"
            yield path

    monkeypatch.setattr(path_conflicts, "_overlapping_paths", counted)
    groups, truncated = find_resource_path_conflicts(resources)
    assert truncated is True
    assert len(groups) == 200
    assert all(len(group["resources"]) == 50 and group["resources_truncated"] for group in groups)


@pytest.mark.parametrize("single", [False, True])
@pytest.mark.parametrize("literal", [False, True])
@pytest.mark.parametrize("count", [2, 60])
def test_any_groups_deduplicate_even_when_resources_truncated(single, literal, count):
    resources = [{"id": index, "method": "ANY", "path": f"/a/{{p{index}}}/fixed"} for index in range(count - 1)]
    candidate = {"id": count, "method": "ANY", "path": "/a/{id}/{tail}" if literal else "/a/{id}/fixed"}
    if not single:
        resources.append(candidate)
        candidate = None
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    overlaps = [group for group in groups if group["type"] == ("literal_parameter" if literal else "normalized_path")]
    assert len(overlaps) == 1
    assert overlaps[0]["method"] == "ANY"
    assert overlaps[0]["resources_truncated"] is (count > 50)
    assert truncated is False


@pytest.mark.parametrize("literal", [False, True])
def test_any_deduplication_precedes_group_limit(literal):
    resources = [
        {"method": "ANY", "path": f"/a/{index}/{{parent}}/" + suffix}
        for index in range(200)
        for suffix in ["fixed" if literal else "{left}", "{right}"]
    ]
    groups, truncated = find_resource_path_conflicts(resources)
    assert len(groups) == 200
    assert truncated is False
    assert all(group["method"] == "ANY" for group in groups)
    resources += [{"method": "ANY", "path": "/extra/{a}"}, {"method": "ANY", "path": "/extra/{b}"}]
    groups, truncated = find_resource_path_conflicts(resources)
    assert len(groups) == 200
    assert truncated is True


@pytest.mark.parametrize("literal", [False, True])
def test_truncated_any_prefix_does_not_hide_concrete_resources(literal):
    # 前 50 条都是相同的 ANY，但每个方法还有一个不同的具体资源，不能误合并。
    resources = [{"id": i, "method": "ANY", "path": f"/a/{{p{i}}}/fixed"} for i in range(60)]
    methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
    resources += [{"id": 100 + i, "method": method, "path": "/a/{id}/fixed"} for i, method in enumerate(methods)]
    candidate = {"method": "ANY", "path": "/a/{id}/{tail}" if literal else "/a/{id}/fixed"}
    groups, truncated = find_resource_path_conflicts(resources, candidate)
    assert len(groups) == 7
    assert {group["method"] for group in groups} == set(methods)
    assert all(group["resources_truncated"] for group in groups)
    assert truncated is False
