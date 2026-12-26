"""Local PyPI archive storage and the BK Log DSL subset used by Dashboard."""

import base64
import json
import re
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit


def matches(row, clause):
    if "term" in clause:
        return all(str(row.get(k)) == str(v) for k, v in clause["term"].items())
    bounds = clause["range"]["dtEventTimeStamp"]
    timestamp = row["dtEventTimeStamp"]
    return (
        timestamp >= bounds["gte"]
        and ("lt" not in bounds or timestamp < bounds["lt"])
        and ("lte" not in bounds or timestamp <= bounds["lte"])
    )


def search(path, body):
    """Filter actual file-logger records, using APISIX's request time in seconds."""
    conditions = body["query"]["bool"]
    filters = conditions.get("filter", []) + conditions.get("must", [])
    if not filters:
        raise ValueError("Expected filters")
    fields = body["_source"]
    output = fields["includes"] if isinstance(fields, dict) else fields
    hits = []
    with path.open("rb") as log:
        for line in log:
            if not line.endswith(b"\n"):
                break  # The last write may be in progress.
            # File logger can include raw gzip bytes from the documentation upload.
            row = json.loads(line.decode("utf-8", errors="replace"))
            if not row.get("timestamp"):
                continue
            timestamp = int(row["timestamp"]) * 1000
            row["dtEventTimeStamp"] = timestamp
            if all(matches(row, clause) for clause in filters):
                hits.append(
                    {
                        "_source": {key: row[key] for key in output if key in row},
                        "sort": [timestamp],
                    }
                )
    hits.sort(key=lambda hit: hit["sort"], reverse=True)
    start = body.get("from", 0)
    end = start + body.get("size", 10)
    return {"hits": {"total": len(hits), "hits": hits[start:end]}}


class Handler(BaseHTTPRequestHandler):
    # This project-private server runs serially. No credentials or package data
    # are persisted outside the container.
    packages = {}

    def log_message(self, *_args):
        pass

    def reply(self, content, mime="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/healthz":
            self.reply(b'{"status":"ok"}')
        elif path.startswith("/simple/"):
            project = path.removeprefix("/simple/").rstrip("/")
            entries = [
                f'<a href="/files/{name}">{name}</a>'
                for name, (package, _) in self.packages.items()
                if package == project
            ]
            if not entries:
                self.send_error(404)
                return
            self.reply("\n".join(entries).encode(), "text/html")
        elif path.startswith("/files/") and path[7:] in self.packages:
            self.reply(self.packages[path[7:]][1], "application/octet-stream")
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 17 * 1024 * 1024:
                self.send_error(413)
                return
            data = self.rfile.read(size)
            if self.path == "/esquery_dsl/":
                results = search(Path("/logs/access.log"), json.loads(data)["body"])
                self.reply(json.dumps({"code": 0, "data": results}).encode())
            elif self.path == "/upload/":
                self.upload(data)
            else:
                self.send_error(404)
        except (KeyError, TypeError, ValueError):
            self.send_error(400, "Invalid query or upload")
        except OSError:
            self.send_error(503, "APISIX log unavailable")

    def upload(self, data):
        auth = base64.b64encode(b"dashboard:l4-only-repository").decode()
        if self.headers.get("Authorization") != "Basic " + auth:
            self.send_error(403)
            return
        content_type = self.headers["Content-Type"]
        header = f"Content-Type: {content_type}\r\n\r\n".encode()
        message = BytesParser(policy=policy.default).parsebytes(header + data)
        fields = {
            p.get_param("name", header="Content-Disposition"): p
            for p in message.iter_parts()
        }
        filename = fields["content"].get_filename()
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+\.tar\.gz", filename or ""):
            self.send_error(400, "Expected a Python source archive")
            return
        package = re.sub(r"[-_.]+", "-", fields["name"].get_content().lower())
        self.packages[filename] = package, fields["content"].get_payload(decode=True)
        self.reply(b"{}")


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
