<template>
  <div class="checkbox-collapse">
    <div class="header">
      <div
        v-bk-tooltips="disabledTooltipOptions"
        class="prefix"
      >
        <BkCheckbox
          v-model="enabled"
          :disabled="disabled"
          @change="handleCheckboxChanged"
        />
      </div>
      <div
        class="header-trigger"
        :class="{ 'is-disabled': disabled }"
        @click="handleTitleClicked"
      >
        <div class="title">
          <div class="name">
            {{ name }}
          </div>
          <div class="desc">
            <BkOverflowTitle
              resizeable
              type="tips"
            >
              {{ desc }}
            </BkOverflowTitle>
          </div>
        </div>
        <div
          v-bk-tooltips="disabledTooltipOptions"
          class="suffix transition-transform"
          :class="{
            '-rotate-90': collapsed,
            'is-disabled': disabled,
          }"
          :aria-disabled="disabled"
        >
          <AgIcon
            name="down-shape"
            size="10"
          />
        </div>
      </div>
    </div>
    <div
      v-show="!collapsed"
      class="content"
    >
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">

interface IProps {
  name?: string
  desc?: string
  disabled?: boolean
  disabledTips?: string
}

const enabled = defineModel<boolean>({ default: false });

const collapsed = defineModel<boolean>('collapsed', { default: true });

const {
  name = '',
  desc = '',
  disabled = false,
  disabledTips = undefined,
} = defineProps<IProps>();

const { t } = useI18n();

const disabledTooltipOptions = computed(() => ({
  content: disabledTips || t('当前只有一个后端服务地址，存在多个后端服务地址才可以配置健康检查'),
  disabled: !disabled,
}));

watch(() => disabled, () => {
  if (disabled) {
    collapsed.value = true;
  }
});

const handleCheckboxChanged = (checked: boolean) => {
  collapsed.value = !checked;
};

const handleTitleClicked = () => {
  if (disabled) {
    collapsed.value = true;
    return;
  }
  collapsed.value = !collapsed.value;
};

</script>

<style scoped lang="scss">
.checkbox-collapse {
  width: 100%;

  .header {
    display: flex;
    align-items: center;
    height: 40px;
    padding-left: 8px;
    background: var(--ag-bg-subtle);
    border: 1px solid var(--ag-border-color);
    border-radius: var(--ag-radius-sm);

    .prefix {
      display: flex;
      align-items: center;
      justify-content: center;
      padding-right: 8px;
    }

    .header-trigger {
      display: flex;
      flex: 1;
      align-items: center;
      min-width: 0;
      height: 100%;
      cursor: pointer;

      &.is-disabled {
        cursor: not-allowed;
      }
    }

    .title {
      display: flex;
      flex: 1;
      align-items: center;
      min-width: 0;

      .name {
        flex-shrink: 0;
        margin-right: 12px;
        font-size: var(--ag-font-size-base);
        font-weight: 700;
        line-height: 20px;
        color: var(--ag-text-secondary);
      }

      .desc {
        flex: 1;
        min-width: 0;
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
        color: var(--ag-text-secondary);
      }
    }

    .suffix {
      display: flex;
      flex-shrink: 0;
      align-items: center;
      justify-content: center;
      padding: 8px;
      margin-left: auto;
      color: var(--ag-text-muted);

      &.is-disabled {
        color: var(--ag-text-disabled);
        cursor: not-allowed;
      }
    }
  }

  .content {
    padding: 16px 32px;
    background-color: var(--ag-bg-surface);
    border: 1px solid var(--ag-border-color);
    border-top: none;
    border-radius: var(--ag-radius-sm);
  }
}

</style>
