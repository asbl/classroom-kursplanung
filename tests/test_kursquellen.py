"""Externe Kursquellen und eigene Kursplanung erscheinen gemeinsam."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from classroom_core.config import Settings
from classroom_frontend import erweiterungen
from classroom_frontend.main import create_app
from test_support import classroom, _catalog, _create, _login, _publish


def test_kurse_aus_beiden_quellen_auf_einer_seite(classroom, monkeypatch):
    _publish(classroom, Settings.from_env(), _catalog("kurs-oop", "Kapitel", kind="course"))

    def register(app, host):
        host.kursquellen.append(lambda owner: [
            host.Kurs("oop", "OOP <H5P>", "2 Kapitel", "Läuft für 5a", "/classroom/fremd/oop"),
            host.Kurs("sql", "SQL <Kurs>", "3 Kapitel", "Nicht gestartet", "/classroom/fremd/sql")])

    echte_entry_points = erweiterungen.entry_points
    monkeypatch.setattr(erweiterungen, "entry_points", lambda group: [
        *echte_entry_points(group=group),
        SimpleNamespace(name="fremd", load=lambda: register, dist=None)])
    monkeypatch.setenv("OM_PLUGINS", "fremd")
    with TestClient(create_app(), base_url="https://classroom.example.org") as client:
        _login(client)
        assert "OOP &lt;H5P&gt;" in client.get("/classroom/kurse").text
        vid = _create(client, "course", "kurs-oop", "Meine OOP")
        seite = client.get("/classroom/kurse").text
        assert seite.count('class="kl-karte"') == 2 and "OOP &lt;H5P&gt;" not in seite
        assert "Meine OOP" in seite and 'href="/classroom/fremd/oop"' in seite and "Läuft für 5a" in seite
        assert "SQL &lt;Kurs&gt;" in seite and "Noch kein Kurs" not in seite
        dashboard = client.get(f"/classroom/kurse/{vid}").text
        assert 'href="/classroom/fremd/oop"' in dashboard and "fremd/sql" not in dashboard
