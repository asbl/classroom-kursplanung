"""Kursraum-Import ausschließlich mit synthetischen temporären Daten."""
from contextlib import closing
import hashlib
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient

from classroom_core.catalog import Catalog
from classroom_core.config import Settings
from classroom_frontend.main import create_app
from classroom_kursplanung import kursraum_import
from test_support import classroom, _catalog, _create, _login, _publish, _publish_view


def _quelle(src, digest):
    src.executescript("""
        CREATE TABLE IF NOT EXISTS courses(id,slug,title,imported_at);
        CREATE TABLE IF NOT EXISTS chapters(id,course_id,position,slug,title,hidden DEFAULT 0,published DEFAULT 1);
        CREATE TABLE IF NOT EXISTS activities(id,course_id,chapter_id,identifier,title,position,
                                              player DEFAULT 'h5p',package_hash,published DEFAULT 1);
        CREATE TABLE IF NOT EXISTS groups(id,course_id,name,created_at,status DEFAULT 'active');
        CREATE TABLE IF NOT EXISTS participants(id,group_id,alias,created_at,status DEFAULT 'active');
        CREATE TABLE IF NOT EXISTS progress(participant_id,activity_id,solved,completion,score,max_score,
                                             attempts,updated_at,draft_json,state_json);
        INSERT INTO courses(id,slug,title,imported_at) VALUES(1,'course-1','Kurs','2026-01-01');
        INSERT INTO chapters(id,course_id,position,slug,title) VALUES(1,1,1,'eins','Start');
        INSERT INTO groups(id,course_id,name,created_at) VALUES(1,1,'Test','2026-01-01');
        INSERT INTO participants(id,group_id,alias,created_at,status) VALUES
            (7,1,'Igel','2026-01-01','active'),(8,1,'Fuchs','2026-01-01','active'),(9,1,'Alt','2026-01-01','archived');
        INSERT INTO activities(id,course_id,chapter_id,identifier,title,position,package_hash)
            VALUES(1,1,1,'a1','Objekte',1,'alt');
        INSERT INTO progress(participant_id,activity_id,solved,completion,score,max_score,attempts,updated_at,draft_json)
            VALUES(8,1,1,1,4,5,2,'2026-02-01T10:00:00+00:00','"privat"');
    """)
    src.execute("UPDATE activities SET package_hash=?", (digest,))
    src.commit()


def _kursraum(classroom):
    settings = Settings.from_env()
    raw = _catalog("kurs-zahlen", "Zahlen", kind="course").model_dump(mode="json", by_alias=True)
    mid = "h5p:course-1:a1"
    digest = hashlib.sha256(b"test").hexdigest()
    item = raw["items"].pop("h5p:a1")
    item.update(material_id=mid, player="h5p", versions=[dict(version=digest, sha256=digest, entry="a.h5p",
                                                             files=[dict(role="h5p", href="a.h5p")])])
    raw["items"][mid] = item
    raw["collections"][0]["sections"][0]["entries"][0].update(material_id=mid, version=digest)
    _publish(classroom, settings, Catalog.model_validate(raw), {"a.h5p": b"test"})
    path = classroom / "synthetisch.sqlite3"
    with closing(sqlite3.connect(path)) as src:
        _quelle(src, digest)
    return settings, path, digest


def test_import(classroom, monkeypatch, capsys):
    settings, path, digest = _kursraum(classroom)
    vorher = path.read_bytes()
    with TestClient(create_app(), base_url="https://classroom.example.org") as client:
        _login(client)
        db = client.app.state.db
        vid = _create(client, "course", "kurs-zahlen")
        route = client.post("/classroom/gruppen", data={"name": "6a"}).url.path
        args = dict(quelle="test", quellgruppe=1, gruppe=1, ansicht=vid, lehrkraft="admin")
        with pytest.raises(ValueError, match="verknüpft"):
            kursraum_import.importieren(db, settings, path, **args)
        assert client.post(route, data={"aktion": "verbinden", "id": vid}).is_success
        assert "/gruppen/1#lernstand" in client.get(f"/classroom/kurse/{vid}").text
        client.post(route, data={"aktion": "hinzufuegen", "kuerzel": "Fuchs"})
        with pytest.raises(ValueError, match="ausdrücklich"):
            kursraum_import.importieren(db, settings, path, **args)
        assert "Igel" not in client.get(route).text
        mapping = classroom / "ids.json"
        mapping.write_text('{"8":1}')
        argv = ["import", "--datenbank", str(path), "--zuordnung", str(mapping)]
        for key, value in args.items():
            argv.extend(["--" + key, str(value)])
        monkeypatch.setattr(sys, "argv", argv)
        kursraum_import.main()
        assert "Probelauf" in capsys.readouterr().out and "Igel" not in client.get(route).text
        argv.append("--uebernehmen")
        kursraum_import.main()
        assert path.read_bytes() == vorher
        page = client.get(route).text
        assert "Igel" in page and "4 / 5" in page and "privat" not in page and ">Alt<" not in page
        assert kursraum_import.importieren(db, settings, path, **args)["unveraendert"] == 1
        with closing(sqlite3.connect(path)) as src:
            for sql, key in [("score=2, updated_at='2025-02-01T11:00:00Z'", "aelter"),
                             ("score=5, updated_at='2026-02-01T11:00:00Z'", "uebernommen"),
                             ("package_hash='anders'", "nicht_passend")]:
                src.execute("UPDATE " + ("activities" if "package_hash" in sql else "progress") + " SET " + sql)
                src.commit()
                assert kursraum_import.importieren(db, settings, path, **args)[key] == 1
            src.execute("UPDATE activities SET package_hash=?", (digest,))
            src.execute("UPDATE chapters SET hidden=1")
            src.commit()
            hidden = kursraum_import.importieren(db, settings, path, **args)
            assert not any(hidden[k] for k in ("uebernommen", "unveraendert", "nicht_passend"))
            src.execute("UPDATE courses SET slug='anderer-kurs'")
            src.commit()
            with pytest.raises(ValueError, match="Kurskennung"):
                kursraum_import.importieren(db, settings, path, **args)
        assert "5 / 5" in client.get(route).text
        assert "5 / 5 Punkte" not in client.get(route + "/vorschau/1").text
        from test_support import _publish_view
        _publish_view(client, "course", vid)
        assert "5 / 5 Punkte" in client.get(route + "/vorschau/1").text
        assert "5 / 5 Punkte" not in client.get(route + "/vorschau/2").text
        cards = client.post(route, data={"aktion": "ausgeben"})
        assert "Igel" in cards.text and "Fuchs" not in cards.text
        client.post(route, data={"aktion": "trennen", "id": vid, "bestaetigt": "ja"})
        assert not db.execute("SELECT * FROM classroom_h5p_stand").fetchall()
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
