/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 *
 *     http://opensource.org/licenses/MIT
 *
 * Unless required by applicable law or agreed to in writing, software distributed under
 * the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
 * either express or implied. See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * We undertake not to change the open source license (MIT license) applicable
 * to the current version of the project delivered to anyone in the future.
 */

<template>
  <div>
    <BkSideslider
      v-model:is-show="renderShow"
      width="640"
      :title="t('查看插件')"
      quick-close
      @hidden="handleHidden"
    >
      <template #default>
        <div class="collapse-wrap">
          <BkCollapse
            v-model="activeIndex"
            class="collapse-cls"
            use-card-theme
          >
            <BkCollapsePanel
              v-for="plugin in plugins"
              :key="plugin.type"
              :name="plugin.name || plugin.type"
            >
              <template #header>
                <div class="panel-header">
                  <AngleUpFill
                    :class="[activeIndex?.includes(plugin.type) ? 'panel-header-show' : 'panel-header-hide']"
                  />
                  <div class="title">
                    {{ plugin.name || plugin.type }}
                  </div>
                </div>
              </template>
              <template #content>
                <article class="p-24px">
                  {{ parseYaml(plugin.yaml) }}
                </article>
              </template>
            </BkCollapsePanel>
          </BkCollapse>
        </div>
      </template>
    </BkSideslider>
  </div>
</template>

<script setup lang="ts">
import { AngleUpFill } from 'bkui-vue/lib/icon';
import { parse as parseYamlDocument } from 'yaml';

type PluginType = {
  id?: number
  name?: string
  type: string
  yaml: string
};

interface IProps {
  isSliderShow?: boolean
  plugins?: PluginType[]
}

const {
  isSliderShow = false,
  plugins = [],
} = defineProps<IProps>();

const emits = defineEmits<{ 'on-hidden': [] }>();

const { t } = useI18n();

const activeIndex = computed(() => plugins.map(plugin => plugin.type));
const renderShow = ref(isSliderShow);

const handleHidden = () => {
  renderShow.value = false;
  emits('on-hidden');
};

const parseYaml = (yamlStr: string) => {
  try {
    return (yamlStr && typeof yamlStr === 'string')
      // 对齐原 js-yaml { json: true } 语义：允许重复键并支持 << 合并键
      ? JSON.stringify(parseYamlDocument(yamlStr, {
        merge: true,
        uniqueKeys: false,
      }))
      : '{}';
  }
  catch {
    return yamlStr;
  }
};

watch(() => isSliderShow, (val: boolean) => {
  renderShow.value = val;
});

</script>

<style scoped lang="scss">
:deep(.bk-modal-content) {
  background-color: var(--ag-bg-page);
}

.collapse-wrap {
  padding: 24px 24px 0;

  :deep(.collapse-cls) {
    margin-bottom: 52px;

    .bk-collapse-item {
      margin-bottom: 16px;
      background: var(--ag-bg-surface);
      box-shadow: var(--ag-shadow-card);
    }
  }

  .panel-header {
    display: flex;
    align-items: center;
    padding: 24px;
    cursor: pointer;

    .title {
      margin-left: 8px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-primary);
    }

    .panel-header-show {
      transform: rotate(0deg);
      transition: var(--ag-transition-base);
    }

    .panel-header-hide {
      transform: rotate(-90deg);
      transition: var(--ag-transition-base);
    }
  }

  :deep(.bk-collapse-content) {
    padding-top: 0 !important;
    padding-left: 0 !important;
  }
}

:deep(.bk-modal-body),
:deep(.bk-sideslider-footer) {
  background-color: var(--ag-bg-page);
}
</style>
