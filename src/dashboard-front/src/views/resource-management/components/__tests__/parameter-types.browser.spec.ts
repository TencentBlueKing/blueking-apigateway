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
    const state = openApiSchemaToState({
      parameters: [{
        in: 'query',
        name: 'page',
        schema: { type: 'string' },
      }],
    });
    const rows = ref(state.parameters.query);
    const { screen } = await renderWithApp(defineComponent({
      setup: () => () => h(ScalarParameterTable, {
        'modelValue': rows.value,
        'onUpdate:modelValue': (value) => {
          rows.value = value;
        },
        'location': 'query',
      }),
    }), { global: { components } });
    const typeSelect = screen.container.querySelector<HTMLElement>('.type-column .bk-select')!;
    typeSelect.click();
    await vi.waitFor(() => expect([...document.querySelectorAll('.bk-select-option')].some(option => option.textContent?.trim() === 'integer')).toBe(true));
    [...document.querySelectorAll<HTMLElement>('.bk-select-option')].find(option => option.textContent?.trim() === 'integer')!.click();
    await nextTick();
    const input = screen.container.querySelector<HTMLInputElement>('.default-column input')!;
    input.value = '12';
    input.dispatchEvent(new Event('input', { bubbles: true }));
    await nextTick();
    expect(requestParamsStateToValue({
      ...state,
      parameters: {
        ...state.parameters,
        query: rows.value,
      },
    }).parameters[0].schema)
      .toEqual({
        type: 'integer',
        default: 12,
      });
  });

  it('loads, saves, reopens, and clones nested integer and complex schemas in the real editors', async () => {
    const schema = {
      type: 'object' as const,
      required: ['id'],
      properties: {
        id: { type: 'integer' as const },
        values: {
          type: 'array' as const,
          items: { type: 'integer' as const },
        },
        optional: { type: ['integer', 'null'] as ('integer' | 'null')[] },
        anything: true,
      },
    };
    const detail = ref<{ schema: import('../request-params/types').IOpenApiOperationSchema & import('../response-params/types').IOpenApiOperationSchema }>({
      schema: {
        parameters: [{
          in: 'query',
          name: 'filter',
          schema: {
            type: 'object' as const,
            properties: { id: { type: 'integer' as const } },
          },
        }],
        requestBody: { content: { 'application/json': { schema } } },
        responses: {
          200: {
            description: 'success',
            content: { 'application/json': { schema } },
          },
        },
      },
    });
    const request = ref<InstanceType<typeof RequestParams>>();
    const response = ref<InstanceType<typeof ResponseParams>>();
    const { screen } = await renderWithApp(defineComponent({
      setup: () => () => h('div', [
        h(RequestParams, {
          ref: request,
          detail: detail.value,
        }),
        h(ResponseParams, {
          ref: response,
          detail: detail.value,
        }),
      ]),
    }), { global: { components } });
    await vi.waitFor(() => expect([...screen.container.querySelectorAll<HTMLInputElement>('.type-column input')]
      .some(input => input.value === 'integer | null')).toBe(true));
    const savedRequest = await request.value!.getValue();
    const savedResponse = await response.value!.getValue();
    expect(savedRequest.requestBody).toMatchObject(detail.value.schema.requestBody!);
    expect(savedResponse).toEqual(detail.value.schema.responses);
    detail.value = {
      schema: {
        parameters: savedRequest.parameters,
        requestBody: savedRequest.requestBody!,
        responses: savedResponse,
      },
    };
    await nextTick();
    expect(await response.value!.getValue()).toEqual(savedResponse);
    expect((await request.value!.getValue()).requestBody).toEqual(savedRequest.requestBody);
  });

  it('shows visible error border and suffix icon inside scroll containers when required names are empty', async () => {
    const detail = {
      schema: {
        parameters: [{
          in: 'query',
          name: '',
          schema: { type: 'string' as const },
        }],
        requestBody: {
          content: {
            'application/json': {
              schema: {
                type: 'object' as const,
                properties: {},
              },
            },
          },
        },
        responses: {
          200: {
            description: 'ok',
            content: {
              'application/json': {
                schema: {
                  type: 'object' as const,
                  properties: {},
                },
              },
            },
          },
        },
      },
    };
    const request = ref<InstanceType<typeof RequestParams>>();
    const response = ref<InstanceType<typeof ResponseParams>>();
    const { screen } = await renderWithApp(defineComponent({
      setup: () => () => h('div', [
        h(RequestParams, {
          ref: request,
          detail,
        }),
        h(ResponseParams, {
          ref: response,
          detail,
        }),
      ]),
    }), { global: { components } });

    // 给响应对象追加一个空字段名以触发响应表校验错误。
    screen.container.querySelector<HTMLElement>('.response-parameter-table .add-row button')!.click();
    await nextTick();

    await expect(request.value!.getValue()).rejects.toThrow('invalid request params');
    await expect(response.value!.getValue()).rejects.toThrow('invalid response params');
    await nextTick();

    const checkVisibleError = async (scrollEl: HTMLElement) => {
      const errorInput = scrollEl.querySelector<HTMLElement>('.bk-input.is-error');
      expect(errorInput).not.toBeNull();
      const errorWrapper = errorInput!.querySelector<HTMLElement>('.field-error-icon-wrapper');
      const errorIcon = errorInput!.querySelector<HTMLElement>('.field-error-icon');
      expect(errorWrapper).not.toBeNull();
      expect(errorIcon).not.toBeNull();
      // BkInput 内置 0.3s 边框过渡动画，等待红框过渡稳定后再断言最终颜色。
      await vi.waitFor(() => {
        const inputStyle = getComputedStyle(errorInput!);
        expect(inputStyle.borderTopColor).toBe('rgb(234, 54, 54)');
        expect(inputStyle.borderBottomColor).toBe('rgb(234, 54, 54)');
        expect(inputStyle.borderLeftColor).toBe('rgb(234, 54, 54)');
        expect(inputStyle.borderRightColor).toBe('rgb(234, 54, 54)');
      });
      expect(getComputedStyle(errorIcon!).color).toBe('rgb(234, 54, 54)');
      const scrollRect = scrollEl.getBoundingClientRect();
      const inputRect = errorInput!.getBoundingClientRect();
      const wrapperRect = errorWrapper!.getBoundingClientRect();
      expect(inputRect.height).toBeGreaterThanOrEqual(30);
      expect(wrapperRect.width).toBeGreaterThan(0);
      expect(wrapperRect.height).toBeGreaterThan(0);
      expect(inputRect.top).toBeGreaterThanOrEqual(scrollRect.top - 1);
      expect(inputRect.bottom).toBeLessThanOrEqual(scrollRect.bottom + 1);
      expect(wrapperRect.top).toBeGreaterThanOrEqual(scrollRect.top - 1);
      expect(wrapperRect.bottom).toBeLessThanOrEqual(scrollRect.bottom + 1);
      expect(wrapperRect.right).toBeLessThanOrEqual(inputRect.right + 1);
    };

    const activeScalarScroll = [...screen.container.querySelectorAll<HTMLElement>('.scalar-parameter-table__scroll')]
      .find(el => el.querySelector('.bk-input.is-error'))!;
    expect(activeScalarScroll).toBeDefined();
    await checkVisibleError(activeScalarScroll);
    await checkVisibleError(screen.container.querySelector<HTMLElement>('.response-parameter-table__scroll')!);

    // 填好 Query 参数名后，再给 Body 对象新增一个空字段并校验 Body 表格红框与图标可见。
    const queryInput = activeScalarScroll.querySelector<HTMLInputElement>('input')!;
    queryInput.value = 'keyword';
    queryInput.dispatchEvent(new Event('input', { bubbles: true }));
    await nextTick();
    screen.container.querySelector<HTMLElement>('.body-parameter-table .add-row button')!.click();
    await nextTick();
    await expect(request.value!.getValue()).rejects.toThrow('invalid request params');
    await nextTick();
    await checkVisibleError(screen.container.querySelector<HTMLElement>('.body-parameter-table__scroll')!);
  });
});
