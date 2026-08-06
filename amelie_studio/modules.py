"""Built-in module catalogue.

New modules are added here (or by calling ``registry.register`` from an optional
extension) without changing the Cinema 4D command or studio dialog.
"""

from .core import ModuleDescriptor, ModuleRegistry, ModuleState


BUILTIN_MODULES = (
    ModuleDescriptor("project_manager", "Projekt Manager", "Projekte, Szenen und Übergaben zentral organisieren.", 10, capabilities=("projects", "scenes")),
    ModuleDescriptor("material_manager", "Material Manager", "Materialien prüfen, vereinheitlichen und für Pipelines vorbereiten.", 20, capabilities=("materials", "pbr")),
    ModuleDescriptor("asset_browser", "Asset Browser", "Studio-Assets suchen, filtern und in die Szene übernehmen.", 30, capabilities=("assets", "search")),
    ModuleDescriptor("ar_visual", "AR Visual", "Auswahl als GLB/USDZ exportieren und an AMELIE übertragen.", 40, ModuleState.READY, "6.1.4", ("export", "upload", "preview")),
    ModuleDescriptor("batch_export", "Batch Export", "Mehrere Assets regelbasiert in einem Lauf exportieren.", 50, capabilities=("export", "batch")),
    ModuleDescriptor("render_queue", "Render Queue", "Renderaufträge planen, priorisieren und überwachen.", 60, capabilities=("render", "queue")),
    ModuleDescriptor("cloud_upload", "Cloud Upload", "Ergebnisse und Projektdateien kontrolliert veröffentlichen.", 70, capabilities=("cloud", "upload")),
)


def build_default_registry(ar_visual_handler=None):
    registry = ModuleRegistry()
    for descriptor in BUILTIN_MODULES:
        handler = ar_visual_handler if descriptor.module_id == "ar_visual" else None
        registry.register(descriptor, handler)
    return registry
