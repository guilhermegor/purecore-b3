"""Report the B3 documents whose listed address the docs do not use.

Usage: check_versions.py <repo>.
Exit 0 when every document is current, 1 when one is not, 2 when a page could not be read.
"""

from http.client import HTTPException, HTTPSConnection
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin


HOST = "www.b3.com.br"
SITE = f"https://{HOST}/pt_br/"
CLEARING = "produtos-e-servicos/compensacao-e-liquidacao/clearing/administracao-de-riscos/"
MARKET = "market-data-e-indices/servicos-de-dados/market-data/consultas/mercado-de-derivativos/"
DOCUMENTS = {
    "Manual de risco": (
        "regulacao/estrutura-normativa/estrutura-normativa/pos-negociacao/",
        r"Manual de Administracao de Risco da Camara B3\.pdf$",
    ),
    "Fórmulas": (
        CLEARING + "modelo-de-risco/parametros-de-risco/",
        r"CORE - Formulas e Mapeamentos.*\.pdf$",
    ),
    "Apreçamento de futuros": (
        MARKET + "metodologia/manual-de-aprecamento-da-b3/",
        r"Manual de Aprecamento - Futuros.*\.pdf$",
    ),
}


def listed(page: str, *, pattern: str) -> str:
    """Return the address of the document that a page of B3 links."""
    connection = HTTPSConnection(HOST, timeout=60)
    connection.request("GET", "/pt_br/" + page, headers={"User-Agent": "Mozilla/5.0"})
    html = connection.getresponse().read().decode("utf-8", errors="replace")
    connection.close()
    for href in re.findall(r'href="([^"]+?\.pdf)"', html):
        if re.search(pattern, unquote(href)):
            return urljoin(SITE + page, href.replace(" ", "%20"))
    raise LookupError(f"no link matching {pattern!r}")


def main() -> int:
    """Compare each listed document with the links of the docs."""
    docs = "".join(
        path.read_text(encoding="utf-8") for path in Path(sys.argv[1], "docs").rglob("*.md")
    )
    status = 0
    for name, (page, pattern) in DOCUMENTS.items():
        try:
            url = listed(page, pattern=pattern)
        except (OSError, HTTPException, LookupError) as error:
            print(f"{name}: page not read ({error})")
            status = 2
            continue
        used = unquote(url) in unquote(docs)
        print(f"{name}: {'current' if used else 'NEW VERSION ' + url}")
        status = status or int(not used)
    return status


if __name__ == "__main__":
    sys.exit(main())
