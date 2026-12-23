<template>
  <div>
    <CheckboxCollapse
      v-model="enabled"
      v-model:collapsed="collapsed"
      :name="t('被动检查')"
      :desc="t('通过实际请求的响应状态判断节点健康情况，无需额外探针请求，但可能会延迟问题发现，导致部分请求失败。')
        + t('由于不健康的节点无法收到请求，仅使用被动健康检查策略无法重新将节点标记为健康，因此通常需要结合主动健康检查策略。')"
      :disabled="disabled"
      :disabled-tips="disabledTips"
    >
      <BkForm
        ref="formRef"
        :model="passive"
        form-type="vertical"
      >
        <BkFormItem
          :label="t('类型')"
          property="type"
        >
          <BkRadioGroup v-model="passive.type">
            <BkRadio label="http" />
            <BkRadio label="https" />
            <BkRadio label="tcp" />
          </BkRadioGroup>
        </BkFormItem>

        <h3 class="text-14px color-#313238 font-700 line-height-18px mb-16px">
          {{ t('健康状态') }}
        </h3>

        <BkFormItem
          v-if="passive.type !== 'tcp'"
          :label="t('状态码')"
          property="healthy.http_statuses"
          required
          :rules="httpStatusesRules"
        >
          <BkTagInput
            v-model="healthyStatusesModel"
            :create-tag-validator="tagValidator"
            :placeholder="t('请输入 HTTP 状态码（200-599），按回车确认')"
            allow-create
            allow-auto-match
            :copyable="false"
            has-delete-icon
          />
        </BkFormItem>
        <BkFormItem
          :label="t('成功次数')"
          property="healthy.successes"
          :rules="countRangeRules"
        >
          <BkInput
            v-model="passive.healthy.successes"
            class="w-260px"
            :precision="0"
            :step="1"
            :max="254"
            :min="1"
            type="number"
          />
        </BkFormItem>

        <h3 class="text-14px color-#313238 font-700 line-height-18px mb-16px">
          {{ t('不健康状态') }}
        </h3>

        <BkFormItem
          v-if="passive.type !== 'tcp'"
          :label="t('状态码')"
          property="unhealthy.http_statuses"
          required
          :rules="httpStatusesRules"
        >
          <BkTagInput
            v-model="unhealthyStatusesModel"
            :create-tag-validator="tagValidator"
            :placeholder="t('请输入 HTTP 状态码（200-599），按回车确认')"
            allow-create
            allow-auto-match
            :copyable="false"
            has-delete-icon
          />
        </BkFormItem>
        <BkFormItem
          v-if="passive.type === 'tcp'"
          :label="t('失败次数')"
          property="unhealthy.tcp_failures"
          :rules="countRangeRules"
        >
          <BkInput
            v-model="passive.unhealthy.tcp_failures"
            class="w-260px"
            :precision="0"
            :step="1"
            :max="254"
            :min="1"
            type="number"
          />
        </BkFormItem>
        <BkFormItem
          v-else
          :label="t('失败次数')"
          property="unhealthy.http_failures"
          :rules="countRangeRules"
        >
          <BkInput
            v-model="passive.unhealthy.http_failures"
            class="w-260px"
            :precision="0"
            :step="1"
            :max="254"
            :min="1"
            type="number"
          />
        </BkFormItem>
        <BkFormItem
          :label="t('超时时间(s)')"
          property="unhealthy.timeouts"
          :rules="countRangeRules"
        >
          <BkInput
            v-model="passive.unhealthy.timeouts"
            class="w-260px"
            :precision="0"
            :step="1"
            :max="254"
            :min="1"
            type="number"
          />
        </BkFormItem>
      </BkForm>
    </CheckboxCollapse>
  </div>
</template>

<script setup lang="ts">
import { Message, TagInput } from 'bkui-vue';
import CheckboxCollapse from './CheckboxCollapse.vue';
import {
  areAllHealthCheckStatusCodesValid,
  isValidHealthCheckStatusCode,
  isValidOptionalIntegerInRange,
  normalizeHealthCheckStatuses,
  sanitizeOptionalNumericField,
} from '../utils';
import type { IHealthCheck } from '@/types/backend';
import type { Component } from 'vue';
import {
  cloneDeep,
  isPlainObject,
} from 'lodash-es';

interface IFormInstance {
  validate: () => Promise<unknown>
  clearValidate: () => void
}

interface IProps {
  checks?: IHealthCheck['passive']
  disabled?: boolean
  disabledTips?: string
}

const enabled = defineModel<boolean>('enabled', { default: false });

