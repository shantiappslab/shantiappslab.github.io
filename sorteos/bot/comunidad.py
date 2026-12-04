"""Bot de la comunidad de Sorteoteca, SIN IA y SIN credenciales (lo lanza GitHub Actions cada 2 horas, gratis).

Lee de Firestore solo lo que es público (las reglas de sorteos/firebase/firestore.rules lo permiten) y publica el
resultado en el repositorio. No puede borrar nada de Firestore: oculta los comentarios publicando su id.

1. Comentarios: oculta el spam (enlaces, teléfonos, correos, palabras de spam o insultos, el mismo texto repetido,
   demasiados de la misma cuenta en un día) y los que han denunciado al menos DENUNCIAS_PARA_OCULTAR personas.
   Escribe sorteos/datos/comunidad.json: {"actualizado", "ocultos": [ids], "comentarios": {id_sorteo: visibles}}.
   La web (sorteos/app.js) y la app lo usan para no mostrar los ocultos y para los contadores 💬.
2. Propuestas de sorteos: las nuevas se apuntan en sorteos/propuestas.json, con el enlace comprobado (si responde,
   si ya está publicado). La tarea de IA (sorteos/INSTRUCCIONES.md) revisa las «pendiente» y hace su ficha.

Uso: python3 sorteos/bot/comunidad.py [--sin-red]   (--sin-red: no comprueba los enlaces de las propuestas)
"""
import collections
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

import comun
import enlaces

PROYECTO = "sorteoteca"
API = f"https://firestore.googleapis.com/v1/projects/{PROYECTO}/databases/(default)/documents"
RUTA_COMUNIDAD = os.path.join(comun.CARPETA, "datos", "comunidad.json")
RUTA_PROPUESTAS = os.path.join(comun.CARPETA, "propuestas.json")

DENUNCIAS_PARA_OCULTAR = 2
MAX_COMENTARIOS_DIA = 15      # de una misma cuenta: a partir de aquí, se ocultan (spam)
MAX_PROPUESTAS_POR_RONDA = 40

ENLACE = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(com|es|net|org|io|ly|me|co|info|xyz|top|link|click|shop)\b)", re.I)
TELEFONO = re.compile(r"(\+?\d[\d .-]{7,}\d)")
CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
# Palabras que en un comentario de un sorteo son casi siempre spam o un insulto (se comparan sin acentos).
PROHIBIDAS = [
    "bitcoin", "cripto", "crypto", "forex", "inversion garantizada", "gana dinero", "ganar dinero desde casa",
    "trabaja desde casa", "prestamo", "casino", "apuestas", "onlyfans", "telegram", "whatsapp", "escribeme",
    "mandame un privado", "link en mi perfil", "enlace en mi perfil", "sigueme", "seguidores gratis",
    "hijo de puta", "hija de puta", "gilipollas", "subnormal", "maricon", "puta madre", "cabron", "zorra",
    "follar", "porno", "xxx", "viagra",
]


def sin_acentos(texto):
    return comun._normalizar(texto)


def motivo_spam(texto, nombre):
    """Por qué hay que ocultar un comentario (o None si parece normal)."""
    junto = f"{nombre}\n{texto}"
    if ENLACE.search(junto):
        return "enlace"
    if CORREO.search(junto):
        return "correo"
    if TELEFONO.search(junto.replace("2026", "").replace("2027", "")):
        return "teléfono"
    plano = f" {sin_acentos(junto)} "
    for p in PROHIBIDAS:
        if f" {p} " in plano:
            return f"palabra: {p}"
    letras = [c for c in texto if c.isalpha()]
    if len(letras) >= 25 and sum(c.isupper() for c in letras) / len(letras) > 0.8:
        return "todo en mayúsculas"
    if re.search(r"(.)\1{9,}", texto):
        return "caracteres repetidos"
    return None


def leer_coleccion(coleccion, campos):
    """Todos los documentos de una colección pública (paginado). Devuelve [(id, {campo: valor})]."""
    salida, token = [], ""
    while True:
        params = [("pageSize", "300")] + [("mask.fieldPaths", c) for c in campos]
        if token:
            params.append(("pageToken", token))
        url = f"{API}/{coleccion}?{urllib.parse.urlencode(params)}"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Sorteoteca-bot"}), timeout=30) as r:
            datos = json.load(r)
        for d in datos.get("documents", []):
            valores = {}
            for k, v in d.get("fields", {}).items():
                valores[k] = next(iter(v.values())) if v else None
            salida.append((d["name"].rsplit("/", 1)[-1], valores))
        token = datos.get("nextPageToken", "")
        if not token:
            return salida


