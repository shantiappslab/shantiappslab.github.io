"""Comprueba si un enlace funciona (solo biblioteca estándar). Lo usan mantener.py y comunidad.py.

Muchas webs bloquean a los robots (403, 429, Cloudflare...): eso NO cuenta como roto, solo como «dudoso».
Roto = la página no existe (404, 410) o el dominio no existe / no responde nunca.
"""
import concurrent.futures
import socket
import ssl
import urllib.error
import urllib.request

AGENTE = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/131.0 Safari/537.36 Sorteoteca-comprobador")
TIEMPO = 15


def comprobar(url):
    """Devuelve {"estado": "ok" | "roto" | "dudoso", "detalle": texto corto}."""
    peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "text/html,*/*;q=0.8",
                                                     "Accept-Language": "es-ES,es;q=0.9"})
    try:
        with urllib.request.urlopen(peticion, timeout=TIEMPO) as r:
            return {"estado": "ok", "detalle": str(r.status)}
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return {"estado": "roto", "detalle": f"HTTP {e.code}"}
        return {"estado": "dudoso", "detalle": f"HTTP {e.code}"}
    except urllib.error.URLError as e:
        motivo = e.reason
        if isinstance(motivo, socket.gaierror):
            return {"estado": "roto", "detalle": "el dominio no existe"}
        if isinstance(motivo, (ssl.SSLError, ssl.CertificateError)):
            return {"estado": "dudoso", "detalle": "certificado"}
        if isinstance(motivo, ConnectionRefusedError):
            return {"estado": "roto", "detalle": "conexión rechazada"}
        return {"estado": "dudoso", "detalle": str(motivo)[:60]}
    except (TimeoutError, socket.timeout):
        return {"estado": "dudoso", "detalle": "no responde a tiempo"}
    except Exception as e:  # noqa: BLE001 - un enlace raro no debe parar el mantenimiento
        return {"estado": "dudoso", "detalle": type(e).__name__}


def comprobar_varios(urls, hilos=8):
    """{url: resultado} de varias a la vez."""
    urls = sorted({u for u in urls if u})
    with concurrent.futures.ThreadPoolExecutor(max_workers=hilos) as ex:
        return dict(zip(urls, ex.map(comprobar, urls)))
