"""Execute migrations and repository tests on a fresh, isolated PostgreSQL container."""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
IMAGE = (
    "pgvector/pgvector:pg17@sha256:"
    "5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061"
)


def docker(*args: str, input: bytes | None = None) -> str:
    result = subprocess.check_output(["docker", *args], cwd=ROOT, input=input)
    return result.decode().strip()


def verify_restore(name: str) -> None:
    dump = subprocess.check_output(
        ["docker", "exec", name, "pg_dump", "-U", "postgres", "-Fc", "postgres"],
        cwd=ROOT,
    )
    restored = "hiring_restore_fixture"
    docker("exec", name, "createdb", "-U", "postgres", restored)
    docker(
        "exec",
        "-i",
        name,
        "pg_restore",
        "--exit-on-error",
        "-U",
        "postgres",
        "-d",
        restored,
        input=dump,
    )
    docker(
        "exec",
        "-i",
        name,
        "psql",
        "-q",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "postgres",
        "-d",
        restored,
        input=(ROOT / "supabase/tests/m04_privileges.sql").read_bytes(),
    )
    count_sql = (
        "select count(*) from hiring.jobs; "
        "select count(*) from hiring.workflow_runs; "
        "select count(*) from hiring.career_artifacts; "
        "select count(*) from hiring.evidence_records;"
    )

    def counts(database: str) -> str:
        return docker(
            "exec",
            name,
            "psql",
            "-At",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            database,
            "-c",
            count_sql,
        )

    if counts("postgres") != counts(restored):
        raise RuntimeError("Disposable restore did not preserve fixture row counts.")
    print(
        "Validated disposable backup restore, fixture counts and runtime privileges",
        flush=True,
    )


def verify_worker(name: str, image: str, test_env: dict[str, str]) -> None:
    worker = f"{name}-worker"
    docker(
        "run",
        "-d",
        "--name",
        worker,
        "--network",
        f"container:{name}",
        "-e",
        "APP_ENV=development",
        "-e",
        "WORKER_ENABLED=true",
        "-e",
        "WORKER_POLL_INTERVAL_SECONDS=0.2",
        "-e",
        "WORKER_HEARTBEAT_SECONDS=1",
        "-e",
        "DB_CONNECTION_MODE=local",
        "-e",
        "DATABASE_URL=postgresql://m04_fixture:m04-runtime-fixture"
        "@127.0.0.1:5432/postgres",
        image,
        "python",
        "-m",
        "apps.worker",
    )
    try:
        subprocess.run(
            [sys.executable, "-m", "evaluations.worker_release_smoke"],
            cwd=ROOT,
            check=True,
            env=test_env,
        )
    except subprocess.CalledProcessError:
        subprocess.run(
            ["docker", "logs", "--tail", "30", worker], cwd=ROOT, check=False
        )
        raise
    finally:
        docker("rm", "-f", worker)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--restore", action="store_true", help="Verify an isolated dump restore."
    )
    parser.add_argument("--retrieval-benchmark", action="store_true")
    parser.add_argument(
        "--worker-image", help="API image to run as an isolated worker."
    )
    options = parser.parse_args()
    name = f"hiring-m04-{uuid4().hex[:12]}"
    docker(
        "run",
        "--rm",
        "-d",
        "--name",
        name,
        "-e",
        f"POSTGRES_PASSWORD={uuid4().hex}",
        "-p",
        "127.0.0.1::5432",
        IMAGE,
    )
    try:
        deadline = monotonic() + 60
        while subprocess.run(
            ["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        ).returncode:
            if monotonic() > deadline:
                raise RuntimeError("Disposable PostgreSQL did not start.")
            sleep(0.5)
        docker(
            "exec",
            name,
            "psql",
            "-q",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-c",
            "create role anon nologin; create role authenticated nologin;",
        )
        files = sorted((ROOT / "supabase" / "migrations").glob("*.sql"))
        files += [
            ROOT / "supabase" / "seed.sql",
            ROOT / "supabase" / "tests" / "m04_privileges.sql",
        ]
        for path in files:
            if path.name == "20261210000700_postgres_work_queue.sql":
                docker(
                    "exec",
                    "-i",
                    name,
                    "psql",
                    "-q",
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-U",
                    "postgres",
                    input=b"BEGIN;\n"
                    + (ROOT / "supabase/tests/queue_before.sql").read_bytes()
                    + b"\n"
                    + path.read_bytes()
                    + b"\n"
                    + (ROOT / "supabase/tests/queue_after.sql").read_bytes()
                    + b"\nROLLBACK;\n",
                )
                print("Validated legacy queue cutover fixture", flush=True)
            docker(
                "exec",
                "-i",
                name,
                "psql",
                "-q",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "postgres",
                input=path.read_bytes(),
            )
            print(f"Validated {path.name}", flush=True)
        docker(
            "exec",
            name,
            "psql",
            "-q",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-c",
            "create role m04_fixture login password 'm04-runtime-fixture' "
            "in role hiring_runtime",
        )
        port = docker("port", name, "5432/tcp").rsplit(":", 1)[-1]
        test_env = os.environ.copy() | {"M04_TEST_PORT": port}
        subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=ROOT,
            check=True,
            env=test_env,
        )
        if options.retrieval_benchmark:
            subprocess.run(
                [sys.executable, "-m", "evaluations.benchmark_retrieval"],
                cwd=ROOT,
                check=True,
                env=test_env,
            )
        if options.restore:
            verify_restore(name)
        if options.worker_image:
            verify_worker(name, options.worker_image, test_env)
    finally:
        docker("stop", name)


if __name__ == "__main__":
    main()
