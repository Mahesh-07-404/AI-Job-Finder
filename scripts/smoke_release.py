"""Build and probe release containers locally without loading project secrets."""

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def smoke() -> None:
    prefix = f"hiring-smoke-{uuid4().hex[:10]}"
    # Retain Docker client context, platform and TLS settings, not app variables.
    safe_keys = {
        "PATH",
        "PATHEXT",
        "HOME",
        "USERPROFILE",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "TMPDIR",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMW6432",
        "COMMONPROGRAMFILES",
        "COMSPEC",
        "OS",
    }
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in safe_keys or key.upper().startswith("DOCKER_")
    }

    def docker(*args: str, capture: bool = True) -> str:
        result = subprocess.run(
            ["docker", *args],
            cwd=ROOT,
            env=env,
            check=True,
            stdout=subprocess.PIPE if capture else None,
            text=True,
        )
        return result.stdout.strip() if capture else ""

    endpoint = env.get("DOCKER_HOST") or docker(
        "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"
    )
    if not endpoint.startswith(("unix://", "npipe://")):
        raise RuntimeError("Release smoke requires a local Docker engine.")

    def probe(url: str) -> tuple[str, str | None]:
        deadline = monotonic() + 60
        while True:
            try:
                with urlopen(url, timeout=5) as reply:
                    return reply.read().decode(), reply.headers.get(
                        "x-content-type-options"
                    )
            except (URLError, OSError):
                if monotonic() >= deadline:
                    raise
                sleep(0.5)

    with TemporaryDirectory(prefix="hiring-smoke-") as temp:
        envfile = Path(temp) / "smoke.env"
        envfile.write_text("", encoding="utf-8")
        compose = (
            "compose",
            "--env-file",
            str(envfile),
            "-p",
            prefix,
            "--profile",
            "web",
        )
        docker(*compose, "config", "--quiet")
        docker(*compose, "build", "api", "web", capture=False)
        built = (("api", 8000), ("web", 3000))
        containers: list[str] = []
        try:
            published = {}
            for target, internal in built:
                name = f"{prefix}-{target}"
                flags = (
                    [
                        "-e",
                        "APP_HOST=0.0.0.0",
                        "-e",
                        "SECURITY_ALLOW_PUBLIC_ACCESS=true",
                    ]
                    if target == "api"
                    else []
                )
                docker(
                    "run",
                    "-d",
                    "--name",
                    name,
                    "-p",
                    f"127.0.0.1::{internal}",
                    *flags,
                    f"{prefix}-{target}",
                )
                containers.append(name)
                port = docker("port", name, f"{internal}/tcp").rsplit(":", 1)[-1]
                published[target] = f"http://127.0.0.1:{port}"
            api = published["api"]
            alive, _ = probe(api + "/health")
            assert json.loads(alive)["status"] == "ok"
            spec, _ = probe(api + "/openapi.json")
            assert "/v1/settings/capabilities" in json.loads(spec)["paths"]
            web, directive = probe(published["web"] + "/")
            assert "Research workspace" in web and directive == "nosniff"
            print(
                "Release smoke passed for API liveness, OpenAPI "
                "and the standalone web workspace."
            )
        except Exception:
            for name in containers:
                docker("logs", "--tail", "20", name, capture=False)
            raise
        finally:
            for name in containers:
                docker("rm", "-f", name)


if __name__ == "__main__":
    smoke()
