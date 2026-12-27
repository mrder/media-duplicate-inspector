from __future__ import annotations

import os

import pytest


def test_root_outside_scan_base_rejected(app_env):
    from app.path_safety import PathSafetyError, resolve_root_path

    outside = app_env["data_dir"]  # existiert, liegt aber nicht unter scan_base
    with pytest.raises(PathSafetyError):
        resolve_root_path(str(outside))


def test_root_inside_scan_base_accepted(app_env):
    from app.path_safety import resolve_root_path

    root_dir = app_env["scan_base"] / "filme"
    root_dir.mkdir()
    resolved = resolve_root_path(str(root_dir))
    assert resolved == root_dir.resolve()


def test_root_must_be_absolute(app_env):
    from app.path_safety import PathSafetyError, resolve_root_path

    with pytest.raises(PathSafetyError):
        resolve_root_path("relative/pfad")


def test_browse_path_traversal_rejected(app_env):
    from app.path_safety import PathSafetyError, validate_relative_browse_path

    root_dir = app_env["scan_base"] / "filme"
    root_dir.mkdir()
    with pytest.raises(PathSafetyError):
        validate_relative_browse_path(root_dir, "../../etc")
    with pytest.raises(PathSafetyError):
        validate_relative_browse_path(root_dir, "/etc")


def test_browse_path_symlink_rejected(app_env, tmp_path):
    from app.path_safety import PathSafetyError, validate_relative_browse_path

    root_dir = app_env["scan_base"] / "filme"
    root_dir.mkdir()
    outside_target = tmp_path / "secret"
    outside_target.mkdir()
    link = root_dir / "link_to_outside"
    try:
        os.symlink(outside_target, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks nicht ohne erhöhte Rechte erstellbar (z. B. Windows ohne Dev-Modus)")
    with pytest.raises(PathSafetyError):
        validate_relative_browse_path(root_dir, "link_to_outside")


def test_safe_walk_skips_symlinks(app_env, tmp_path):
    from app.path_safety import safe_walk

    root_dir = app_env["scan_base"] / "filme"
    root_dir.mkdir()
    (root_dir / "real.txt").write_bytes(b"hello")
    outside_target = tmp_path / "outside.txt"
    outside_target.write_bytes(b"geheim")
    link = root_dir / "link.txt"
    try:
        os.symlink(outside_target, link)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks nicht ohne erhöhte Rechte erstellbar (z. B. Windows ohne Dev-Modus)")

    found = []
    for _dir_path, files in safe_walk(root_dir):
        for name, _st in files:
            found.append(name)
    assert "real.txt" in found
    assert "link.txt" not in found


def test_check_mount_readonly_unconfirmed_without_proc(app_env):
    from app.path_safety import check_mount_readonly

    is_ro, detail = check_mount_readonly(app_env["scan_base"])
    if os.name != "posix" or not os_path_proc_exists():
        assert is_ro is None
        assert "nicht bestätigbar" in detail


def os_path_proc_exists() -> bool:
    from pathlib import Path

    return Path("/proc/self/mountinfo").exists()
