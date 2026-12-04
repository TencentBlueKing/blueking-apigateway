import { describe, expect, it } from 'vitest';
import { openApiJsonToState } from '../request-params/import-utils';
import { BODY_PARAMETER_TYPES, type JsonSchema, SCALAR_PARAMETER_TYPES } from '../schema-fields';
import { fieldRowToSchema, openApiSchemaToState, requestParamsStateToValue, schemaToFieldRow } from '../request-params/utils';
import { openApiSchemaToResponses, responseFieldToSchema, responseStatesToValue, schemaToResponseField } from '../response-params/utils';

describe('parameter editor type alignment', () => {
  it('offers integer independently in every type selector', () => {
    expect(SCALAR_PARAMETER_TYPES).toContain('integer');
    expect(BODY_PARAMETER_TYPES).toContain('integer');
    expect(schemaToFieldRow({ type: 'integer' }).type).toBe('integer');
    expect(schemaToResponseField({ type: 'integer' }).type).toBe('integer');
  });

  it.each<JsonSchema>([
    { type: 'integer',
      format: 'int64',
      minimum: 1 },
    { type: 'object',
      required: ['id'],
      properties: { id: { type: 'integer' } } },
    { type: 'array',
      items: { type: 'integer' } },
    { type: 'null' },
    { type: ['integer', 'null'],
      minimum: 0 },
    { type: ['string', 'number'] },
    {},
    true,
    false,
    { anyOf: [{ type: 'integer' }, { type: 'string' }] },
    { type: 'array',
      items: [{ type: 'integer' }, { type: 'boolean' }] },
    { type: 'array',
      items: false },
    { type: 'array',
      prefixItems: [{ type: 'integer' }] },
    { type: 'object',
      additionalProperties: { type: 'integer' } },
    { type: 'object',
      required: ['id'],
      additionalProperties: { type: 'integer' } },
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
      { in: 'query',
        name: 'ids',
        style: 'form',
        explode: false,
        schema: { type: 'array' as const,
          items: { type: 'integer' as const } } },
      { in: 'query',
        name: 'disabled',
        schema: false },
      { in: 'query',
        name: 'filter',
        content: { 'application/json': { schema: { type: 'object',
          properties: { id: { type: 'integer' } } } } } },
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
      200: { description: 'success',
        headers: { trace: { schema: { type: 'integer' } } },
        links: { next: { operationId: 'next' } },
        content: { 'application/json': { example: {},
          schema: { type: 'object' as const,
            description: 'payload',
            additionalProperties: { type: 'integer' as const } } } } },
      204: { description: 'no content' },
      202: { description: 'empty array',
        content: { 'application/json': { schema: { type: 'array' as const } } } },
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
    { type: 'object',
      properties: [] },
    { type: 'object',
      properties: { id: { type: 'unknown' } } },
    { type: 'object',
      required: true },
    { type: 'array',
      items: 42 },
    { oneOf: false },
  ])('rejects malformed imported schemas %j', (schema) => {
    expect(() => openApiJsonToState({ requestBody: { content: { 'application/json': { schema } } } })).toThrow();
  });

  it('accepts complex standard schemas through JSON without changing their meaning', () => {
    const operation = { parameters: [{ in: 'query',
      name: 'ids',
      schema: { type: 'array' as const,
        items: { type: 'integer' as const } } }],
    requestBody: { content: { 'application/json': { schema: { type: ['integer', 'null'] as const } } } } };
    const state = openApiJsonToState(operation, '3.1.0');
    expect(requestParamsStateToValue(state).parameters[0].schema).toEqual(operation.parameters[0].schema);
    expect(requestParamsStateToValue(state).requestBody).toMatchObject(operation.requestBody);
  });

  it.each([{ type: 'null' },
    { type: ['integer', 'null'] },
    true,
    false,
    { type: 'array',
      prefixItems: [{ type: 'integer' }] }])('rejects 3.1-only syntax in new 3.0 imports: %j', (schema) => {
    expect(() => openApiJsonToState({ requestBody: { content: { 'application/json': { schema } } } })).toThrow();
    expect(() => openApiJsonToState({ requestBody: { content: { 'application/json': { schema } } } }, '3.1.0')).not.toThrow();
  });

  it('retains the existing application/json media policy', () => {
    const state = openApiSchemaToState({ requestBody: { content: {
      'application/json': { schema: { type: 'integer' } },
      'text/plain': { schema: { type: 'string' } },
    } } });
    expect(Object.keys(requestParamsStateToValue(state).requestBody?.content ?? {})).toEqual(['application/json']);
  });
});
