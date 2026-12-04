"""Comprueba y publica las fichas de sorteos que prepara la tarea de IA (ver sorteos/INSTRUCCIONES.md).

La tarea de IA busca sorteos y rellena las fichas, sin revisión humana. Este script es la red de
seguridad antes de publicarlas: nada se publica si no pasa estas comprobaciones.

Ficha a ficha:
- Las fichas correctas se publican al momento en sorteos/sorteos.json.
- Las que tienen un fallo de formato (falta un campo, fecha mal escrita, texto demasiado largo...)
  NO se publican y se pueden corregir y volver a enviar.
- Las que no se pueden publicar (sin fecha de fin, ya terminado, señales de estafa, datos poco
  fiables, web excluida) se rechazan y quedan anotadas en vistos.json para no volver a mirarlas.

Uso: python3 sorteos/bot/comprueba_fichas.py <borrador.json>
  Código 0: todo correcto.  Código 2: hay fichas que corregir (las demás ya están publicadas).
  Código 1: hay fichas rechazadas (las demás ya están publicadas); no hay que hacer nada más con ellas.

Formato del borrador:
  {"fichas": [{
      "url": "https://marca.es/sorteo-navidad",     página oficial del sorteo (no redes sociales)
      "notario_id": "75185",                       solo si viene de una pista del registro notarial
      "propuesta_id": "aB3...",                    solo si viene de una propuesta de un usuario (propuestas.json)
      "titulo": "Sortean ...", "organizador": "...", "premio": "...",
      "valor_estimado_eur": 300 | null, "numero_ganadores": 1 | null,
      "fecha_inicio": "AAAA-MM-DD" | null, "fecha_fin": "AAAA-MM-DD",
      "ambito": "España", "edad_minima": 18 | null, "requiere_compra": false,
      "requisitos": [{"tipo": "rellenar_formulario", "descripcion": "..."}],
      "url_participacion": "https://..." | null, "url_bases_legales": "https://..." | null,
      "categoria": "tecnologia", "esfuerzo": "bajo", "senales_estafa": [], "confianza": "alta"}],
   "descartadas": [{"url": "https://...", "motivo": "es un listado, no un sorteo"}],
   "pistas_sin_web": ["75185"],
   "propuestas_descartadas": [{"id": "aB3...", "motivo": "ya terminó"}]}
"""
import datetime as dt
import json
import sys

import comun
import comunidad

LIMITES = {"titulo": 120, "organizador": 80, "premio": 200, "ambito": 80}
LIMITE_DESCRIPCION = 160
MAX_DIAS_FUTURO = 400   # una fecha de fin a más de un año vista es casi seguro un error


class Corregir(Exception):
    pass


class Rechazar(Exception):
    pass


def _fecha(valor, campo, obligatoria=False):
    if valor in (None, ""):
        if obligatoria:
            raise Rechazar(f"no tiene {campo}: sin fecha de fin no se publica (no se inventa)")
        return None
    try:
        return dt.date.fromisoformat(str(valor)).isoformat()
    except ValueError:
        raise Corregir(f"«{campo}» debe ir en formato AAAA-MM-DD (llegó «{valor}»)")


def _url(valor, campo, obligatoria=False):
    if valor in (None, ""):
        if obligatoria:
            raise Corregir(f"falta «{campo}»")
        return None
    if not isinstance(valor, str) or not valor.startswith(("https://", "http://")):
        raise Corregir(f"«{campo}» debe ser una URL http(s) completa (llegó «{valor}»)")
    return valor


def _texto(ficha, campo):
    valor = ficha.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise Corregir(f"falta «{campo}»")
    valor = " ".join(valor.split())
    if len(valor) > LIMITES[campo]:
        raise Corregir(f"«{campo}» tiene {len(valor)} caracteres (máximo {LIMITES[campo]}): resúmelo")
    return valor


