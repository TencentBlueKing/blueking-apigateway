from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from requests.exceptions import ConnectionError, InvalidURL, ProxyError
from requests.utils import select_proxy
from urllib3.exceptions import ConnectTimeoutError, MaxRetryError


class _BackendAdapter(HTTPAdapter):
    """仅供一次模型列表检测使用，连接时只尝试本次校验通过的 IP。"""

    def __init__(self, endpoint: str, addresses: list[str]):
        super().__init__()
        self._endpoint = urlsplit(endpoint)
        self._addresses = addresses

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        target = urlsplit(request.url)
        if target.username is not None or (target.scheme, target.hostname, target.port) != (
            self._endpoint.scheme,
            self._endpoint.hostname,
            self._endpoint.port,
        ):
            raise InvalidURL("unexpected model provider origin")
        if select_proxy(request.url, proxies):
            raise ProxyError("model provider connectivity checks require a direct connection")

        request.headers["Host"] = target.netloc
        for address in self._addresses:
            self._address = address
            try:
                return super().send(request, stream=stream, timeout=timeout, verify=verify, cert=cert, proxies=proxies)
            except ConnectionError as exc:
                # 仅在 TCP 建连失败时换 IP，不重试证书错误或已发出的请求。
                error = exc.args[0]
                if not isinstance(error, MaxRetryError) or not isinstance(error.reason, ConnectTimeoutError):
                    raise
        raise ConnectionError("could not connect to any validated model provider address")

    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):
        params, tls_options = self.build_connection_pool_key_attributes(request, verify, cert)
        pool_kwargs = dict(tls_options)
        # 只替换连接池的目标地址，TLS 握手和证书校验仍使用原始主机名。
        if params["scheme"] == "https":
            pool_kwargs["server_hostname"] = self._endpoint.hostname
        return self.poolmanager.connection_from_host(
            self._address, port=params["port"], scheme=params["scheme"], pool_kwargs=pool_kwargs
        )


def create_backend_session(endpoint: str, addresses: list[str]) -> requests.Session:
    session = requests.Session()
    adapter = _BackendAdapter(endpoint, addresses)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session
