# AMELIE Cinema Studio

Das Repository enthält die Grundarchitektur des **AMELIE Cinema Studio** für
Cinema 4D. Der bisherige AR-Bridge-Workflow ist das erste ausführbare Modul;
weitere Studio-Bereiche sind bereits im gemeinsamen Modul-Katalog angelegt.

## Architektur

- `amelie_studio/core.py` ist der DCC-unabhängige Kernel. `ModuleRegistry` ist
  der zentrale Erweiterungspunkt, `ModuleDescriptor` beschreibt ein Modul und
  `ModuleContext` transportiert Dokument und Services zum Adapter.
- `amelie_studio/modules.py` enthält den eingebauten Studio-Katalog.
- `AMELIE_Cinema_Bridge.pyp` bleibt der dünne Cinema-4D-Adapter und stellt den
  Studio-Hub sowie den bestehenden AR-Visual-Dialog bereit.

## Modul ergänzen

1. Einen `ModuleDescriptor` mit stabiler `module_id` definieren.
2. Einen Handler implementieren, der genau einen `ModuleContext` erhält.
3. Descriptor und Handler mit `registry.register(descriptor, handler)`
   registrieren. Der Studio-Hub erzeugt seine Navigation aus der Registry; eine
   Änderung am Hub ist nicht erforderlich.

Ein Modul wird erst mit `state=ModuleState.READY` als startbar behandelt. So
können Roadmap-Module bereits sichtbar sein, ohne unfertige Funktionen
vorzutäuschen.

## Tests

```bash
python -m unittest discover -s tests -v
```
