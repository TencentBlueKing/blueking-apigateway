<template>
  <div class="release-sideslider">
    <BkSideslider
      v-model:is-show="isShow"
      :width="960"
      :title="`${t('资源详情')}【${info.name}】`"
      quick-close
      @hidden="emit('hidden')"
    >
      <template #default>
        <div class="sideslider-content">
          <p class="title mt-16px">
            {{ t('基本信息') }}
          </p>
          <BkContainer
            class="ag-kv-box"
            :col="14"
            :margin="6"
          >
            <BkRow v-if="isAIGateway">
              <BkCol :span="4">
                <label class="ag-key">{{ t('资源类型') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  <BkTag :theme="isModelProxy ? 'info' : 'default'">
                    {{ isModelProxy ? t('模型代理 API') : t('普通 API') }}
                  </BkTag>
                </div>
              </BkCol>
            </BkRow>

            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('资源名称') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource.name }}
                </div>
              </BkCol>
            </BkRow>

            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('资源地址') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource.path }}
                </div>
              </BkCol>
            </BkRow>

            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('描述') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource.description || '--' }}
                </div>
              </BkCol>
            </BkRow>

            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('标签') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value tags">
                  <template v-if="currentSource.gateway_label_ids?.length">
                    <BkTag
                      v-for="tag in matchedLabels"
                      :key="tag.id"
                    >
                      {{ tag.name }}
                    </BkTag>
                  </template>
                  <template v-else>
                    --
                  </template>
                </div>
              </BkCol>
            </BkRow>

            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ gatewayStore.isResourceAuthV2 ? t('认证类型') : t('认证方式') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ getAuthTypeLabel(authConfig, t, gatewayStore.isResourceAuthV2) }}
                </div>
              </BkCol>
            </BkRow>

            <!-- 只有打开“用户认证”才展示用户认证方式 -->
            <template v-if="authConfig?.auth_verified_required">
              <BkRow>
                <BkCol :span="4">
                  <label class="ag-key">{{ gatewayStore.isResourceAuthV2 ? t('用户认证方式') : t('个人令牌') }}:</label>
                </BkCol>
                <BkCol :span="10">
                  <div class="ag-value">
                    {{ getUserAuthMethodsLabel(authConfig, t, gatewayStore.isResourceAuthV2) }}
                  </div>
                </BkCol>
              </BkRow>
            </template>

            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('是否公开') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource?.is_public ? t('是') : t('否') }}
                </div>
              </BkCol>
            </BkRow>

            <BkRow v-if="canAllowApplyPermission(Boolean(currentSource?.is_public), authConfig)">
              <BkCol :span="4">
                <label class="ag-key">{{ t('允许申请权限') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource?.allow_apply_permission ? t('是') : t('否') }}
                </div>
              </BkCol>
            </BkRow>

            <BkRow v-if="canConfigureResourcePerm(authConfig)">
              <BkCol :span="4">
                <label class="ag-key">{{ t('校验应用权限') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ authConfig?.resource_perm_required ? t('是') : t('否') }}
                </div>
              </BkCol>
            </BkRow>
          </BkContainer>

          <p
            class="title mt-16px"
          >
            {{ t('请求配置') }}
          </p>
          <BkContainer
            class="ag-kv-box"
            :col="14"
            :margin="6"
          >
            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('请求方法') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  <BkTag :theme="getMethodTheme(currentSource.method)">
                    {{ currentSource.method }}
                  </BkTag>
                </div>
              </BkCol>
            </BkRow>

            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('请求路径') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource.path }}
                </div>
              </BkCol>
            </BkRow>

            <BkRow v-if="!isModelProxy">
              <BkCol :span="4">
                <label class="ag-key">{{ t('启用 Websocket') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource.enable_websocket ? t('是') : t('否') }}
                </div>
              </BkCol>
            </BkRow>
          </BkContainer>

          <template v-if="!isModelProxy">
            <p class="title">
              {{ t('请求参数') }}
            </p>
            <div>
              <BkContainer
                v-if="isNoneSchema"
                class="ag-kv-box pb-24px"
                :col="14"
                :margin="6"
              >
                <BkRow class="mb-0!">
                  <BkCol :span="4">
                    <label class="ag-key invisible">
                      {{ t('请求方法') }}
                    </label>
                  </BkCol>
                  <BkCol :span="10">
                    <div class="ag-value">
                      {{ t('该资源无请求参数') }}
                    </div>
                  </BkCol>
                </BkRow>
              </BkContainer>
              <RequestParams
                v-else
                :detail="currentSource"
                readonly
              />
            </div>
          </template>

          <p class="title mt-16px">
            {{ isModelProxy ? t('模型服务配置') : t('后端配置') }}
          </p>
          <BkContainer
            class="ag-kv-box"
            :col="14"
            :margin="6"
          >
            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ isModelProxy ? t('模型服务') : t('后端配置') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{
                    currentSource?.proxy?.backend?.name
                  }}
                </div>
              </BkCol>
            </BkRow>

            <template v-if="!isModelProxy">
              <BkRow>
                <BkCol :span="4">
                  <label class="ag-key">{{ t('请求方法') }}:</label>
                </BkCol>
                <BkCol :span="10">
                  <div class="ag-value">
                    <BkTag :theme="getMethodTheme(currentSource?.proxy?.config?.method)">
                      {{ currentSource?.proxy?.config?.method }}
                    </BkTag>
                  </div>
                </BkCol>
              </BkRow>

              <BkRow v-if="currentSource?.proxy?.config?.timeout !== 0">
                <BkCol :span="4">
                  <label class="ag-key">{{ t('自定义超时时间') }}:</label>
                </BkCol>
                <BkCol :span="10">
                  <div class="ag-value">
                    {{ currentSource?.proxy?.config?.timeout }}
                  </div>
                </BkCol>
              </BkRow>

              <BkRow>
                <BkCol :span="4">
                  <label class="ag-key">{{ t('请求路径') }}:</label>
                </BkCol>
                <BkCol :span="10">
                  <div class="ag-value">
                    {{
                      currentSource?.proxy?.config?.path
                    }}
                  </div>
                </BkCol>
              </BkRow>
            </template>
          </BkContainer>

          <template v-if="!isModelProxy">
            <p class="title">
              {{ t('响应参数') }}
            </p>
            <div>
              <ResponseParams
                v-if="Object.keys(currentSource.openapi_schema?.responses || {}).length"
                :detail="currentSource"
                readonly
              />
              <BkContainer
                v-else
                class="ag-kv-box pb-24px"
                :col="14"
                :margin="6"
              >
                <BkRow class="mb-0!">
                  <BkCol :span="4">
                    <label class="ag-key invisible">
                      {{ t('响应参数') }}
                    </label>
                  </BkCol>
                  <BkCol :span="10">
                    <div class="ag-value">
                      {{ t('该资源无响应参数') }}
                    </div>
                  </BkCol>
                </BkRow>
              </BkContainer>
            </div>
          </template>

          <p class="title mt-16px">
            {{ t('文档') }}
          </p>
          <BkContainer
            class="ag-kv-box"
            :col="14"
            :margin="6"
          >
            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('中文文档更新时间') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource?.doc_updated_time?.zh || '--' }}
                </div>
              </BkCol>
            </BkRow>
            <BkRow>
              <BkCol :span="4">
                <label class="ag-key">{{ t('英文文档更新时间') }}:</label>
              </BkCol>
              <BkCol :span="10">
                <div class="ag-value">
                  {{ currentSource?.doc_updated_time?.en || '--' }}
                </div>
              </BkCol>
            </BkRow>
          </BkContainer>

          <template
            v-for="plugin in currentSource.plugins"
            :key="plugin.id"
          >
            <p class="title plugin-display">
              {{ t('插件') }}: {{ plugin.name }}
            </p>
            <ConfigDisplayTable :plugin="plugin" />
          </template>
        </div>
      </template>
    </BkSideslider>
  </div>
