"""Registro público de sorteos con bases depositadas ante notario (notariado.org, servicio Ábaco).

Del registro solo sacamos datos objetivos (empresa, promoción, fechas, protocolo) leyendo el HTML,
sin IA: el robots.txt del Notariado declara "ai-input=no", así que su página no se pasa nunca a
un modelo ni la visita la tarea de IA. Cada entrada se guarda como "pista" y la tarea de IA solo
busca, con el nombre de la empresa y de la promoción, la página oficial en la web de la marca.

Solo se lee la primera página (las 20 entradas más recientes): la paginación usa parámetros que
el robots.txt no permite. Ejecutándolo a diario no se pierde nada, porque lo nuevo sale arriba.
"""
import re
import urllib.request
import urllib.robotparser
from urllib.parse import urljoin

from bs4 import BeautifulSoup

URL_REGISTRO = "https://www.notariado.org/portal/sorteos-en-vigor"
USER_AGENT = "SorteotecaBot/0.3 (+https://shantiappslab.github.io/sorteos/; agregador de sorteos)"


class RegistroNoLegible(Exception):
    pass


def _fecha_iso(texto):
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto or "")
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None


def _limpia(texto):
    return re.sub(r"\s+", " ", texto).strip(" :")


def parsear_registro(html, base_url=URL_REGISTRO):
    """Devuelve una lista de pistas (dicts) a partir del HTML del registro."""
    soup = BeautifulSoup(html, "html.parser")
    pistas = []
    for tarjeta in soup.select("div.card"):
        cabecera = tarjeta.select_one(".card-header")
        datos = tarjeta.select_one(".bloque-datos-concurso")
        if not cabecera or not datos:
            continue
        campos = {}
        for fila in datos.select(":scope > div"):
            etiqueta = fila.select_one(".dato-concurso")
            if etiqueta:
                campos[_limpia(etiqueta.get_text()).lower()] = _limpia(
                    fila.get_text(" ").replace(etiqueta.get_text(), "", 1))
        fechas = re.findall(r"\d{1,2}/\d{1,2}/\d{4}", campos.get("validez", ""))
        enlace = cabecera.select_one("a.link-bases-concurso-descarga[href]")
        titulo = cabecera.select_one(".btn-title")
        pista_id = re.sub(r"\D", "", cabecera.get("id", "")) or campos.get("nº protocolo", "")
        if not pista_id:
            continue
        pistas.append({
            "id": pista_id,
            "promocion": campos.get("promoción", "") or (_limpia(titulo.get_text()) if titulo else ""),
            "empresa": campos.get("empresa", ""),
            "inicio": _fecha_iso(fechas[0]) if fechas else None,
            "fin": _fecha_iso(fechas[1]) if len(fechas) > 1 else None,
            "notario": campos.get("notario titular", ""),
            "protocolo": campos.get("nº protocolo", ""),
            "fecha_protocolo": _fecha_iso(campos.get("fecha", "")),
            "colegio": campos.get("colegio", ""),
            "url_bases": urljoin(base_url, enlace["href"]) if enlace else None,
        })
    return pistas


def leer_registro():
    """Descarga la primera página del registro, respetando robots.txt."""
    robots = urllib.robotparser.RobotFileParser(urljoin(URL_REGISTRO, "/robots.txt"))
    try:
        robots.read()
    except OSError as e:
        raise RegistroNoLegible(f"no se pudo leer robots.txt: {e}")
    if not robots.can_fetch(USER_AGENT, URL_REGISTRO):
        raise RegistroNoLegible("robots.txt no permite leer el registro")
    peticion = urllib.request.Request(URL_REGISTRO, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(peticion, timeout=30) as r:
            html = r.read().decode(r.headers.get_content_charset() or "utf-8", errors="replace")
    except OSError as e:
        raise RegistroNoLegible(str(e))
    pistas = parsear_registro(html)
    if not pistas:
        raise RegistroNoLegible("la página no tiene entradas reconocibles (¿ha cambiado el HTML?)")
    return pistas