def _opcion(ficha, campo, opciones):
    valor = ficha.get(campo)
    if valor not in opciones:
        raise Corregir(f"«{campo}» debe ser uno de {sorted(opciones)} (llegó «{valor}»)")
    return valor


def _numero(ficha, campo, tipo):
    valor = ficha.get(campo)
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor < 0:
        raise Corregir(f"«{campo}» debe ser un número o null (llegó «{valor}»)")
    return tipo(valor)


def limpiar_ficha(f, pistas, hoy, excluidos):
    """Devuelve (ficha limpia, pista notarial o None). Lanza Corregir o Rechazar."""
    if not isinstance(f, dict):
        raise Corregir("cada ficha debe ser un objeto JSON")
    url = comun.normalizar_url(_url(f.get("url"), "url", obligatoria=True))
    if comun.dominio_excluido(url, excluidos):
        raise Rechazar(f"la web {comun.dominio(url)} está en la lista de excluidas: busca la página oficial de la marca")

    pista = None
    if f.get("notario_id"):
        pista = next((p for p in pistas if p["id"] == str(f["notario_id"])), None)
        if pista is None:
            raise Corregir(f"no hay ninguna pista notarial con id «{f['notario_id']}»")

    fecha_fin = _fecha(f.get("fecha_fin"), "fecha_fin")
    fecha_inicio = _fecha(f.get("fecha_inicio"), "fecha_inicio")
    if pista:
        # Las fechas del registro notarial son fiables: completan las que falten en la web.
        if fecha_fin and pista["fin"] and fecha_fin != pista["fin"]:
            raise Corregir(f"la fecha de fin ({fecha_fin}) no coincide con la del registro notarial "
                           f"({pista['fin']}): comprueba que es la misma promoción y, si lo es, usa la del registro")
        fecha_fin = fecha_fin or pista["fin"]
        fecha_inicio = fecha_inicio or pista["inicio"]
    if not fecha_fin:
        raise Rechazar("no tiene fecha de fin: sin fecha de fin no se publica (no se inventa)")
    if fecha_fin < hoy:
        raise Rechazar(f"ya terminó (fecha de fin {fecha_fin})")
    if fecha_fin > comun.sumar_dias(hoy, MAX_DIAS_FUTURO):
        raise Rechazar(f"fecha de fin {fecha_fin} a más de {MAX_DIAS_FUTURO} días: seguramente es un error")

    senales = f.get("senales_estafa")
    if not isinstance(senales, list):
        raise Corregir("«senales_estafa» debe ser una lista (vacía si no hay)")
    if senales:
        raise Rechazar("tiene señales de estafa: " + "; ".join(map(str, senales)))
    confianza = _opcion(f, "confianza", comun.CONFIANZAS)
    if confianza == "baja":
        raise Rechazar("confianza baja en los datos")

    if not isinstance(f.get("requiere_compra"), bool):
        raise Corregir("«requiere_compra» debe ser true o false")
    requisitos = f.get("requisitos")
    if not isinstance(requisitos, list) or not requisitos:
        raise Corregir("«requisitos» debe ser una lista con al menos un requisito (cómo se participa)")
    limpios = []
    for n, r in enumerate(requisitos, 1):
        if not isinstance(r, dict) or r.get("tipo") not in comun.TIPOS_REQUISITO:
            raise Corregir(f"requisito {n}: «tipo» debe ser uno de {sorted(comun.TIPOS_REQUISITO)}")
        descripcion = " ".join(str(r.get("descripcion") or "").split())
        if not descripcion:
            raise Corregir(f"requisito {n}: falta la descripción")
        if len(descripcion) > LIMITE_DESCRIPCION:
            raise Corregir(f"requisito {n}: {len(descripcion)} caracteres (máximo {LIMITE_DESCRIPCION}): resúmelo")
        limpios.append({"tipo": r["tipo"], "descripcion": descripcion})

    url_bases = _url(f.get("url_bases_legales"), "url_bases_legales")
    if pista and not url_bases:
        url_bases = pista["url_bases"]

    ficha = {
        "url": url,
        "titulo": _texto(f, "titulo"),
        "organizador": _texto(f, "organizador"),
        "premio": _texto(f, "premio"),
        "valor_estimado_eur": _numero(f, "valor_estimado_eur", float),
        "numero_ganadores": _numero(f, "numero_ganadores", int),
        "fecha_inicio": fecha_inicio,
        "fecha_fin": fecha_fin,
        "ambito": _texto(f, "ambito"),
        "edad_minima": _numero(f, "edad_minima", int),
        "requiere_compra": f["requiere_compra"],
        "requisitos": limpios,
        "url_participacion": _url(f.get("url_participacion"), "url_participacion"),
        "url_bases_legales": url_bases,
        "categoria": _opcion(f, "categoria", comun.CATEGORIAS),
        "esfuerzo": _opcion(f, "esfuerzo", comun.ESFUERZOS),
        "senales_estafa": [],
        "confianza": confianza,
    }
    return ficha, pista


