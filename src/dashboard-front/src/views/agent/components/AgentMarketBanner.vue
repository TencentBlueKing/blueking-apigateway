/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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
    <div
      v-if="visible"
      class="agent-market-banner relative rounded-2px"
    >
      <slot />
      <AgIcon
        name="icon-close"
        class="
          banner-close absolute top-12px right-12px z-1
          color-#979ba5 cursor-pointer bg-#f0f1f5 rounded-full hover:bg-#dcdee5
        "
        size="20"
        @click="emit('update:visible', false)"
      />
    </div>
  </div>
</template>

<script lang="ts" setup>
interface IProps {
  visible: boolean
}

defineProps<IProps>();

const emit = defineEmits<{
  'update:visible': [value: boolean]
}>();
</script>
