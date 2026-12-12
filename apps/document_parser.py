"""Fixed-purpose child process for parsing untrusted document data."""

import os
import subprocess
import sys

from pydantic import ValidationError

from sdk.storage.processing import (
    DocumentProcessingError,
    ParsedDocument,
    process_document,
)


def parse_isolated(
    data: bytes,
    media: str,
    *,
    max_bytes: int,
    max_pages: int,
    timeout: float,
) -> ParsedDocument:
    if not data or len(data) > max_bytes:
        raise DocumentProcessingError("Document size exceeds the processing limit.")
    child_env = {
        name: value
        for name, value in os.environ.items()
        if name.upper()
        in {"SYSTEMROOT", "WINDIR", "PATH", "LANG", "LC_ALL", "TEMP", "TMP"}
    }
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "apps.document_parser",
                media,
                str(max_bytes),
                str(max_pages),
            ],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=True,
            env=child_env,
        )
        return ParsedDocument.model_validate_json(result.stdout)
    except (OSError, subprocess.SubprocessError, ValidationError):
        raise DocumentProcessingError(
            "Document parser failed or exceeded its deadline."
        ) from None


def main() -> None:
    media, size, pages = sys.argv[1:]
    limit = int(size)
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (512_000_000, 512_000_000))
    try:
        parsed = process_document(
            sys.stdin.buffer.read(limit + 1),
            media,
            max_bytes=limit,
            max_pages=int(pages),
        )
    except (DocumentProcessingError, MemoryError):
        raise SystemExit(2) from None
    sys.stdout.buffer.write(parsed.model_dump_json().encode())


if __name__ == "__main__":
    main()
