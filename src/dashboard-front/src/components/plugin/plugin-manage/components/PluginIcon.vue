<template>
  <span
    class="plugin-icon"
    :style="iconContainerStyle"
    aria-hidden="true"
  >
    <AgIcon
      v-if="icon"
      :name="icon"
      :size="iconSize"
      svg
    />
    <span
      v-else
      class="plugin-initial"
      :style="initialStyle"
    >
      {{ initial }}
    </span>
  </span>
</template>

<script lang="ts" setup>
import { PLUGIN_ICONS } from '@/constants';

interface IProps {
  code?: string
  size?: number | string
}

const { code = '', size = 48 } = defineProps<IProps>();

const DEFAULT_ICON_SIZE = 48;

const icon = computed(() => PLUGIN_ICONS.get(code));
const initial = computed(() => code.replace(/^bk-/, '').charAt(0).toUpperCase());
const normalizedSize = computed(() => {
  const numericSize = Number(size);
  return Number.isFinite(numericSize) && numericSize > 0 ? numericSize : DEFAULT_ICON_SIZE;
});
const iconSize = computed(() => String(normalizedSize.value));
const iconContainerStyle = computed(() => {
  const px = `${normalizedSize.value}px`;
  return {
    flexBasis: px,
    width: px,
    height: px,
  };
});
const initialStyle = computed(() => ({
  fontSize: `${Math.max(12, Math.round(normalizedSize.value * 0.5))}px`,
}));
</script>

<style lang="scss" scoped>
.plugin-icon {
  display: inline-flex;
  flex-grow: 0;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  line-height: 1;
}

.plugin-initial {
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  font-weight: 700;
  color: var(--ag-color-primary);
  background-color: #e2edfd;
  border-radius: var(--ag-radius-full);
}
</style>
