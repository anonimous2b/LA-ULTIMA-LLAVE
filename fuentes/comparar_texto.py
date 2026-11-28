"""Compara el TEXTO visible de dos copias de una misma página web, sin el código.

Uso:
    python3 comparar_texto.py <nuestra_copia.html> <copia_wayback.html>

Sirve cuando las dos copias tienen distinta huella SHA256 porque el sitio mete códigos
al azar en cada visita (identificadores de menú, códigos antibots, etc.). Saca scripts,
estilos y etiquetas, y muestra las líneas de texto que cambian. «0 diferencias» quiere decir
que el lector ve exactamente lo mismo en las dos.

Solo usa la biblioteca estándar de Python 3.
"""
import difflib
import sys
from html.parser import HTMLParser


class Texto(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lineas, self.saltar = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.saltar += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.saltar:
            self.saltar -= 1

    def handle_data(self, data):
        if not self.saltar and data.strip():
            self.lineas.append(" ".join(data.split()))


def texto(archivo):
    p = Texto()
    p.feed(open(archivo, encoding="utf-8", errors="replace").read())
    return p.lineas


def main(a, b):
    ta, tb = texto(a), texto(b)
    dif = [l for l in difflib.unified_diff(ta, tb, a, b, lineterm="", n=0)
           if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    for l in dif[:60]:
        print(l)
    print(f"\n{len(ta)} y {len(tb)} líneas de texto; {len(dif)} diferencias.")
    return 0 if not dif else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
