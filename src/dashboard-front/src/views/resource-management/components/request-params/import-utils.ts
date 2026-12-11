/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 * http://opensource.org/licenses/MIT
 */

import { inferJsonSchema } from '../infer-json-schema';
import { isRecord } from '../schema-fields';
import { openApiSchemaToState, schemaToFieldRow } from './utils';
import {
  type IJsonSchemaObject,
  type IOpenApiOperationSchema,
  type IRequestBodyState,
  PARAMETER_LOCATIONS,
  type ParameterLocation,
} from './types';

/** 与后端 OpenapiSchemaSLZ 默认 OPENAPIV30 对齐的导入校验默认版本。 */
const DEFAULT_OPENAPI_VERSION = '3.0.3';

type ImportErrorCode = 'operation' | 'parameters' | 'location' | 'schema'
  | 'reference' | 'body' | 'metadata';

export class RequestParamsImportError extends Error {
  constructor(public code: ImportErrorCode, public path: string) {
    super(code);
  }
}

const fail = (code: ImportErrorCode, path: string): never => {
  throw new RequestParamsImportError(code, path);
};

const validateMetadata = (value: Record<string, unknown>, path: string) => {
  if (('description' in value && typeof value.description !== 'string')
    || ('required' in value && typeof value.required !== 'boolean')) {
    fail('metadata', path);
  }
};

/** 判断资源协议版本是否为 OpenAPI 3.1，兼容后端 OpenAPIV3.1 与标准 3.1.x 格式。 */
export const isOpenApi31Version = (version = '') => {
  return /^(?:OpenAPIV)?3\.1(?:\.|$)/i.test(version.trim());
};

/** 校验标准类型与结构；复杂节点由 JSON 编辑，转换时保留原文。 */
const validateSchema = (value: unknown, path: string, version: string): void => {
  const isOpenApi31 = isOpenApi31Version(version);
  if (typeof value === 'boolean') {
    if (!isOpenApi31) {
      fail('schema', path);
    }
    return;
  }
  if (!isRecord(value)) {
    return fail('schema', path);
  }
  if (['$ref', '$dynamicRef'].some(key => key in value)) {
    fail('reference', path);
  }
  if ('type' in value) {
    const types = Array.isArray(value.type) ? value.type : [value.type];
    if ((!isOpenApi31 && (Array.isArray(value.type) || value.type === 'null')) || !types.length || types.some(type => !['string', 'number', 'integer', 'boolean', 'object', 'array', 'null'].includes(type))) {
      fail('schema', `${path}.type`);
    }
  }
  if (!isOpenApi31 && 'prefixItems' in value) {
    fail('schema', `${path}.prefixItems`);
  }
  if ('description' in value && typeof value.description !== 'string') {
    fail('schema', `${path}.description`);
  }
  if ('properties' in value) {
    if (!isRecord(value.properties)) {
      return fail('schema', `${path}.properties`);
    }
    const names = new Set<string>();
    Object.entries(value.properties).forEach(([name, schema]) => {
      if (!name.trim() || names.has(name.trim())) {
        fail('schema', `${path}.properties`);
      }
      names.add(name.trim());
      validateSchema(schema, `${path}.properties[${JSON.stringify(name)}]`, version);
    });
  }
  if ('required' in value && (!Array.isArray(value.required) || value.required.some(name => typeof name !== 'string'))) {
    fail('schema', `${path}.required`);
  }
  // OpenAPI 3.0 与 3.1（JSON Schema 2020-12）均要求 items 为单一 Schema，元组应使用 3.1 的 prefixItems。
  if ('items' in value) {
    if (Array.isArray(value.items)) {
      fail('schema', `${path}.items`);
    }
    validateSchema(value.items, `${path}.items`, version);
  }
  ['allOf', 'anyOf', 'oneOf', 'prefixItems'].forEach((key) => {
    if (key in value) {
      if (!Array.isArray(value[key])) {
        return fail('schema', `${path}.${key}`);
      }
      value[key].forEach((schema, index) => validateSchema(schema, `${path}.${key}[${index}]`, version));
    }
  });
  // OpenAPI 3.0 与 3.1 均允许 additionalProperties 为布尔关键字值，仅在为 Schema 对象时递归校验。
  if ('additionalProperties' in value && typeof value.additionalProperties !== 'boolean') {
    validateSchema(value.additionalProperties, `${path}.additionalProperties`, version);
  }
  if ('not' in value) {
    validateSchema(value.not, `${path}.not`, version);
  }
};

