import unittest

from amelie_studio import ModuleContext, ModuleDescriptor, ModuleRegistry, ModuleState, build_default_registry


class ModuleRegistryTests(unittest.TestCase):
    def test_default_catalogue_has_all_studio_modules_in_display_order(self):
        registry = build_default_registry(lambda context: context.document)
        self.assertEqual(
            [module.module_id for module in registry.modules()],
            ["project_manager", "material_manager", "asset_browser", "ar_visual", "batch_export", "render_queue", "cloud_upload"],
        )
        self.assertTrue(registry.is_available("ar_visual"))
        self.assertFalse(registry.is_available("render_queue"))

    def test_ready_module_receives_context(self):
        registry = ModuleRegistry().register(
            ModuleDescriptor("example", "Example", "Example extension", state=ModuleState.READY),
            lambda context: context.service("answer"),
        )
        self.assertEqual(registry.launch("example", ModuleContext(services={"answer": 42})), 42)

    def test_duplicate_module_ids_are_rejected(self):
        registry = ModuleRegistry().register(ModuleDescriptor("example", "Example", "One"))
        with self.assertRaises(ValueError):
            registry.register(ModuleDescriptor("example", "Example 2", "Two"))

    def test_planned_module_cannot_be_launched(self):
        registry = ModuleRegistry().register(ModuleDescriptor("future", "Future", "Later"), lambda context: True)
        with self.assertRaises(RuntimeError):
            registry.launch("future")


if __name__ == "__main__":
    unittest.main()
