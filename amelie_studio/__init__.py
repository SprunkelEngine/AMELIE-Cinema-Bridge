"""Public, Cinema-4D-independent API for the AMELIE Cinema Studio."""

from .core import ModuleContext, ModuleDescriptor, ModuleRegistry, ModuleState
from .modules import build_default_registry

__all__ = [
    "ModuleContext",
    "ModuleDescriptor",
    "ModuleRegistry",
    "ModuleState",
    "build_default_registry",
]
