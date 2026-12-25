# Plugin changes

- For catalog changes, check [codes](../../../apps/plugin/constants.py) and
  [fixtures](../../../fixtures/plugins.yaml) against the supported APISIX Lua
  schema and priority. Verify translations, tags, scope, visibility and the
  schema key `[plugin-code, plugin, '0']` or `schema: null`.
- Prefer native APISIX YAML. [Web conversion](convertor.py) handles two legacy
  formats, `bk-rate-limit` and `bk-ip-restriction`. [Updates](views.py) compare
  parsed YAML, so formatting-only edits may leave stored text unchanged.
  [Publication conversion](../../../service/plugin/convertor.py) has its own
  registry. Check scope-specific names in [PluginData](../../../controller/release_data.py).
- [Validation](../../../service/plugin/validator.py) requires a YAML mapping,
  then runs semantic checks. A nonempty schema validates the converted
  configuration. Add a checker only for missing semantics or clearer errors.
- Visibility and [resource compatibility](../../../service/plugin/compatibility.py)
  are independent. Apply the same kind policy on create, update and import.
  Use [binding rules](../../../service/plugin/binding.py) for scope, controller ownership
  and tenant restrictions. Automation may bind hidden plugins. AI Service
  compilation filters stage plugins at publication.

For catalog-only edits inspect actual fixture records and schema references.
Test Web CRUD at the [unit](../../../tests/unit/apis/web/plugin/) and
[integration](../../../tests/integration/apis/web/plugin/) levels. Cover affected service
behavior in [unit](../../../tests/unit/service/plugin/) and
[integration](../../../tests/integration/service/plugin/) tests.
Changes to compatibility sets need an explicit product classification and tests.
Include controller tests for publishing changes.
