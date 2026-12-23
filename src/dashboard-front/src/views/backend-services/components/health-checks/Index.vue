<template>
  <div
    ref="rootRef"
    class="mt-18px"
  >
    <div
      class="text-14px line-height-22px flex items-center cursor-pointer color-#3a84ff mb-24px"
      @click="visible = !visible"
    >
      <span>{{ t('高级配置') }}</span>
      <AgIcon
        :class="{ 'rotate-180': visible }"
        color="#3a84ff"
        name="arrows-down"
        size="22"
      />
    </div>
    <div
      v-show="visible"
      class="mt-18px"
    >
      <BkFormItem :label="t('健康检查')">
        <ActiveChecks
          ref="active-checks"
          v-model:enabled="isActiveEnabled"
          :disabled="disabled"
          :checks="checks?.active"
          class="mt-18px mb-24px"
        />
        <PassiveChecks
          ref="passive-checks"
          v-model:enabled="isPassiveEnabled"
          :disabled="disabled || !isActiveEnabled"
          :checks="checks?.passive"
          :disabled-tips="passiveDisabledTips"
        />
      </BkFormItem>
    </div>
  </div>
</template>

<script setup lang="ts">
import ActiveChecks from './components/ActiveChecks.vue';
import PassiveChecks from './components/PassiveChecks.vue';
import type { IHealthCheck } from '@/services/source/backend-services.ts';
import { isPlainObject } from 'lodash-es';

interface IProps {
  checks?: IHealthCheck
  disabled?: boolean
}

const {
  checks = undefined,
  disabled = false,
} = defineProps<IProps>();

const { t } = useI18n();

const rootRef = useTemplateRef<HTMLElement>('rootRef');
const visible = shallowRef(false);
const activeChecksRef = useTemplateRef('active-checks');
const passiveChecksRef = useTemplateRef('passive-checks');

const isActiveEnabled = shallowRef(false);
const isPassiveEnabled = shallowRef(false);

const passiveDisabledTips = computed(() => {
  if (disabled) {
    return undefined;
  }
  return isActiveEnabled.value ? undefined : t('请先开启主动健康检查');
});

watch(() => checks, () => {
  if (checks && isPlainObject(checks)) {
    isActiveEnabled.value = checks.active !== undefined;
    isPassiveEnabled.value = checks.passive !== undefined;
  }
}, {
  immediate: true,
  deep: true,
});

watch(isActiveEnabled, () => {
  if (!isActiveEnabled.value) {
    isPassiveEnabled.value = false;
  }
}, { deep: true });

const scrollIntoView = () => {
  rootRef.value?.scrollIntoView?.({
    behavior: 'smooth',
    block: 'center',
  });
};

const validate = async () => {
  if (disabled || (!isActiveEnabled.value && !isPassiveEnabled.value)) {
    return true;
  }
  const activeValid = isActiveEnabled.value ? await activeChecksRef.value?.validate() ?? true : true;
  const passiveValid = isPassiveEnabled.value ? await passiveChecksRef.value?.validate() ?? true : true;
  const isValid = activeValid && passiveValid;
  if (!isValid) {
    visible.value = true;
  }
  return isValid;
};

defineExpose({
  validate,
  scrollIntoView,
  getValue: () => {
    const checks = {};
    if (isActiveEnabled.value) {
      Object.assign(checks, { active: activeChecksRef.value!.getValue() });
    }
    if (isPassiveEnabled.value) {
      Object.assign(checks, { passive: passiveChecksRef.value!.getValue() });
    }
    return Object.keys(checks).length > 0 ? checks : undefined;
  },
});

</script>
