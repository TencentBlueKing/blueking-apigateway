# Gateway registrations and shipped content

- Match [registrations](apigw-definitions/) to [views and serializers](../apis/)
  and API docs by `operationId`. Check method, path, inputs, outputs, status,
  errors, backend, authentication and visibility. Check consumers before
  removing entries. [post_migrate](../../../bin/post_migrate) syncs resources
  with `--delete` and then creates and publishes a version.
- The operation-level `description` and `x-bk-apigateway-resource.descriptionEn`
  appear in the resource list and under the API name. Use one short phrase
  to describe the action, e.g. “回收应用访问网关 API 的权限”. Put conditions, parameter
  rules and examples in the **描述** section of `apidocs/zh/<operationId>.md` and
  the **Description** section of the corresponding English doc when present.
- Archive sync includes [Chinese](apidocs/zh/) and [English](apidocs/en/) docs.
  The consistency checker reads only Chinese. Inspect legacy routes and
  [excluded operations or backends](../../../lint/openapi/config.yaml) directly.
- From `src/dashboard`, run `uv run make lint-openapi` for consistency.
  `uv run make lint-openapi-help` only lists options. `FIX=1` writes missing
  documentation templates that need content review.

For [Skill assets](skill/), check the affected [generation tests (unit)](../tests/unit/biz/skill/) and [generation tests (integration)](../tests/integration/biz/skill/).
See the [Skill guide](../biz/skill/AGENTS.md) for packaging and injection.
