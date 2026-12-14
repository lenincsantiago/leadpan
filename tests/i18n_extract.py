"""Extrai os textos traduzíveis do web/index.html e as chamadas t('...') do web/app.js.
Uso para regenerar o pt-BR.json:  python3 -m tests.i18n_extract
"""
import json
import os
import re
from html.parser import HTMLParser

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
ATTRS = ("placeholder", "title", "aria-label", "alt")
IGNORE = {"WL"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def has_words(s: str) -> bool:
    return bool(re.search(r"[A-Za-zÀ-ú]{3,}", s))


class _P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.keys, self.skip = set(), 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        for k, v in attrs:
            if k in ATTRS and v and has_words(v):
                self.keys.add(norm(v))

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and has_words(data) and norm(data) not in IGNORE:
            self.keys.add(norm(data))


def html_keys() -> set:
    p = _P()
    with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
        p.feed(f.read())
    return p.keys


_T = re.compile(r"""\btk?\(\s*(?:'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`)""")


def js_keys() -> set:
    with open(os.path.join(WEB, "app.js"), encoding="utf-8") as f:
        src = f.read()
    out = set()
    for m in _T.finditer(src):
        raw = m.group(1) or m.group(2) or m.group(3) or ""
        raw = raw.replace("\\'", "'").replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
        out.add(raw)
    return out


def all_keys() -> set:
    return html_keys() | js_keys()


if __name__ == "__main__":
    keys = sorted(all_keys())
    path = os.path.join(WEB, "locales", "pt-BR.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({k: k for k in keys}, f, ensure_ascii=False, indent=2)
    print(len(keys), "chaves em", path)
