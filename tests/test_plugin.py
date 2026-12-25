"""Entry Point, Paketdaten und Abschalter des installierten Plugins."""
import ast
from importlib.metadata import entry_points
from pathlib import Path

from fastapi.testclient import TestClient

from classroom_frontend.main import create_app
from classroom_kursplanung import plugin
from test_support import classroom, _login


def test_entry_point():
    treffer = [ep for ep in entry_points(group="classroom.plugins") if ep.name == "kursplanung"]
    assert len(treffer) == 1
    assert treffer[0].load() is plugin.register


def test_package_data():
    static = Path(plugin.__file__).parent / "static"
    for name in ("classroom-kurs.css", "classroom-kurs.js"):
        assert (static / name).is_file()


def test_plugin_laesst_sich_abschalten(classroom, monkeypatch):
    for schalter, status in (("", 200), ("-kursplanung", 404)):
        monkeypatch.setenv("OM_PLUGINS", schalter)
        with TestClient(create_app(), base_url="https://classroom.example.org") as client:
            _login(client)
            assert client.get("/classroom/kurse").status_code == status


def test_frontend_imports_bleiben_hinter_der_plugin_api():
    verstöße = []
    for pfad in Path(plugin.__file__).parent.rglob("*.py"):
        for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            if isinstance(knoten, ast.ImportFrom) and (knoten.module or "").startswith("classroom_frontend"):
                if knoten.module != "classroom_frontend.plugin_api" or any(
                        alias.name.startswith("_") for alias in knoten.names):
                    verstöße.append(f"{pfad.name}:{knoten.lineno}")
            elif isinstance(knoten, ast.Import):
                for alias in knoten.names:
                    if alias.name.startswith("classroom_frontend") and alias.name != "classroom_frontend.plugin_api":
                        verstöße.append(f"{pfad.name}:{knoten.lineno}")
    assert not verstöße
