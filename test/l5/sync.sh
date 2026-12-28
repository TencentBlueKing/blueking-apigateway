#!/bin/bash

set -e

CURRENT_DIR=$(cd -P "$(dirname "$0")/../sync" && pwd)

if [[ -z $1 ]]; then
    echo "please set the arg of domain"
    exit 1
else
    DOMAIN=$1
fi

# sync httpbin
docker run --rm \
    -v "$CURRENT_DIR/httpbin/:/data/" \
    -e BK_APIGW_NAME=httpbin \
    -e BK_API_URL_TMPL="http://bkapi.${DOMAIN}/api/{api_name}" \
    -e BK_APP_CODE=bk_apigateway \
    -e ENABLE_SYNC_MCP_SERVERS=true \
    -e BK_APP_SECRET=358627d8-d3e8-4522-8f16-b5530776bbb8 \
    --network=host \
    hub.bktencent.com/blueking/apigw-manager:4.2.3


# sync smoke
docker run --rm \
    -v "$CURRENT_DIR/smoke/:/data/" \
    -e BK_APIGW_NAME=smoke \
    -e BK_API_URL_TMPL="http://bkapi.${DOMAIN}/api/{api_name}" \
    -e BK_APP_CODE=bk_apigateway \
    -e BK_APP_SECRET=358627d8-d3e8-4522-8f16-b5530776bbb8 \
    --network=host \
    hub.bktencent.com/blueking/apigw-manager:4.2.3

# sync smoke stage2
docker run \
    -v "$CURRENT_DIR/smoke/:/data/" \
    -e BK_APIGW_NAME=smoke \
    -e BK_API_URL_TMPL="http://bkapi.${DOMAIN}/api/{api_name}" \
    -e BK_APP_CODE=bk_apigateway \
    -e BK_APP_SECRET=358627d8-d3e8-4522-8f16-b5530776bbb8 \
    --network=host \
    hub.bktencent.com/blueking/apigw-manager:4.2.3 \
    bash -c  'source /apigw-manager/bin/functions.sh && call_definition_command_or_exit sync_apigw_stage /data/definition.yaml --gateway-name=smoke --namespace="stage2" && call_definition_command_or_exit create_version_and_release_apigw /data/definition.yaml'

# oauth2_app_enabled is only accepted by the v2 sync api, which apigw-manager uses since 5.0.
# Use the same v2 importer for the configurable plugin fixture.
for name in oauth2-app oauth2-app-off plugin-e2e; do
    docker run --rm \
        -v "$CURRENT_DIR/$name/:/data/" \
        -e BK_APIGW_NAME=$name \
        -e BK_API_URL_TMPL="http://bkapi.${DOMAIN}/api/{api_name}" \
        -e BK_APP_CODE=bk_apigateway \
        -e BK_APP_SECRET=358627d8-d3e8-4522-8f16-b5530776bbb8 \
        --network=host \
        hub.bktencent.com/blueking/apigw-manager:5.0.3
done
