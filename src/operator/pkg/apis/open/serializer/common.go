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

// Package serializer  ...
package serializer

import "operator/pkg/entity"

// ResourceList copies the stage resources for diagnostics and omits private keys
// and plugin configuration. The data-plane cache shares the nested entities.
func ResourceList(resources map[string]*entity.ApisixStageResource) map[string]*entity.ApisixStageResource {
	result := make(map[string]*entity.ApisixStageResource, len(resources))
	for stageKey, stage := range resources {
		response := entity.NewEmptyApisixConfiguration()
		for id, route := range stage.Routes {
			diagnostic := *route
			diagnostic.Plugins = pluginNames(route.Plugins)
			diagnostic.Upstream = diagnosticUpstream(route.Upstream)
			response.Routes[id] = &diagnostic
		}
		for id, service := range stage.Services {
			diagnostic := *service
			diagnostic.Plugins = pluginNames(service.Plugins)
			diagnostic.Upstream = diagnosticUpstream(service.Upstream)
			response.Services[id] = &diagnostic
		}
		for id, ssl := range stage.SSLs {
			diagnostic := *ssl
			diagnostic.Key = ""
			diagnostic.Keys = nil
			response.SSLs[id] = &diagnostic
		}
		result[stageKey] = response
	}
	return result
}

func diagnosticUpstream(upstream *entity.UpstreamDef) *entity.UpstreamDef {
	if upstream == nil || upstream.TLS == nil {
		return upstream
	}
	diagnostic := *upstream
	tls := *upstream.TLS
	tls.ClientKey = ""
	diagnostic.TLS = &tls
	return &diagnostic
}

func pluginNames(plugins map[string]any) map[string]any {
	if len(plugins) == 0 {
		return nil
	}
	names := make(map[string]any, len(plugins))
	for name := range plugins {
		names[name] = struct{}{}
	}
	return names
}
