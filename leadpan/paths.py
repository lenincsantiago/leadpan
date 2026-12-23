"""Onde ficam as telas, os perfis e os dados: no codigo-fonte (python3 -m leadpan) e no pacote instalado (pipx)."""
import os
import sys


def is_source_checkout(pkg_dir: str) -> bool:
    """So e codigo-fonte se web/, profiles/ e pyproject.toml estao ao lado de leadpan/ (um site-packages/web de outra biblioteca nao conta)."""
    root = os.path.dirname(pkg_dir)
    return (os.path.isdir(os.path.join(root, "web")) and os.path.isdir(os.path.join(root, "profiles"))
            and os.path.isfile(os.path.join(root, "pyproject.toml")))


def find_assets(pkg_dir: str) -> tuple:
    """(pasta web, pasta de perfis). Codigo-fonte: web/ e profiles/ ao lado de leadpan/. Instalado: leadpan/web e leadpan/profile_files."""
    root = os.path.dirname(pkg_dir)
    for web, prof in ((os.path.join(pkg_dir, "web"), os.path.join(pkg_dir, "profile_files")),
                      (os.path.join(root, "web"), os.path.join(root, "profiles"))):
        if os.path.isdir(web) and os.path.isdir(prof):
            return web, prof
    raise FileNotFoundError("A instalacao do Leadpan esta incompleta: nao achei as pastas web e de perfis. Reinstale o pacote.")


def default_data_dir(pkg_dir: str, system: str = sys.platform, env=os.environ, home: str = None) -> str:
    """Codigo-fonte: data/ ao lado do codigo (como sempre foi). Instalado: pasta do usuario, para atualizar nunca apagar leads."""
    if is_source_checkout(pkg_dir):
        return os.path.join(os.path.dirname(pkg_dir), "data")
    home = home or os.path.expanduser("~")
    if system == "win32":
        return os.path.join(env.get("APPDATA") or os.path.join(home, "AppData", "Roaming"), "Leadpan")
    if system == "darwin":
        return os.path.join(home, "Library", "Application Support", "Leadpan")
    xdg = env.get("XDG_DATA_HOME") or ""
    return os.path.join(xdg if os.path.isabs(xdg) else os.path.join(home, ".local", "share"), "leadpan")
