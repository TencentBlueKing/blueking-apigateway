"""A local implementation of the external identity HTTP contracts used by L4."""

import hmac
import json
import os
import re
import time
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


APP_PATH = re.compile(r"/api/v1/apps/([^/]+)(/access-keys(?:/verify)?)?")
OAUTH2_PATH = "/realms/blueking/oauth2/introspect"
SSM_PATH = "/api/v1/auth/access-tokens/verify"
ESB_LOGIN_PATHS = {
    "/api/c/compapi/v2/bk_login/is_login/",
    "/api/c/compapi/v2/bk_login/get_user/",
}
LOGIN_PATH = "/login/api/v2/is_login/"
LOGIN_CLIENT_TOKEN = "l4-only-login-client"
USER_INFO_PATH = re.compile(
    r"/api/bk-user-web/prod/api/v3/open-web/tenant/users/([^/]+)/display_info/"
)

TEST_APP_CODE = "l4app"
UNAUTHORIZED_APP_CODE = "l4-no-permission"
BK_TOKENS = {"l4-admin-bk-token": "admin", "l4-second-bk-token": "l4-second-admin"}
LEGACY_TOKEN = "l4-legacy-access-token"
OAUTH2_TOKENS = {
    "bko_l4_delegated": (TEST_APP_CODE, "admin", "gateway:oauth2-app/api:*"),
    "bko_l4_app": (TEST_APP_CODE, "", "gateway:oauth2-app/api:*"),
    "bko_l4_no_permission": (
        UNAUTHORIZED_APP_CODE,
        "",
        "gateway:oauth2-app/api:app_p1",
    ),
}


def oauth2_result(token):
    identity = OAUTH2_TOKENS.get(token)
    if not identity:
        return {"active": False}

    app_code, username, audience = identity
    return {
        "active": True,
        "bk_app_code": app_code,
        "username": username,
        "sub": username or app_code,
        "client_id": app_code,
        "aud": [audience],
        "exp": int(time.time()) + 3600,
    }


