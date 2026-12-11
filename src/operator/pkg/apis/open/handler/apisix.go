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

// Package handler  ...
package handler

import (
	"fmt"
	"net/http"

	"github.com/gin-gonic/gin"

	"operator/pkg/apis/open/serializer"
	"operator/pkg/biz"
	"operator/pkg/entity"
	"operator/pkg/utils"
)

// ApisixList 查询 apisix 当前环境的资源列表
func (r *ResourceHandler) ApisixList(c *gin.Context) {
	var req serializer.ApisixListRequest
	if err := c.ShouldBind(&req); err != nil {
		utils.BadRequestErrorJSONResponse(c, utils.ValidationErrorMessage(err))
		return
	}
	var resources map[string]*entity.ApisixStageResource
	var err error
	if req.Resource.ID != 0 || req.Resource.Name != "" {
		resources, err = biz.GetApisixResource(
			r.apisixEtcdStore,
			req.GatewayName,
			req.StageName,
			req.Resource.Name,
			req.Resource.ID,
		)
	} else {
		resources = biz.ListApisixResources(r.apisixEtcdStore, req.GatewayName, req.StageName)
	}
	if err != nil {
		utils.BaseErrorJSONResponse(
			c,
			utils.SystemError,
			fmt.Sprintf("apisix list err:%+v", err.Error()),
			http.StatusOK,
		)
		return
	}
	utils.SuccessJSONResponse(c, serializer.ResourceList(resources))
}

// ApisixStageResourceCount 查询 apisix 当前环境资源数量
func (r *ResourceHandler) ApisixStageResourceCount(c *gin.Context) {
	var req serializer.ApisixListRequest
	if err := c.ShouldBind(&req); err != nil {
		utils.BadRequestErrorJSONResponse(c, utils.ValidationErrorMessage(err))
		return
	}
	count, err := biz.GetApisixResourceCount(r.apisixEtcdStore, req.GatewayName, req.StageName)
	if err != nil {
		utils.BaseErrorJSONResponse(
			c,
			utils.SystemError,
			fmt.Sprintf("apisix count:%+v", err.Error()),
			http.StatusOK,
		)
		return
	}
	output := serializer.ApisixListResourceCountResponse{Count: count}
	utils.SuccessJSONResponse(c, output)
}

// ApisixStageCurrentVersion 查询 apisix 当前环境发布后的版本
func (r *ResourceHandler) ApisixStageCurrentVersion(c *gin.Context) {
	var req serializer.ApisixListRequest
	if err := c.ShouldBind(&req); err != nil {
		utils.BadRequestErrorJSONResponse(c, utils.ValidationErrorMessage(err))
		return
	}
	versionInfo, err := biz.GetApisixStageCurrentVersionInfo(r.apisixEtcdStore, req.GatewayName, req.StageName)
	if err != nil {
		utils.BaseErrorJSONResponse(
			c,
			utils.SystemError,
			fmt.Sprintf("apisix version:%+v", err.Error()),
			http.StatusOK,
		)
		return
	}
	output := serializer.ApisixListCurrentVersionInfoResponse(versionInfo)
	utils.SuccessJSONResponse(c, output)
}
