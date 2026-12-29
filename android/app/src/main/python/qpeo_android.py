"""Private, in-process Android adapter; never starts a provider or shell."""
import os
from pathlib import Path
import tempfile
import threading
import zipfile

_lock = threading.RLock()
_panel = None
_http = None
_thread = None
_url = None
_home = None


def start(home, cache, tunnel):
    global _panel, _http, _thread, _url, _home
    with _lock:
        if _thread and _thread.is_alive() and not _panel.exit_requested:
            return _url
        if _thread and _thread.is_alive():
            raise RuntimeError("Qpeo sedang ditutup")
        _home = Path(home).resolve()
        _home.mkdir(parents=True, exist_ok=True)
        projects = _home / "Projects"
        projects.mkdir(exist_ok=True)
        os.environ["HOME"] = str(_home)
        os.environ["TMPDIR"] = cache
        os.environ["QPEO_ANDROID_HOME"] = str(_home)
        os.environ["QPEO_ANDROID_TUNNEL_BINARY"] = tunnel
        tempfile.tempdir = cache
        import qpeo_runtime as runtime
        runtime.BASE = _home / ".qpeo-local"
        runtime.BASE.mkdir(exist_ok=True)
        _panel = panel = runtime.LocalPanel()
        _http, _url = runtime.panel_server(panel)
        http = _http

        def serve():
            try:
                while not panel.exit_requested:
                    http.handle_request()
            finally:
                panel.close()
                http.server_close()

        _thread = threading.Thread(target=serve, name="qpeo-panel", daemon=True)
        _thread.start()
        return _url


def running():
    return bool(_thread and _thread.is_alive() and not _panel.exit_requested)


def stop():
    with _lock:
        if _panel:
            _panel.exit_requested = True
            if _panel.stop_event:
                _panel.stop_event.set()


def stop_and_wait():
    stop()
    if _thread:
        _thread.join(timeout=22)


def export_project():
    """Export only saved project data, no snapshot, credential or runtime state."""
    with _lock:
        if not _panel:
            raise RuntimeError("Buka proyek dahulu")
        with _panel.lock:
            if _panel.phase != "complete" or not _panel.folder:
                raise RuntimeError("Simpan proyek sebelum mengekspor")
            import qpeo_runtime as runtime
            root = runtime.remote_project_root(_panel.folder)
            fd, path = tempfile.mkstemp(prefix="qpeo-export-", suffix=".zip")
            os.close(fd)
            try:
                engine = runtime.Engine(root, runtime.BASE, False)
                with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                    for rel in runtime.chat_share(root, 512):
                        target = runtime.remote_project_path(engine, rel)
                        z.write(target, rel)
                return path
            except BaseException:
                Path(path).unlink(missing_ok=True)
                raise
