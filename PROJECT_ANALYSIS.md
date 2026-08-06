# Projektanalyse: AMELIE Cinema Bridge

## Ausgangslage und Untersuchungsumfang

Diese Analyse bezieht sich auf den vollständig im aktuellen Git-Stand (`a399833`,
Branch `work`) vorhandenen Inhalt. Das Repository enthält ausschließlich die leere,
versionierte Platzhalterdatei `.gitkeep`. Es gibt keine Python-Dateien, keine
Konfigurationsdateien, keine Abhängigkeitsspezifikation, keine Assets, keine Tests
und keine Dokumentation. Auch weitere Branches, Tags oder frühere Commits mit
Anwendungscode sind lokal nicht vorhanden.

Deshalb lassen sich die angefragten Programmabläufe und Fehlerursachen nicht am
Quellcode nachvollziehen. Die folgenden Abschnitte unterscheiden ausdrücklich
zwischen dem **feststellbaren Ist-Zustand** und allgemeinen **Prüfhypothesen**, die
erst mit dem fehlenden Anwendungscode, Beispielprojekten und Laufzeitprotokollen
verifiziert werden können.

## 1. Projektstruktur

Die versionierte Projektstruktur lautet vollständig:

```text
AMELIE-Cinema-Bridge/
└── .gitkeep    # leere Platzhalterdatei, 0 Byte
```

Der Ordner `.git/` enthält lediglich die lokale Git-Verwaltung und ist kein Teil
des versionierten Projekts. Aus der vorhandenen Struktur sind weder Architektur,
Module, Einstiegspunkte noch Zielplattformen ableitbar.

## 2. Zweck jeder Python-Datei

Im Repository existiert keine Datei mit der Endung `.py` und damit keine
Python-Datei, deren Zweck beschrieben werden könnte. Insbesondere sind weder ein
Cinema-4D-Plug-in beziehungsweise Skript noch Export-, Upload- oder
Viewer-Startmodule vorhanden.

## 3. Ablauf des Exportprozesses

Ein Exportprozess ist im aktuellen Stand nicht implementiert oder dokumentiert.
Es fehlen unter anderem:

- ein aufrufbarer Einstiegspunkt und eine Cinema-4D-Integration,
- die Auswahl und Traversierung von Szene beziehungsweise Objekten,
- Exportoptionen und ein Zielpfad,
- Serialisierung oder ein Aufruf eines GLTF-/GLB-Exporters,
- Fortschritts-, Fehler- und Aufräumlogik.

Eine belastbare Ablaufbeschreibung ist deshalb nicht möglich. Zur Rekonstruktion
wären mindestens der Plug-in-Einstiegspunkt, sämtliche aufgerufenen Exportmodule
und ein Laufzeitprotokoll eines Exports erforderlich.

## 4. Ablauf des Uploads

Ein Upload ist weder als Python-Code noch als Konfiguration vorhanden. Nicht
feststellbar sind daher insbesondere:

- Ziel-URL und API-Protokoll,
- Authentifizierung und Header,
- Form der Nutzdaten (Einzeldatei, Multipart-Upload oder Archiv),
- Zeitüberschreitungen, Wiederholungsversuche und Fehlerbehandlung,
- Interpretation der Serverantwort und Ermittlung einer Viewer-URL.

Der tatsächliche Ablauf kann erst anhand des fehlenden HTTP-Clients, seiner
Konfiguration und der zugehörigen Server-API analysiert werden.

## 5. Ablauf des Viewer-Starts

Es gibt keinen Code, der einen Viewer startet, eine URL erzeugt oder einen
Browser beziehungsweise Prozess öffnet. Unklar bleibt, ob der Viewer lokal oder
entfernt läuft und ob ihm eine einzelne GLB-Datei, mehrere URLs, eine Szenen-ID
oder ein Manifest übergeben werden soll. Auch ein Viewer-Frontend ist nicht Teil
dieses Repository-Stands.

## 6. Materialexport

Eine Materialkonvertierung ist nicht vorhanden. Daher kann nicht geprüft werden,
wie Cinema-4D-Materialien auf glTF-PBR-Eigenschaften abgebildet werden, etwa:

- Basisfarbe und Basisfarbentextur,
- Metall-/Rauheitswerte und zugehörige Kanäle,
- Normalen-, Emissions- und Ambient-Occlusion-Texturen,
- Transparenzmodus, Alphagrenzwert und doppelseitige Darstellung,
- UV-Sets, Projektion, Texturtransformation und Farbraum,
- Node-Materialien gegenüber klassischen Materialien.

Für eine konkrete Analyse werden die Materialextraktion, die Mapping-Tabellen
beziehungsweise Konvertierungsfunktionen sowie repräsentative Cinema-4D-Szenen
benötigt.

## 7. GLB-Verarbeitung

Im Repository gibt es weder GLB-Dateien noch Code zum Erzeugen, Lesen, Ändern,
Validieren oder Bündeln von GLB-Daten. Es ist somit nicht erkennbar,

- welcher Exporter und welche glTF-Version verwendet werden,
- ob Texturen eingebettet oder extern referenziert werden,
- ob nach dem Export eine Optimierung oder Kompression erfolgt,
- wie mehrere Objekte, Szenen, Knoten und Materialien behandelt werden,
- ob Erweiterungen wie Draco, Meshopt oder KTX2 eingesetzt werden,
- ob eine Validierung vor dem Upload stattfindet.

