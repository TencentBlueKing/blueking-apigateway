"""Shorten cache and publication timers only in disposable L4 build outputs."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

out = Path(".build/fast").resolve()
source = Path("../../src/core-api").resolve()
operator_config = Path("config/operator.yaml")
image = sys.argv[1]
image_id = subprocess.check_output(
    ["docker", "image", "inspect", "-f", "{{.Id}}", image]
)
key = hashlib.sha256(image_id)
key.update(sys.argv[2].encode())
for item in [Path(__file__), operator_config, source / "pkg/cacheimpls/init.go"]:
    key.update(item.read_bytes())

if sys.argv[3:] == ["check"]:
    if not (out / "ready").is_file() or (out / "ready").read_text() != key.hexdigest():
        sys.exit("Run ./run.sh prepare fast to refresh the local timer overrides.")
    sys.exit(0)


def replace_once(data, before, after):
    if data.count(before) != 1:
        sys.exit(
            f"Unexpected timer definition: {before!r}. Use full with original timers."
        )
    return data.replace(before, after)


out.mkdir(exist_ok=True)
(out / "ready").unlink(missing_ok=True)
for path, old, new in [
    ("plugins/bk-permission.lua", "lrucache_ttl = 90,", "lrucache_ttl = 2,"),
    (
        "http/router/radixtree_uri_with_parameter.lua",
        "random_interval = random(5, 15)",
        "random_interval = 1",
    ),
]:
    data = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--entrypoint",
            "cat",
            image,
            "/usr/local/apisix/apisix/" + path,
        ],
        text=True,
    )
    (out / Path(path).name).write_text(replace_once(data, old, new))

# Retain the same deletion order and one-second margin over the router interval.
config = operator_config.read_text()
for old, new in [
    ("  etcdDelInterval: 16s", "  etcdDelInterval: 2s"),
    ("  agentEventsWaitingTimeWindow: 5s", "  agentEventsWaitingTimeWindow: 250ms"),
    ("  agentCommitTimeWindow: 5s", "  agentCommitTimeWindow: 250ms"),
    ("    waitTime: 15s", "    waitTime: 250ms"),
    ("    timeout: 2m", "    timeout: 45s"),
    ("      count: 60", "      count: 8"),
    ("      interval: 1000ms", "      interval: 500ms"),
]:
    # Match the whole YAML line. A prefix such as 2m in 2m30s is not the same timer.
    config = replace_once(config, f"\n{old}\n", f"\n{new}\n")
(out / "operator.yaml").write_text(config)

original = source / "pkg/cacheimpls/init.go"
data = original.read_text()
for kind in ["Gateway", "Resource"]:
    anchor = f'tracedFuncWrapper("app_{kind.lower()}_permission", retrieveApp{kind}Permission),'
    data = replace_once(
        data,
        anchor + "\n\t\t1*time.Minute,\n\t\tnewRandomDuration(10),",
        anchor + "\n\t\t1*time.Second,\n\t\tnewRandomDuration(1),",
    )
(out / "init.go").write_text(data)
overlay = out / "overlay.json"
overlay.write_text(json.dumps({"Replace": {str(original): str(out / "init.go")}}))
subprocess.run(
    ["go", "build", "-overlay", overlay, "-o", out / "core-api", "."],
    cwd=source,
    check=True,
)
(out / "ready").write_text(key.hexdigest())
