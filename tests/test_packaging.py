import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class PackagingTest(unittest.TestCase):
    def test_pyproject_declares_script_python_floor_and_no_dependencies(self):
        py = read("pyproject.toml")
        self.assertRegex(py, r'(?m)^name = "leadpan"')
        self.assertRegex(py, r'(?m)^requires-python = ">=3\.10"')
        self.assertRegex(py, r'(?m)^leadpan = "leadpan\.__main__:main"')
        self.assertNotRegex(py, r"(?m)^dependencies\s*=\s*\[\s*\"")          # nenhuma dependencia em tempo de execucao

    def test_package_dir_maps_web_and_profiles(self):
        py = read("pyproject.toml")
        self.assertRegex(py, r'"leadpan\.web"\s*=\s*"web"')
        self.assertRegex(py, r'"leadpan\.profile_files"\s*=\s*"profiles"')
        self.assertIn('packages = ["leadpan", "leadpan.web", "leadpan.profile_files"]', py)

    def test_version_is_read_from_package(self):
        self.assertRegex(read("pyproject.toml"), r'version\s*=\s*\{\s*attr\s*=\s*"leadpan\.__version__"\s*\}')
        self.assertRegex(read("leadpan", "__init__.py"), r'__version__ = "\d+\.\d+\.\d+"')

    def test_gitignore_ignores_build_artifacts(self):
        gi = read(".gitignore")
        for pattern in ("build/", "dist/", "*.egg-info/"):
            self.assertIn(pattern, gi)

    def test_readme_documents_pipx_install_in_both_languages(self):
        readme = read("README.md")
        pt, en = readme.split("## English", 1)
        for half in (pt, en):
            self.assertIn("pipx install git+https://github.com/lenincsantiago/leadpan", half)
            self.assertIn("pipx upgrade leadpan", half)
            self.assertIn("docs/install.md", half)

    def test_readme_python_floor_matches_pyproject(self):
        floor = re.search(r'requires-python = ">=(\d+\.\d+)"', read("pyproject.toml")).group(1)
        readme = read("README.md")
        self.assertEqual(readme.count(f"Python {floor}"), 2)       # uma vez em cada idioma
        self.assertNotIn("Requisito: Python 3 (testado", readme)

if __name__ == "__main__":
    unittest.main()