Eine künftige Untersuchung sollte erzeugte Dateien zusätzlich mit einem
glTF-Validator prüfen und die JSON- sowie BIN-Chunks eines fehlerhaften und eines
funktionierenden Exports vergleichen.

## 8. Bekannte Schwachstellen

Aus dem vorhandenen Quellstand können keine implementierungsspezifischen
Schwachstellen identifiziert werden. Die zentrale, unmittelbar feststellbare
Schwachstelle ist, dass der gesamte Anwendungscode und jede Betriebsanleitung
fehlen. Dadurch sind Reproduzierbarkeit, Tests, Wartung und Fehlerdiagnose nicht
möglich.

Aus den genannten Fehlersymptomen ergeben sich lediglich folgende allgemeine
Risikobereiche, nicht jedoch bestätigte Defekte:

- verlustbehaftete Materialübersetzung zwischen Cinema 4D und glTF,
- fehlerhafte Auflösung oder Einbettung von Texturpfaden,
- nicht abgefangene Fehler oder zu hoher Speicherbedarf im Cinema-Prozess,
- falsche UV-/Sampler- oder Alpha-Einstellungen,
- ein uneindeutiger Datenvertrag für mehrere Objekte zwischen Export, Upload und
  Viewer.

Zusätzlich fehlen automatisierte Tests, Beispieldaten, Logging und eine
Abhängigkeitsfixierung, mit denen solche Risiken eingegrenzt werden könnten.

## 9. Vermutete Entstehungsorte der gemeldeten Fehler

Die folgenden Angaben sind **Prüfhypothesen**. Ohne Code und reproduzierbare
Eingabedaten kann keiner dieser Punkte als Ursache bestätigt oder einer konkreten
Datei oder Funktion zugeordnet werden.

### Graue Materialien

Der Fehler dürfte am ehesten in der Materialextraktion oder in der Abbildung auf
glTF-PBR-Materialien entstehen. Zu prüfen wären fehlende oder verworfene
`baseColorFactor`-/`baseColorTexture`-Werte, nicht unterstützte Cinema-4D-
Node-Materialien, falsche Farbkonvertierung sowie ein Fallback auf das graue
Standardmaterial. Ebenfalls möglich ist, dass der Viewer das Material wegen
ungültiger Referenzen nicht lädt.

### Verlorene Texturen

Der wahrscheinlichste Entstehungsbereich ist die Kette aus Pfadauflösung,
Dateizugriff, Kopieren beziehungsweise Einbetten in die GLB-Datei und Upload. Zu
prüfen sind relative und absolute Pfade, fehlende Assets, URL-Encoding,
Groß-/Kleinschreibung, unterstützte Bildformate, GLB-BufferView-Referenzen,
Upload-Filter und serverseitige Größenlimits. Ein Netzwerkfehler im Viewer ist
ebenfalls denkbar, falls Texturen entgegen der Erwartung extern bleiben.

### Cinema-Absturz

Der Absturz dürfte im Cinema-4D-Plug-in-Kontext oder in einer nativen
Exporter-/SDK-Grenze entstehen. Typische Prüfpunkte sind Zugriffe auf ungültige
Objekte, Veränderungen der Szene während ihrer Traversierung, falsche
Thread-Nutzung der Cinema-API, nicht freigegebene Ressourcen und Speicherspitzen
beim Erzeugen großer GLB-Dateien oder Texturen. Maßgeblich wären Cinema-
Crashreports, Plug-in-Logs, Versionen und eine minimal reproduzierbare Szene.

### Alpha-Kachelung

Hier sind primär Material- und Textur-Sampler-Export zu untersuchen: UV-Projektion
und UV-Skalierung, `wrapS`/`wrapT`, Texturtransformationen sowie die Wahl von
`alphaMode` (`OPAQUE`, `MASK` oder `BLEND`) und `alphaCutoff`. Auch eine
Verwechslung von Alpha- und Farbkanal oder ein im Viewer wiederholtes Sampling
außerhalb des UV-Bereichs kann sichtbare Kacheln erzeugen.

### Multiobjekt-Viewer funktioniert nicht

Der Fehler kann an drei Schnittstellen entstehen: Der Export könnte nur das erste
selektierte Objekt aufnehmen, der Upload könnte nur eine Datei oder ID behalten,
oder der Viewer könnte lediglich eine einzelne Asset-URL akzeptieren. Zu prüfen
sind Szene-/Knotenhierarchie und aktive Szene in der GLB-Datei, eindeutige Namen
und IDs, die Reihenfolge und Vollständigkeit eines möglichen Manifests, die
Upload-Antwort sowie die Iteration und Kamerarahmung im Viewer. Ohne Exportcode,
API-Vertrag und Viewer-Code ist keine dieser Möglichkeiten priorisierbar.

## Für eine belastbare Folgeanalyse benötigte Artefakte

Erforderlich sind mindestens der vollständige Anwendungscode, die zugehörige
Abhängigkeits- und Plug-in-Konfiguration, je eine funktionierende und fehlerhafte
Cinema-4D-Beispielszene, die daraus erzeugten GLB-Dateien, Export-/Upload-Logs,
Cinema-Crashreports, Serverantworten sowie der Viewer-Quellcode oder dessen
Browser-Konsole und Netzwerkprotokoll. Erst dann lassen sich die oben genannten
Hypothesen konkreten Dateien, Funktionen und Datenübergängen zuordnen.
