from pathlib import Path
import runpy
import sys
import pytest


def test_launcher_is_windowed_and_hides_child_console():
    builder = Path('build_launcher.ps1').read_text('utf-8')
    source = Path('launcher/Launcher.cs').read_text('utf-8')
    assert '/target:winexe' in builder
    assert 'pythonw.exe' in source
    assert 'CreateNoWindow = true' in source
    assert 'UseShellExecute = false' in source
    assert 'bootstrap.ps1' in source
    assert 'MessageBox.Show' in source


def test_gui_entrypoint_restores_streams_before_import(tmp_path, monkeypatch):
    script = Path('launch_gui.pyw').resolve()
    monkeypatch.setattr(sys, 'stdout', None)
    monkeypatch.setattr(sys, 'stderr', None)
    namespace = runpy.run_path(str(script))
    assert sys.stdout is not None and sys.stderr is not None
    sys.stdout.write('startup stream works\n')
    sys.stdout.flush()


def test_source_launcher_delegates_to_gui():
    launcher = Path('start.bat').read_text('utf-8').lower()
    assert 'livetranslate.exe' in launcher
    assert 'python.exe main.py' not in launcher
    assert 'pause' not in launcher


def test_portable_release_compiles_gui_entrypoint():
    builder = Path('build_release.ps1').read_text('utf-8').lower()
    assert 'build_launcher.ps1' in builder
    assert 'livetranslate.exe' in builder

def test_gui_entrypoint_logs_import_failure(monkeypatch, capsys):
    from types import SimpleNamespace
    namespace = runpy.run_path(str(Path('launch_gui.pyw').resolve()))
    def fail():
        raise RuntimeError('synthetic startup failure')
    monkeypatch.setitem(sys.modules, 'main', SimpleNamespace(main=fail))
    assert namespace['run']() == 1
    assert 'synthetic startup failure' in capsys.readouterr().err
