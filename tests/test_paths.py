import os
import tempfile
import unittest

from leadpan.paths import default_data_dir, find_assets, is_source_checkout


def touch_dir(*parts):
    path = os.path.join(*parts)
    os.makedirs(path, exist_ok=True)
    return path


class PathsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name

    def test_source_layout_finds_web_and_profiles_next_to_package(self):
        pkg = touch_dir(self.root, "leadpan")
        web, prof = touch_dir(self.root, "web"), touch_dir(self.root, "profiles")
        open(os.path.join(self.root, "pyproject.toml"), "w").close()
        self.assertEqual(find_assets(pkg), (web, prof))
        self.assertTrue(is_source_checkout(pkg))

    def test_installed_layout_finds_web_and_profile_files_inside_package(self):
        pkg = touch_dir(self.root, "site-packages", "leadpan")
        web, prof = touch_dir(pkg, "web"), touch_dir(pkg, "profile_files")
        self.assertEqual(find_assets(pkg), (web, prof))
        self.assertFalse(is_source_checkout(pkg))

    def test_missing_assets_raise_clear_error(self):
        pkg = touch_dir(self.root, "leadpan")
        with self.assertRaises(FileNotFoundError) as cm:
            find_assets(pkg)
        self.assertIn("incompleta", str(cm.exception))

    def test_default_data_dir_in_source_checkout_is_data_next_to_code(self):
        pkg = touch_dir(self.root, "leadpan")
        touch_dir(self.root, "web"), touch_dir(self.root, "profiles")
        open(os.path.join(self.root, "pyproject.toml"), "w").close()
        for system in ("linux", "darwin", "win32"):
            self.assertEqual(default_data_dir(pkg, system=system, env={"APPDATA": "X", "XDG_DATA_HOME": "/x"}, home="/casa-falsa"),
                             os.path.join(self.root, "data"))

    def test_stray_web_folder_next_to_installed_package_is_not_a_source_checkout(self):
        # site-packages/web (de outra biblioteca) nao pode fazer o Leadpan gravar os dados dentro do ambiente Python
        pkg = self._installed()
        touch_dir(pkg, "web"), touch_dir(pkg, "profile_files")
        touch_dir(os.path.dirname(pkg), "web")
        self.assertFalse(is_source_checkout(pkg))
        self.assertEqual(default_data_dir(pkg, system="linux", env={}, home="/casa-falsa"),
                         os.path.join("/casa-falsa", ".local", "share", "leadpan"))
        self.assertEqual(find_assets(pkg), (os.path.join(pkg, "web"), os.path.join(pkg, "profile_files")))

    def _installed(self):
        return touch_dir(self.root, "site-packages", "leadpan")

    def test_default_data_dir_installed_per_system(self):
        pkg = self._installed()
        d = lambda system, env, home="/casa-falsa": default_data_dir(pkg, system=system, env=env, home=home)
        self.assertEqual(d("linux", {}), os.path.join("/casa-falsa", ".local", "share", "leadpan"))
        self.assertEqual(d("linux", {"XDG_DATA_HOME": "/dados"}), os.path.join("/dados", "leadpan"))
        self.assertEqual(d("linux", {"XDG_DATA_HOME": "relativo"}), os.path.join("/casa-falsa", ".local", "share", "leadpan"))   # relativo é ignorado
        self.assertEqual(d("linux", {"XDG_DATA_HOME": ""}), os.path.join("/casa-falsa", ".local", "share", "leadpan"))
        self.assertEqual(d("darwin", {}), os.path.join("/casa-falsa", "Library", "Application Support", "Leadpan"))
        self.assertEqual(d("win32", {"APPDATA": "X:\\Dados\\Roaming"}), os.path.join("X:\\Dados\\Roaming", "Leadpan"))
        self.assertEqual(d("win32", {}), os.path.join("/casa-falsa", "AppData", "Roaming", "Leadpan"))
        self.assertEqual(d("win32", {"APPDATA": ""}), os.path.join("/casa-falsa", "AppData", "Roaming", "Leadpan"))

    def test_default_data_dir_handles_spaces_and_accents(self):
        pkg = self._installed()
        got = default_data_dir(pkg, system="linux", env={}, home="/casa/José da Silva")
        self.assertEqual(got, os.path.join("/casa/José da Silva", ".local", "share", "leadpan"))
        self.assertTrue(os.path.isabs(got))


if __name__ == "__main__":
    unittest.main()
