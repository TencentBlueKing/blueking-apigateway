<template>
  <div>
    <CheckboxCollapse
      v-model="enabled"
      v-model:collapsed="collapsed"
      :name="t('主动检查')"
      :desc="t('通过预设的探针类型，主动探测上游节点的存活性')"
      :disabled="disabled"
    >
      <BkForm
        ref="formRef"
        :model="active"
        form-type="vertical"
      >
        <BkFormItem
          :label="t('类型')"
          property="type"
        >
          <BkRadioGroup v-model="active.type">
            <BkRadio label="http" />
            <BkRadio label="https" />
            <BkRadio label="tcp" />
          </BkRadioGroup>
        </BkFormItem>
        <BkFormItem
          v-if="active.type === 'https'"
          :label="t('是否检查证书')"
          property="https_verify_certificate"
        >
          <BkRadioGroup v-model="active.https_verify_certificate">
            <BkRadio label>
              {{ t('是') }}
            </BkRadio>
            <BkRadio :label="false">
              {{ t('否') }}
            </BkRadio>
          </BkRadioGroup>
        </BkFormItem>
        <BkFormItem
          :label="t('超时时间(s)')"
          property="timeout"
          :rules="minOneRules"
        >
          <BkInput
            v-model="active.timeout"
            class="w-260px"
            :precision="0"
            :min="1"
            :step="1"
            type="number"
          />
        </BkFormItem>
        <BkFormItem
          :label="t('并行数量')"
          property="concurrency"
          :rules="concurrencyRules"
        >
          <BkInput
            v-model="active.concurrency"
            class="w-260px"
            :precision="0"
            :min="1"
            :max="100"
            :step="1"
            type="number"
          />
        </BkFormItem>
        <BkFormItem
          v-if="active.type !== 'tcp'"
          :label="t('健康检查.请求路径')"
          property="http_path"
        >
          <BkInput
            v-model="active.http_path"
          />
        </BkFormItem>

        <h3 class="text-14px color-#313238 font-700 line-height-18px mb-16px">
          {{ t('健康状态') }}
        </h3>

        <BkFormItem
          :label="t('间隔时间(s)')"
          property="healthy.interval"
          :rules="minOneRules"
        >
          <BkInput
            v-model="active.healthy.interval"
            class="w-260px"
            :precision="0"
            :min="1"
            :step="1"
            type="number"
          />
        </BkFormItem>
        <BkFormItem
          v-if="active.type !== 'tcp'"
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
            v-model="active.healthy.successes"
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
          :label="t('间隔时间(s)')"
          property="unhealthy.interval"
          :rules="minOneRules"
        >
          <BkInput
            v-model="active.unhealthy.interval"
            class="w-260px"
            :precision="0"
            :min="1"
            :step="1"
            type="number"
          />
        </BkFormItem>
        <BkFormItem
          v-if="active.type !== 'tcp'"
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
          v-if="active.type === 'tcp'"
          :label="t('失败次数')"
          property="unhealthy.tcp_failures"
          :rules="countRangeRules"
        >
          <BkInput
            v-model="active.unhealthy.tcp_failures"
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
            v-model="active.unhealthy.http_failures"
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
            v-model="active.unhealthy.timeouts"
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
  checks?: IHealthCheck['active']
  disabled?: boolean
}

const enabled = defineModel<boolean>('enabled', { default: false });

const {
  checks = undefined,
  disabled = false,
} = defineProps<IProps>();

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkTagInput: Component = TagInput;

const { t } = useI18n();

const formRef = useTemplateRef<IFormInstance>('formRef');
const collapsed = shallowRef(true);

const createDefaultActiveChecks = (): IHealthCheck['active'] => ({
  type: 'http',
  timeout: 1,
  concurrency: 10,
  http_path: '/',
  https_verify_certificate: true,
  healthy: {
    http_statuses: [200, 302],
    successes: 2,
    interval: 1,
  },
  unhealthy: {
    http_statuses: [429, 404, 500, 501, 502, 503, 504, 505],
    http_failures: 5,
    tcp_failures: 2,
    timeouts: 3,
    interval: 1,
  },
});

const active = ref<IHealthCheck['active']>(createDefaultActiveChecks());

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

const minOneRules = [
  {
    validator: (val: unknown) => isValidOptionalIntegerInRange(val, 1),
    message: t('请输入大于等于 {min} 的整数', { min: 1 }),
    trigger: 'change',
  },
];

const concurrencyRules = [
  {
    validator: (val: unknown) => isValidOptionalIntegerInRange(val, 1, 100),
    message: t('请输入 {min} 到 {max} 之间的整数', {
      min: 1,
      max: 100,
    }),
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
    const defaults = createDefaultActiveChecks();
    // 保留后端省略的可选数值字段，不强行补齐；仅在嵌套对象整体缺失时提供默认状态码
    active.value = {
      type: cloned.type ?? defaults.type,
      timeout: cloned.timeout,
      concurrency: cloned.concurrency,
      http_path: cloned.http_path,
      https_verify_certificate: cloned.https_verify_certificate ?? defaults.https_verify_certificate,
      healthy: isPlainObject(cloned.healthy)
        ? { ...cloned.healthy }
        : { http_statuses: defaults.healthy.http_statuses },
      unhealthy: isPlainObject(cloned.unhealthy)
        ? { ...cloned.unhealthy }
        : { http_statuses: defaults.unhealthy.http_statuses },
    } as IHealthCheck['active'];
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
  get: () => (active.value.healthy.http_statuses ?? []).map(String),
  set: (values) => {
    active.value.healthy.http_statuses = normalizeHealthCheckStatuses(values);
  },
});

const unhealthyStatusesModel = computed<string[]>({
  get: () => (active.value.unhealthy.http_statuses ?? []).map(String),
  set: (values) => {
    active.value.unhealthy.http_statuses = normalizeHealthCheckStatuses(values);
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
    const checks = cloneDeep(active.value);
    const checksRecord = checks as unknown as Record<string, unknown>;
    const healthyRecord = checks.healthy as unknown as Record<string, unknown>;
    const unhealthyRecord = checks.unhealthy as unknown as Record<string, unknown>;

    sanitizeOptionalNumericField(checksRecord, 'timeout');
    sanitizeOptionalNumericField(checksRecord, 'concurrency');
    sanitizeOptionalNumericField(healthyRecord, 'interval');
    sanitizeOptionalNumericField(healthyRecord, 'successes');
    sanitizeOptionalNumericField(unhealthyRecord, 'interval');
    sanitizeOptionalNumericField(unhealthyRecord, 'timeouts');

    if (checks.type === 'tcp') {
      delete checks.http_path;
      delete checks.healthy.http_statuses;
      delete checks.unhealthy.http_statuses;
      delete checks.unhealthy.http_failures;
      sanitizeOptionalNumericField(unhealthyRecord, 'tcp_failures');
    }
    else {
      if (checks.http_path === undefined || checks.http_path === '') {
        delete checks.http_path;
      }
      checks.healthy.http_statuses = normalizeHealthCheckStatuses(checks.healthy.http_statuses);
      checks.unhealthy.http_statuses = normalizeHealthCheckStatuses(checks.unhealthy.http_statuses);
      delete checks.unhealthy.tcp_failures;
      sanitizeOptionalNumericField(unhealthyRecord, 'http_failures');
    }
    if (checks.type !== 'https') {
      delete checks.https_verify_certificate;
    }
    return checks;
  },
});

</script>
