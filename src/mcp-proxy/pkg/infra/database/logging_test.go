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

package database_test

import (
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"mcp_proxy/pkg/config"
	"mcp_proxy/pkg/infra/database"
)

func TestInitDBClientFailure(t *testing.T) {
	if os.Getenv("MCP_DATABASE_FAILURE_TEST") == "1" {
		database.InitDBClient(&config.Database{
			Host: "127.0.0.1", Port: -1, Name: "testdb",
			User: "test-db-user", Password: "test-db-password@:/?",
		})
		return
	}
	cmd := exec.Command(os.Args[0], "-test.run=^TestInitDBClientFailure$")
	cmd.Env = append(os.Environ(), "MCP_DATABASE_FAILURE_TEST=1")
	output, err := cmd.CombinedOutput()
	if exitErr, ok := err.(*exec.ExitError); !ok || exitErr.ExitCode() != 1 {
		t.Fatalf("expected startup to exit with code 1, got %v", err)
	}
	text := string(output)
	if !strings.Contains(text, "failed to connect database 127.0.0.1:-1/testdb:") {
		t.Fatalf("expected database identifier and connection error, got %q", text)
	}
	for _, credential := range []string{"test-db-user", "test-db-password", "@tcp("} {
		if strings.Contains(text, credential) {
			t.Errorf("startup log contains %q", credential)
		}
	}
}

// TestLogArguments checks production log calls throughout this component.
func TestLogArguments(t *testing.T) {
	logMethods := map[string]bool{
		"Print": true, "Printf": true, "Println": true,
		"Fatal": true, "Fatalf": true, "Fatalln": true,
		"Panic": true, "Panicf": true, "Panicln": true,
		"Debug": true, "Debugf": true, "Debugw": true,
		"Info": true, "Infof": true, "Infow": true,
		"Warn": true, "Warnf": true, "Warnw": true,
		"Error": true, "Errorf": true, "Errorw": true,
		"DPanic": true, "DPanicf": true, "DPanicw": true,
		"Fatalw": true, "Panicw": true, "Log": true, "LogAttrs": true,
	}
	fset := token.NewFileSet()
	err := filepath.WalkDir("../../..", func(path string, entry fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if entry.IsDir() {
			if path != "../../.." &&
				(entry.Name() == "vendor" || entry.Name() == "bin" || strings.HasPrefix(entry.Name(), ".")) {
				return filepath.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(path, ".go") || strings.HasSuffix(path, "_test.go") {
			return nil
		}
		file, parseErr := parser.ParseFile(fset, path, nil, 0)
		if parseErr != nil {
			return parseErr
		}
		ast.Inspect(file, func(node ast.Node) bool {
			call, ok := node.(*ast.CallExpr)
			if !ok {
				return true
			}
			method, ok := call.Fun.(*ast.SelectorExpr)
			if !ok || !logMethods[method.Sel.Name] {
				return true
			}
			for _, arg := range call.Args {
				ast.Inspect(arg, func(argNode ast.Node) bool {
					nested, ok := argNode.(*ast.CallExpr)
					if ok {
						selector, selected := nested.Fun.(*ast.SelectorExpr)
						if selected && selector.Sel.Name == "DSN" {
							t.Errorf(
								"%s: use MaskedDSN in log arguments",
								fset.Position(nested.Pos()),
							)
						}
					}
					return true
				})
			}
			return true
		})
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
}
