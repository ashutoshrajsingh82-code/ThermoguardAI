import unittest
from pathlib import Path

from datasets.scripts.input_paths import RAW_INPUTS, PROJECT_ROOT, resolve_raw_input


class PipelineInputPathTests(unittest.TestCase):
    def test_all_registered_inputs_resolve_to_existing_project_files(self):
        self.assertEqual(
            set(RAW_INPUTS),
            {
                "zenodo_steam_G",
                "zenodo_steam_P",
                "boiler_completed_archive",
                "boiler_uncompleted_archive",
            },
        )
        for name in RAW_INPUTS:
            with self.subTest(name=name):
                path = resolve_raw_input(name)
                self.assertTrue(path.is_absolute())
                self.assertEqual(path.anchor, PROJECT_ROOT.anchor)
                self.assertTrue(path.is_file(), str(path))
                self.assertTrue(path.is_relative_to(PROJECT_ROOT))

    def test_paths_are_independent_of_current_working_directory(self):
        temporary_root = Path("E:/unrelated-working-directory")
        for name, relative in RAW_INPUTS.items():
            self.assertEqual(resolve_raw_input(name, root=temporary_root), temporary_root / relative)

    def test_unknown_input_fails_with_clear_error(self):
        with self.assertRaisesRegex(KeyError, "Unknown raw pipeline input"):
            resolve_raw_input("unregistered")


if __name__ == "__main__":
    unittest.main()