/** 导入单个 Operation 的请求定义，不推测其他包装或普通业务 JSON。 */
export const openApiJsonToState = (input: unknown, version = DEFAULT_OPENAPI_VERSION) => {
  if (!isRecord(input)
    || ['openapi', 'swagger', 'paths', 'openapi_schema', 'request_body'].some(key => key in input)
    || (!('parameters' in input) && !('requestBody' in input))) {
    return fail('operation', '$');
  }
  if ('parameters' in input && !Array.isArray(input.parameters)) {
    fail('parameters', '$.parameters');
  }
  const parameters = Array.isArray(input.parameters) ? input.parameters : [];
  const names = new Set<string>();
  parameters.forEach((parameter, index) => {
    const path = `$.parameters[${index}]`;
    if (!isRecord(parameter)) {
      return fail('parameters', path);
    }
    if ('$ref' in parameter) {
      fail('reference', path);
    }
    if (!PARAMETER_LOCATIONS.includes(parameter.in as ParameterLocation)) {
      fail('location', path);
    }
    if (typeof parameter.name !== 'string' || !parameter.name.trim()) {
      return fail('parameters', path);
    }
    const key = `${parameter.in}:${parameter.name.trim()}`;
    if (names.has(key)) {
      fail('parameters', path);
    }
    names.add(key);
    validateMetadata(parameter, path);
    if ('content' in parameter) {
      if ('schema' in parameter || !isRecord(parameter.content)
        || Object.keys(parameter.content).length !== 1 || !isRecord(parameter.content['application/json'])) {
        fail('schema', `${path}.content`);
      }
      else {
        validateSchema(parameter.content['application/json'].schema, `${path}.content.application/json.schema`, version);
      }
    }
    else {
      validateSchema(parameter.schema, `${path}.schema`, version);
    }
  });
  if ('requestBody' in input) {
    const body = input.requestBody;
    if (!isRecord(body)) {
      return fail('body', '$.requestBody');
    }
    if ('$ref' in body) {
      fail('reference', '$.requestBody');
    }
    validateMetadata(body, '$.requestBody');
    if (!isRecord(body.content) || Object.keys(body.content).length !== 1
      || !isRecord(body.content['application/json'])) {
      return fail('body', '$.requestBody.content');
    }
    validateSchema(body.content['application/json'].schema, '$.requestBody.content.application/json.schema', version);
  }
  return openApiSchemaToState(input as IOpenApiOperationSchema);
};

/** 普通 JSON 始终作为示例；无法推断的节点明确列出，供用户在表格中调整。 */
export const jsonExampleToBody = (input: unknown): {
  body: IRequestBodyState
  uncertainPaths: string[]
} => {
  const uncertainPaths: string[] = [];
  // 数组逐层合并全部样本的字段，避免推断库在对象形状不同时丢弃 properties。
  const infer = (samples: unknown[], path: string): IJsonSchemaObject => {
    const values = samples.filter(value => value !== null);
    const types = new Set(values.map(value => Array.isArray(value) ? 'array' : typeof value));
    const nullable = values.length < samples.length ? { nullable: true } : {};
    if (!values.length || types.size !== 1) {
      uncertainPaths.push(path);
      return {
        type: 'string',
        ...nullable,
      };
    }
    if (types.has('object')) {
      const objects = values as Record<string, unknown>[];
      const names = new Set(objects.flatMap(value => Object.keys(value)));
      return {
        type: 'object',
        ...nullable,
        properties: Object.fromEntries([...names].map((name) => {
          const children = objects.filter(value => Object.hasOwn(value, name)).map(value => value[name]);
          return [name, infer(children, `${path}[${JSON.stringify(name)}]`)];
        })),
      };
    }
    if (types.has('array')) {
      return {
        type: 'array',
        ...nullable,
        items: infer(values.flat(), `${path}[]`),
      };
    }
    // 数字样本中存在小数时使用 number，否则保留 integer。
    const sample = types.has('number') ? values.find(value => !Number.isInteger(value)) ?? values[0] : values[0];
    return {
      ...inferJsonSchema(sample, { detectFormat: false }) as IJsonSchemaObject,
      ...nullable,
    };
  };
  const schema = infer([input], '$');
  validateSchema(schema, '$', DEFAULT_OPENAPI_VERSION);
  return {
    body: {
      mediaType: 'application/json',
      required: false,
      root: schemaToFieldRow(schema),
    },
    uncertainPaths,
  };
};
