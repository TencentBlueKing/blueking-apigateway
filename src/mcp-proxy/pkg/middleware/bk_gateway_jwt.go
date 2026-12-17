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

// Package middleware ...
package middleware

import (
	"database/sql"
	"errors"
	"fmt"
	"time"

	"github.com/gin-gonic/gin"
	jwt "github.com/golang-jwt/jwt/v4"
	"gorm.io/gorm"

	"mcp_proxy/pkg/biz"
	"mcp_proxy/pkg/config"
	"mcp_proxy/pkg/constant"
	"mcp_proxy/pkg/util"
)

// AppInfo ...
type AppInfo struct {
	AppCode  string `json:"app_code"`
	Verified bool   `json:"verified"`
}

// UserInfo ...
type UserInfo struct {
	Verified bool   `json:"verified"`
	Username string `json:"username"`
}

// CustomClaims ...
type CustomClaims struct {
	App  AppInfo  `json:"app"`
	User UserInfo `json:"user"`
	jwt.RegisteredClaims
}

// ErrUnauthorized ...
var (
	ErrUnauthorized = errors.New("jwtauth: token is unauthorized")

	ErrExpired    = errors.New("jwtauth: token is expired")
	ErrNBFInvalid = errors.New("jwtauth: token nbf validation failed")
	ErrIATInvalid = errors.New("jwtauth: token iat validation failed")

	ErrAPIGatewayJWTAppInfoNoAppCode   = errors.New("app_code not in app info")
	ErrAPIGatewayJWTUserInfoNoUsername = errors.New("username not in user info")
	ErrAPIGatewayJWTAppNotVerified     = errors.New("app not verified")
	ErrAPIGatewayJWTUserNotVerified    = errors.New("user not verified")
)

// BkGatewayJWTAuthMiddleware is the middleware to verify the bk gateway jwt
// 优化：移除 JWT 签发逻辑，改为延迟签发（lazy signing）
// JWT 签发只在调用外部 API 的 tool handler 中进行，其他 MCP 操作（如 tools/list, prompts/get）不需要签发
func BkGatewayJWTAuthMiddleware() func(c *gin.Context) {
	return func(c *gin.Context) {
		start := time.Now()
		abort := func() {
			c.Abort()
			logGatewayJWTFailure(c, time.Since(start))
		}

		signedToken := c.GetHeader(constant.BkGatewayJWTHeaderKey)
		if signedToken == "" {
			util.UnauthorizedJSONResponse(c, "no authorization credentials provided")
			abort()
			return
		}
		jwtInfo, err := biz.GetJWTInfoByGatewayName(c.Request.Context(), constant.OfficialGatewayName)
		if err != nil {
			if errors.Is(err, sql.ErrNoRows) || errors.Is(err, gorm.ErrRecordNotFound) {
				util.NotFoundJSONResponse(c, err.Error())
				abort()
				return
			}
			util.SystemErrorJSONResponse(c, err)
			abort()
			return
		}

		// parse token
		claims, err := parseBKJWTToken(signedToken, []byte(jwtInfo.PublicKey))
		if err != nil {
			util.UnauthorizedJSONResponse(c, err.Error())
			abort()
			return
		}
		// verify token
		err = verifyJWTToken(claims)
		if err != nil {
			util.UnauthorizedJSONResponse(c, err.Error())
			abort()
			return
		}
		util.SetBkAppCode(c, claims.App.AppCode)
		util.SetBkUsername(c, claims.User.Username)
		// Store client IP for downstream logging
		util.SetClientIP(c)
		// Set initial client_id based on app_code; LoggingMiddleware will override
		// with clientInfo.Name from the MCP initialize handshake if available.
		util.SetClientID(c, claims.App.AppCode)
		// 将 claims 转换为延迟签发结构体，保存到 context
		// 只有在调用外部 API 的 tool handler 中才会签发 JWT
		lazySigningClaims := &util.JWTClaimsForLazySigning{
			AppCode:      claims.App.AppCode,
			AppVerified:  claims.App.Verified,
			Username:     claims.User.Username,
			UserVerified: claims.User.Verified,
			Issuer:       claims.Issuer,
			Audience:     claims.Audience,
		}
		util.SetJWTClaimsForLazySigning(c, lazySigningClaims, []byte(jwtInfo.PrivateKey))
		c.Next()
	}
}

// SignBkInnerJWTToken ...
func SignBkInnerJWTToken(c *gin.Context, claims *CustomClaims, privateKeyText []byte) error {
	innerJwtClaims := CustomClaims{
		App: AppInfo{
			AppCode: fmt.Sprintf(
				constant.BkVirtualAppCodeFormat,
				util.GetMCPServerID(c),
				claims.App.AppCode,
			),
			Verified: claims.App.Verified,
		},
		User: UserInfo{
			Username: claims.User.Username,
			Verified: claims.User.Verified,
		},
		RegisteredClaims: jwt.RegisteredClaims{
			Issuer:    claims.Issuer,                                                             // 签发人
			Audience:  claims.Audience,                                                           // 签发目标
			ExpiresAt: jwt.NewNumericDate(time.Now().Add(config.G.McpServer.InnerJwtExpireTime)), // 过期时间
			NotBefore: jwt.NewNumericDate(time.Now()),                                            // 生效时间
			IssuedAt:  jwt.NewNumericDate(time.Now()),                                            // 签发时间
		},
	}
	token := jwt.NewWithClaims(jwt.SigningMethodRS512, innerJwtClaims)
	token.Header["kid"] = constant.OfficialGatewayName
	privateKey, err := util.ParsePrivateKey(privateKeyText)
	if err != nil {
		return err
	}
	signedJwt, err := token.SignedString(privateKey)
	if err != nil {
		return err
	}
	// set inner jwt to context
	util.SetInnerJWTToken(c, signedJwt)
	return nil
}

// BKJWTAuthMiddleware parse the bk jwt
func parseBKJWTToken(tokenString string, publicKey []byte) (*CustomClaims, error) {
	keyFunc := func(token *jwt.Token) (any, error) {
		pubKey, err := jwt.ParseRSAPublicKeyFromPEM(publicKey)
		if err != nil {
			return pubKey, fmt.Errorf("jwt parse fail, err=%w", err)
		}
		return pubKey, nil
	}
	claims := &CustomClaims{}
	token, err := jwt.ParseWithClaims(
		tokenString, claims, keyFunc, jwt.WithValidMethods([]string{jwt.SigningMethodRS512.Alg()}),
	)
	if err != nil {
		if verr, ok := errors.AsType[*jwt.ValidationError](err); ok {
			switch {
			case verr.Errors&jwt.ValidationErrorExpired > 0:
				return nil, ErrExpired
			case verr.Errors&jwt.ValidationErrorIssuedAt > 0:
				return nil, ErrIATInvalid
			case verr.Errors&jwt.ValidationErrorNotValidYet > 0:
				return nil, ErrNBFInvalid
			}
		}
		return nil, err
	}

	if !token.Valid {
		return nil, ErrUnauthorized
	}

	return claims, nil
}

// verifyJWTToken verify the jwtToken
func verifyJWTToken(claims *CustomClaims) error {
	// verify app info
	if claims.App.AppCode == "" {
		return ErrAPIGatewayJWTAppInfoNoAppCode
	}
	if !claims.App.Verified {
		return ErrAPIGatewayJWTAppNotVerified
	}
	return nil
}
