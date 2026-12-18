"""Exercise owned Win32 file dialogs without opening a desktop window."""

import ctypes
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import Window
from swirui.platforms import NativeWindowHandle
from swirui.platforms.windows import Win32PlatformBackend
from swirui.platforms.windows_files import _OpenFileName


@pytest.fixture
def dialogs(monkeypatch):
    library = Mock()
    library.GetOpenFileNameW.return_value = 0
    library.GetSaveFileNameW.return_value = 0
    library.CommDlgExtendedError.return_value = 0
    monkeypatch.setattr(ctypes, "WinDLL", Mock(return_value=library), raising=False)
    backend = Win32PlatformBackend.__new__(Win32PlatformBackend)
    backend._initialized = True
    window = Window()
    window.native_handle = NativeWindowHandle(123)
    backend._windows = {window.native_handle}
    window._platform_backend = backend
    return window, library


def test_open_returns_one_existing_unicode_file_with_owned_dialog(dialogs, tmp_path):
    window, library = dialogs
    target = tmp_path / "Zażółć 🌍.json"
    target.write_text("{}", encoding="utf-8")
    cwd = Path.cwd()

    def choose(pointer):
        dialog = ctypes.cast(pointer, ctypes.POINTER(_OpenFileName)).contents
        assert dialog.hwndOwner == 123
        assert dialog.lpstrTitle == "Otwórz motyw"
        assert dialog.lpstrFilter == "JSON files (*.json)"
        assert dialog.lpstrDefExt == "json"
        assert dialog.nFilterIndex == 1
        assert dialog.Flags & 0x1000  # FILEMUSTEXIST
        assert dialog.Flags & 0x800  # PATHMUSTEXIST
        assert dialog.Flags & 0x8  # NOCHANGEDIR
        assert not dialog.Flags & (0x2 | 0x200)  # OVERWRITEPROMPT, ALLOWMULTISELECT
        assert not ctypes.wstring_at(dialog.lpstrFile)
        name = ctypes.create_unicode_buffer(str(target))
        assert len(name) <= dialog.nMaxFile
        ctypes.memmove(dialog.lpstrFile, name, ctypes.sizeof(name))
        return 1

    library.GetOpenFileNameW.side_effect = choose
    assert window.choose_open_file(extension="json", title="Otwórz motyw") == target
    assert Path.cwd() == cwd
    assert target.read_text(encoding="utf-8") == "{}"
    library.GetSaveFileNameW.assert_not_called()
    library.CommDlgExtendedError.assert_not_called()


def test_open_all_files_cancel_and_native_error(dialogs):
    window, library = dialogs

    def cancel(pointer):
        dialog = ctypes.cast(pointer, ctypes.POINTER(_OpenFileName)).contents
        assert dialog.lpstrTitle == "Open"
        assert dialog.lpstrFilter == "All files (*.*)"
        assert dialog.lpstrDefExt is None
        return 0

    library.GetOpenFileNameW.side_effect = cancel
    assert window.choose_open_file() is None
    library.CommDlgExtendedError.return_value = 0x3002
    with pytest.raises(OSError, match="Open.*3002"):
        window.choose_open_file()


@pytest.mark.parametrize("error", [0, 0x3002])
def test_open_restores_working_directory_after_browsing(dialogs, tmp_path, monkeypatch, error):
    window, library = dialogs
    previous = Path.cwd()

    def browse_and_cancel(pointer):
        monkeypatch.chdir(tmp_path)
        return 0

    library.GetOpenFileNameW.side_effect = browse_and_cancel
    library.CommDlgExtendedError.return_value = error
    if error:
        with pytest.raises(OSError):
            window.choose_open_file()
    else:
        assert window.choose_open_file() is None
    assert Path.cwd() == previous


def test_open_rejects_empty_native_result_and_detached_window(dialogs):
    window, library = dialogs
    library.GetOpenFileNameW.return_value = 1
    with pytest.raises(OSError):
        window.choose_open_file()
    window.native_handle = NativeWindowHandle(456)
    with pytest.raises(ValueError, match="Unknown"):
        window.choose_open_file()
    library.GetOpenFileNameW.assert_called_once()
    with pytest.raises(NotImplementedError):
        Window().choose_open_file()


@pytest.mark.parametrize("suffix", ["*.json", "x;*", "js\0on", "a/b", "..", "x\\y", "js\non"])
def test_invalid_filter_never_reaches_native_dialog(dialogs, suffix):
    window, library = dialogs
    with pytest.raises(ValueError):
        window.choose_open_file(extension=suffix)
    library.GetOpenFileNameW.assert_not_called()


def test_invalid_title_never_reaches_native_dialog(dialogs):
    window, library = dialogs
    with pytest.raises(ValueError):
        window.choose_open_file(title="a\0b")
    library.GetOpenFileNameW.assert_not_called()


def test_save_preserves_suggested_path_and_overwrite_prompt(dialogs, tmp_path):
    window, library = dialogs
    suggested = tmp_path / "Motyw.json"

    def cancel(pointer):
        dialog = ctypes.cast(pointer, ctypes.POINTER(_OpenFileName)).contents
        assert ctypes.wstring_at(dialog.lpstrFile) == suggested.name
        assert dialog.lpstrInitialDir == str(tmp_path)
        assert dialog.lpstrDefExt == "json"
        assert dialog.Flags & 0x2
        assert not dialog.Flags & 0x1000
        return 0

    library.GetSaveFileNameW.side_effect = cancel
    assert window.choose_save_file(str(suggested)) is None
    library.GetOpenFileNameW.assert_not_called()
    assert not suggested.exists()
