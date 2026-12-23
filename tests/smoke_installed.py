"""Prova que o pacote INSTALADO funciona: sobe o comando `leadpan` e confere a tela, a API e os arquivos estaticos.

Rode com o Python do ambiente onde o pacote foi instalado (nao e um teste do `unittest`):
    <venv>/bin/python tests/smoke_installed.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request


def fail(msg):
    print(f"FALHOU: {msg}", file=sys.stderr)
    return 1


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, r.read()


def main():
    scripts = os.path.dirname(sys.executable)
    exe = next((os.path.join(scripts, n) for n in ("leadpan", "leadpan.exe") if os.path.exists(os.path.join(scripts, n))), None)
    if not exe:
        return fail(f"comando leadpan nao encontrado em {scripts}")
    with tempfile.TemporaryDirectory() as tmp:
        data = os.path.join(tmp, "dados com espaço")
        proc = subprocess.Popen([exe, "--no-browser", "--port", "0", "--data-dir", data], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"})
        try:
            first = proc.stdout.readline()
            m = re.search(r"http://127\.0\.0\.1:\d+", first)
            if not m:
                return fail(f"o comando nao imprimiu a URL: {first!r}")
            base = m.group(0)
            status, page = get(base + "/")
            if status != 200 or b"Leadpan" not in page:
                return fail("a pagina inicial nao e a do Leadpan")
            refs = {r for r in re.findall(r'(?:src|href)="([^"#?]+)', page.decode("utf-8")) if not r.startswith(("http", "//", "#"))}
            refs |= {"locales/en-US.json", "locales/pt-BR.json"}
            if len(refs) < 8:
                return fail(f"poucas referencias na pagina inicial: {sorted(refs)}")
            for ref in sorted(refs):
                if get(f"{base}/{ref.lstrip('/')}")[0] != 200:
                    return fail(f"arquivo estatico nao serviu: {ref}")
            presets = json.loads(get(base + "/api/profiles")[1])["presets"]
            if len(presets) < 3:
                return fail(f"perfis prontos faltando: {len(presets)}")
            if not json.loads(get(base + "/api/funnel")[1])["funnel"]:
                return fail("funil padrao vazio")
            if not os.path.exists(os.path.join(data, "leadpan.db")):
                return fail("o banco nao foi criado na pasta de dados pedida")
        except Exception as e:  # noqa: BLE001 - qualquer erro aqui e falha do smoke
            return fail(f"{type(e).__name__}: {e}")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    print(f"OK: {len(refs)} arquivos estaticos, {len(presets)} perfis, banco criado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
