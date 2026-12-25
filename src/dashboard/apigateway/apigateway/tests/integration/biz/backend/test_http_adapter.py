import datetime as dt
import errno
import os
import socket
import ssl
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from requests.exceptions import ProxyError, SSLError

from apigateway.biz.backend.http_adapter import create_backend_session

pytestmark = pytest.mark.no_meta_schema

MODEL_HOST = "models.example.test"
LOOPBACK = "127.0.0.1"


class _ModelHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.headers["Host"].encode("ascii"))


@contextmanager
def _serve_models(tls=None):
    with HTTPServer((LOOPBACK, 0), _ModelHandler) as server:
        if tls is not None:
            server.socket = tls.wrap_socket(server.socket, server_side=True)

        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


@pytest.fixture(autouse=True)
def isolate_network_environment(monkeypatch, tmp_path):
    for name in os.environ.copy():
        if name.lower().endswith("_proxy") or name in {"REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"}:
            monkeypatch.delenv(name)
    monkeypatch.setenv("NETRC", str(tmp_path / "netrc"))

    getaddrinfo = socket.getaddrinfo

    def resolve_loopback(host, *args, **kwargs):
        assert host in {LOOPBACK, "127.0.0.2"}, f"unexpected network address {host}"
        return getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", resolve_loopback)


@pytest.fixture
def tls_context(monkeypatch, tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    common_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, MODEL_HOST)])
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(common_name)
        .issuer_name(common_name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=1))
        .not_valid_after(now + dt.timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(MODEL_HOST)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path = tmp_path / "key.pem"
    key_path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(ca_path, key_path)
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(ca_path))
    return context


def test_http_falls_back_to_another_validated_address(monkeypatch):
    unavailable_address = "127.0.0.2"
    connect = socket.socket.connect
    attempted_hosts = []

    def connect_or_refuse(sock, address):
        attempted_hosts.append(address[0])
        if address[0] == unavailable_address:
            raise ConnectionRefusedError(errno.ECONNREFUSED, "test connection refused")
        return connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", connect_or_refuse)

    with _serve_models() as port:
        endpoint = f"http://{MODEL_HOST}:{port}/models"
        with create_backend_session(endpoint, [unavailable_address, LOOPBACK]) as session:
            response = session.get(endpoint, timeout=2, verify=True, allow_redirects=False)

    assert response.status_code == 200
    assert response.text == f"{MODEL_HOST}:{port}"
    assert attempted_hosts == [unavailable_address, LOOPBACK]


def test_https_preserves_hostname_for_tls_and_http(tls_context):
    server_names = []

    def record_server_name(_sock, server_name, _context):
        server_names.append(server_name)

    tls_context.sni_callback = record_server_name
    with _serve_models(tls_context) as port:
        endpoint = f"https://{MODEL_HOST}:{port}/models"
        with create_backend_session(endpoint, [LOOPBACK]) as session:
            response = session.get(endpoint, timeout=2, verify=True, allow_redirects=False)

    assert response.status_code == 200
    assert response.text == f"{MODEL_HOST}:{port}"
    assert server_names == [MODEL_HOST]


def test_https_rejects_certificate_for_different_hostname(tls_context):
    with _serve_models(tls_context) as port:
        endpoint = f"https://other.example.test:{port}/models"
        with (
            create_backend_session(endpoint, [LOOPBACK]) as session,
            pytest.raises(SSLError, match="(?i)hostname"),
        ):
            session.get(endpoint, timeout=2, verify=True, allow_redirects=False)


def test_effective_proxy_is_rejected(monkeypatch):
    with _serve_models() as port:
        monkeypatch.setenv("HTTP_PROXY", f"http://{LOOPBACK}:{port}")
        endpoint = f"http://{MODEL_HOST}:{port}/models"
        with create_backend_session(endpoint, [LOOPBACK]) as session, pytest.raises(ProxyError):
            session.get(endpoint, timeout=2, verify=True, allow_redirects=False)


def test_no_proxy_allows_direct_connection(monkeypatch):
    with _serve_models() as port:
        monkeypatch.setenv("HTTP_PROXY", f"http://{LOOPBACK}:{port}")
        monkeypatch.setenv("NO_PROXY", MODEL_HOST)
        endpoint = f"http://{MODEL_HOST}:{port}/models"
        with create_backend_session(endpoint, [LOOPBACK]) as session:
            response = session.get(endpoint, timeout=2, verify=True, allow_redirects=False)

    assert response.status_code == 200
    assert response.text == f"{MODEL_HOST}:{port}"
