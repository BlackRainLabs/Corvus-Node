"""Pinned SHA-256 for kernel, Firecracker, and jailer. Re-check on every launch.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

import hashlib
from pathlib import Path

KERNEL_SHA256: dict[str, str] = {
    "x86_64": "7f8ba4d0787cdd4167530c686a041943b999afc1157eaf558240541a679f1030",
    "aarch64": "201156855399a4e339555d70bbd2811130f6dcd2906fede7bc63feaf4eaea5ed",
}

FIRECRACKER_TGZ_SHA256: dict[str, str] = {
    "x86_64": "400ed33374acad0ab938d0462bfcc4b86a972ea0ae36c8caaab2cf9dc9df5d4a",
    "aarch64": "73ff6d342a3a318c8c233325dbcbc422ee40713ea174d53c190bf76cd2f6d19d",
}

FIRECRACKER_BIN_SHA256: dict[str, str] = {
    "x86_64": "2f356bb4eeb6b2a2d7985825f68d88025a15d61b3018143c641c692de9da7c7a",
    "aarch64": "ac5ea76a9751955a0c181c0fb4574426ff948c10d332eca6fc8a2e01539aa574",
}

JAILER_BIN_SHA256: dict[str, str] = {
    "x86_64": "774afbfb220a3eceadaf33175076ae7cfcfb00ddef9d862091b0f56ab1eb51d6",
    "aarch64": "f007d50446d859ca27482328fe67ade42818a4ba18f931de6091cff844cfce50",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(path: Path, expected: str, *, name: str) -> None:
    actual = sha256_file(path)
    if actual != expected:
        raise ValueError(f"{name} sha256 mismatch (got {actual}, want {expected})")
