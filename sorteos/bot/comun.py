"""Utilidades compartidas por los scripts del bot de sorteos (solo biblioteca estándar).

Todo el estado vive en ficheros JSON dentro de sorteos/, versionados en git:
- sorteos.json          lo que se publica (lo lee la página y, en el futuro, la app)
- pistas_notario.json   promociones del registro notarial (las rellena mantener.py, sin IA)
- vistos.json           URLs ya revisadas, para que la tarea de IA no repita trabajo
"""
import datetime as dt
import hashlib
import json
import os
import re
import unicodedata
import urllib.parse

BOT = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.dirname(BOT)
RUTA_SORTEOS = os.path.join(CARPETA, "sorteos.json")
RUTA_PISTAS = os.path.join(CARPETA, "pistas_notario.json")
RUTA_VISTOS = os.path.join(CARPETA, "vistos.json")
RUTA_FUENTES = os.path.join(CARPETA, "fuentes.json")

TIPOS_REQUISITO = {
    "seguir_cuenta", "dar_like", "comentar", "mencionar_amigos", "compartir",
    "rellenar_formulario", "registro_web", "responder_pregunta", "subir_foto_o_video",
    "codigo_o_ticket_compra", "suscribirse_newsletter", "otro",
}
CATEGORIAS = {
    "tecnologia", "viajes", "alimentacion", "belleza", "hogar", "moda", "dinero",
    "experiencias", "motor", "infantil", "deporte", "otros",
}
ESFUERZOS = {"muy_bajo", "bajo", "medio", "alto"}
CONFIANZAS = {"alta", "media", "baja"}

DIAS_FINALIZADOS = 30   # los sorteos finalizados se siguen mostrando este tiempo y luego se borran
DIAS_VISTOS = 120       # una URL revisada no se vuelve a mirar hasta pasado este tiempo


def hoy() -> str:
    return os.environ.get("SORTEOS_HOY") or dt.date.today().isoformat()


def ahora() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sumar_dias(fecha: str, dias: int) -> str:
    return (dt.date.fromisoformat(fecha) + dt.timedelta(days=dias)).isoformat()


def leer(ruta, por_defecto):
    if not os.path.exists(ruta):
        return por_defecto
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def escribir(ruta, datos) -> None:
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
        f.write("\n")


def fuentes() -> dict:
    return leer(RUTA_FUENTES, {})


PARAMETROS_SEGUIMIENTO = re.compile(r"^(utm_|fbclid$|gclid$|mc_|_hs|igshid$)")


def normalizar_url(url: str) -> str:
    """Quita los parámetros de seguimiento y el fragmento, para no duplicar URLs."""
    p = urllib.parse.urlsplit(url.strip())
    query = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
             if not PARAMETROS_SEGUIMIENTO.match(k)]
    return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or "/",
                                    urllib.parse.urlencode(query), ""))


def dominio(url: str) -> str:
    d = urllib.parse.urlsplit(url).hostname or ""
    return d[4:] if d.startswith("www.") else d


def dominio_excluido(url: str, excluidos) -> bool:
    d = dominio(url)
    return any(d == x or d.endswith("." + x) for x in excluidos)


def _normalizar(texto) -> str:
    texto = unicodedata.normalize("NFKD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def huella(organizador, premio, fecha_fin) -> str:
    """Mismo organizador + premio + fecha de fin = mismo sorteo, aunque venga de otra URL."""
    base = "|".join([_normalizar(organizador), _normalizar(premio), fecha_fin or ""])
    return hashlib.sha1(base.encode()).hexdigest()[:16]