</template>

<script lang="ts" setup>
import { getLabelList } from '@/services/source/gateway/label';
import { getMethodTheme } from '@/enums';
import { useGateway } from '@/stores/useGateway';
import {
  canAllowApplyPermission,
  canConfigureResourcePerm,
  getAuthTypeLabel,
  getUserAuthMethodsLabel,
  parseResourceAuthConfig,
} from '@/utils/auth-config';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import type {
  IResourceVersionProxyConfig,
  IResourceVersionRetrieveOutput,
} from '@/services/types/gateway/resource-version';
import ConfigDisplayTable from '@/components/plugin/plugin-manage/config-display/Index.vue';
import ResponseParams from '@/views/resource-management/components/response-params/Index.vue';
import RequestParams from '@/views/resource-management/components/request-params/Index.vue';

type IGatewayLabelItem = IExtractApiReturn<typeof getLabelList>[number];
type IVersionResourceItem = IResourceVersionRetrieveOutput['resources'][number];

type IRequestDetailProp = NonNullable<InstanceType<typeof RequestParams>['$props']['detail']>;
type IOpenApiSchemaWithFlag = NonNullable<IRequestDetailProp['openapi_schema']> & {
  none_schema?: boolean
};

interface IParsedResourceDetail extends Omit<Partial<IVersionResourceItem>, 'proxy' | 'openapi_schema'> {
  proxy?: Omit<IVersionResourceItem['proxy'], 'config'> & {
    config?: IResourceVersionProxyConfig
  }
  openapi_schema?: IOpenApiSchemaWithFlag
}

