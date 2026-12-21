"""guest/bake.sh: mmdebstrap unshare and Debian keys on Ubuntu.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_mmdebstrap_streams_tar_via_world_writable_tmp() -> None:
    text = (ROOT / "guest" / "bake.sh").read_text()
    assert "mmdebstrap_tmpdir" in text
    assert "--format=tar" in text
    assert "printf '/tmp'" in text
    mm_block = text.split("baking rootfs with mmdebstrap", 1)[1].split(
        "baking rootfs with debootstrap", 1
    )[0]
    assert 'bookworm "$tree"' not in mm_block
    assert "--format=tar" in mm_block
    assert "--keyring=" in mm_block
    assert 'mkdir -p "$1/etc/apt/trusted.gpg.d"' in mm_block
    assert "copy-in" in mm_block
    assert "signed-by=" not in mm_block
    assert "fetching Debian archive keyring" in text
    assert 'echo "fetching Debian archive keyring' in text
    assert ">&2" in text.split("fetching Debian archive keyring", 1)[1][:80]


def test_bake_pins_debian_archive_keyring() -> None:
    text = (ROOT / "guest" / "bake.sh").read_text()
    assert "debian-archive-keyring_2025.1_all.deb" in text
    assert "9ea7778e443144ca490668737a8ab22dd3e748bb99e805e22ec055abeb3c7fac" in text
    assert "debian_keyring_for_unshare" in text
    install = (ROOT / "packaging" / "operator-install.sh").read_text()
    assert "debian-archive-keyring" in install


def test_bake_pins_firecracker_and_kernel() -> None:
    text = (ROOT / "guest" / "bake.sh").read_text()
    checksums = (ROOT / "src" / "corvus_node" / "vm" / "checksums.py").read_text()
    assert 'FC_VERSION="v1.19.0"' in text
    assert "vmlinux-6.18.65" in text
    assert "firecracker-ci/20261216-389b9d58e0cc-0" in text
    assert "v1.16.1" not in text
    assert "vmlinux-6.1.141" not in text
    for digest in (
        "7f8ba4d0787cdd4167530c686a041943b999afc1157eaf558240541a679f1030",
        "201156855399a4e339555d70bbd2811130f6dcd2906fede7bc63feaf4eaea5ed",
        "400ed33374acad0ab938d0462bfcc4b86a972ea0ae36c8caaab2cf9dc9df5d4a",
        "73ff6d342a3a318c8c233325dbcbc422ee40713ea174d53c190bf76cd2f6d19d",
        "2f356bb4eeb6b2a2d7985825f68d88025a15d61b3018143c641c692de9da7c7a",
        "ac5ea76a9751955a0c181c0fb4574426ff948c10d332eca6fc8a2e01539aa574",
        "774afbfb220a3eceadaf33175076ae7cfcfb00ddef9d862091b0f56ab1eb51d6",
        "f007d50446d859ca27482328fe67ade42818a4ba18f931de6091cff844cfce50",
    ):
        assert digest in text
        assert digest in checksums


def test_bake_copies_payload_without_host_pydantic() -> None:
    text = (ROOT / "guest" / "bake.sh").read_text()
    assert "spec_from_file_location" in text
    assert "from corvus_node.vm.guest_payload" not in text
    payload = text.split("install_payload()", 1)[1].split("install_pydantic()", 1)[0]
    assert "PYTHONPATH=" not in payload
