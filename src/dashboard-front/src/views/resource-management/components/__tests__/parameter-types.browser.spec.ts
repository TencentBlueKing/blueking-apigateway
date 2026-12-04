/* eslint-disable vue/one-component-per-file -- Browser tests use isolated component hosts. */
import { defineComponent, h, nextTick, ref } from 'vue';
import { Alert, Checkbox, OverflowTitle, Switcher, Tab } from 'bkui-vue';
import { describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import RequestParams from '../request-params/Index.vue';
import ResponseParams from '../response-params/Index.vue';
import ScalarParameterTable from '../request-params/components/ScalarParameterTable.vue';
import { openApiSchemaToState, requestParamsStateToValue } from '../request-params/utils';

const components = {
  BkAlert: Alert,
  BkCheckbox: Checkbox,
  BkOverflowTitle: OverflowTitle,
  BkSwitcher: Switcher,
  BkTab: Tab,
  BkTabPanel: Tab.TabPanel,
};

describe('parameter editor browser behavior', () => {
  it('selects integer in a query parameter and saves it after editing its default', async () => {
    const state = openApiSchemaToState({ parameters: [{ in: 'query',
      name: 'page',
      schema: { type: 'string' } }] });
    const rows = ref(state.parameters.query);
    const { screen } = await renderWithApp(defineComponent({ setup: () => () => h(ScalarParameterTable, {
      'modelValue': rows.value,
      'onUpdate:modelValue': (value) => {
        rows.value = value;
      },
      'location': 'query',
    }) }), { global: { components } });
    const typeSelect = screen.container.querySelector<HTMLElement>('.type-column .bk-select')!;
    typeSelect.click();
    await vi.waitFor(() => expect([...document.querySelectorAll('.bk-select-option')].some(option => option.textContent?.trim() === 'integer')).toBe(true));
    [...document.querySelectorAll<HTMLElement>('.bk-select-option')].find(option => option.textContent?.trim() === 'integer')!.click();
    await nextTick();
    const input = screen.container.querySelector<HTMLInputElement>('.default-column input')!;
    input.value = '12';
    input.dispatchEvent(new Event('input', { bubbles: true }));
    await nextTick();
    expect(requestParamsStateToValue({ ...state,
      parameters: { ...state.parameters,
        query: rows.value } }).parameters[0].schema)
      .toEqual({ type: 'integer',
        default: 12 });
  });

  it('loads, saves, reopens, and clones nested integer and complex schemas in the real editors', async () => {
    const schema = { type: 'object' as const,
      required: ['id'],
      properties: {
        id: { type: 'integer' as const },
        values: { type: 'array' as const,
          items: { type: 'integer' as const } },
        optional: { type: ['integer', 'null'] as ('integer' | 'null')[] },
        anything: true,
      } };
    const detail = ref<{ schema: import('../request-params/types').IOpenApiOperationSchema & import('../response-params/types').IOpenApiOperationSchema }>({ schema: {
      parameters: [{ in: 'query',
        name: 'filter',
        schema: { type: 'object' as const,
          properties: { id: { type: 'integer' as const } } } }],
      requestBody: { content: { 'application/json': { schema } } },
      responses: { 200: { description: 'success',
        content: { 'application/json': { schema } } } },
    } });
    const request = ref<InstanceType<typeof RequestParams>>();
    const response = ref<InstanceType<typeof ResponseParams>>();
    const { screen } = await renderWithApp(defineComponent({ setup: () => () => h('div', [
      h(RequestParams, { ref: request,
        detail: detail.value }),
      h(ResponseParams, { ref: response,
        detail: detail.value }),
    ]) }), { global: { components } });
    expect(screen.container.textContent).toContain('复杂 Schema 保留原始定义');
    await vi.waitFor(() => expect([...screen.container.querySelectorAll<HTMLInputElement>('.type-column input')]
      .some(input => input.value === 'integer | null')).toBe(true));
    const savedRequest = await request.value!.getValue();
    const savedResponse = await response.value!.getValue();
    expect(savedRequest.requestBody).toMatchObject(detail.value.schema.requestBody!);
    expect(savedResponse).toEqual(detail.value.schema.responses);
    detail.value = { schema: {
      parameters: savedRequest.parameters,
      requestBody: savedRequest.requestBody!,
      responses: savedResponse,
    } };
    await nextTick();
    expect(await response.value!.getValue()).toEqual(savedResponse);
    expect((await request.value!.getValue()).requestBody).toEqual(savedRequest.requestBody);
  });
});
