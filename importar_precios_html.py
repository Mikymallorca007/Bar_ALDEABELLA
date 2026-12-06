import json
import re
import shutil
from pathlib import Path
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parent
CARPETA_COMIDAS = RAIZ / "comidas"
RUTA_CATALOGO = CARPETA_COMIDAS / "catalogo_comidas.js"
PREFIJO_JS = "window.CATALOGO_COMIDAS = "


def cargar_catalogo(ruta: Path) -> list:
    texto = ruta.read_text(encoding="utf-8").strip()
    inicio = texto.find("[")
    fin = texto.rfind("]")
    if inicio == -1 or fin == -1:
        raise ValueError("No s'ha trobat l'array a catalogo_comidas.js")
    bloque = texto[inicio : fin + 1]
    bloque = re.sub(r",\s*([}\]])", r"\1", bloque)
    return json.loads(bloque)


def guardar_catalogo(ruta: Path, datos: list):
    contenido = PREFIJO_JS + json.dumps(datos, ensure_ascii=False, indent=4) + ";\n"
    ruta.write_text(contenido, encoding="utf-8")


def normalizar(txt: str) -> str:
    txt = txt.lower().strip()
    txt = re.sub(r"\.(html?|jpg|jpeg|png|webp)$", "", txt)
    txt = re.sub(r"[^a-z0-9]+", "_", txt)
    return txt.strip("_")


def extraer_precios_de_html(ruta_html: Path) -> dict:
    html_txt = ruta_html.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(html_txt, "html.parser")

    precio_base_js = None
    m_js = re.search(r"\bPRECIO_BASE\s*=\s*([0-9]+(?:[.,][0-9]+)?)", html_txt)
    if m_js:
        try:
            val = round(float(m_js.group(1).replace(",", ".")), 2)
            if val > 0:
                precio_base_js = val
        except ValueError:
            pass

    data_precios = []
    for el in soup.find_all(attrs={"data-precio": True}):
        raw = str(el.get("data-precio", "")).strip().replace(",", ".")
        try:
            val = round(float(raw), 2)
            if val > 0:
                texto = " ".join(el.get_text(" ", strip=True).split())
                data_precios.append((texto, val))
        except ValueError:
            pass

    return {
        "precio_base_js": precio_base_js,
        "data_precios": data_precios,
    }


def indexar_htmls(carpeta: Path) -> list:
    archivos = []
    for p in carpeta.rglob("*.html"):
        archivos.append((normalizar(p.stem), normalizar(str(p.relative_to(carpeta))), p))
    return archivos


def main():
    if not RUTA_CATALOGO.exists():
        print(f"No existeix {RUTA_CATALOGO}")
        return

    datos = cargar_catalogo(RUTA_CATALOGO)
    htmls = indexar_htmls(CARPETA_COMIDAS)

    shutil.copy2(RUTA_CATALOGO, RUTA_CATALOGO.with_suffix(".js.bak"))

    actualizados = 0

    for item in datos:
        id_norm = normalizar(item.get("id", ""))
        nom_norm = normalizar(item.get("nombre", ""))
        img_norm = normalizar(item.get("imagen", ""))

        html_match = None
        for stem_norm, rel_norm, ruta_h in htmls:
            if (
                (id_norm and (id_norm == stem_norm or id_norm in rel_norm))
                or (nom_norm and (nom_norm == stem_norm or nom_norm in rel_norm))
                or (img_norm and (img_norm == stem_norm or img_norm in rel_norm))
            ):
                html_match = ruta_h
                break

        if not html_match:
            continue

        info = extraer_precios_de_html(html_match)

        if info["precio_base_js"] is not None:
            item["precio"] = info["precio_base_js"]
            actualizados += 1
        elif info["data_precios"]:
            elegido = None
            for txt, val in info["data_precios"]:
                if "para llevar" not in txt.lower() and "takeaway" not in txt.lower():
                    elegido = val
                    break
            if elegido is None:
                elegido = info["data_precios"][0][1]

            if elegido > 0:
                item["precio"] = elegido
                actualizados += 1

    guardar_catalogo(RUTA_CATALOGO, datos)
    print(f"Preus base actualitzats a catalogo_comidas.js: {actualizados}")


if __name__ == "__main__":
    main()