interface IProps {
  info: Partial<IVersionResourceItem>
}

const { info } = defineProps<IProps>();

const emit = defineEmits<{ hidden: [void] }>();

const { t } = useI18n();
const route = useRoute();
const gatewayStore = useGateway();

const isShow = ref(false);
const currentSource = ref<IParsedResourceDetail>({});

// 网关标签
const labels = ref<IGatewayLabelItem[]>([]);

// 当前资源已绑定的标签列表
const matchedLabels = computed(() => {
  const labelIds = currentSource.value.gateway_label_ids;
  if (!labelIds?.length) {
    return [];
  }
  return labels.value.filter(label => labelIds.includes(label.id));
});

// 网关id
const apigwId = computed(() => +route.params.id);

const authConfig = computed(() => parseResourceAuthConfig(info.contexts?.resource_auth?.config));

const isAIGateway = computed(() => gatewayStore.isAIGateway);

const isModelProxy = computed(() => currentSource.value.kind === 'ai');

const isNoneSchema = computed(() =>
  !Object.keys(currentSource.value.openapi_schema ?? {})?.length || currentSource.value?.openapi_schema?.none_schema,
);

watch(
  () => info,
  () => {
    getInfo();
  },
);

// 获取详情数据
const getInfo = () => {
  if (!info) return;
  const rawProxy = info.proxy;
  let parsedConfig: IResourceVersionProxyConfig | undefined;
  if (rawProxy?.config) {
    parsedConfig = typeof rawProxy.config === 'string'
      ? JSON.parse(rawProxy.config) as IResourceVersionProxyConfig
      : {};
  }
  currentSource.value = {
    ...info,
    openapi_schema: info.openapi_schema as unknown as IOpenApiSchemaWithFlag | undefined,
    proxy: rawProxy
      ? {
        ...rawProxy,
        config: parsedConfig ?? {},
      }
      : undefined,
  };
};
getInfo();

// 显示侧边栏
const showSideslider = () => {
  isShow.value = true;
};

const getLabels = async () => {
  labels.value = await getLabelList(apigwId.value);
};
getLabels();

defineExpose({ showSideslider });

</script>

<style lang="scss" scoped>
.sideslider-content {
  box-sizing: border-box;
  width: 100%;
  padding: 24px 24px 12px;
  overflow-y: auto;

  .log-name {
    font-size: 12px;
    font-weight: 700;
    color: #63656e;
  }

  .title {
    padding-bottom: 10px;
    margin-bottom: 17px;
    font-size: 13px;
    font-weight: bold;
    color: #63656e;
    border-bottom: 1px solid #dcdee5;

    &.plugin-display {
      padding-bottom: 0;
      margin-top: 36px;
      margin-bottom: 6px;
      border-bottom: none;
    }
  }

  .ag-kv-box {
    .bk-grid-row {
      margin-bottom: 12px;
    }

    .ag-key {
      display: block;
      padding-right: 0;
      font-size: 14px;
      color: #63656e;
      text-align: right;
    }

    .ag-value {
      font-size: 14px;
      color: #313238;

      &.tags {
        display: flex;
        flex-wrap: wrap;
        gap: 4px;
      }
    }
  }
}
</style>

<!-- eslint-disable-next-line vue/enforce-style-attribute -- 覆盖侧滑抽屉内折叠面板样式 -->
<style lang="scss">
.sideslider-rg-version-collapse .bk-collapse-source {
  .bk-collapse-header {
    background-color: #f0f1f5;
  }

  .bk-collapse-content {
    padding: 12px 0 24px;
  }
}
</style>
