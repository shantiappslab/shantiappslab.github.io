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
        '<meta name="twitter:card" content="summary">',
        f'<link rel="icon" href="/sorteos/icono.svg?v={vi}" type="image/svg+xml">',
        f'<link rel="stylesheet" href="/sorteos/estilo.css?v={v}">',
    ]
    if jsonld:
        datos = json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
        partes.append(f'<script type="application/ld+json">{datos}</script>')
    partes += [f'<script src="/sorteos/app.js?v={v}" defer></script>', "</head>", "<body>"]
    caja = ('<input id="buscar" type="search" placeholder="Buscar premio, marca…" aria-label="Buscar sorteos">'
            if buscador else "")
    partes.append(f'<header class="cab"><a class="marca" href="/sorteos/"><img src="/sorteos/icono.svg?v={vi}" width="30" '
                  f'height="30" alt="">{e(marca)}</a>{caja}<button type="button" class="cab-cuenta" data-accion="cuenta">'
                  f'<span>Entrar</span></button></header>')
    return "\n".join(partes)


def pie(cfg):
    config = {"proyecto": cfg["firebase"]["proyecto"], "clave": cfg["firebase"]["clave"],
              "version": cfg["firebase"]["version_js"]}
    return f"""<footer class="pie-web">
<p>{e(cfg['marca'])} recoge cada día sorteos de las webs oficiales de las marcas y del registro de sorteos ante notario, y los resume con sus requisitos. No organizamos ningún sorteo: lee siempre las bases legales antes de participar.</p>
<p><a href="/sorteos/">Sorteos activos</a> · <a href="/sorteos/sin-compra/">Sorteos sin compra</a> · <a href="/sorteos/privacidad/">Privacidad</a></p>
</footer>
<dialog class="dlg" id="dlg-cuenta"><div id="cuenta-cos"></div></dialog>
<div class="aviso-flotante" id="toast" role="status" hidden></div>
<script id="cfg" type="application/json">{json.dumps(config)}</script>
</body>
</html>
"""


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
            f' · <a class="fuente" href="{url}">Ver requisitos</a></span>{boton}</div></div></article>')


def datos_js(sorteos):
    """Lo que necesita app.js para filtrar y ordenar sin volver a leer sorteos.json."""
    return [{"id": s["id"], "slug": slug(s), "titulo": s["titulo"], "premio": s["premio"],
             "organizador": s["organizador"], "fecha_fin": s["fecha_fin"], "estado": s["estado"],
             "compra": s["ficha"]["requiere_compra"], "creado": s["creado"]} for s in sorteos]


def portada(cfg, sorteos, hoy, sin_compra=False):
    base = cfg["url_base"]
    activos = sorted([s for s in sorteos if s["estado"] == "activo" and not (sin_compra and s["ficha"]["requiere_compra"])],
                     key=lambda s: (s["fecha_fin"], s["titulo"]))
    finalizados = sorted([s for s in sorteos if s["estado"] == "finalizado" and not (sin_compra and s["ficha"]["requiere_compra"])],
                         key=lambda s: s["fecha_fin"], reverse=True)
    mes = MESES[dt.date.fromisoformat(hoy).month - 1]
    anyo = hoy[:4]
    if sin_compra:
        url = base + "sin-compra/"
        titulo = f"Sorteos sin compra en España ({mes} {anyo}) · {cfg['marca']}"
        h1 = "Sorteos sin compra"
        intro = (f"{len(activos)} sorteos activos en los que no hace falta comprar nada para participar. "
                 "Cada uno con sus requisitos, la fecha en que termina y el enlace a la web oficial.")
    else:
        url = base
        titulo = f"{cfg['marca']}: {cfg['lema']} en España ({mes} {anyo})"
        h1 = "Sorteos activos en España"
        sc = sum(not s["ficha"]["requiere_compra"] for s in activos)
        intro = (f"{len(activos)} sorteos y concursos activos ({sc} sin compra), sacados de las webs oficiales de las marcas. "
                 "Ves de un vistazo qué hay que hacer para participar, cuánto esfuerzo pide y cuándo termina.")
    descripcion = intro[:155].rsplit(" ", 1)[0] + "…" if len(intro) > 158 else intro
    jsonld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": h1, "url": url,
               "description": descripcion, "inLanguage": "es-ES",
               "mainEntity": {"@type": "ItemList", "numberOfItems": len(activos), "itemListElement": [
                   {"@type": "ListItem", "position": i, "url": base + slug(s) + "/", "name": s["titulo"]}
                   for i, s in enumerate(activos, 1)]}}]
    if not sin_compra:
        jsonld.append({"@context": "https://schema.org", "@type": "WebSite", "name": cfg["marca"],
                       "description": f"{cfg['marca']}: {cfg['lema']}", "url": base, "inLanguage": "es-ES"})
    partes = [cabecera(cfg, titulo, descripcion, url, jsonld=jsonld, buscador=True),
              f'<nav class="pestanas" aria-label="Filtrar sorteos">'
              f'<button type="button" data-vista="activos" class="activo">{"Activos" if not sin_compra else "Sin compra"}</button>'
              '<button type="button" data-vista="pronto">Terminan pronto</button>'
              '<button type="button" data-vista="nuevos">Nuevos</button>'
              + ('' if sin_compra else '<a href="/sorteos/sin-compra/">Sin compra</a>') +
              '<button type="button" data-vista="finalizados">Finalizados</button></nav>',
              f'<main class="lista-cont"><h1>{e(h1)}</h1><p class="intro">{e(intro)}</p>',
              '<div id="lista" class="lista">' + ("".join(tarjeta(s) for s in activos)
                                                  or '<p class="vacio">Ahora mismo no hay sorteos en esta lista.</p>') + "</div>"]
    if finalizados:
        partes.append('<section class="acabados"><h2>Terminados hace poco</h2><div class="lista">'
                      + "".join(tarjeta(s) for s in finalizados[:10]) + "</div></section>")
    datos = json.dumps(datos_js(activos + finalizados), ensure_ascii=False).replace("</", "<\\/")
    partes.append(f'</main><script id="datos" type="application/json">{datos}</script>')
    partes.append(pie(cfg))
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
    jsonld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Sorteos", "item": base},
        {"@type": "ListItem", "position": 2, "name": s["titulo"], "item": url}]}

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
              f'<main class="ficha"><p class="miga"><a href="/sorteos/">Sorteos</a> › {e(f["organizador"])}</p>',
              f'<article class="tarjeta grande{" finalizado" if fin else ""}" data-id="{e(s["id"])}">'
              f'<div class="icono" aria-hidden="true">{ICONOS.get(f["categoria"], "🎁")}</div><div>',
              f'<div class="fila1">{widget_votos(s)}<span>{e(f["organizador"])} · {e(f["ambito"])}</span></div>',
              f'<h1>{e(s["titulo"])}</h1><div class="premio">🎁 {e(f["premio"])}</div>{chips(s, completo=True)}{estado}',
              f'<div class="botones">{"".join(botones)}</div></div></article>',
              f'<section><h2>Cómo participar</h2><ol class="pasos">{pasos_html}</ol></section>',
              f'<section><h2>Datos del sorteo</h2><dl class="datos">{datos}</dl></section>', notario,
              '<p class="nota">Resumen hecho a partir de la web oficial del sorteo. Si algo no cuadra, mandan las bases legales del organizador.</p>']
    if otros:
        partes.append('<section><h2>Otros sorteos activos</h2><div class="lista">' + "".join(tarjeta(o) for o in otros) + "</div></section>")
    partes.append("</main>")
    partes.append(pie(cfg))
    return "\n".join(partes)


