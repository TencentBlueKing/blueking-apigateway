# Gateway registrations and shipped content

- Match [registrations](apigw-definitions/) to [views and serializers](../apis/)
  and API docs by `operationId`. Check method, path, inputs, outputs, status,
  errors, backend, authentication and visibility. Check consumers before
  removing entries. [post_migrate](../../../bin/post_migrate) syncs resources
  with `--delete` and then creates and publishes a version.
- Archive sync includes [Chinese](apidocs/zh/) and [English](apidocs/en/) docs.
  The consistency checker reads only Chinese. Inspect legacy routes and
  [excluded operations or backends](../../../lint/openapi/config.yaml) directly.
- From `src/dashboard`, run `uv run make lint-openapi` for consistency.
  `uv run make lint-openapi-help` only lists options. `FIX=1` writes missing
  documentation templates that need content review.

For [Skill assets](skill/), check the affected [generation tests](../tests/biz/skill/).
See the [Skill guide](../biz/skill/AGENTS.md) for packaging and injection.
