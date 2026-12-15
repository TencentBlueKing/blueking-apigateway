import { describe, expect, it } from 'vitest';
import { isOpenApi31Version, openApiJsonToState } from '../request-params/import-utils';
import { BODY_PARAMETER_TYPES, type JsonSchema, SCALAR_PARAMETER_TYPES } from '../schema-fields';
import {
  createRequestField,
  fieldRowToSchema,
  openApiSchemaToState,
  requestParamsStateToEditorJson,
  requestParamsStateToValue,
  resetFieldForType,
  schemaToFieldRow,
} from '../request-params/utils';
import {
  createResponseField,
  createResponseState,
  openApiSchemaToResponses,
  resetResponseFieldForType,
  responseFieldToSchema,
  responseStatesToValue,
  schemaToResponseField,
} from '../response-params/utils';

describe('parameter editor type alignment', () => {
  it('offers integer independently in every type selector', () => {
    expect(SCALAR_PARAMETER_TYPES).toContain('integer');
    expect(BODY_PARAMETER_TYPES).toContain('integer');
    expect(schemaToFieldRow({ type: 'integer' }).type).toBe('integer');
    expect(schemaToResponseField({ type: 'integer' }).type).toBe('integer');
  });

  it.each<JsonSchema>([
    {
      type: 'integer',
      format: 'int64',
      minimum: 1,
    },
    {
      type: 'object',
      required: ['id'],
      properties: { id: { type: 'integer' } },
    },
    {
      type: 'array',
      items: { type: 'integer' },
    },
    { type: 'null' },
    {
      type: ['integer', 'null'],
      minimum: 0,
    },
    { type: ['string', 'number'] },
    {},
    true,
    false,
    { anyOf: [{ type: 'integer' }, { type: 'string' }] },
    {
      type: 'array',
      items: [{ type: 'integer' }, { type: 'boolean' }],
    },
    {
      type: 'array',
      items: false,
    },
    {
      type: 'array',
      prefixItems: [{ type: 'integer' }],
    },
    {
      type: 'object',
      additionalProperties: { type: 'integer' },
    },
    {
      type: 'object',
      required: ['id'],
      additionalProperties: { type: 'integer' },
    },
  ])('preserves request and response Schema %j through load/save/reopen', (schema) => {
    const request = fieldRowToSchema(schemaToFieldRow(schema));
    const response = responseFieldToSchema(schemaToResponseField(schema));
    expect(request).toEqual(schema);
    expect(response).toEqual(schema);
    expect(fieldRowToSchema(schemaToFieldRow(request))).toEqual(schema);
    expect(responseFieldToSchema(schemaToResponseField(response))).toEqual(schema);
  });

  it('preserves complex query schemas and content parameters without adding a conflicting schema', () => {
    const parameters = [
      {
        in: 'query',
        name: 'ids',
        style: 'form',
        explode: false,
        schema: {
          type: 'array' as const,
          items: { type: 'integer' as const },
        },
      },
      {
        in: 'query',
        name: 'disabled',
        schema: false,
      },
      {
        in: 'query',
        name: 'filter',
        content: {
          'application/json': {
            schema: {
              type: 'object',
              properties: { id: { type: 'integer' } },
            },
          },
        },
      },
    ];
    const value = requestParamsStateToValue(openApiSchemaToState({ parameters }));
    expect(value.parameters[0].schema).toEqual(parameters[0].schema);
    expect(value.parameters[0].style).toBe('form');
    expect(value.parameters[0].explode).toBe(false);
    expect(value.parameters[1].schema).toBe(false);
    expect(value.parameters[2].content).toEqual(parameters[2].content);
    expect(value.parameters[2]).not.toHaveProperty('schema');
  });

  it('keeps response metadata and empty JSON bodies, and separates response and schema descriptions', () => {
    const responses = {
      200: {
        description: 'success',
        headers: { trace: { schema: { type: 'integer' } } },
        links: { next: { operationId: 'next' } },
        content: {
          'application/json': {
            example: {},
            schema: {
              type: 'object' as const,
              description: 'payload',
              additionalProperties: { type: 'integer' as const },
            },
          },
        },
      },
      204: { description: 'no content' },
      202: {
        description: 'empty array',
        content: { 'application/json': { schema: { type: 'array' as const } } },
      },
    };
    const states = openApiSchemaToResponses({ responses });
    expect(responseStatesToValue(states)).toEqual(responses);
    states[0].root.description = 'updated success';
    const value = responseStatesToValue(states);
    expect(value['200'].description).toBe('updated success');
    expect(value['200'].content?.['application/json'].schema).toEqual(responses['200'].content['application/json'].schema);
  });

  it.each([
    { type: 'any' },
    { type: ['string', 'unknown'] },
    { type: [] },
    {
      type: 'object',
      properties: [],
    },
    {
      type: 'object',
      properties: { id: { type: 'unknown' } },
    },
    {
      type: 'object',
      required: true,
    },
    {
      type: 'array',
      items: 42,
    },
    {
      type: 'array',
      items: [],
    },
    { oneOf: false },
  ])('rejects malformed imported schemas %j', (schema) => {
    expect(() => openApiJsonToState({ requestBody: { content: { 'application/json': { schema } } } })).toThrow();
  });

  it('recognizes both backend OpenAPIV3.1 and standard 3.1.x version formats', () => {
    expect(isOpenApi31Version('OpenAPIV3.1')).toBe(true);
    expect(isOpenApi31Version('3.1.0')).toBe(true);
    expect(isOpenApi31Version('3.1')).toBe(true);
    expect(isOpenApi31Version('OpenAPIV3.0')).toBe(false);
    expect(isOpenApi31Version('OpenAPIV2.0')).toBe(false);
    expect(isOpenApi31Version('3.0.3')).toBe(false);
    expect(isOpenApi31Version('3.10.0')).toBe(false);
    expect(isOpenApi31Version('')).toBe(false);
  });

  it.each([false, true])('accepts boolean additionalProperties=%j in OpenAPI 3.0 and supports export/re-import round-trip', (additionalProperties) => {
    const operation = {
      requestBody: {
        content: {
          'application/json': {
            schema: {
              type: 'object' as const,
              properties: { id: { type: 'integer' as const } },
              additionalProperties,
            },
          },
        },
      },
    };
    const defaultState = openApiJsonToState(operation);
    expect(requestParamsStateToValue(defaultState).requestBody).toMatchObject(operation.requestBody);
    // 验证后端存储的 OpenAPIV3.0 版本格式及编辑器导出后再导入链路。
    const exportedJson = requestParamsStateToEditorJson(defaultState);
    const reimported = openApiJsonToState(exportedJson, 'OpenAPIV3.0');
    expect(requestParamsStateToValue(reimported).requestBody).toMatchObject(operation.requestBody);
  });

  it('still rejects invalid additionalProperties or boolean not in OpenAPI 3.0 while allowing them in 3.1', () => {
    const nullMapOp = {
      requestBody: {
        content: {
          'application/json': {
            schema: {
              type: 'object',
              additionalProperties: { type: 'null' },
            },
          },
        },
      },
    };
    const boolNotOp = {
      requestBody: {
        content: {
          'application/json': {
            schema: { not: false },
          },
        },
      },
    };
    expect(() => openApiJsonToState(nullMapOp, 'OpenAPIV3.0')).toThrow();
    expect(() => openApiJsonToState(boolNotOp, 'OpenAPIV3.0')).toThrow();
    expect(() => openApiJsonToState(nullMapOp, 'OpenAPIV3.1')).not.toThrow();
    expect(() => openApiJsonToState(boolNotOp, 'OpenAPIV3.1')).not.toThrow();
  });

  it('accepts complex standard schemas through JSON without changing their meaning', () => {
    const operation = {
      parameters: [{
        in: 'query',
        name: 'ids',
        schema: {
          type: 'array' as const,
          items: { type: 'integer' as const },
        },
      }],
      requestBody: { content: { 'application/json': { schema: { type: ['integer', 'null'] as const } } } },
    };
    const state = openApiJsonToState(operation, 'OpenAPIV3.1');
    expect(requestParamsStateToValue(state).parameters[0].schema).toEqual(operation.parameters[0].schema);
    expect(requestParamsStateToValue(state).requestBody).toMatchObject(operation.requestBody);
  });

  it.each([{ type: 'null' },
    { type: ['integer', 'null'] },
    true,
    false,
    {
      type: 'array',
      prefixItems: [{ type: 'integer' }],
    }])('rejects 3.1-only syntax in 3.0 imports and accepts it in OpenAPIV3.1 / 3.1.0: %j', (schema) => {
    const operation = { requestBody: { content: { 'application/json': { schema } } } };
    expect(() => openApiJsonToState(operation)).toThrow();
    expect(() => openApiJsonToState(operation, 'OpenAPIV3.0')).toThrow();
    expect(() => openApiJsonToState(operation, 'OpenAPIV3.1')).not.toThrow();
    expect(() => openApiJsonToState(operation, '3.1.0')).not.toThrow();
  });

  it('tolerates non-array required metadata when converting response schemas', () => {
    const row = schemaToResponseField({
      type: 'object',
      required: 'id' as unknown as string[],
      properties: { id: { type: 'integer' } },
    });
    expect(row.children?.[0].required).toBe(false);
  });

  it('fills default string items for newly created or switched arrays while preserving loaded itemless arrays', () => {
    // 表格新建或从其他类型切换为 array 且未添加元素时，导出默认 string items 满足 OpenAPI 3.0 约束。
    expect(fieldRowToSchema(createRequestField('array', 'tags'))).toEqual({
      type: 'array',
      items: { type: 'string' },
    });
    expect(responseFieldToSchema(createResponseField('array', 'tags'))).toEqual({
      type: 'array',
      items: { type: 'string' },
    });

    const switchedReq = schemaToFieldRow({ type: 'string' }, 'tags');
    resetFieldForType(switchedReq, 'array');
    expect(fieldRowToSchema(switchedReq)).toEqual({
      type: 'array',
      items: { type: 'string' },
    });

    const switchedRes = schemaToResponseField({ type: 'string' }, 'tags');
    resetResponseFieldForType(switchedRes, 'array');
    expect(responseFieldToSchema(switchedRes)).toEqual({
      type: 'array',
      items: { type: 'string' },
    });

    // 原 Schema 含 items 时删除子行回退默认 string items；原 Schema 本就无 items 时保持无 items。
    const loadedWithItems = schemaToFieldRow({
      type: 'array',
      items: { type: 'integer' },
    }, 'ids');
    loadedWithItems.children = [];
    expect(fieldRowToSchema(loadedWithItems)).toEqual({
      type: 'array',
      items: { type: 'string' },
    });

    expect(fieldRowToSchema(schemaToFieldRow({ type: 'array' }, 'raw'))).toEqual({ type: 'array' });
    expect(responseFieldToSchema(schemaToResponseField({ type: 'array' }, 'raw'))).toEqual({ type: 'array' });
  });

  it('rejects array-form items in OpenAPI 3.0 and 3.1 request imports while allowing 3.1 prefixItems', () => {
    const tupleItemsOp = {
      requestBody: {
        content: {
          'application/json': {
            schema: {
              type: 'array',
              items: [{ type: 'integer' }, { type: 'string' }],
            },
          },
        },
      },
    };
    expect(() => openApiJsonToState(tupleItemsOp)).toThrow();
    expect(() => openApiJsonToState(tupleItemsOp, 'OpenAPIV3.0')).toThrow();
    expect(() => openApiJsonToState(tupleItemsOp, 'OpenAPIV3.1')).toThrow();

    const prefixItemsOp = {
      requestBody: {
        content: {
          'application/json': {
            schema: {
              type: 'array' as const,
              prefixItems: [{ type: 'integer' as const }, { type: 'string' as const }],
            },
          },
        },
      },
    };
    const imported = openApiJsonToState(prefixItemsOp, 'OpenAPIV3.1');
    expect(requestParamsStateToValue(imported).requestBody).toMatchObject(prefixItemsOp.requestBody);
  });

  it('omits content for a newly created response once all fields are removed', () => {
    const created = createResponseState('204');
    created.root.description = 'no content';
    created.root.children = [];
    expect(responseStatesToValue([created])).toEqual({
      204: { description: 'no content' },
    });
  });

  it('retains the existing application/json media policy', () => {
    const state = openApiSchemaToState({
      requestBody: {
        content: {
          'application/json': { schema: { type: 'integer' } },
          'text/plain': { schema: { type: 'string' } },
        },
      },
    });
    expect(Object.keys(requestParamsStateToValue(state).requestBody?.content ?? {})).toEqual(['application/json']);
  });
});
