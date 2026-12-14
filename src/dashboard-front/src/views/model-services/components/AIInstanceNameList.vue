<template>
  <div class="min-w-0 py-2px px-0">
    <div
      v-for="instance in instanceList"
      :key="instance.key"
      class="instance-row"
    >
      <BkTag
        size="small"
        class="shrink-0"
        :theme="instance.role === 'primary' ? 'info' : 'warning'"
      >
        {{ instance.role === 'primary' ? t('主') : t('备') }}
      </BkTag>
      <span
        class="instance-name"
        :title="instance.name"
      >{{ instance.name }}</span>
    </div>
    <span v-if="!instanceList.length">--</span>
  </div>
</template>

<script setup lang="ts">
import {
  type IStageAIBackendConfigOutput,
  getAIBackendInstanceDisplayList,
} from '@/views/model-services/utils/ai-backend-config.ts';

interface IProps {
  // 来自接口的已保存配置，后端保证正常数据至少包含一个有名称的实例
  config?: IStageAIBackendConfigOutput | null
}

const { config = null } = defineProps<IProps>();

const { t } = useI18n();

const instanceList = computed(() => getAIBackendInstanceDisplayList(config));
</script>

<style lang="scss" scoped>
.instance-row {
  display: flex;
  gap: 8px;
  align-items: center;
  line-height: 20px;
}

.instance-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
