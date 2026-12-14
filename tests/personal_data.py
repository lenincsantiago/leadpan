"""Procura padrões de dado pessoal em arquivos de texto. Nunca devolve o valor achado, só arquivo, linha e tipo."""
import os
import re

PUBLIC_PATHS = ["leadpan", "web", "profiles", "tests", "README.md", "LICENSE", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md",
                "SECURITY.md", "THIRD_PARTY_NOTICES.md", ".github", "open-source"]
BINARY_OK = (".png", ".woff2")   # unicos binarios aceitos (capturas de tela e fontes); qualquer outro arquivo e lido como texto
SKIP_DIRS = (".git", "__pycache__", "node_modules")

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
SAFE_EMAIL_DOMAIN = re.compile(r"(?:\.(?:invalid|test|example|localhost)|(?:^|\.)example\.(?:com|org|net))$", re.I)
# telefone brasileiro: com separador, com o 9 separado, numero cru de 10 (fixo) ou 11 digitos, e numeros internacionais com +
PHONE_FORMATTED = re.compile(r"(?<![\w.-])(?:\+?55[ .-]?)?\(?(\d{2})\)?[ .-]?(?:9[ .-]?)?\d{4}[ .-]\d{4}(?![\w-])")
PHONE_RAW = re.compile(r"(?<![\w.-])(?:\+?55)?[1-9]\d(?:9|[2-5])\d{7,8}(?![\w-])")
PHONE_INTL = re.compile(r"(?<![\w.-])\+(?!55)\d{1,3}[ .-]?\(?\d{1,4}\)?[ .-]?\d{2,4}[ .-]?\d{2,4}(?:[ .-]?\d{2,4})?(?![\w-])")
# numeros de teste obviamente falsos (so estes): 99999-9999, 99999-000x, 3333-4444, a faixa 7946 0xxx (ficticios da Ofcom, UK) e 555-01xx (ficticios dos EUA)
PHONE_FAKE = re.compile(r"99999[ .-]?(?:9999|000\d)|3333[ .-]?4444|7946[ .-]?0\d{3}|555[ .-]?01\d{2}")
PATH = re.compile(r"/home/[A-Za-z0-9._-]+|/Users/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\[A-Za-z0-9._ -]+", re.I)
CPF = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
CNPJ = re.compile(r"(?<!\d)\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}(?!\d)")


def iter_files(root, only=None):
    """(caminho relativo, caminho absoluto) de todo arquivo sob `root` (ou so sob as entradas de `only`), menos os binarios aceitos."""
    for entry in (only if only is not None else [""]):
        base = os.path.join(root, entry) if entry else root
        if os.path.isfile(base):
            found = [base]
        elif os.path.isdir(base):
            found = []
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
                found += [os.path.join(dirpath, n) for n in sorted(filenames)]
        else:
            continue
        for path in found:
            if not path.lower().endswith(BINARY_OK):
                yield os.path.relpath(path, root).replace(os.sep, "/"), path


def read_text(path):
    """Texto do arquivo (UTF-8, com troca dos bytes invalidos), ou None se for binario (tem bytes nulos)."""
    with open(path, "rb") as f:
        data = f.read()
    return None if b"\x00" in data else data.decode("utf-8", "replace")


def line_findings(line):
    """Tipos de dado pessoal numa linha (sem os valores)."""
    kinds = []
    if any(not SAFE_EMAIL_DOMAIN.search(m.group(1)) for m in EMAIL.finditer(line)):
        kinds.append("email")
    phones = [m for m in PHONE_FORMATTED.finditer(line) if m.group(1) != "00"] + list(PHONE_RAW.finditer(line)) + list(PHONE_INTL.finditer(line))
    if any(not PHONE_FAKE.search(m.group(0)) for m in phones):
        kinds.append("telefone")
    if PATH.search(line):
        kinds.append("caminho")
    if CPF.search(line):
        kinds.append("cpf")
    if CNPJ.search(line):
        kinds.append("cnpj")
    return kinds


def find_personal_data(root, only=None):
    out = []
    for rel, path in iter_files(root, only):
        try:
            text = read_text(path)
        except OSError:
            out.append(f"{rel}:0: ilegivel")
            continue
        if text is None:
            out.append(f"{rel}:0: binario")   # falha fechada: binario fora da lista nao e conferido
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for kind in line_findings(line):
                out.append(f"{rel}:{n}: {kind}")
    return out
