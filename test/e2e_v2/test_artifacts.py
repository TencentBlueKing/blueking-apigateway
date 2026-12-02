"""Import resource docs and validate generated Python SDK archive content."""

import io
import tarfile
import zipfile
from urllib.parse import urlsplit
from urllib.request import Request
from uuid import uuid4

from .client import GatewayTestCase
from .test_release import resource_document


def documentation_upload(entries):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        for name, content in entries.items():
            bundle.writestr(name, content)
    boundary = "e2e-" + uuid4().hex
    data = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="docs.zip"\r\nContent-Type: application/zip\r\n\r\n'.encode()
        + archive.getvalue()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    return data, {"Content-Type": "multipart/form-data; boundary=" + boundary}


class ResourceArtifactsTest(GatewayTestCase):
    fixture_kind = "docs"

    def test_document_import_snapshot_and_python_sdk(self):
        self.create_gateway(self.gateway)
        self.sync_stage(self.gateway, "prod")
        self.sync_resources(resource_document(self.gateway, "artifact"))
        marker = "E2E documentation " + self.gateway
        data, headers = documentation_upload(
            {"en/echo.md": "# Echo\n\n" + marker, "zh/echo.md": "# Echo\n\n" + marker}
        )
        self.client.expect(
            "POST", self.sync + "resource-docs/", status=201, data=data, headers=headers
        )
        self.create_version("1.0.0")
        self.publish("1.0.0", ["prod"])
        path = self.public + "resources/echo/"
        response = self.client.poll(
            lambda: self.client.request(
                "GET",
                path,
                query={"stage_name": "prod"},
                headers={"Accept-Language": "en"},
            ),
            lambda r: (
                r.status == 200
                and isinstance(r.body, dict)
                and marker in str(r.body.get("data", {}).get("doc"))
            ),
            "published imported resource document",
        )
        self.assertIn(marker, response.body["data"]["doc"]["content"])
        invalid_data, invalid_headers = documentation_upload(
            {"readme.txt": "No resource docs"}
        )
        invalid = self.client.request(
            "POST",
            self.sync + "resource-docs/",
            data=invalid_data,
            headers=invalid_headers,
        )
        self.assertEqual(invalid.status, 400, self.client.describe_response(invalid))
        self.assertEqual(invalid.body["error"]["code"], "INVALID_ARGUMENT")
        unchanged = self.client.expect(
            "GET", path, query={"stage_name": "prod"}, headers={"Accept-Language": "en"}
        )
        self.assertIn(marker, unchanged["doc"]["content"])
        sdk = self.client.expect(
            "POST",
            self.sync + "sdks/",
            status=201,
            body={
                "resource_version": "1.0.0",
                "languages": ["python"],
                "version": "1.0.0",
            },
        )
        self.assertEqual(len(sdk), 1)
        self.assertEqual(
            (sdk[0]["name"], sdk[0]["version"]), ("bkapi-" + self.gateway, "1.0.0")
        )
        download = urlsplit(sdk[0]["url"])
        self.assertIn(download.scheme, ("http", "https"))
        # Use the redirect-blocking opener without API headers on artifact storage.
        with self.client.opener.open(
            Request(sdk[0]["url"]), timeout=self.client.request_timeout
        ) as artifact:
            self.assertEqual(artifact.status, 200)
            content = artifact.read(16 * 1024 * 1024)
        with tarfile.open(fileobj=io.BytesIO(content), mode="r:*") as package:
            members = [m for m in package.getmembers() if m.isfile()]
            python_files = [m for m in members if m.name.endswith(".py")]
            generated = "\n".join(
                package.extractfile(m).read().decode() for m in python_files
            )
        self.assertIn("echo", generated)
        self.assertIn("hidden", generated)
        self.assertIn("removed", generated)
        bad_version = self.client.request(
            "POST",
            self.sync + "sdks/",
            body={"resource_version": "9.9.9", "languages": ["python"]},
        )
        self.assertEqual(
            bad_version.status, 404, self.client.describe_response(bad_version)
        )