def privacidad(cfg):
    url = cfg["url_base"] + "privacidad/"
    m = e(cfg["marca"])
    return "\n".join([cabecera(cfg, f"Privacidad · {cfg['marca']}", f"Qué datos guarda {cfg['marca']} y cómo borrarlos.", url, indexar=False),
                      f"""<main class="ficha texto"><h1>Privacidad</h1>
<p>{m} se puede usar sin cuenta. Para votar los sorteos hace falta entrar con una cuenta de Google o con un correo verificado.</p>
<h2>Qué guardamos</h2>
<ul><li>Para la cuenta usamos Firebase Authentication (Google): tu correo y un identificador interno. No vemos tu contraseña.</li>
<li>Por cada voto guardamos ese identificador, si es a favor o en contra y la fecha. Los votos solo se muestran sumados.</li>
<li>No hay publicidad ni cookies de seguimiento. Tu navegador guarda en su memoria local tus votos y tu sesión para no tener que entrar cada vez.</li></ul>
<h2>Borrar tus datos</h2>
<p>Escríbenos a shantiappslab@gmail.com desde el correo de tu cuenta y borraremos la cuenta y sus votos.</p>
<h2>Los sorteos</h2>
<p>No organizamos ningún sorteo ni recogemos datos para participar: cada sorteo se hace en la web de su organizador, con sus propias bases y su propia política de privacidad.</p>
</main>""", pie(cfg)])


def sitemap(cfg, sorteos):
    base = cfg["url_base"]
    urls = [(base, None), (base + "sin-compra/", None)]
    urls += [(base + slug(s) + "/", s["creado"]) for s in sorteos if s["estado"] == "activo"]
    filas = "".join(f"<url><loc>{e(u)}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>\n" for u, d in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{filas}</urlset>\n'


def escribir(ruta_rel, contenido):
    ruta = os.path.join(comun.CARPETA, ruta_rel)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(contenido)


def limpiar(slugs_vivos):
    """Borra las páginas de sorteos que ya no están (solo las que generó este script)."""
    fijas = {"sin-compra", "privacidad", "bot", "firebase"}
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
    escribir("index.html", portada(cfg, sorteos, hoy))
    escribir("sin-compra/index.html", portada(cfg, sorteos, hoy, sin_compra=True))
    escribir("privacidad/index.html", privacidad(cfg))
    vivos = set()
    for s in sorteos:
        vivos.add(slug(s))
        escribir(f"{slug(s)}/index.html", pagina_sorteo(cfg, s, sorteos, hoy))
    escribir("sitemap.xml", sitemap(cfg, sorteos))
    limpiar(vivos)
    print(f"Web generada: portada, sin compra y {len(sorteos)} páginas de sorteo")


if __name__ == "__main__":
    main()
