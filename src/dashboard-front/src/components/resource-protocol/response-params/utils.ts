/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 *
 *     http://opensource.org/licenses/MIT
 *
 * Unless required by applicable law or agreed to in writing, software distributed under
 * the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
 * either express or implied. See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * We undertake not to change the open source license (MIT license) applicable
 * to the current version of the project delivered to anyone in the future.
 */

import { cloneDeep, uniqueId } from 'lodash-es';
import type { IDocsOpenAPISchema } from '@/services/types/docs/gateway';
import { inferJsonSchema } from '../infer-json-schema';
import {
  JSON_SCHEMA_TYPES,
  createSchemaSourceMarker,
  getSchemaOptions,
  getSchemaType,
  isRecord,
  normalizeSchema,
  omitSnapshotKeys,
  preservedFieldSchema,
  serializeSchemaFieldRowSnapshot,
} from '../schema-fields';

import {
  type BodyParameterType,
  type IJsonSchemaObject,
  type IOpenApiOperationSchema,
  type IOpenApiResponse,
  type IResponseFieldRow,
  type IResponseParamsValue,
  type IResponseState,
  type JsonSchema,
} from './types';

const SCHEMA_HINT_KEYS = [
  '$ref',
  'allOf',
  'anyOf',
  'enum',
  'format',
  'items',
  'oneOf',
  'properties',
  'not',
  'prefixItems',
  'additionalProperties',
  'type',
];

/** 判断输入是否为 JSON Schema 支持的布尔值或对象形式。 */
const isJsonSchema = (value: unknown): value is JsonSchema => {
  return typeof value === 'boolean' || isRecord(value);
};

/** 判断对象是否包含足以识别为 JSON Schema 的关键字。 */
const isSchemaLike = (value: unknown): value is IJsonSchemaObject => {
  if (!isRecord(value)) {
    return false;
  }

  if ('type' in value) {
    const types = Array.isArray(value.type) ? value.type : [value.type];
    const hasValidType = types.length > 0 && types.every((type) => {
      return typeof type === 'string' && (JSON_SCHEMA_TYPES as readonly string[]).includes(type);
    });

    if (hasValidType) {
      return true;
    }
  }

  return SCHEMA_HINT_KEYS
    .filter(key => key !== 'type')
    .some(key => key in value);
};

/** 将普通 JSON 示例转换为 Schema，转换失败时回退为基础类型。 */
const sampleToSchema = (value: unknown): IJsonSchemaObject => {
  try {
    return normalizeSchema(inferJsonSchema(value));
  }
  catch {
    const type = typeof value;

    return {
      type: type === 'boolean' || type === 'number' ? type : 'string',
    };
  }
};

/** 优先读取 application/json，并从响应 content 中提取 Schema。 */
const getResponseSchema = (response: IOpenApiResponse) => {
  if (!isRecord(response.content)) {
    return undefined;
  }

  const mediaType = response.content['application/json']
    ? 'application/json'
    : Object.keys(response.content)[0];
  const media = response.content[mediaType];

  return isRecord(media) && isJsonSchema(media.schema)
    ? media.schema
    : undefined;
};

/** 创建一个带唯一标识的响应字段行。 */
export const createResponseField = (
  type: BodyParameterType = 'string',
  name = '',
): IResponseFieldRow => {
  return {
    description: '',
    id: uniqueId('response-field-'),
    name,
    options: {},
    required: false,
    type,
  };
};

/** 创建响应状态，新建状态默认包含一个示例字段。 */
export const createResponseState = (
  code = '200',
  withExample = true,
): IResponseState => {
  const root = createResponseField('object');

  if (withExample) {
    root.children = [createResponseField('string', 'example')];
  }

  return {
    code,
    expanded: true,
    id: uniqueId('response-'),
    root,
  };
};

/** 递归地将 JSON Schema 转换为响应字段树。 */
export const schemaToResponseField = (
  schemaValue: JsonSchema | undefined,
  name = '',
): IResponseFieldRow => {
  const schema = typeof schemaValue === 'boolean'
    ? {}
    : normalizeSchema(schemaValue);
  const type = typeof schemaValue === 'boolean' ? 'schema' : getSchemaType(schema);
  const row: IResponseFieldRow = {
    description: typeof schema.description === 'string' ? schema.description : '',
    id: uniqueId('response-field-'),
    name,
    options: getSchemaOptions(schema),
    required: false,
    sourceSchema: type === 'schema' ? cloneDeep(schemaValue) : createSchemaSourceMarker(schema),
    type,
  };

  if (type === 'object') {
    const properties = isRecord(schema.properties) ? schema.properties : {};
    const requiredNames = new Set(Array.isArray(schema.required) ? schema.required : []);
    row.children = Object.entries(properties).map(([propertyName, propertySchema]) => {
      const child = schemaToResponseField(propertySchema as JsonSchema, propertyName);
      child.required = requiredNames.has(propertyName);
      return child;
    });
  }
  else if (type === 'array') {
    // Array.isArray(schema.items) 已由 getSchemaType 归为 schema 保留原文，此处仅处理单 Schema items。
    const itemSchema = schema.items as JsonSchema | undefined;
    row.children = itemSchema === undefined
      ? []
      : [schemaToResponseField(itemSchema, '')];
  }

  return row;
};

