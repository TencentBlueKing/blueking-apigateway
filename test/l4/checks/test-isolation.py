"""Check interrupted Compose projects after running ./run.sh prepare fast."""

import json
import os
import secrets
import signal
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT_LABEL = "com.docker.compose.project"
TIMEOUT = 180


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=30).split()


def containers(project, service=None):
    args = ["ps", f"--filter=label={PROJECT_LABEL}={project}"]
    if service:
        args.append(f"--filter=label=com.docker.compose.service={service}")
    else:
        args.append("--all")
    return docker(*args, "--quiet")


def resources(project, volumes):
    label = f"--filter=label={PROJECT_LABEL}={project}"
    return (
        containers(project)
        + docker("network", "ls", label, "--quiet")
        + docker("volume", "ls", label, "--quiet")
        + sorted(volumes.intersection(docker("volume", "ls", "--quiet")))
    )


def wait_for_service(process, project, service):
    deadline = time.monotonic() + TIMEOUT
    while process.poll() is None and time.monotonic() < deadline:
        if ids := containers(project, service):
            return ids
        time.sleep(0.2)
    raise RuntimeError(f"{project} did not reach {service}")


def run(*args, env, log):
    return subprocess.Popen(
        ["./run.sh", *args],
        cwd=ROOT,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )


def stop(process, signum):
    if process.poll() is None:
        os.killpg(process.pid, signum)
    return process.wait(timeout=60)


def remove_project(env):
    # A just-cancelled Docker CLI may briefly retain the project lock.
    for _ in range(10):
        result = subprocess.run(
            ["./run.sh", "down"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
            timeout=60,
        )
        if result.returncode == 0:
            return
        if "is busy" not in result.stdout:
            break
        time.sleep(0.5)
    raise RuntimeError(result.stdout)


def check_interruption(action, signum, service, checksum):
    project_id = "it-" + secrets.token_hex(6)
    env = dict(os.environ, L4_ID=project_id)
    project = f"agwl4-{checksum}-{project_id}"
    state = ROOT / ".build" / f"{project}.mode"
    reports = ROOT / ".build" / "reports" / project
    if state.exists() or reports.exists() or resources(project, set()):
        raise RuntimeError(f"{project} already exists")

    volumes = set()
    with tempfile.TemporaryFile() as log:
        process = run(action, "fast", env=env, log=log)
        try:
            running = wait_for_service(process, project, service)
            volumes = set(
                docker(
                    "inspect",
                    "--format",
                    '{{range .Mounts}}{{if eq .Type "volume"}}{{println .Name}}{{end}}{{end}}',
                    *containers(project),
                )
            )
            if action == "up":
                assert not state.exists(), "up already finished before interruption"
            assert process.poll() is None, f"{action} exited before interruption"
            status = stop(process, signum)
            assert status != 0, "the interrupted command exited successfully"

            if signum == signal.SIGKILL:
                assert running == containers(project, service), (
                    "the original runner did not survive"
                )
                with tempfile.TemporaryFile() as retry_log:
                    retry = run("test", env=env, log=retry_log)
                    try:
                        status = retry.wait(timeout=15)
                        assert status != 0, "same-ID test was accepted"
                        retry_log.seek(0)
                        message = retry_log.read().decode(errors="replace")
                        assert "runner" in message and "down" in message, message
                        assert running == containers(project, service), (
                            "same-ID retry changed the runner"
                        )
                    finally:
                        stop(retry, signal.SIGKILL)
                remove_project(env)

            if action == "run":
                (metadata,) = reports.glob("fast-*/meta.json")
                result = json.loads(metadata.read_text())
                assert result["mode"] == "fast" and not result["verified"]
                if signum == signal.SIGTERM:
                    assert result["exit_code"] == 128 + signum, result
                else:
                    assert result["exit_code"] is None, result
            remaining = resources(project, volumes)
            assert not remaining, f"{project} left Docker resources: {remaining}"
            assert not state.exists(), f"{project} left its readiness file"
            assert not state.with_suffix(".pending").exists(), (
                f"{project} left a pending run"
            )
            temporary_files = [
                path
                for name in ("fixtures.json", "cookie")
                for path in reports.rglob(name)
            ]
            assert not temporary_files, f"{project} left {temporary_files}"
        except Exception:
            log.seek(max(0, log.seek(0, os.SEEK_END) - 4000))
            print(log.read().decode(errors="replace"), flush=True)
            raise
        finally:
            stop(process, signal.SIGKILL)
            remove_project(env)
    print(f"{action} with {signum.name}: passed", flush=True)


if __name__ == "__main__":
    checksum = (
        subprocess.check_output(["cksum"], input=os.fsencode(ROOT) + b"\n", timeout=10)
        .split()[0]
        .decode()
    )
    check_interruption("up", signal.SIGTERM, "dashboard", checksum)
    check_interruption("run", signal.SIGTERM, "runner", checksum)
    check_interruption("run", signal.SIGKILL, "runner", checksum)
