# Classroom-Kursplanung

In-Process-Plugin für „Meine Kurse“, Kursdashboard, Freigaben sowie manuellen und
zeitgesteuerten Abgleich mit einer lokalen Kursraum-Sicherung.

## Installation

```sh
python -m pip install classroom-kursplanung
# Standardmäßig aktiv, sobald das Paket installiert ist:
export OM_PLUGINS=kursplanung       # ausdrücklich einschalten
export OM_PLUGINS=-kursplanung      # abschalten
```

Das Paket pinnt derzeit auf `classroom-core==0.5.0` und `classroom-frontend==0.5.0`, weil die
Kursseiten vorhandene Host-Helfer verwenden. Diese private Host-API ist damit eine ausdrückliche
Versionsabhängigkeit, noch keine unabhängige öffentliche Fassade.

H5P-Tabellen, Release-Verwaltung, Restore und Bestandsdaten bleiben aus Kompatibilitäts- und
Datenschutzgründen im Host. Das separate Plugin `kurse` aus `h5p-courses` wird nicht benötigt;
seine Kurse erscheinen über `host.kursquellen` auf derselben Übersichtsseite.

## Konfiguration

- `OM_H5P_SYNC`: JSON-Objekt mit Kursraum-Datenbanken und freigegebenen Import-IDs
- `OM_H5P_SYNC_SEKUNDEN`: Intervall zwischen 30 und 86400 Sekunden
- CLI: `python -m classroom_kursplanung.kursraum_import --help`

## Tests

```sh
python -m pytest tests
```

Die Tests werden mit dem gebauten Wheel und den gepinnten Host-Ständen ausgeführt. Sie decken
Entry Point, Package-Data, Kursseiten, Import und Synchronisation ab.