/** 递归地将响应字段树还原为 JSON Schema。 */
export const responseFieldToSchema = (row: IResponseFieldRow): JsonSchema => {
  if (row.type === 'schema') {
    return preservedFieldSchema(row);
  }
  const schema = cloneDeep(row.options);
  schema.type = row.type;

  if (row.description) {
    schema.description = row.description;
  }
  else {
    delete schema.description;
  }

  if (row.type === 'object') {
    const properties = Object.fromEntries(
      (row.children ?? [])
        .filter(child => child.name)
        .map(child => [child.name, responseFieldToSchema(child)]),
    );
    if (Object.keys(properties).length || row.sourceSchema === undefined
      || (isRecord(row.sourceSchema) && 'properties' in row.sourceSchema)) {
      schema.properties = properties;
    }
    const required = (row.children ?? []).filter(child => child.name && child.required).map(child => child.name);
    if (required.length) {
      schema.required = required;
    }
    else {
      delete schema.required;
    }
    delete schema.items;
  }
  else if (row.type === 'array') {
    if (row.children?.[0]) {
      schema.items = responseFieldToSchema(row.children[0]);
    }
    // 仅对已加载且原本无 items 的 Schema 省略 items；新建/切换或原含 items 的数组回退为默认 string，满足 OpenAPI 3.0 规范。
    else if (row.sourceSchema === undefined || (isRecord(row.sourceSchema) && 'items' in row.sourceSchema)) {
      schema.items = { type: 'string' };
    }
    else {
      delete schema.items;
    }
    delete schema.properties;
    delete schema.required;
  }
  else {
    delete schema.items;
    delete schema.properties;
    delete schema.required;
  }

  return schema;
};

/** 将单个 OpenAPI Response 转换为可编辑的响应状态。 */
const openApiResponseToState = (
  code: string,
  response: IOpenApiResponse,
): IResponseState => {
  const schema = getResponseSchema(response);
  const root = schemaToResponseField(schema ?? { type: 'object' });

  if (typeof response.description === 'string') {
    root.description = response.description;
  }

  return {
    code,
    expanded: true,
    id: uniqueId('response-'),
    root,
    source: cloneDeep(response),
  };
};

/** 将 OpenAPI Operation 中的 responses 转换为响应编辑器状态列表。 */
export const openApiSchemaToResponses = (
  operation: IOpenApiOperationSchema | IDocsOpenAPISchema | null | undefined,
): IResponseState[] => {
  if (!isRecord(operation?.responses)) {
    return [];
  }

  return Object.entries(operation.responses)
    .filter(([, response]) => isRecord(response))
    .map(([code, response]) => {
      return openApiResponseToState(code, response as unknown as IOpenApiResponse);
    });
};

/** 判断根字段是否包含需要输出到 content 的响应体结构。 */
const shouldIncludeContent = (root: IResponseFieldRow) => {
  return [
    'boolean',
    'integer',
    'number',
    'schema',
    'string',
  ].includes(root.type)
  || Boolean(root.children?.length);
};

/** 将单个响应编辑状态序列化为 OpenAPI Response。 */
export const responseStateToOpenApi = (
  response: IResponseState,
): IOpenApiResponse => {
  const body: IOpenApiResponse = {
    ...cloneDeep(response.source),
    description: response.root.description,
  };

  if ((response.source !== undefined && getResponseSchema(response.source) !== undefined)
    || shouldIncludeContent(response.root)) {
    const schema = responseFieldToSchema(response.root);
    if (isRecord(schema) && response.source) {
      const sourceSchema = getResponseSchema(response.source);
      if (isRecord(sourceSchema) && typeof sourceSchema.description === 'string') {
        schema.description = sourceSchema.description;
      }
      else {
        delete schema.description;
      }
    }
    body.content = {
      'application/json': {
        ...cloneDeep(response.source?.content?.['application/json']),
        schema,
      },
    };
  }

  else {
    delete body.content;
  }
  return body;
};

