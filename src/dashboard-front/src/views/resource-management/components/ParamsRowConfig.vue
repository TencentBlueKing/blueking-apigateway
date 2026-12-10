<template>
  <div class="pr-4px">
    <BkPopover
      trigger="click"
      theme="light"
      width="300"
      :disabled="disabled"
      @after-hidden="onPopoverHidden"
    >
      <div
        v-bk-tooltips="{content:t('枚举值'), disabled:disabled}"
        class="row-config-icon"
        :class="{'is-disabled': disabled}"
      >
        <AgIcon
          name="settings"
          size="14"
        />
      </div>
      <template #content>
        <div class="min-w-280px py-8px px-0">
          <div class="flex gap-6px items-center">
            <span class="text-12px color-#63656e">{{ t('枚举值') }}</span>
            <BkSwitcher
              v-model="enums.enabled"
              theme="primary"
              size="small"
            />
          </div>
          <div
            v-if="enums.enabled"
            class="mt-8px"
          >
            <BkTagInput
              v-model="enums.values"
              :copyable="false"
              :list="[]"
              :placeholder="t('输入枚举值并按 Enter 添加')"
              allow-create
              has-delete-icon
              allow-auto-match
            />
          </div>
        </div>
      </template>
    </BkPopover>
  </div>
</template>

<script setup lang="ts">
import { isEqual } from 'lodash-es';

export interface IConfig { enums: IEnumConfig }

interface IEnumConfig {
  enabled: boolean
  values: (string | number)[]
}

interface IProps {
  row: {
    [key: string]: unknown
    type: string
    enum?: (string | number)[]
  }
}

interface IEmits { change: [config: IConfig] }

const { row } = defineProps<IProps>();

const emit = defineEmits<IEmits>();

const { t } = useI18n();

const enums = ref<IEnumConfig>({
  enabled: false,
  values: [],
});

const disabled = computed(() => ['array', 'object', 'boolean'].includes(row?.type || ''));

watch(
  () => row.enum,
  () => {
    if (row.enum?.length) {
      enums.value = {
        enabled: true,
        values: [...row.enum],
      };
    }
    else {
      enums.value = {
        enabled: false,
        values: [],
      };
    }
  },
  {
    immediate: true,
    deep: true,
  },
);

const onPopoverHidden = () => {
  if (isEqual(enums.value, row.enum)) {
    return;
  }
  emit('change', { enums: enums.value });
};

</script>

<style lang="scss" scoped>
.row-config-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 4px;
  color: var(--ag-text-muted);
  cursor: pointer;
  background: transparent;
  border-radius: var(--ag-radius-sm);
  transition: all var(--ag-transition-base);

  &:hover {
    color: var(--ag-color-primary);
    background: var(--ag-color-primary-light);
  }

  &:active {
    color: #2b6acf;
    background: #ccddf9;
  }

  &.is-disabled {
    cursor: not-allowed;

    &:hover {
      color: var(--ag-text-inverse);
      background: var(--ag-border-color);
    }
  }
}

</style>
