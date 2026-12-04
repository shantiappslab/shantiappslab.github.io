"""Genera la web estática de sorteos a partir de sorteos/sorteos.json (sin IA; solo biblioteca estándar).

Para que Google la lea sin ejecutar JavaScript, todo sale ya escrito en el HTML:
- sorteos/index.html             portada: sorteos activos (y los finalizados hace poco, aparte)
- sorteos/sin-compra/index.html  solo los que no piden comprar nada
- sorteos/<slug>/index.html      una página por sorteo, con todos sus datos y requisitos
- sorteos/sitemap.xml
Luego sorteos/app.js añade los votos, las cuentas (Firebase), el buscador y las pestañas.

Las carpetas de sorteos que ya no están en sorteos.json se borran (solo las generadas por este script, que llevan
la marca GENERADOR en su index.html).

Uso: python3 sorteos/bot/genera_web.py
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import unicodedata

import comun

GENERADOR = '<meta name="generator" content="sorteos/bot/genera_web.py">'
RUTA_WEB = os.path.join(comun.CARPETA, "web.json")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
ICONOS = {"tecnologia": "📱", "viajes": "✈️", "alimentacion": "🛒", "belleza": "💄", "hogar": "🏠", "moda": "👕",
          "dinero": "💶", "experiencias": "🎟️", "motor": "🚗", "infantil": "🧸", "deporte": "⚽", "otros": "🎁"}
REQUISITOS = {"seguir_cuenta": "Seguir cuenta", "dar_like": "Dar like", "comentar": "Comentar",
              "mencionar_amigos": "Mencionar amigos", "compartir": "Compartir", "rellenar_formulario": "Formulario",
              "registro_web": "Registro", "responder_pregunta": "Responder pregunta",
              "subir_foto_o_video": "Subir foto/vídeo", "codigo_o_ticket_compra": "Ticket de compra",
              "suscribirse_newsletter": "Newsletter", "otro": "Otro"}
ESFUERZO = {"muy_bajo": "Esfuerzo muy bajo", "bajo": "Esfuerzo bajo", "medio": "Esfuerzo medio",
            "alto": "Esfuerzo alto"}
# Páginas por categoría (/sorteos/<categoria>/): nombre corto, título para buscadores y una frase propia de cada una.
CATEGORIAS_WEB = {
    "tecnologia": ("Tecnología", "Sorteos de tecnología: móviles, consolas y gadgets",
                   "Sorteos de móviles, consolas, portátiles, auriculares y otros aparatos que regalan marcas y tiendas en España."),
    "viajes": ("Viajes", "Sorteos de viajes: gana un viaje gratis",
               "Sorteos y concursos en los que se gana un viaje, una escapada o noches de hotel en España y fuera."),
    "alimentacion": ("Comida", "Sorteos de comida y supermercados: cestas y lotes",
                     "Sorteos de cestas, lotes de productos y compras gratis de supermercados y marcas de alimentación."),
    "belleza": ("Belleza", "Sorteos de belleza y cosmética",
                "Sorteos de cosmética, perfumes, maquillaje y cuidado personal de marcas y perfumerías."),
    "hogar": ("Hogar", "Sorteos para el hogar: electrodomésticos y muebles",
              "Sorteos de electrodomésticos, robots de cocina, muebles y cosas para casa."),
    "moda": ("Moda", "Sorteos de moda: ropa, zapatillas y accesorios",
             "Sorteos de ropa, zapatillas, bolsos, relojes y tarjetas regalo de tiendas de moda."),
    "dinero": ("Dinero", "Sorteos de dinero y tarjetas regalo",
               "Sorteos y concursos con premios en metálico, cheques y tarjetas regalo."),
    "experiencias": ("Entradas", "Sorteos de entradas y experiencias: conciertos, cine y planes",
                     "Sorteos de entradas para conciertos, festivales, cine, partidos y experiencias."),
    "motor": ("Motor", "Sorteos de coches y motos",
              "Sorteos de coches, motos, patinetes y accesorios de motor."),
    "infantil": ("Niños", "Sorteos para niños y bebés: juguetes y más",
                 "Sorteos de juguetes, productos para bebés y planes en familia."),
    "deporte": ("Deporte", "Sorteos de deporte: material, camisetas y entradas",
                "Sorteos de material deportivo, camisetas, bicis y entradas para eventos deportivos."),
}
MIN_INDEXAR = 3          # una categoría con menos sorteos activos se genera, pero sin indexar (contenido escaso)
RUTA_GUIAS = os.path.join(comun.CARPETA, "_guias")   # con «_» delante, Jekyll no publica los originales

e = html.escape


def slug(s):
    """Dirección estable de cada sorteo: el título en minúsculas y sin acentos + 6 letras de su id."""
    t = unicodedata.normalize("NFKD", s["titulo"].lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    if len(t) > 55:
        t = t[:56].rsplit("-", 1)[0]
    return f"{t}-{s['id'][:6]}"


def fecha_larga(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def fecha_corta(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.day} de {MESES[d.month - 1]}"


def version(*rutas):
    """Huella de los ficheros estáticos, para que el navegador no use una copia vieja tras cambiarlos."""
    h = hashlib.sha1()
    for r in rutas:
        with open(os.path.join(comun.CARPETA, r), "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:8]


def cabecera(cfg, titulo, descripcion, url, indexar=True, jsonld=None, buscador=False):
    marca = cfg["marca"]
    v = version("estilo.css", "app.js")
    vi = version("icono.svg")
    partes = [
        "<!doctype html>", '<html lang="es">', "<head>", '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">', GENERADOR,
        f"<title>{e(titulo)}</title>", f'<meta name="description" content="{e(descripcion)}">',
        f'<link rel="canonical" href="{e(url)}">',
        '<meta name="robots" content="index,follow,max-snippet:-1">' if indexar else '<meta name="robots" content="noindex,follow">',
        '<meta name="theme-color" content="#0f2a1c">',
        '<meta property="og:type" content="website">', '<meta property="og:locale" content="es_ES">',
        f'<meta property="og:site_name" content="{e(marca)}">', f'<meta property="og:title" content="{e(titulo)}">',
        f'<meta property="og:description" content="{e(descripcion)}">', f'<meta property="og:url" content="{e(url)}">',
        f'<meta property="og:image" content="{e(cfg["url_base"])}og.png?v={version("og.png")}">',
        '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{e(marca)}: {e(cfg["lema"])}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<link rel="icon" href="/sorteos/icono.svg?v={vi}" type="image/svg+xml">',
        f'<link rel="icon" href="/sorteos/icono-192.png?v={vi}" sizes="192x192" type="image/png">',
        f'<link rel="apple-touch-icon" href="/sorteos/apple-touch-icon.png?v={vi}">',
        '<link rel="manifest" href="/sorteos/manifest.webmanifest">',
        f'<link rel="stylesheet" href="/sorteos/estilo.css?v={v}">',
    ]
    if jsonld:
        datos = json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
        partes.append(f'<script type="application/ld+json">{datos}</script>')
    partes += [f'<script src="/sorteos/app.js?v={v}" defer></script>', "</head>", "<body>"]
    caja = ('<input id="buscar" type="search" placeholder="Buscar premio, marca…" aria-label="Buscar sorteos">'
            if buscador else "")
    partes.append(f'<header class="cab"><a class="marca" href="/sorteos/"><img src="/sorteos/icono.svg?v={vi}" width="30" '
                  f'height="30" alt="">{e(marca)}</a>{caja}<a class="cab-proponer" href="/sorteos/proponer/" '
                  f'title="Proponer un sorteo que no esté en la lista">＋ Proponer</a><button type="button" class="cab-cuenta" '
                  f'data-accion="cuenta"><span>Entrar</span></button></header>')
    return "\n".join(partes)


def pie(cfg):
    config = {"proyecto": cfg["firebase"]["proyecto"], "clave": cfg["firebase"]["clave"],
              "version": cfg["firebase"]["version_js"]}
    return f"""<footer class="pie-web">