/** 按状态码汇总响应状态，生成组件对外输出的 responses 对象。 */
export const responseStatesToValue = (
  responses: IResponseState[],
): IResponseParamsValue => {
  return Object.fromEntries(
    responses.map(response => [
      response.code.trim(),
      responseStateToOpenApi(response),
    ]),
  );
};

/** 计算响应体最终输出的独立 Schema 说明，与 responseStateToOpenApi 保持一致。 */
const getEffectiveResponseSchemaDescription = (
  response: IResponseState,
  includeContent: boolean,
) => {
  if (!includeContent || (response.root.type === 'schema' && typeof response.root.sourceSchema === 'boolean')) {
    return '';
  }
  if (response.source) {
    const sourceSchema = getResponseSchema(response.source);
    return isRecord(sourceSchema) && typeof sourceSchema.description === 'string'
      ? sourceSchema.description
      : '';
  }
  return response.root.description;
};

/** 提取响应参数编辑态快照，忽略折叠状态、临时标识与已被字段树覆盖的历史 source，不触发校验或合并重复状态码。 */
export const responseStatesToSnapshot = (responses: IResponseState[]) => {
  return responses.map((response) => {
    const includeContent = (response.source !== undefined && getResponseSchema(response.source) !== undefined)
      || shouldIncludeContent(response.root);
    const jsonMedia = response.source?.content?.['application/json'];

    return {
      code: response.code,
      contentMeta: includeContent && isRecord(jsonMedia) ? omitSnapshotKeys(jsonMedia, ['schema']) : {},
      includeContent,
      meta: omitSnapshotKeys(response.source, ['content', 'description']),
      root: serializeSchemaFieldRowSnapshot(response.root),
      schemaDescription: getEffectiveResponseSchemaDescription(response, includeContent),
    };
  });
};

export {
  flattenSchemaFields as flattenResponseFields,
  resetSchemaFieldForType as resetResponseFieldForType,
} from '../schema-fields';

/** 从包含 responses 的包装对象中选取当前状态码或首个可用响应。 */
const getWrappedResponse = (
  input: Record<string, unknown>,
  code: string,
) => {
  if (isRecord(input.responses)) {
    const response = input.responses[code]
      ?? Object.values(input.responses).find(isRecord);

    return isRecord(response) ? response : undefined;
  }

  return input;
};

/**
 * 解析响应 JSON（兼容 OpenAPI 包装、单个 Response、JSON Schema 及普通示例），
 * 分离返回响应字段树、独立的 Schema 定义以及显式声明的响应级说明。
 */
export const parseResponseJson = (
  input: unknown,
  code = '',
): {
  responseDescription?: string
  root: IResponseFieldRow
  schema: JsonSchema
} => {
  if (isRecord(input) && isRecord(input.openapi_schema)) {
    return parseResponseJson(input.openapi_schema, code);
  }

  const wrappedInput = isRecord(input)
    && isRecord(input.schema)
    && (isRecord(input.schema.responses) || isRecord(input.schema.content))
    ? input.schema
    : input;
  const source = isRecord(wrappedInput)
    ? getWrappedResponse(wrappedInput, code)
    : undefined;
  let responseDescription: string | undefined;
  let rawSchema: JsonSchema | undefined;

  if (source && isRecord(source.content)) {
    responseDescription = typeof source.description === 'string'
      ? source.description
      : undefined;
    rawSchema = getResponseSchema(source as unknown as IOpenApiResponse);
  }
  else if (source && isJsonSchema(source.schema)) {
    responseDescription = typeof source.description === 'string'
      ? source.description
      : undefined;
    rawSchema = source.schema;
  }
  else if (isSchemaLike(wrappedInput)) {
    rawSchema = wrappedInput;
  }

  const root = schemaToResponseField(rawSchema ?? sampleToSchema(wrappedInput));
  const schema = responseFieldToSchema(root);

  return {
    responseDescription,
    root,
    schema,
  };
};

/**
 * 将编辑器或导入文件中的 JSON 转换为响应字段树。
 * 兼容 OpenAPI 包装、单个 Response、JSON Schema 以及普通响应示例。
 */
export const responseJsonToField = (
  input: unknown,
  currentDescription = '',
  code = '',
): IResponseFieldRow => {
  const { responseDescription, root } = parseResponseJson(input, code);

  if (responseDescription !== undefined) {
    root.description = responseDescription;
  }
  else if (!root.description) {
    root.description = currentDescription;
  }

  return root;
};

/** 深拷贝响应状态列表，避免编辑数据与原始对象共享引用。 */
export const cloneResponseStates = (responses: IResponseState[]) => {
  return cloneDeep(responses);
};