const {
  checks = undefined,
  disabled = false,
  disabledTips = undefined,
} = defineProps<IProps>();

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkTagInput: Component = TagInput;

const { t } = useI18n();

const formRef = useTemplateRef<IFormInstance>('formRef');
const collapsed = shallowRef(true);

const createDefaultPassiveChecks = (): IHealthCheck['passive'] => ({
  type: 'http',
  healthy: {
    http_statuses: [200, 201, 202, 203, 204, 205, 206, 207, 208, 226, 300, 301, 302, 303, 304, 305, 306, 307, 308],
    successes: 5,
  },
  unhealthy: {
    http_statuses: [429, 500, 503],
    http_failures: 5,
    tcp_failures: 2,
    timeouts: 7,
  },
});

const passive = ref<IHealthCheck['passive']>(createDefaultPassiveChecks());

const httpStatusesRules = [
  {
    required: true,
    validator: (val: unknown) => Array.isArray(val) && val.length > 0,
    message: t('请至少输入一个状态码'),
    trigger: 'change',
  },
  {
    validator: (val: unknown) => areAllHealthCheckStatusCodesValid(val),
    message: t('HTTP 状态码须为 200-599 的整数'),
    trigger: 'change',
  },
];

const countRangeRules = [
  {
    validator: (val: unknown) => isValidOptionalIntegerInRange(val, 1, 254),
    message: t('请输入 {min} 到 {max} 之间的整数', {
      min: 1,
      max: 254,
    }),
    trigger: 'change',
  },
];

watch(() => checks, () => {
  if (checks && isPlainObject(checks)) {
    const cloned = cloneDeep(checks);
    const defaults = createDefaultPassiveChecks();
    // 保留后端省略的可选数值字段，不强行补齐；仅在嵌套对象整体缺失时提供默认状态码
    passive.value = {
      type: cloned.type ?? defaults.type,
      healthy: isPlainObject(cloned.healthy)
        ? { ...cloned.healthy }
        : { http_statuses: defaults.healthy.http_statuses },
      unhealthy: isPlainObject(cloned.unhealthy)
        ? { ...cloned.unhealthy }
        : { http_statuses: defaults.unhealthy.http_statuses },
    } as IHealthCheck['passive'];
  }
}, {
  immediate: true,
  deep: true,
});

watch(enabled, (isEnabled) => {
  if (!isEnabled) {
    formRef.value?.clearValidate();
  }
});

const tagValidator = (value: string) => {
  if (!isValidHealthCheckStatusCode(value)) {
    Message({
      theme: 'warning',
      message: t('{code} 不是合法的 HTTP 状态码', { code: value }),
    });
    return false;
  }

  return true;
};

// BkTagInput 仅接受 string[]，通过 computed 与后端 number[] 双向桥接并自动去重
const healthyStatusesModel = computed<string[]>({
  get: () => (passive.value.healthy.http_statuses ?? []).map(String),
  set: (values) => {
    passive.value.healthy.http_statuses = normalizeHealthCheckStatuses(values);
  },
});

const unhealthyStatusesModel = computed<string[]>({
  get: () => (passive.value.unhealthy.http_statuses ?? []).map(String),
  set: (values) => {
    passive.value.unhealthy.http_statuses = normalizeHealthCheckStatuses(values);
  },
});

const validate = async () => {
  if (!enabled.value || disabled) {
    return true;
  }
  try {
    await formRef.value?.validate();
    return true;
  }
  catch {
    collapsed.value = false;
    return false;
  }
};

defineExpose({
  validate,
  getValue: () => {
    const checks = cloneDeep(passive.value);
    const healthyRecord = checks.healthy as unknown as Record<string, unknown>;
    const unhealthyRecord = checks.unhealthy as unknown as Record<string, unknown>;

    sanitizeOptionalNumericField(healthyRecord, 'successes');
    sanitizeOptionalNumericField(unhealthyRecord, 'timeouts');

    if (checks.type === 'tcp') {
      delete checks.healthy.http_statuses;
      delete checks.unhealthy.http_statuses;
      delete checks.unhealthy.http_failures;
      sanitizeOptionalNumericField(unhealthyRecord, 'tcp_failures');
    }
    else {
      checks.healthy.http_statuses = normalizeHealthCheckStatuses(checks.healthy.http_statuses);
      checks.unhealthy.http_statuses = normalizeHealthCheckStatuses(checks.unhealthy.http_statuses);
      delete checks.unhealthy.tcp_failures;
      sanitizeOptionalNumericField(unhealthyRecord, 'http_failures');
    }
    return checks;
  },
});

</script>
