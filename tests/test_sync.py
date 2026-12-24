"""Automatischer Kursraum-Abgleich mit temporären Testdaten."""
from contextlib import closing
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from classroom_frontend.main import create_app
from classroom_kursplanung import kursraum_import, kursraum_sync
from test_kursraum import _kursraum
from test_support import classroom, _create, _login

B = "/classroom/gruppen/1"


def test_automatischer_abgleich(classroom, monkeypatch):
    settings, path, _ = _kursraum(classroom)
    with TestClient(create_app(), base_url=settings.base_url) as c:
        _login(c)
        db = c.app.state.db
        vid = _create(c, "course", "kurs-zahlen")
        c.post("/classroom/gruppen", data={"name": "6a"})
        c.post(B, data={"aktion": "verbinden", "id": vid})
        kursraum_import.importieren(db, settings, path, quelle="schule", quellgruppe=1,
                               gruppe=1, ansicht=vid, lehrkraft="admin")
        assert "4 / 5" in c.get(B).text
        c.post(B, data={"aktion":"entfernen", "id":1, "bestaetigt":"ja"})
    with closing(sqlite3.connect(path)) as src:
        src.execute("UPDATE progress SET score=5, updated_at='2026-03-01T10:00:00Z'")
        src.commit()
    vorher = path.read_bytes()
    monkeypatch.setenv("OM_H5P_SYNC", json.dumps({"schule":{"datenbank":str(path), "importe":[1]}}))
    jobs, intervall = kursraum_sync.konfiguration()
    # Beim Herunterfahren wartet der Lebenszyklus auf den laufenden Hintergrundauftrag.
    with TestClient(create_app(), base_url=settings.base_url) as c:
        _login(c)
        assert "Automatisch" in c.get(B).text
    with TestClient(create_app(), base_url=settings.base_url) as c:
        _login(c)
        db = c.app.state.db
        page = c.get(B).text
        assert "5 / 5" in page and "Igel" not in page and "1 nicht zugeordnet" in page
        assert path.read_bytes() == vorher
        assert intervall == 300
        def status():
            return db.execute("SELECT status FROM classroom_h5p_sync").fetchone()[0]
        def faellig():
            db.execute("UPDATE classroom_h5p_sync SET versuch=0")
        kursraum_sync.durchlauf(settings, jobs, intervall)
        assert "1 aktualisiert" in status()
        faellig()
        kursraum_sync.durchlauf(settings, {1:("schule", classroom / "fehlt.db")}, intervall)
        assert "Fehler" in status() and "5 / 5" in c.get(B).text
        assert not (classroom / "fehlt.db").exists()
        with closing(sqlite3.connect(path)) as src:
            src.execute("UPDATE progress SET score=2, updated_at='2025-03-01T10:00:00Z'")
            src.commit()
        faellig()
        kursraum_sync.durchlauf(settings, jobs, intervall)
        assert "1 ältere" in status() and "5 / 5" in c.get(B).text
        with closing(sqlite3.connect(path)) as src:
            src.execute("UPDATE groups SET created_at='neu'")
            src.commit()
        faellig()
        kursraum_sync.durchlauf(settings, jobs, intervall)
        assert "Fehler" in status()
        c.post(B, data={"aktion":"trennen", "id":vid, "bestaetigt":"ja"})
        kursraum_sync.durchlauf(settings, jobs, intervall)
        assert not db.execute("SELECT * FROM classroom_h5p_sync").fetchall()
        assert not db.execute("SELECT * FROM classroom_h5p_quellen").fetchall()


def test_konfiguration(monkeypatch):
    monkeypatch.delenv("OM_H5P_SYNC", raising=False)
    assert kursraum_sync.konfiguration()[0] == {}
    for raw in ('[]', '{"a":{"datenbank":"relativ","importe":[1]}}', '{"a":{"datenbank":"/x","importe":[true]}}'):
        monkeypatch.setenv("OM_H5P_SYNC", raw)
        with pytest.raises(ValueError):
            kursraum_sync.konfiguration()
