"""python3 -m leadpan [--data-dir DIR] [--port N] [--no-browser]"""
import argparse
import os
import sqlite3
import sys
import webbrowser

from .db import Store
from .server import make_server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(ROOT, "web")
DEFAULT_DATA_DIR = os.path.join(ROOT, "data")


class StartupError(Exception):
    pass


def parse_args(argv):
    p = argparse.ArgumentParser(prog="leadpan", description="Leadpan: prospeccao de clientes, local.")
    p.add_argument("--data-dir", default=DEFAULT_DATA_DIR, help="pasta do banco (padrao: data/ ao lado do projeto)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="nao abrir o navegador")
    return p.parse_args(argv)


def prepare(args):
    db_path = os.path.join(args.data_dir, "leadpan.db")
    backups = os.path.join(args.data_dir, "backups")
    try:
        store = Store(db_path)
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
        return make_server(store, WEB_DIR, port=args.port)
    except OSError as e:
        raise StartupError(f"Nao consegui usar a porta {args.port}: {e}. Tente --port com outro numero.") from e


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        srv = prepare(args)
    except StartupError as e:
        print(e, file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    print(f"Leadpan rodando em {url}  (Ctrl+C para parar)")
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