def moderar(comentarios, denuncias):
    """Devuelve (ocultos {id: motivo}, visibles por sorteo {id_sorteo: n})."""
    ocultos = {}
    por_comentario = collections.Counter(d.get("comentario") for _, d in denuncias)
    vistos_texto = {}
    por_cuenta_dia = collections.Counter()
    for cid, c in sorted(comentarios, key=lambda x: x[1].get("creado") or ""):
        texto, nombre = c.get("texto") or "", c.get("nombre") or ""
        motivo = motivo_spam(texto, nombre)
        clave = (c.get("uid"), sin_acentos(texto))
        if not motivo and clave in vistos_texto:
            motivo = "repetido"
        vistos_texto.setdefault(clave, cid)
        dia = (c.get("uid"), (c.get("creado") or "")[:10])
        por_cuenta_dia[dia] += 1
        if not motivo and por_cuenta_dia[dia] > MAX_COMENTARIOS_DIA:
            motivo = "demasiados en un día"
        if not motivo and por_comentario[cid] >= DENUNCIAS_PARA_OCULTAR:
            motivo = f"{por_comentario[cid]} denuncias"
        if motivo:
            ocultos[cid] = motivo
    visibles = collections.Counter(c.get("sorteo") for cid, c in comentarios if cid not in ocultos)
    return ocultos, dict(sorted(visibles.items()))


def limpiar_nota(nota):
    """La nota se publica en el repositorio: sin correos, teléfonos ni enlaces."""
    nota = " ".join(str(nota or "").split())[:300]
    for patron in (CORREO, TELEFONO):
        nota = patron.sub("[oculto]", nota)
    return nota


def revisar_propuestas(nuevas, propuestas, sorteos, vistos, con_red):
    """Añade a `propuestas` las nuevas, con el enlace comprobado. Devuelve cuántas se han añadido."""
    conocidas = {p["id"] for p in propuestas}
    urls_publicadas = {s["url"] for s in sorteos} | {s["ficha"].get("url_participacion") for s in sorteos}
    urls_pendientes = {p["url"] for p in propuestas if p["estado"] in ("pendiente", "publicada")}
    añadidas = 0
    for pid, d in sorted(nuevas, key=lambda x: x[1].get("creado") or ""):
        if pid in conocidas or añadidas >= MAX_PROPUESTAS_POR_RONDA:
            continue
        url_original = str(d.get("url") or "")
        try:
            url = comun.normalizar_url(url_original)
        except ValueError:
            url = url_original
        p = {"id": pid, "url": url, "nota": limpiar_nota(d.get("nota")), "recibida": (d.get("creado") or "")[:10],
             "estado": "pendiente", "motivo": ""}
        if not url.startswith(("http://", "https://")):
            p.update(estado="descartada", motivo="no es un enlace")
        elif url in urls_publicadas:
            p.update(estado="ya_publicado", motivo="ese sorteo ya está en la web")
        elif url in urls_pendientes:
            p.update(estado="duplicada", motivo="ya la había propuesto alguien")
        elif url in vistos and vistos[url].get("resultado") in ("rechazado", "descartado"):
            p.update(estado="descartada", motivo="ya se revisó: " + vistos[url].get("motivo", ""))
        elif con_red:
            r = enlaces.comprobar(url)
            p["enlace"] = r["estado"]
            if r["estado"] == "roto":
                p.update(estado="enlace_roto", motivo=f"el enlace no funciona ({r['detalle']})")
        propuestas.append(p)
        urls_pendientes.add(url)
        añadidas += 1
    return añadidas


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    con_red = "--sin-red" not in sys.argv
    try:
        comentarios = leer_coleccion("comentarios", ["sorteo", "uid", "nombre", "texto", "creado"])
        denuncias = leer_coleccion("denuncias", ["comentario"])
        nuevas = leer_coleccion("propuestas", ["url", "nota", "creado"])
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        # Si Firestore no responde, no se toca nada: la próxima ronda lo vuelve a intentar.
        print(f"! No se ha podido leer Firestore: {e}")
        return

    ocultos, visibles = moderar(comentarios, denuncias)
    anterior = comun.leer(RUTA_COMUNIDAD, {})
    nuevo = {"ocultos": sorted(ocultos), "comentarios": visibles}
    if {k: anterior.get(k) for k in nuevo} != nuevo:
        os.makedirs(os.path.dirname(RUTA_COMUNIDAD), exist_ok=True)
        comun.escribir(RUTA_COMUNIDAD, {"actualizado": comun.ahora(), **nuevo})
    for cid, motivo in ocultos.items():
        print(f"  oculto {cid}: {motivo}")
    print(f"Comentarios: {len(comentarios)} ({len(ocultos)} ocultos), denuncias: {len(denuncias)}")

    propuestas = comun.leer(RUTA_PROPUESTAS, [])
    sorteos = comun.leer(comun.RUTA_SORTEOS, {"sorteos": []})["sorteos"]
    vistos = comun.leer(comun.RUTA_VISTOS, {})
    añadidas = revisar_propuestas(nuevas, propuestas, sorteos, vistos, con_red)
    # Las ya resueltas hace más de 60 días no hacen falta
    limite = comun.sumar_dias(comun.hoy(), -60)
    propuestas[:] = [p for p in propuestas if p["estado"] == "pendiente" or (p.get("recibida") or "9") >= limite]
    if añadidas or not os.path.exists(RUTA_PROPUESTAS):
        comun.escribir(RUTA_PROPUESTAS, propuestas)
    pendientes = sum(p["estado"] == "pendiente" for p in propuestas)
    print(f"Propuestas: {añadidas} nuevas; {pendientes} pendientes de revisar por la tarea de IA")


if __name__ == "__main__":
    main()
