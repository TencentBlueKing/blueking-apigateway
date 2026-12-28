# Skill generation and injection

## Validation and publishing

- [Declaration rules](declaration.py) apply to both light checks and uploads.
  The light check rejects a malformed version such as `1.0` without looking up
  resources or comparing stored versions. [References](refs.py) must occupy
  the entire value. Concatenated or nested expressions are errors.
- [Resource loading](resource_loader.py) preserves the released schema.
  `orchestration.resources` can fill missing definitions, including when
  `none_schema` is set. Applied and ignored supplements produce warnings.
  Supplements cannot enable a disabled or unreleased resource.
- [Schema conversion](schema_converter.py) marks a whole JSON body, including
  arrays and free-form maps, with `whole_body`. An object property named
  `$body` alone has no such meaning. [Validation](validator.py) distinguishes
  JSON types from path, query and header conversions. File responses have
  no referenceable fields. A lone `*/*` is not a file response.
- [Built-in injection](syncer.py) runs from [post_migrate](../../../../bin/post_migrate).
  Check declarations and directory bundles without writing, then pass prepared
  content to `save_platform_skills()`, which calls `writer.save_skill_version_content()`.
  A failed item is skipped independently so deployment can continue. Only
  the current version can be overwritten.
- [Gateway uploads](uploader.py) import only `declaration.yaml`. Errors block
  writes. Warnings are advisory. At publish time
  [save_skill_version](writer.py) delegates to `save_skill_version_content()`,
  which locks existing metadata before checking version history.
  Confirmed overwrites may target any existing version and make it current.
  New versions must exceed the highest stored version.
- Use `update_fields` for metadata edits to preserve concurrent download counts.
  Explain surprising rejection, overwrite or skip rules and side effects where
  they occur. Put executable examples in tests.

## Market access

[Open v2](../../apis/v2/open/views.py) lists and downloads marketplace Skills
for authenticated apps. [Lookup](skill.py) filters by the calling app's tenant.
A cross-tenant gateway Skill yields `NOT_FOUND` on Open download and
`NO_PERMISSION` on Web market lookup. Keep both contracts covered.

## Generated files

- [The body template](../../data/skill/templates/SKILL.md.j2) and [renderer](renderer.py)
  snapshot resource definitions at publication. A later gateway release does
  not rerender a Skill. Reinjection at the current version refreshes its body.
  Keep credential injection with the caller. Generated steps must never ask
  users for credentials.
- [Packaging](package.py) builds frontmatter and the title from current metadata
  and fills [references](../../data/skill/references/) at download. Preserve the
  literal placeholders in `how-to-call-apis.md` without running Jinja on it.
  Only gateway management downloads and previews include a regenerated declaration.
- [Directory bundles](../../data/skill/bundles/) supply a handwritten body and
  files without orchestration. Keep names distinct from [declarations](../../data/skill/declarations/).

## Verification

After intentional template changes, regenerate the [golden output](../../tests/utils/fixtures/expected/)
with the renderer, review its diff and verify OpenAPI 3.1 snippets in
[test_renderer.py](../../tests/unit/biz/skill/test_renderer.py).
[test_shipped_declarations.py](../../tests/integration/biz/skill/test_shipped_declarations.py)
checks shipped declarations against [fixture resources](../../tests/utils/fixtures/shipped_resources.json).
Only expected supplement warnings are allowed, including ignored EE-only
supplements on TE. Rendering must be warning-free. Cover both injection commands in the
[command tests](../../tests/integration/apps/skill/management/commands/).
