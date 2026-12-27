from __future__ import annotations

import hashlib
import os

import pytest

from app.hashing import HashError, bytes_equal, compute_full_hash, compute_partial_hash


def test_full_hash_matches_hashlib(tmp_path):
    f = tmp_path / "a.bin"
    data = os.urandom(5000)
    f.write_bytes(data)
    assert compute_full_hash(f) == hashlib.sha256(data).hexdigest()


def test_full_hash_size_mismatch_raises(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"x" * 100)
    with pytest.raises(HashError):
        compute_full_hash(f, expected_size=999)


def test_partial_hash_small_file_reads_whole_file_once(tmp_path):
    f = tmp_path / "small.bin"
    data = b"abcdef"
    f.write_bytes(data)
    digest = compute_partial_hash(f, len(data), sample_bytes=65536)
    assert digest == hashlib.sha256(data).hexdigest()


def test_partial_hash_large_file_uses_head_and_tail(tmp_path):
    f = tmp_path / "large.bin"
    head = b"H" * 10
    middle = b"M" * 1000
    tail = b"T" * 10
    f.write_bytes(head + middle + tail)
    digest = compute_partial_hash(f, len(head) + len(middle) + len(tail), sample_bytes=10)
    expected = hashlib.sha256(head + tail).hexdigest()
    assert digest == expected


def test_bytes_equal_true_for_identical_content(tmp_path):
    a = tmp_path / "a.bin"
    b = tmp_path / "b.bin"
    a.write_bytes(b"identical content")
    b.write_bytes(b"identical content")
    assert bytes_equal(a, b) is True


def test_bytes_equal_false_for_different_content(tmp_path):
    a = tmp_path / "a.bin"
    b = tmp_path / "b.bin"
    a.write_bytes(b"content one")
    b.write_bytes(b"content two")
    assert bytes_equal(a, b) is False


def test_symlink_never_opened_for_hashing(tmp_path):
    target = tmp_path / "target.bin"
    target.write_bytes(b"secret")
    link = tmp_path / "link.bin"
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks nicht ohne erhöhte Rechte erstellbar (z. B. Windows ohne Dev-Modus)")
    with pytest.raises(HashError):
        compute_full_hash(link)
    with pytest.raises(HashError):
        compute_partial_hash(link, 6, sample_bytes=65536)
