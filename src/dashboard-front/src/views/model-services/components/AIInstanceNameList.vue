<template>
  <div class="ai-instance-name-list">
    <div
      v-for="instance in instanceList"
      :key="instance.key"
      class="instance-row"
    >
      <BkTag
        size="small"
        class="role-tag"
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
.ai-instance-name-list {
  min-width: 0;
  padding: 2px 0;
}

.instance-row {
  display: flex;
  gap: 8px;
  align-items: center;
  line-height: 20px;
}

.role-tag {
  flex-shrink: 0;
}

.instance-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