<p>{e(cfg['marca'])} recoge cada día sorteos de las webs oficiales de las marcas y del registro de sorteos ante notario, y los resume con sus requisitos. No organizamos ningún sorteo: lee siempre las bases legales antes de participar.</p>
<p><a href="/sorteos/">Sorteos activos</a> · <a href="/sorteos/sin-compra/">Sorteos sin compra</a>{enlaces_categorias(cfg)}</p>
<p><a href="/sorteos/guia/">Guías</a>{"".join(f' · <a href="/sorteos/guia/{g["slug"]}/">{e(g["corto"])}</a>' for g in cfg.get("_guias", []))}{enlace_app(cfg, " · ", "pie")} · <a href="/sorteos/proponer/">Proponer un sorteo</a> · <a href="/sorteos/privacidad/">Privacidad</a></p>
</footer>
<dialog class="dlg" id="dlg-cuenta"><div id="cuenta-cos"></div></dialog>
<div class="aviso-flotante" id="toast" role="status" hidden></div>
<script id="cfg" type="application/json">{json.dumps(config)}</script>{analitica(cfg)}
</body>
</html>
"""


def analitica(cfg):
    """Cloudflare Web Analytics: cuenta las visitas sin cookies ni datos personales (no necesita aviso de cookies)."""
    token = cfg.get("analitica_web", {}).get("cloudflare_token", "").strip()
    if not token:
        return ""
    return ("\n<script defer src=\"https://static.cloudflareinsights.com/beacon.min.js\" "
            f"data-cf-beacon='{json.dumps({'token': token})}'></script>")


def url_app(cfg, medio):
    """Enlace a Google Play con utm para ver en Play Console cuántas instalaciones vienen de la web."""
    app = cfg.get("app_android", {})
    return (f"https://play.google.com/store/apps/details?id={app.get('paquete', '')}"
            f"&referrer=utm_source%3Dweb%26utm_medium%3D{medio}")


def enlace_app(cfg, prefijo, medio):
    if not cfg.get("app_android", {}).get("publicada"):
        return ""
    return f'{prefijo}<a href="{e(url_app(cfg, medio))}" rel="noopener">App para Android</a>'


def enlaces_categorias(cfg):
    cats = cfg.get("_categorias", [])
    if not cats:
        return ""
    return "</p>\n<p>Por categoría: " + " · ".join(f'<a href="/sorteos/{c}/">{e(CATEGORIAS_WEB[c][0])}</a>' for c in cats)


def widget_votos(s):
    return (f'<span class="temp" data-id="{e(s["id"])}"><button type="button" data-voto="-1" aria-label="Votar en contra">−</button>'
            f'<b>{s.get("votos", 0)}°</b><button type="button" data-voto="1" aria-label="Votar a favor">+</button></span>')


def chips(s, completo=False):
    f = s["ficha"]
    out = []
    if s.get("notario"):
        n = s["notario"]
        out.append(f'<span class="verificado" title="Notario: {e(n["notario"])} · Protocolo nº {e(n["protocolo"])}">'
                   "✓ Bases ante notario</span>")
    if not completo:
        vistos = set()
        for r in f["requisitos"]:
            if r["tipo"] not in vistos:
                vistos.add(r["tipo"])
                out.append(f'<span class="chip" title="{e(r["descripcion"])}">{e(REQUISITOS.get(r["tipo"], r["tipo"]))}</span>')
    if s.get("enlace_roto") and s["estado"] == "activo":
        out.append('<span class="aviso" title="Nuestro comprobador diario no ha podido abrir el enlace para participar. '
                   'Lo estamos revisando.">⚠️ Enlace caído</span>')
    out.append(f'<span class="chip">{e(ESFUERZO[f["esfuerzo"]])}</span>')
    out.append('<span class="aviso">Requiere compra</span>' if f["requiere_compra"] else '<span class="sin-compra">Sin compra</span>')
    return '<div class="chips">' + "".join(out) + "</div>"


def tarjeta(s):
    f = s["ficha"]
    fin = s["estado"] == "finalizado"
    url = f"/sorteos/{slug(s)}/"
    destino = f.get("url_participacion") or s["url"]
    boton = "" if fin else f'<a class="boton" href="{e(destino)}" target="_blank" rel="noopener nofollow">Ir al sorteo ↗</a>'
    cuando = f"Finalizado el {fecha_corta(s['fecha_fin'])}" if fin else f"Termina el {fecha_corta(s['fecha_fin'])}"
    return (f'<article class="tarjeta{" finalizado" if fin else ""}" data-id="{e(s["id"])}">'
            f'<div class="icono" aria-hidden="true">{ICONOS.get(f["categoria"], "🎁")}</div><div>'
            f'<div class="fila1">{widget_votos(s)}<span>{e(f["organizador"])} · {e(f["ambito"])}</span></div>'
            f'<h2><a href="{url}">{e(s["titulo"])}</a></h2>'
            f'<div class="premio">🎁 {e(f["premio"])}</div>{chips(s)}'
            f'<div class="pie"><span><span class="cuando" data-fin="{s["fecha_fin"]}" data-estado="{s["estado"]}">{cuando}</span>'
            f' · <a class="fuente" href="{url}">Ver requisitos</a> <a class="n-com" data-id="{e(s["id"])}" '
            f'href="{url}#comentarios" hidden></a></span>{boton}</div></div></article>')


def datos_js(sorteos):
    """Lo que necesita app.js para filtrar y ordenar sin volver a leer sorteos.json."""
    return [{"id": s["id"], "slug": slug(s), "titulo": s["titulo"], "premio": s["premio"],
             "organizador": s["organizador"], "fecha_fin": s["fecha_fin"], "estado": s["estado"],
             "compra": s["ficha"]["requiere_compra"], "creado": s["creado"]} for s in sorteos]


PREGUNTAS = [
    ("¿Los sorteos de Sorteoteca son gratis?",
     "Participar siempre es gratis en los que llevan la etiqueta «Sin compra». En los demás, las bases piden una compra "
     "(por ejemplo, subir el ticket). Nunca hay que pagar para recibir un premio: si te lo piden, es una estafa."),
    ("¿Quién organiza los sorteos?",
     "Las marcas y tiendas de cada ficha. Sorteoteca solo los recoge de sus webs oficiales y del registro de sorteos ante "
     "notario, y resume qué hay que hacer para participar. Se participa siempre en la web del organizador."),
    ("¿Cada cuánto se actualiza?",
     "Todos los días: se añaden los sorteos nuevos y los que terminan pasan a «Finalizados»."),
    ("¿Cómo sé si un sorteo es fiable?",
     "Mira si tiene bases legales publicadas y si sale de la web o la cuenta oficial de la marca. Los que tienen la "
     "etiqueta «Bases ante notario» están depositados ante un notario. Más consejos en la guía de sorteos falsos."),
]


def portada(cfg, sorteos, hoy, sin_compra=False, categoria=None):
    """Listado de sorteos: la portada, la página «sin compra» o la de una categoría."""
    base = cfg["url_base"]

    def entra(s):
        f = s["ficha"]
        return not (sin_compra and f["requiere_compra"]) and (categoria is None or f["categoria"] == categoria)

    activos = sorted([s for s in sorteos if s["estado"] == "activo" and entra(s)],
                     key=lambda s: (s["fecha_fin"], s["titulo"]))
    finalizados = sorted([s for s in sorteos if s["estado"] == "finalizado" and entra(s)],
                         key=lambda s: s["fecha_fin"], reverse=True)
    mes = MESES[dt.date.fromisoformat(hoy).month - 1]
    anyo = hoy[:4]
    sc = sum(not s["ficha"]["requiere_compra"] for s in activos)
    indexar = True
    if categoria:
        corto, largo, frase = CATEGORIAS_WEB[categoria]
        url = base + categoria + "/"
        titulo = f"{largo} ({mes} {anyo})"
        h1 = largo.split(":")[0]
        intro = f"{frase} Ahora hay {len(activos)} activos ({sc} sin compra), con sus requisitos y la fecha en que terminan."
        indexar = len(activos) >= MIN_INDEXAR
    elif sin_compra:
        url = base + "sin-compra/"
        titulo = f"Sorteos sin compra en España ({mes} {anyo}) · {cfg['marca']}"
        h1 = "Sorteos sin compra"
        intro = (f"{len(activos)} sorteos activos para ganar premios gratis: no hace falta comprar nada para participar. "
                 "Cada uno con sus requisitos, la fecha en que termina y el enlace a la web oficial.")
    else:
        url = base
        titulo = f"{cfg['marca']}: {cfg['lema']} en España ({mes} {anyo})"
        h1 = "Sorteos activos en España"
        intro = (f"{len(activos)} sorteos y concursos activos para ganar premios ({sc} sin compra), sacados de las webs "
                 "oficiales de las marcas. Ves de un vistazo qué hay que hacer para participar, cuánto esfuerzo pide y cuándo termina.")
    descripcion = intro[:155].rsplit(" ", 1)[0] + "…" if len(intro) > 158 else intro
    jsonld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": h1, "url": url,
               "description": descripcion, "inLanguage": "es-ES", "dateModified": hoy,
               "mainEntity": {"@type": "ItemList", "numberOfItems": len(activos), "itemListElement": [
                   {"@type": "ListItem", "position": i, "url": base + slug(s) + "/", "name": s["titulo"]}
                   for i, s in enumerate(activos, 1)]}}]
    inicio = not sin_compra and not categoria
    if inicio:
        jsonld.append({"@context": "https://schema.org", "@type": "WebSite", "name": cfg["marca"],
                       "description": f"{cfg['marca']}: {cfg['lema']}", "url": base, "inLanguage": "es-ES",
                       "publisher": {"@type": "Organization", "name": cfg["marca"], "url": base,
                                     "logo": base + "icono-512.png"}})
        jsonld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": p, "acceptedAnswer": {"@type": "Answer", "text": r}} for p, r in PREGUNTAS]})
    else:
        jsonld.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Sorteos", "item": base},
            {"@type": "ListItem", "position": 2, "name": h1, "item": url}]})
    miga = "" if inicio else f'<p class="miga"><a href="/sorteos/">Sorteos</a> › {e(h1)}</p>'
    partes = [cabecera(cfg, titulo, descripcion, url, indexar=indexar, jsonld=jsonld, buscador=True),
              f'<nav class="pestanas" aria-label="Filtrar sorteos">'
              f'<button type="button" data-vista="activos" class="activo">{"Sin compra" if sin_compra else "Activos"}</button>'
              '<button type="button" data-vista="pronto">Terminan pronto</button>'
              '<button type="button" data-vista="nuevos">Nuevos</button>'
              + ('' if sin_compra else '<a href="/sorteos/sin-compra/">Sin compra</a>') +
              '<button type="button" data-vista="finalizados">Finalizados</button></nav>',
              f'<main class="lista-cont">{miga}<h1>{e(h1)}</h1><p class="intro">{e(intro)}</p>',
              f'<p class="actualizado">Actualizado el <time datetime="{hoy}">{fecha_larga(hoy)}</time></p>']
    if inicio:
        partes.append(chips_categorias(cfg))
        if cfg.get("app_android", {}).get("publicada"):
            partes.append(f'<a class="app-banner" href="{e(url_app(cfg, "portada"))}" rel="noopener">📱 <b>Sorteoteca para Android</b>'
                          '<span>Guarda los sorteos en los que participas. Gratis en Google Play.</span></a>')
    partes.append('<div id="lista" class="lista">' + ("".join(tarjeta(s) for s in activos)
                                                      or '<p class="vacio">Ahora mismo no hay sorteos en esta lista.</p>') + "</div>")
    if finalizados:
        partes.append('<section class="acabados"><h2>Terminados hace poco</h2><div class="lista">'
                      + "".join(tarjeta(s) for s in finalizados[:10]) + "</div></section>")
    if categoria:
        partes.append(chips_categorias(cfg, actual=categoria))
    partes.append(caja_guias(cfg))
    if inicio:
        partes.append('<section class="faq"><h2>Preguntas frecuentes</h2>' + "".join(
            f"<details><summary>{e(p)}</summary><p>{e(r)}</p></details>" for p, r in PREGUNTAS) + "</section>")
    datos = json.dumps(datos_js(activos + finalizados), ensure_ascii=False).replace("</", "<\\/")
    partes.append(f'</main><script id="datos" type="application/json">{datos}</script>')
    partes.append(pie(cfg))
    return "\n".join(partes)


def chips_categorias(cfg, actual=None):
    cats = [c for c in cfg.get("_categorias", []) if c != actual]
    if not cats:
        return ""
    titulo = "Otras categorías" if actual else "Por categoría"
    return (f'<nav class="categorias" aria-label="{titulo}"><span>{titulo}:</span>'
            + "".join(f'<a href="/sorteos/{c}/">{ICONOS.get(c, "🎁")} {e(CATEGORIAS_WEB[c][0])}</a>' for c in cats) + "</nav>")


def caja_guias(cfg):
    guias = cfg.get("_guias", [])
    if not guias:
        return ""
    return ('<section class="guias"><h2>Guías para ganar más sorteos</h2><ul>'
            + "".join(f'<li><a href="/sorteos/guia/{g["slug"]}/">{e(g["h1"])}</a><span>{e(g["descripcion"])}</span></li>'
                      for g in guias) + "</ul></section>")


def leer_guias():
    """Lee sorteos/_guias/*.html: un comentario inicial con los datos en JSON y luego el texto en HTML."""
    guias = []
    if not os.path.isdir(RUTA_GUIAS):
        return guias
    for nombre in sorted(os.listdir(RUTA_GUIAS)):
        if not nombre.endswith(".html"):
            continue
        with open(os.path.join(RUTA_GUIAS, nombre), encoding="utf-8") as f:
            texto = f.read()
        m = re.match(r"\s*<!--(.*?)-->(.*)", texto, re.S)
        if not m:
            raise SystemExit(f"{nombre}: falta el comentario inicial con los datos de la guía")
        datos = json.loads(m.group(1))
        datos["slug"] = nombre[:-5]
        datos["html"] = m.group(2).strip()
        guias.append(datos)
    return sorted(guias, key=lambda g: g.get("orden", 99))


def pagina_guia(cfg, g, sorteos):
    base = cfg["url_base"]
    url = f"{base}guia/{g['slug']}/"
    jsonld = [{"@context": "https://schema.org", "@type": "Article", "headline": g["h1"], "description": g["descripcion"],
               "inLanguage": "es-ES", "datePublished": g["publicado"], "dateModified": g["actualizado"],
               "mainEntityOfPage": url, "image": base + "og.png",
               "author": {"@type": "Organization", "name": cfg["marca"], "url": base},
               "publisher": {"@type": "Organization", "name": cfg["marca"], "logo": {"@type": "ImageObject", "url": base + "icono-512.png"}}},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "Sorteos", "item": base},
                  {"@type": "ListItem", "position": 2, "name": "Guías", "item": base + "guia/"},
                  {"@type": "ListItem", "position": 3, "name": g["corto"], "item": url}]}]
    activos = sorted([s for s in sorteos if s["estado"] == "activo"], key=lambda s: s["fecha_fin"])[:4]
    otras = [o for o in cfg.get("_guias", []) if o["slug"] != g["slug"]]
    partes = [cabecera(cfg, g["titulo"], g["descripcion"], url, jsonld=jsonld),
              '<main class="ficha"><p class="miga"><a href="/sorteos/">Sorteos</a> › <a href="/sorteos/guia/">Guías</a> › '
              f'{e(g["corto"])}</p><article class="texto guia"><h1>{e(g["h1"])}</h1>'
              f'<p class="actualizado">Actualizado el <time datetime="{g["actualizado"]}">{fecha_larga(g["actualizado"])}</time></p>'
              f'{g["html"]}</article>']
    if otras:
        partes.append('<section class="guias"><h2>Otras guías</h2><ul>' + "".join(
            f'<li><a href="/sorteos/guia/{o["slug"]}/">{e(o["h1"])}</a><span>{e(o["descripcion"])}</span></li>' for o in otras)
            + "</ul></section>")
    if activos:
        partes.append('<section><h2>Sorteos que terminan pronto</h2><div class="lista">' + "".join(tarjeta(s) for s in activos)
                      + '</div><p><a class="boton" href="/sorteos/">Ver todos los sorteos activos</a></p></section>')
    partes += ["</main>", pie(cfg)]
    return "\n".join(partes)


def indice_guias(cfg):
    base = cfg["url_base"]
    url = base + "guia/"
    titulo = f"Guías de sorteos: cómo ganar, evitar estafas y Hacienda · {cfg['marca']}"
    descripcion = "Consejos para ganar más sorteos, reconocer los sorteos falsos y saber qué pasa con Hacienda si ganas un premio."
    partes = [cabecera(cfg, titulo, descripcion, url),
              '<main class="ficha"><p class="miga"><a href="/sorteos/">Sorteos</a> › Guías</p><h1>Guías de sorteos</h1>'
              f'<p class="intro">{e(descripcion)}</p>', caja_guias(cfg).replace("<h2>Guías para ganar más sorteos</h2>", ""),
              "</main>", pie(cfg)]
    return "\n".join(partes)


def pagina_sorteo(cfg, s, sorteos, hoy):
    f = s["ficha"]
    base = cfg["url_base"]
    url = base + slug(s) + "/"
    fin = s["estado"] == "finalizado"
    compra = "Requiere compra" if f["requiere_compra"] else "Sin compra"
    pasos = "; ".join(r["descripcion"].rstrip(".") for r in f["requisitos"][:3])
    titulo = f"{s['titulo']} | hasta el {fecha_corta(s['fecha_fin'])}"
    if len(titulo) > 70:
        titulo = s["titulo"]
    descripcion = f"{f['premio']}. {compra}. Cómo participar: {pasos}."
    if len(descripcion) > 158:
        descripcion = descripcion[:155].rsplit(" ", 1)[0] + "…"
    cat = f["categoria"] if f["categoria"] in cfg.get("_categorias", []) else None
    migas = [("Sorteos", base)] + ([(CATEGORIAS_WEB[cat][0], base + cat + "/")] if cat else []) + [(s["titulo"], url)]
    jsonld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": n, "item": u} for i, (n, u) in enumerate(migas, 1)]}
    miga_cat = f' › <a href="/sorteos/{cat}/">{e(CATEGORIAS_WEB[cat][0])}</a>' if cat else ""

    filas = [("Organiza", f["organizador"]), ("Premio", f["premio"])]
    if f.get("valor_estimado_eur"):
        filas.append(("Valor aproximado", f"{round(f['valor_estimado_eur']):,} €".replace(",", ".")))
    if f.get("numero_ganadores"):
        filas.append(("Ganadores", str(f["numero_ganadores"])))
    plazo = (f"Del {fecha_larga(f['fecha_inicio'])} al {fecha_larga(s['fecha_fin'])}" if f.get("fecha_inicio")
             else f"Hasta el {fecha_larga(s['fecha_fin'])}")
    filas += [("Plazo", plazo), ("Quién puede participar", f["ambito"] + (f", mayores de {f['edad_minima']} años" if f.get("edad_minima") else "")),
              ("¿Hay que comprar?", "Sí: " + next((r["descripcion"] for r in f["requisitos"] if r["tipo"] == "codigo_o_ticket_compra"), "hace falta una compra") if f["requiere_compra"] else "No"),
              ("Esfuerzo", ESFUERZO[f["esfuerzo"]].replace("Esfuerzo ", ""))]
    datos = "".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in filas)
    pasos_html = "".join(f'<li><span class="chip">{e(REQUISITOS.get(r["tipo"], r["tipo"]))}</span> {e(r["descripcion"])}</li>'
                         for r in f["requisitos"])
    notario = ""
    if s.get("notario"):
        n = s["notario"]
        notario = (f'<section class="notario"><h2>✓ Bases depositadas ante notario</h2><p>Las bases de «{e(n["promocion"])}» '
                   f'({e(n["empresa"])}) están depositadas ante el notario {e(n["notario"])} ({e(n["colegio"])}), '
                   f'protocolo nº {e(n["protocolo"])}. Es una garantía de que el sorteo es real y de cómo se elige al ganador.</p></section>')
    destino = f.get("url_participacion") or s["url"]
    botones = []
    if not fin:
        botones.append(f'<a class="boton" href="{e(destino)}" target="_blank" rel="noopener nofollow">Ir al sorteo ↗</a>')
    if f.get("url_bases_legales"):
        botones.append(f'<a class="boton-lleu" href="{e(f["url_bases_legales"])}" target="_blank" rel="noopener nofollow">Bases legales</a>')
    if s["url"] != destino:
        botones.append(f'<a class="boton-lleu" href="{e(s["url"])}" target="_blank" rel="noopener nofollow">Web oficial</a>')
    estado = (f'<p class="estado-fin">Este sorteo terminó el {fecha_larga(s["fecha_fin"])}. Mira los que siguen abiertos abajo.</p>'
              if fin else f'<p class="cuando grande" data-fin="{s["fecha_fin"]}" data-estado="activo">Termina el {fecha_larga(s["fecha_fin"])}</p>')
    otros = sorted([o for o in sorteos if o["estado"] == "activo" and o["id"] != s["id"]],
                   key=lambda o: (o["ficha"]["categoria"] != f["categoria"], o["fecha_fin"]))[:6]
    partes = [cabecera(cfg, titulo, descripcion, url, indexar=not fin, jsonld=jsonld),
              f'<main class="ficha"><p class="miga"><a href="/sorteos/">Sorteos</a>{miga_cat} › {e(f["organizador"])}</p>',
              f'<article class="tarjeta grande{" finalizado" if fin else ""}" data-id="{e(s["id"])}">'
              f'<div class="icono" aria-hidden="true">{ICONOS.get(f["categoria"], "🎁")}</div><div>',
              f'<div class="fila1">{widget_votos(s)}<span>{e(f["organizador"])} · {e(f["ambito"])}</span></div>',
              f'<h1>{e(s["titulo"])}</h1><div class="premio">🎁 {e(f["premio"])}</div>{chips(s, completo=True)}{estado}',
              f'<div class="botones">{"".join(botones)}</div></div></article>',
              f'<section><h2>Cómo participar</h2><ol class="pasos">{pasos_html}</ol></section>',
              f'<section><h2>Datos del sorteo</h2><dl class="datos">{datos}</dl></section>', notario,
              '<p class="nota">Resumen hecho a partir de la web oficial del sorteo. Si algo no cuadra, mandan las bases legales del organizador.</p>',
              bloque_comentarios(s)]
    if otros:
        partes.append('<section><h2>Otros sorteos activos</h2><div class="lista">' + "".join(tarjeta(o) for o in otros) + "</div>"
                      + (f'<p><a class="boton-lleu" href="/sorteos/{cat}/">Ver todos: {e(CATEGORIAS_WEB[cat][1].split(":")[0].lower())}</a></p>'
                         if cat else "") + "</section>")
    partes.append(caja_guias(cfg))
    partes.append("</main>")
    partes.append(pie(cfg))
    return "\n".join(partes)


def bloque_comentarios(s):
    """Hueco de los comentarios de un sorteo: los lee y los publica sorteos/app.js (Firestore, colección comentarios)."""
    return (f'<section class="comentarios" id="comentarios" data-id="{e(s["id"])}"><h2>Comentarios</h2>'
            '<div id="lista-comentarios"><p class="nota">Cargando comentarios…</p></div>'
            '<form id="form-comentario" class="formulario com-form" novalidate>'
            '<label>Tu comentario<textarea name="texto" rows="3" maxlength="1000" required '
            'placeholder="¿Has participado? ¿Es fácil? ¿Ha ganado alguien?"></textarea></label>'
            '<label>Nombre público<input name="nombre" maxlength="40" autocomplete="nickname" placeholder="Tu nombre o un apodo"></label>'
            '<p class="dlg-error" id="com-error" role="alert"></p>'
            '<div class="dlg-botons"><button class="boto-pri" type="submit">Publicar</button></div>'
            '<p class="nota">Hace falta una cuenta. Sin enlaces ni datos personales: los comentarios con spam o denunciados se ocultan.</p>'
            '</form></section>')


def pagina_proponer(cfg):
    """/sorteos/proponer/: formulario para que la gente mande sorteos que faltan (los revisa el bot y la tarea de IA)."""
    url = cfg["url_base"] + "proponer/"
    titulo = f"Proponer un sorteo · {cfg['marca']}"
    descripcion = "¿Conoces un sorteo o concurso de España que no está en Sorteoteca? Mándanos el enlace y lo revisamos para publicarlo."
    return "\n".join([cabecera(cfg, titulo, descripcion, url), f"""<main class="ficha texto"><p class="miga"><a href="/sorteos/">Sorteos</a> › Proponer</p>
<h1>Proponer un sorteo</h1>
<p>¿Has visto un sorteo o concurso abierto en España que no está en {e(cfg['marca'])}? Mándanos el enlace a la web oficial
del sorteo o a sus bases legales. Si eres la marca que lo organiza, también puedes mandarlo.</p>
<form id="form-propuesta" class="formulario" novalidate>
<label>Enlace al sorteo o a sus bases<input type="url" name="url" inputmode="url" maxlength="500" required placeholder="https://…"></label>
<label>Nota (opcional)<textarea name="nota" rows="3" maxlength="500" placeholder="Por ejemplo: es en Instagram, termina el 20 de diciembre…"></textarea></label>
<p class="dlg-error" id="propuesta-error" role="alert"></p>
<p class="ok" id="propuesta-ok" hidden>¡Gracias! Lo revisaremos y, si es un sorteo válido, lo publicaremos en uno o dos días.</p>
<div class="dlg-botons"><button class="boto-pri" type="submit">Enviar propuesta</button></div>
</form>
<h2>Qué revisamos</h2>
<ul><li>Que el sorteo es real y está abierto, y que se puede participar desde España.</li>
<li>Que tiene bases legales y no pide pagar ni datos bancarios para recibir el premio.</li>
<li>Resumimos los requisitos, las fechas y si hace falta comprar, como en el resto de fichas.</li></ul>
<p class="nota">Hace falta entrar con una cuenta (Google o correo) para evitar el spam. Como mucho, una propuesta por minuto.</p>
</main>""", pie(cfg)])


def privacidad(cfg):
    url = cfg["url_base"] + "privacidad/"
    m = e(cfg["marca"])
    return "\n".join([cabecera(cfg, f"Privacidad · {cfg['marca']}", f"Qué datos guarda {cfg['marca']} y cómo borrarlos.", url, indexar=False),
                      f"""<main class="ficha texto"><h1>Privacidad</h1>
<p>Esta política vale para la web {m} y para la app {m} para Android. Responsable: Shanti Lab (shantiappslab@gmail.com).
Las dos se pueden usar sin cuenta; la cuenta solo hace falta para votar, comentar y proponer sorteos.</p>
<h2>Cuenta, votos, comentarios y propuestas (web y app)</h2>
<ul><li><b>Cuenta:</b> puedes entrar con tu cuenta de Google o con un correo verificado. Usamos Firebase Authentication
(Google): guarda tu correo, tu nombre de Google si entras con Google y un identificador interno. No vemos tu contraseña.</li>
<li><b>Votos:</b> por cada voto guardamos ese identificador, si es a favor o en contra y la fecha. Los votos solo se muestran sumados.</li>
<li><b>Comentarios:</b> guardamos el texto, el nombre público que elijas, la fecha, el sorteo y tu identificador. Los
comentarios son públicos (se ven el nombre público y el texto, nunca el correo). Un programa revisa los comentarios para
ocultar el spam y los que se denuncian.</li>
<li><b>Propuestas de sorteos:</b> guardamos el enlace, la nota, la fecha y tu identificador, para revisarlas.</li>
<li>Los datos se guardan en Google Cloud Firestore (servidores de la Unión Europea).</li></ul>
<h2>En la web</h2>
<ul><li><b>Estadísticas de visitas:</b> usamos Cloudflare Web Analytics, que cuenta las visitas sin cookies y sin guardar
datos que te identifiquen (no guarda tu IP ni te sigue entre webs).</li>
<li>No hay publicidad en la web. Tu navegador guarda en su memoria local tus votos, tu nombre público y tu sesión para no tener que entrar cada vez.</li></ul>
<h2>En la app para Android</h2>
<ul><li><b>Publicidad:</b> la app muestra anuncios de Google AdMob. Al abrirla por primera vez te preguntamos si aceptas
anuncios personalizados; puedes cambiarlo cuando quieras en «Información › Opciones de privacidad». AdMob puede usar el
identificador de publicidad del móvil y datos del dispositivo según lo que elijas.
<a href="https://policies.google.com/technologies/ads?hl=es" rel="noopener">Cómo usa Google los datos de los anuncios</a>.</li>
<li><b>Estadísticas de uso:</b> Google Analytics para Firebase cuenta qué pantallas se usan y qué sorteos se abren, para
mejorar la app. Solo se activa si lo aceptas en el mismo mensaje.</li>
<li><b>Tus listas:</b> los sorteos que guardas o marcas como «Ya participo» se quedan solo en tu móvil. No los enviamos a ningún sitio.</li>
<li>La app descarga cada día la lista de sorteos de esta web.</li></ul>
<h2>Borrar tus datos</h2>
<p>Puedes borrar tu cuenta tú mismo: en la web, pulsa tu nombre arriba a la derecha › «Borrar mi cuenta»; en la app,
«Información › Tu cuenta › Borrar mi cuenta». Se borran la cuenta, tus comentarios y tus propuestas; los votos se quedan
solo como parte de la suma, sin ningún dato tuyo. También puedes escribirnos a shantiappslab@gmail.com desde el correo
de tu cuenta y lo borramos nosotros en menos de 30 días. Los datos de la app se borran al desinstalarla o al borrar sus
datos en los ajustes de Android.</p>
<h2>Los sorteos</h2>
<p>No organizamos ningún sorteo ni recogemos datos para participar: cada sorteo se hace en la web de su organizador, con sus propias bases y su propia política de privacidad.</p>
<p>Última actualización: 4 de diciembre de 2026.</p>
</main>""", pie(cfg)])


def sitemap(cfg, sorteos, hoy, categorias_indexables):
    base = cfg["url_base"]
    urls = [(base, hoy), (base + "sin-compra/", hoy), (base + "proponer/", None)]
    urls += [(base + c + "/", hoy) for c in categorias_indexables]
    urls += [(base + "guia/", None)] + [(f"{base}guia/{g['slug']}/", g["actualizado"]) for g in cfg.get("_guias", [])]
    urls += [(base + slug(s) + "/", s["creado"]) for s in sorteos if s["estado"] == "activo"]
    filas = "".join(f"<url><loc>{e(u)}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>\n" for u, d in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{filas}</urlset>\n'


def datos_app(cfg, sorteos, hoy):
    """sorteos/datos/v1.json: lo que lee la app de Android (formato estable, independiente de sorteos.json).
    Si algún día hay que cambiarlo de forma incompatible, se crea v2.json y se deja v1 para las versiones viejas."""
    base = cfg["url_base"]
    lista = []
    for s in sorted(sorteos, key=lambda s: (s["estado"] != "activo", s["fecha_fin"])):
        f = s["ficha"]
        n = s.get("notario")
        lista.append({
            "id": s["id"], "slug": slug(s), "url_web": base + slug(s) + "/", "titulo": s["titulo"],
            "organizador": f["organizador"], "premio": f["premio"], "fecha_fin": s["fecha_fin"],
            "fecha_inicio": f.get("fecha_inicio"), "estado": s["estado"], "creado": s["creado"],
            "categoria": f["categoria"], "requiere_compra": f["requiere_compra"], "esfuerzo": f["esfuerzo"],
            "ambito": f["ambito"], "edad_minima": f.get("edad_minima"), "ganadores": f.get("numero_ganadores"),
            "valor_eur": f.get("valor_estimado_eur"), "url_participar": f.get("url_participacion") or s["url"],
            "url_bases": f.get("url_bases_legales"), "url_oficial": s["url"],
            "requisitos": [{"tipo": r["tipo"], "texto": r["descripcion"]} for r in f["requisitos"]],
            "notario": (f'Bases de «{n["promocion"]}» depositadas ante el notario {n["notario"]} ({n["colegio"]}), '
                        f'protocolo nº {n["protocolo"]}.') if n else None,
            "enlace_roto": bool(s.get("enlace_roto")),
        })
    guias = [{"titulo": g["h1"], "descripcion": g["descripcion"], "url": f"{base}guia/{g['slug']}/"} for g in cfg.get("_guias", [])]
    return json.dumps({"version": 1, "actualizado": hoy, "sorteos": lista, "guias": guias},
                      ensure_ascii=False, separators=(",", ":"))


def escribir(ruta_rel, contenido):
    ruta = os.path.join(comun.CARPETA, ruta_rel)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(contenido)


def limpiar(slugs_vivos):
    """Borra las páginas de sorteos que ya no están (solo las que generó este script)."""
    fijas = {"sin-compra", "privacidad", "proponer", "bot", "firebase", "guia", "_guias", "datos"}
    for nombre in os.listdir(comun.CARPETA):
        carpeta = os.path.join(comun.CARPETA, nombre)
        indice = os.path.join(carpeta, "index.html")
        if nombre in fijas or nombre in slugs_vivos or not os.path.isfile(indice):
            continue
        with open(indice, encoding="utf-8") as f:
            vieja = GENERADOR in f.read(2000)
        if vieja:
            try:
                shutil.rmtree(carpeta)
                print(f"  borrada la página vieja {nombre}/")
            except OSError as e:
                print(f"  ! no se pudo borrar {nombre}/: {e}")


def main():
    cfg = comun.leer(RUTA_WEB, {})
    pais = cfg.get("pais", "ES")
    sorteos = [s for s in comun.leer(comun.RUTA_SORTEOS, {"sorteos": []})["sorteos"] if s.get("pais", "ES") == pais]
    hoy = comun.hoy()
    # Categorías con algún sorteo (activo o terminado hace poco): tienen página propia
    con_sorteos = {s["ficha"]["categoria"] for s in sorteos}
    activos_cat = {c: sum(1 for s in sorteos if s["estado"] == "activo" and s["ficha"]["categoria"] == c) for c in CATEGORIAS_WEB}
    cfg["_categorias"] = sorted((c for c in CATEGORIAS_WEB if c in con_sorteos), key=lambda c: (-activos_cat[c], c))
    indexables = [c for c in cfg["_categorias"] if activos_cat[c] >= MIN_INDEXAR]
    cfg["_guias"] = leer_guias()

    escribir("index.html", portada(cfg, sorteos, hoy))
    escribir("sin-compra/index.html", portada(cfg, sorteos, hoy, sin_compra=True))
    escribir("privacidad/index.html", privacidad(cfg))
    escribir("proponer/index.html", pagina_proponer(cfg))
    vivos = set(cfg["_categorias"])
    for c in cfg["_categorias"]:
        escribir(f"{c}/index.html", portada(cfg, sorteos, hoy, categoria=c))
    escribir("guia/index.html", indice_guias(cfg))
    for g in cfg["_guias"]:
        escribir(f"guia/{g['slug']}/index.html", pagina_guia(cfg, g, sorteos))
    for s in sorteos:
        vivos.add(slug(s))
        escribir(f"{slug(s)}/index.html", pagina_sorteo(cfg, s, sorteos, hoy))
    escribir("sitemap.xml", sitemap(cfg, sorteos, hoy, indexables))
    escribir("datos/v1.json", datos_app(cfg, sorteos, hoy))
    limpiar(vivos)
    print(f"Web generada: portada, sin compra, {len(cfg['_categorias'])} categorías ({len(indexables)} indexables), "
          f"{len(cfg['_guias'])} guías y {len(sorteos)} páginas de sorteo")


if __name__ == "__main__":
    main()
