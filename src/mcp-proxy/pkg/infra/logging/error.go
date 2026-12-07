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

// Package logging ...
package logging

import (
	"context"
	"errors"
	"fmt"
	"net"

	"github.com/go-openapi/runtime"
	"github.com/modelcontextprotocol/go-sdk/jsonrpc"
)

// ErrorSummary keeps diagnostic metadata without serializing error text, which can
// contain upstream response bodies, request URLs, or authentication parameters.
func ErrorSummary(err error) string {
	if apiErr, ok := errors.AsType[*runtime.APIError](err); ok {
		return fmt.Sprintf("call tool err (status %d)", apiErr.Code)
	}
	if rpcErr, ok := errors.AsType[*jsonrpc.Error](err); ok {
		return fmt.Sprintf("MCP error (code %d)", rpcErr.Code)
	}
	switch {
	case errors.Is(err, context.Canceled):
		return "request canceled"
	case errors.Is(err, context.DeadlineExceeded):
		return "request deadline exceeded"
	}
	if netErr, ok := errors.AsType[net.Error](err); ok && netErr.Timeout() {
		return "request timed out"
	}
	if _, ok := errors.AsType[*net.DNSError](err); ok {
		return "DNS lookup failed"
	}
	return fmt.Sprintf("%T", err)
}
