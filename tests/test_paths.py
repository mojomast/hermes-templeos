from __future__ import annotations

import pytest

from templeos.paths import PathError, confine, ensure_layout, home, socket_paths


def test_home_uses_templeos_home(tos_home):
    assert home() == tos_home.resolve()
    root = ensure_layout()
    assert (root / "isos").is_dir()
    assert (root / "disks").is_dir()
    socks = socket_paths()
    assert socks["qmp"].name == "qmp.sock"
    assert socks["vnc"].parent == root / "sockets"


def test_confine_rejects_escape_and_symlink(tos_home, tmp_path):
    inside = tos_home / "disks" / "guest.qcow2"
    inside.parent.mkdir(parents=True, exist_ok=True)
    inside.write_bytes(b"x")
    assert confine(inside, tos_home, "disk") == inside.resolve()
    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(PathError, match="must stay inside"):
        confine(outside, tos_home, "disk")
    with pytest.raises(PathError, match="must stay inside"):
        confine(tos_home / ".." / "outside", tos_home, "disk")
    link = tos_home / "escape"
    link.symlink_to(outside)
    with pytest.raises(PathError, match="must stay inside"):
        confine(link, tos_home, "disk")
    with pytest.raises(PathError, match="empty"):
        confine("  ", tos_home, "disk")


def test_home_rejects_filesystem_root(monkeypatch, tmp_path):
    monkeypatch.setenv("TEMPLEOS_HOME", "/")
    with pytest.raises(PathError, match="filesystem root"):
        home()


def test_data_dir_uses_public_get_hermes_home_not_private_plugin_api(monkeypatch, tmp_path):
    import sys
    import types
    from pathlib import Path

    from templeos import paths

    monkeypatch.delenv("TEMPLEOS_HOME", raising=False)
    hermes_home = tmp_path / "hermes-home"
    fake_constants = types.ModuleType("hermes_constants")
    fake_constants.get_hermes_home = lambda: hermes_home
    monkeypatch.setitem(sys.modules, "hermes_constants", fake_constants)

    # A private hermes_cli.plugins.plugin_data_dir must never be consulted.
    fake_cli = types.ModuleType("hermes_cli")
    fake_plugins = types.ModuleType("hermes_cli.plugins")

    def private_plugin_data_dir(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("plugin_data_dir (private API) was used")

    fake_plugins.plugin_data_dir = private_plugin_data_dir
    fake_cli.plugins = fake_plugins
    monkeypatch.setitem(sys.modules, "hermes_cli", fake_cli)
    monkeypatch.setitem(sys.modules, "hermes_cli.plugins", fake_plugins)

    assert home() == (hermes_home / "plugin-data" / paths.PLUGIN_ID).resolve()
    assert "plugin_data_dir" not in Path(paths.__file__).read_text()
    assert "hermes_cli" not in Path(paths.__file__).read_text()


def test_data_dir_falls_back_outside_hermes(monkeypatch, tmp_path):
    import sys

    monkeypatch.delenv("TEMPLEOS_HOME", raising=False)
    monkeypatch.setitem(sys.modules, "hermes_constants", None)  # import raises
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert home() == (tmp_path / "xdg" / "hermes-plugins" / "templeos").resolve()
