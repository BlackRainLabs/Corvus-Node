"""Isolation asset pin checks and operator refresh.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from pathlib import Path

import pytest

from corvus_node.node.assets import (
    assets_match_pins,
    github_install_tarball_ref,
    is_live_test_prefix,
    refresh_isolation_assets,
)
from corvus_node.vm.checksums import (
    FIRECRACKER_BIN_SHA256,
    JAILER_BIN_SHA256,
    KERNEL_SHA256,
    sha256_file,
)


def test_github_install_tarball_ref() -> None:
    ref = github_install_tarball_ref("0.2.1")
    assert ref.endswith("corvus-node-install.tar.gz")
    assert "releases/download/v0.2.1/" in github_install_tarball_ref("v0.2.1")
    assert "BlackRainLabs/Corvus-Node" in ref


def test_assets_match_pins_false_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CORVUS_NODE_PREFIX", str(tmp_path / "Corvus-Node"))
    monkeypatch.delenv("CORVUS_NODE_KERNEL", raising=False)
    monkeypatch.delenv("CORVUS_NODE_ROOTFS", raising=False)
    monkeypatch.delenv("CORVUS_NODE_FIRECRACKER", raising=False)
    monkeypatch.delenv("CORVUS_NODE_JAILER", raising=False)
    assert assets_match_pins(tmp_path / "Corvus-Node") is False


def test_assets_match_pins_true_for_recorded_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prefix = tmp_path / "Corvus-Node"
    assets = prefix / "assets"
    assets.mkdir(parents=True)
    monkeypatch.delenv("CORVUS_NODE_KERNEL", raising=False)
    monkeypatch.delenv("CORVUS_NODE_ROOTFS", raising=False)
    monkeypatch.delenv("CORVUS_NODE_FIRECRACKER", raising=False)
    monkeypatch.delenv("CORVUS_NODE_JAILER", raising=False)
    kernel = assets / "vmlinux"
    firecracker = assets / "firecracker"
    jailer = assets / "jailer"
    rootfs = assets / "rootfs.ext4"
    kernel.write_bytes(b"kernel")
    firecracker.write_bytes(b"fc")
    jailer.write_bytes(b"jailer")
    rootfs.write_bytes(b"rootfs")
    (assets / "rootfs.ext4.sha256").write_text(sha256_file(rootfs) + "\n", encoding="utf-8")
    monkeypatch.setattr(
        "corvus_node.node.assets.KERNEL_SHA256",
        {"x86_64": sha256_file(kernel), "aarch64": sha256_file(kernel)},
    )
    monkeypatch.setattr(
        "corvus_node.node.assets.FIRECRACKER_BIN_SHA256",
        {"x86_64": sha256_file(firecracker), "aarch64": sha256_file(firecracker)},
    )
    monkeypatch.setattr(
        "corvus_node.node.assets.JAILER_BIN_SHA256",
        {"x86_64": sha256_file(jailer), "aarch64": sha256_file(jailer)},
    )
    assert assets_match_pins(prefix) is True
    kernel.write_bytes(b"stale")
    assert assets_match_pins(prefix) is False


def test_refresh_refuses_live_test_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prefix = tmp_path / "Corvus-Node-dev"
    prefix.mkdir()
    monkeypatch.setattr("corvus_node.node.assets.live_test_prefix", lambda: prefix)
    assert is_live_test_prefix(prefix) is True
    assert refresh_isolation_assets("0.2.1", prefix) == 2
    err = capsys.readouterr().err
    assert "install.sh" in err


def test_refresh_skips_when_pins_already_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prefix = tmp_path / "Corvus-Node"
    prefix.mkdir()
    monkeypatch.setattr(
        "corvus_node.node.assets.installed_assets_match_pins",
        lambda _prefix=None: True,
    )
    downloaded: list[str] = []
    monkeypatch.setattr(
        "corvus_node.node.assets._download",
        lambda url, dest: downloaded.append(url),
    )
    assert refresh_isolation_assets("0.2.1", prefix) == 0
    assert downloaded == []


def test_checksum_maps_cover_both_arches() -> None:
    for table in (KERNEL_SHA256, FIRECRACKER_BIN_SHA256, JAILER_BIN_SHA256):
        assert set(table) == {"x86_64", "aarch64"}
        for digest in table.values():
            assert len(digest) == 64