def datos_notario(pista):
    if not pista:
        return None
    return {k: pista[k] for k in ("empresa", "promocion", "inicio", "fin", "notario", "protocolo",
                                  "fecha_protocolo", "colegio", "url_bases")}


def marca_propuesta(propuestas, f, estado, motivo="", sorteo_id=None):
    """Apunta en propuestas.json qué ha pasado con la propuesta de la que sale una ficha (si sale de una)."""
    pid = f.get("propuesta_id") if isinstance(f, dict) else None
    p = next((p for p in propuestas if pid and p["id"] == str(pid)), None)
    if p:
        p.update(estado=estado, motivo=str(motivo)[:200])
        if sorteo_id:
            p["sorteo"] = sorteo_id


def procesar(borrador, datos, pistas, vistos, hoy, excluidos, propuestas=None):
    """Aplica el borrador al estado. Devuelve (publicadas, a_corregir, rechazadas, repetidas) como listas de textos."""
    propuestas = [] if propuestas is None else propuestas
    publicadas, corregir, rechazadas, repetidas = [], [], [], []
    por_url = {s["url"]: s for s in datos["sorteos"]}
    pais = comun.fuentes().get("pais", "ES")  # de momento, solo España
    huellas = {s["id"] for s in datos["sorteos"]}

    fichas = borrador.get("fichas", [])
    if not isinstance(fichas, list):
        return [], ["el borrador está mal formado: «fichas» debe ser una lista"], [], []
    for n, f in enumerate(fichas, 1):
        nombre = f"ficha {n} ({f.get('url') if isinstance(f, dict) else '?'})"
        try:
            ficha, pista = limpiar_ficha(f, pistas, hoy, excluidos)
        except Corregir as e:
            corregir.append(f"{nombre}: {e}")
            continue
        except Rechazar as e:
            rechazadas.append(f"{nombre}: {e}")
            marca_propuesta(propuestas, f, "descartada", e)
            if isinstance(f, dict) and isinstance(f.get("url"), str) and f["url"].startswith("http"):
                url = comun.normalizar_url(f["url"])
                if url not in por_url:
                    vistos[url] = {"fecha": hoy, "resultado": "rechazado", "motivo": str(e)}
            continue

        url = ficha["url"]
        if pista:
            pista.update(estado="con_web", url_oficial=url)
        existente = por_url.get(url)
        if existente:
            # Ya estaba publicado: si ahora llega con su pista notarial, se marca como verificado.
            if pista and not existente.get("notario"):
                existente["notario"] = datos_notario(pista)
                repetidas.append(f"{nombre}: ya estaba publicado; ahora consta con bases ante notario")
            else:
                repetidas.append(f"{nombre}: ya estaba publicado")
            marca_propuesta(propuestas, f, "ya_publicado", "ese sorteo ya está en la web", existente["id"])
            continue
        h = comun.huella(ficha["organizador"], ficha["premio"], ficha["fecha_fin"])
        if h in huellas:
            repetidas.append(f"{nombre}: es el mismo sorteo que uno ya publicado desde otra URL")
            vistos[url] = {"fecha": hoy, "resultado": "duplicado", "motivo": "mismo organizador, premio y fecha"}
            marca_propuesta(propuestas, f, "ya_publicado", "ese sorteo ya está en la web", h)
            continue

        sorteo = {"id": h, "url": url, "titulo": ficha["titulo"], "organizador": ficha["organizador"],
                  "premio": ficha["premio"], "fecha_fin": ficha["fecha_fin"], "estado": "activo",
                  "votos": 0, "origen": "propuesta" if f.get("propuesta_id") else "bot", "pais": pais, "creado": hoy,
                  "ficha": ficha, "notario": datos_notario(pista)}
        datos["sorteos"].append(sorteo)
        por_url[url] = sorteo
        huellas.add(h)
        vistos[url] = {"fecha": hoy, "resultado": "publicado", "motivo": ""}
        marca_propuesta(propuestas, f, "publicada", "", h)
        publicadas.append(f"{ficha['titulo']} (fin {ficha['fecha_fin']})"
                          + (" ✓ notario" if pista else ""))

    for d in borrador.get("descartadas", []) or []:
        if isinstance(d, dict) and isinstance(d.get("url"), str) and d["url"].startswith("http"):
            url = comun.normalizar_url(d["url"])
            if url not in por_url:
                vistos[url] = {"fecha": hoy, "resultado": "descartado", "motivo": str(d.get("motivo") or "")[:200]}

    for pista_id in borrador.get("pistas_sin_web", []) or []:
        p = next((p for p in pistas if p["id"] == str(pista_id)), None)
        if p and p["estado"] == "nueva":
            p["estado"] = "sin_web"

    for d in borrador.get("propuestas_descartadas", []) or []:
        if isinstance(d, dict) and d.get("id"):
            marca_propuesta(propuestas, {"propuesta_id": d["id"]}, "descartada", d.get("motivo") or "")

    return publicadas, corregir, rechazadas, repetidas


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        with open(sys.argv[1], encoding="utf-8") as fh:
            borrador = json.load(fh)
    except (OSError, ValueError) as e:
        print(f"CORREGIR: el borrador no es un JSON válido ({e})")
        sys.exit(2)

    hoy = comun.hoy()
    datos = comun.leer(comun.RUTA_SORTEOS, {"sorteos": []})
    pistas = comun.leer(comun.RUTA_PISTAS, [])
    vistos = comun.leer(comun.RUTA_VISTOS, {})
    excluidos = comun.fuentes().get("dominios_excluidos", [])
    propuestas = comun.leer(comunidad.RUTA_PROPUESTAS, [])

    publicadas, corregir, rechazadas, repetidas = procesar(borrador, datos, pistas, vistos, hoy, excluidos, propuestas)

    datos["actualizado"] = comun.ahora()
    comun.escribir(comun.RUTA_SORTEOS, datos)
    comun.escribir(comun.RUTA_PISTAS, pistas)
    comun.escribir(comun.RUTA_VISTOS, vistos)
    if propuestas:
        comun.escribir(comunidad.RUTA_PROPUESTAS, propuestas)

    for titulo, lista in (("PUBLICADAS", publicadas), ("YA ESTABAN", repetidas),
                          ("RECHAZADAS (no se publican; no hay que hacer nada más con ellas)", rechazadas),
                          ("A CORREGIR (no se han publicado: corrígelas y vuelve a enviar solo estas)", corregir)):
        if lista:
            print(f"{titulo}:\n- " + "\n- ".join(lista))
    if not (publicadas or repetidas or rechazadas or corregir):
        print("El borrador no tenía fichas.")
    sys.exit(2 if corregir else 1 if rechazadas else 0)


if __name__ == "__main__":
    main()
