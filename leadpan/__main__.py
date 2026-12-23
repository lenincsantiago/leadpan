"""python3 -m leadpan [--data-dir DIR] [--port N] [--no-browser]"""
import argparse
import os
import sqlite3
import sys
import webbrowser

from . import __version__
from .db import NewerDatabase, Store
from .paths import default_data_dir, find_assets
from .server import make_server

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_DIR = default_data_dir(PKG_DIR)


class StartupError(Exception):
    pass


def parse_args(argv):
    p = argparse.ArgumentParser(prog="leadpan", description="Leadpan: prospeccao de clientes, local.")
    p.add_argument("--data-dir", default=DEFAULT_DATA_DIR, help="pasta do banco (padrao: data/ ao lado do codigo-fonte; instalado: a pasta de dados do usuario)")
    p.add_argument("--version", action="version", version=f"leadpan {__version__}")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="nao abrir o navegador")
    return p.parse_args(argv)


def prepare(args):
    db_path = os.path.join(args.data_dir, "leadpan.db")
    backups = os.path.join(args.data_dir, "backups")
    try:
        store = Store(db_path)
    except NewerDatabase as e:
        raise StartupError(f"O banco {db_path} foi gravado por uma versao mais nova do Leadpan (formato {e}). "
                           f"Atualize o Leadpan (pipx upgrade leadpan) ou use outra pasta com --data-dir.") from e
    except sqlite3.OperationalError as e:
        raise StartupError(f"Nao consegui usar a pasta de dados {args.data_dir}: {e}") from e
    except sqlite3.DatabaseError as e:
        raise StartupError(f"O banco {db_path} parece corrompido ({e}). Cada dia de uso guarda uma copia em {backups}: "
                           f"feche o Leadpan, copie a mais recente para {db_path} e abra de novo.") from e
    except OSError as e:
        raise StartupError(f"Nao consegui usar a pasta de dados {args.data_dir}: {e}") from e
    if store.list_leads():
        store.backup(backups, keep=7, daily=True)
    store.interrupted_searches_mark()   # busca que ficou "em andamento" quando o Leadpan foi fechado
    try:
        web_dir, profiles_dir = find_assets(PKG_DIR)
    except FileNotFoundError as e:
        raise StartupError(str(e)) from e
    try:
        return make_server(store, web_dir, port=args.port, profiles_dir=profiles_dir)
    except OSError as e:
        raise StartupError(f"Nao consegui usar a porta {args.port}: {e}. Tente --port com outro numero.") from e


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):    # saida redirecionada no Windows e cp1252: caractere sem par vira "?" em vez de derrubar
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        srv = prepare(args)
    except StartupError as e:
        print(e, file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    print(f"Leadpan rodando em {url}  (Ctrl+C para parar)")
    print(f"Dados em: {args.data_dir}")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