class PlatformHandler(BaseHTTPRequestHandler):
    def reply(self, status, data):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def reply_ok(self, data):
        self.reply(
            HTTPStatus.OK, {"result": True, "code": 0, "message": "", "data": data}
        )

    def reply_not_found(self):
        self.reply(
            HTTPStatus.NOT_FOUND,
            {"code": 1903404, "message": "Unknown platform resource"},
        )

    def log_message(self, *_args):
        # The login query string contains the test token.
        pass

    def matches_secret(self, app_code, secret):
        return (
            isinstance(app_code, str)
            and app_code in self.server.app_secrets
            and isinstance(secret, str)
            and hmac.compare_digest(
                secret.encode("utf-8", "surrogatepass"),
                self.server.app_secrets[app_code],
            )
        )

    def valid_caller(self, credentials):
        return credentials.get(
            "bk_app_code"
        ) == self.server.app_code and self.matches_secret(
            self.server.app_code, credentials.get("bk_app_secret")
        )

    def valid_internal_caller(self):
        return self.valid_caller(
            {
                "bk_app_code": self.headers.get("X-Bk-App-Code"),
                "bk_app_secret": self.headers.get("X-Bk-App-Secret"),
            }
        )

    def require_caller(self, is_valid):
        if not is_valid:
            self.reply(HTTPStatus.FORBIDDEN, {"message": "Invalid platform caller"})
        return is_valid

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/healthz":
            self.reply(HTTPStatus.OK, {"status": "ok"})
        elif url.path == LOGIN_PATH or url.path in ESB_LOGIN_PATHS:
            self.login(url.path, parse_qs(url.query).get("bk_token", [""])[0])
        elif user_info := USER_INFO_PATH.fullmatch(url.path):
            self.user_info(user_info.group(1), parse_qs(url.query))
        else:
            self.app_info(APP_PATH.fullmatch(url.path))

    def user_info(self, username, params):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            cookie = {}
        token = cookie.get("bk_token")
        if token is None or token.value not in BK_TOKENS:
            self.reply(HTTPStatus.UNAUTHORIZED, {"message": "Invalid login cookie"})
            return
        if self.headers.get("X-Bk-Tenant-Id", "default") != "default":
            self.reply_not_found()
            return

        users = set(BK_TOKENS.values())
        if username == "-":
            requested = params.get("bk_usernames", [""])[0].split(",")
            self.reply_ok(
                [
                    {"bk_username": name, "display_name": name}
                    for name in requested
                    if name in users
                ]
            )
        elif username in users:
            self.reply_ok({"bk_username": username, "display_name": username})
        else:
            self.reply_not_found()

    def login(self, path, token):
        if path == LOGIN_PATH:
            authorized = (
                self.headers.get("Authorization") == f"Bearer {LOGIN_CLIENT_TOKEN}"
            )
        else:
            try:
                credentials = json.loads(
                    self.headers.get("X-Bkapi-Authorization", "{}")
                )
            except ValueError:
                credentials = None
            authorized = isinstance(credentials, dict) and self.valid_caller(
                credentials
            )

        if not self.require_caller(authorized):
            return

        username = BK_TOKENS.get(token)
        if not username:
            self.reply(
                HTTPStatus.OK,
                {
                    "result": False,
                    "code": 1302100,
                    "bk_error_msg": "Invalid bk_token",
                    "data": {},
                },
            )
            return
        self.reply_ok(
            {"bk_username": username, "username": username, "display_name": username}
        )

    def app_info(self, match):
        if not match or match.group(2) == "/access-keys/verify":
            self.reply_not_found()
            return
        if not self.require_caller(self.valid_internal_caller()):
            return
        app_code, endpoint = match.groups()
        if app_code not in self.server.app_secrets:
            self.reply_not_found()
        elif endpoint == "/access-keys":
            self.reply_ok(
                [{"bk_app_secret": self.server.app_secrets[app_code].decode("utf-8")}]
            )
        else:
            self.reply_ok(
                {"app_code": app_code, "bk_tenant": {"mode": "single", "id": "default"}}
            )

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 4096:
            raise ValueError("Invalid request length")
        data = json.loads(self.rfile.read(length))
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data

    def do_POST(self):
        match = APP_PATH.fullmatch(self.path)
        if self.path not in (OAUTH2_PATH, SSM_PATH) and (
            not match or match.group(2) != "/access-keys/verify"
        ):
            self.reply_not_found()
            return
        if not self.require_caller(self.valid_internal_caller()):
            return

        try:
            data = self.read_json()
        except ValueError:
            self.reply(
                HTTPStatus.BAD_REQUEST, {"message": "Expected a JSON platform request"}
            )
            return

        if self.path == OAUTH2_PATH:
            token = data.get("token")
            self.reply(
                HTTPStatus.OK, oauth2_result(token if isinstance(token, str) else "")
            )
        elif self.path == SSM_PATH:
            if data.get("access_token") != LEGACY_TOKEN:
                self.reply(
                    HTTPStatus.OK, {"code": 1001, "message": "Invalid access_token"}
                )
                return
            self.reply_ok(
                {
                    "bk_app_code": self.server.app_code,
                    "identity": {"username": "admin"},
                    "expires_in": 3600,
                }
            )
        else:
            app_code = match.group(1)
            if app_code not in self.server.app_secrets:
                self.reply_not_found()
                return
            self.reply_ok(
                {"is_match": self.matches_secret(app_code, data.get("bk_app_secret"))}
            )


def main():
    app_code = os.environ["BK_APP_CODE"]
    app_secret = os.environ["BK_APP_SECRET"].encode("utf-8")
    if not app_code or not app_secret:
        raise ValueError(
            "The local platform service requires a non-empty application identity"
        )

    with ThreadingHTTPServer(("0.0.0.0", 8080), PlatformHandler) as server:
        server.app_code = app_code
        server.app_secrets = {
            app_code: app_secret,
            TEST_APP_CODE: b"l4-only-test-secret",
            UNAUTHORIZED_APP_CODE: b"l4-only-unauthorized-secret",
        }
        server.serve_forever()


if __name__ == "__main__":
    main()
