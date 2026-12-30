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
  <BkDialog
    v-model:is-show="isShow"
    :title="dialogTitle"
    width="640"
    theme="primary"
    dialog-type="show"
    quick-close
    render-directive="if"
    class="skill-install-dialog"
    @closed="handleClosed"
  >
    <div class="skill-install-dialog-body">
      <SkillGetGuide
        v-if="skill"
        :skill="skill"
        :show-title="false"
        flush-body
        @download-zip="handleDownload"
      />
      <div
        v-else
        class="h-full flex items-center justify-center"
      >
        <BkLoading :loading="loading" />
      </div>
    </div>
  </BkDialog>
</template>

<script lang="ts" setup>
import { Message } from 'bkui-vue';
import { locale, t } from '@/locales';
import { downloadSkill, getSkillDetail } from '@/services/source/skill';
import { getRequestErrorMessage } from '@/utils/error';
import { type IMarketSkillView, skillView } from '@/types/skill';
import SkillGetGuide from '@/views/agent/components/SkillGetGuide.vue';

const isShow = ref(false);
const skillId = ref('');
// 卡片上的名称，详情返回前先用它拼标题，避免标题里名字为空
const skillName = ref('');

// 安装信息依赖详情接口的免登录下载地址，快速切换 Skill 时自动丢弃过期响应
const {
  data: skill,
  loading,
  run: loadSkill,
  reset: resetSkill,
} = useAgRequest(
  async (id: string): Promise<IMarketSkillView> => skillView(await getSkillDetail(id), locale.value),
  {
    immediate: false,
    keepPreviousData: false,
    onError: async (error) => {
      isShow.value = false;
      Message({
        theme: 'error',
        message: await getRequestErrorMessage(error, t('系统错误')),
      });
    },
  },
);

// 标题带上 Skill 展示名，依次回退到卡片名称、skill_id，保证标题不会为空
const dialogTitle = computed(() => t('安装「{name}」', {
  name: skill.value?.title || skillName.value || skillId.value,
}));

const handleDownload = async () => {
  try {
    await downloadSkill(skillId.value);
  }
  catch (error) {
    Message({
      theme: 'error',
      message: await getRequestErrorMessage(error, t('系统错误')),
    });
  }
};

// 列表、市场卡片通过 ref 调用：传入 skill_id 与卡片名称打开安装说明
const show = (id: string, name = '') => {
  skillId.value = id;
  skillName.value = name;
  isShow.value = true;
  loadSkill(id);
};

const handleClosed = () => {
  resetSkill();
};

defineExpose({ show });
</script>

<style lang="scss" scoped>
.skill-install-dialog {
  &-body {
    height: 100%;

    :deep(.borderless-tabs) {
      padding: 0;
    }
  }
}
</style>
