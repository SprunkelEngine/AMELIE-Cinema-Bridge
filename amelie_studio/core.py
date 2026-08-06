"""Small, dependency-free module kernel used by the Cinema 4D adapter.

Keeping the kernel free of ``c4d`` makes module discovery and validation usable
in tests, build scripts and, later, other DCC integrations.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Tuple


class ModuleState(str, Enum):
    READY = "ready"
    PLANNED = "planned"
    DISABLED = "disabled"


@dataclass(frozen=True)
class ModuleDescriptor:
    """Stable metadata shown by the studio shell and used for discovery."""

    module_id: str
    name: str
    description: str
    order: int = 100
    state: ModuleState = ModuleState.PLANNED
    version: str = "0.1.0"
    capabilities: Tuple[str, ...] = ()

    def __post_init__(self):
        if not self.module_id or not self.module_id.replace("_", "").isalnum():
            raise ValueError("module_id must contain only letters, numbers and underscores")


@dataclass
class ModuleContext:
    """Services supplied to a module without coupling it to the studio shell."""

    document: Any = None
    services: Mapping[str, Any] = field(default_factory=dict)

    def service(self, name: str, default: Any = None) -> Any:
        return self.services.get(name, default)


ModuleHandler = Callable[[ModuleContext], Any]


class ModuleRegistry:
    """Ordered registry and the single extension point for studio modules."""

    def __init__(self):
        self._descriptors: Dict[str, ModuleDescriptor] = {}
        self._handlers: Dict[str, ModuleHandler] = {}

    def register(self, descriptor: ModuleDescriptor, handler: Optional[ModuleHandler] = None):
        if descriptor.module_id in self._descriptors:
            raise ValueError("module already registered: %s" % descriptor.module_id)
        self._descriptors[descriptor.module_id] = descriptor
        if handler is not None:
            self._handlers[descriptor.module_id] = handler
        return self

    def modules(self) -> Tuple[ModuleDescriptor, ...]:
        return tuple(sorted(self._descriptors.values(), key=lambda item: (item.order, item.name)))

    def get(self, module_id: str) -> ModuleDescriptor:
        try:
            return self._descriptors[module_id]
        except KeyError:
            raise KeyError("unknown AMELIE module: %s" % module_id)

    def is_available(self, module_id: str) -> bool:
        descriptor = self.get(module_id)
        return descriptor.state == ModuleState.READY and module_id in self._handlers

    def launch(self, module_id: str, context: Optional[ModuleContext] = None):
        descriptor = self.get(module_id)
        if descriptor.state != ModuleState.READY:
            raise RuntimeError("module is not ready: %s" % descriptor.name)
        handler = self._handlers.get(module_id)
        if handler is None:
            raise RuntimeError("module has no adapter: %s" % descriptor.name)
        return handler(context or ModuleContext())

    def extend(self, entries: Iterable[Tuple[ModuleDescriptor, Optional[ModuleHandler]]]):
        for descriptor, handler in entries:
            self.register(descriptor, handler)
        return self
