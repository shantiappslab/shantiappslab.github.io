"""Mantenimiento diario del agregador de sorteos, SIN IA (lo lanza GitHub Actions, gratis).

1. Lee el registro notarial y guarda las promociones nuevas y vigentes en pistas_notario.json.
2. Pasa a "finalizado" los sorteos cuya fecha de fin ya ha pasado, y borra los finalizados hace
   más de DIAS_FINALIZADOS días.
3. Marca como caducadas las pistas vencidas y olvida las URLs de vistos.json muy antiguas.
4. Comprueba los enlaces de los sorteos activos (enlaces.py). Si el de participar da «roto» (404, el dominio no
   existe...) DIAS_ROTO días seguidos, el sorteo se marca con "enlace_roto": true: la web lo avisa y la tarea de IA
   lo revisa (si el sorteo ya no existe, lo da por terminado).

Uso: python3 sorteos/bot/mantener.py [--sin-registro] [--sin-enlaces]
     (la fecha de hoy se puede fijar con la variable SORTEOS_HOY=AAAA-MM-DD para pruebas)
"""
import sys

import comun
import enlaces

DIAS_ROTO = 2


def actualizar_pistas(pistas, hoy):
    from notario import RegistroNoLegible, leer_registro
    try:
        leidas = leer_registro()
    except RegistroNoLegible as e:
        # No paramos el resto del mantenimiento: mañana se vuelve a intentar.
        print(f"! Registro notarial no disponible: {e}")
        return 0
    conocidas = {p["id"] for p in pistas}
    nuevas = 0
    for p in leidas:
        if p["id"] in conocidas or (p["fin"] and p["fin"] < hoy):
            continue
        p.update(estado="nueva", url_oficial=None, detectada=hoy)
        pistas.append(p)
        nuevas += 1
    print(f"Registro notarial: {len(leidas)} entradas leídas, {nuevas} pistas nuevas")
    return nuevas


def caducar(datos, pistas, vistos, hoy):
    finalizados = borrados = 0
    limite_borrado = comun.sumar_dias(hoy, -comun.DIAS_FINALIZADOS)
    conservar = []
    for s in datos["sorteos"]:
        if s["estado"] == "activo" and s["fecha_fin"] < hoy:
            s["estado"] = "finalizado"
            finalizados += 1
        if s["estado"] == "finalizado" and s["fecha_fin"] < limite_borrado:
            borrados += 1
            continue
        conservar.append(s)
    datos["sorteos"] = conservar

    for p in pistas:
        if p["estado"] != "caducada" and p["fin"] and p["fin"] < hoy:
            p["estado"] = "caducada"
    # Las pistas caducadas hace tiempo ya no sirven para nada.
    pistas[:] = [p for p in pistas if not (p["estado"] == "caducada" and p["fin"] < limite_borrado)]

    limite_vistos = comun.sumar_dias(hoy, -comun.DIAS_VISTOS)
    for url in [u for u, v in vistos.items() if v["fecha"] < limite_vistos]:
        del vistos[url]
    print(f"Sorteos finalizados hoy: {finalizados}; borrados por antiguos: {borrados}")


def comprobar_enlaces(datos, hoy):
    activos = [s for s in datos["sorteos"] if s["estado"] == "activo"]
    destino = {s["id"]: s["ficha"].get("url_participacion") or s["url"] for s in activos}
    resultados = enlaces.comprobar_varios(destino.values())
    rotos = 0
    for s in activos:
        r = resultados.get(destino[s["id"]], {"estado": "dudoso", "detalle": ""})
        antes = s.get("enlace") or {}
        fallos = (antes.get("fallos", 0) + 1) if r["estado"] == "roto" else 0
        s["enlace"] = {"comprobado": hoy, "estado": r["estado"], "detalle": r["detalle"], "fallos": fallos}
        if fallos >= DIAS_ROTO:
            s["enlace_roto"] = True
            rotos += 1
        elif r["estado"] == "ok":
            s.pop("enlace_roto", None)
        rotos_txt = f" ({r['detalle']})" if r["estado"] != "ok" else ""
        print(f"  enlace {r['estado']}{rotos_txt}: {s['titulo'][:60]}")
    print(f"Enlaces comprobados: {len(activos)}; marcados como rotos: {rotos}")


def main():
    hoy = comun.hoy()
    datos = comun.leer(comun.RUTA_SORTEOS, {"sorteos": []})
    pistas = comun.leer(comun.RUTA_PISTAS, [])
    vistos = comun.leer(comun.RUTA_VISTOS, {})

    if "--sin-registro" not in sys.argv and comun.fuentes().get("registro_notarial", True):
        actualizar_pistas(pistas, hoy)
    caducar(datos, pistas, vistos, hoy)
    if "--sin-enlaces" not in sys.argv:
        comprobar_enlaces(datos, hoy)

    datos["actualizado"] = comun.ahora()
    comun.escribir(comun.RUTA_SORTEOS, datos)
    comun.escribir(comun.RUTA_PISTAS, pistas)
    comun.escribir(comun.RUTA_VISTOS, vistos)
    activos = sum(s["estado"] == "activo" for s in datos["sorteos"])
    pendientes = sum(p["estado"] == "nueva" for p in pistas)
    print(f"Publicados: {activos} activos de {len(datos['sorteos'])}; pistas pendientes de buscar: {pendientes}")


if __name__ == "__main__":
    main()
