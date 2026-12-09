"""Prevención de fraude: teléfonos bloqueados que no pueden hacer pedidos.
La lista se maneja desde el menú "Prevención de fraude" de la app y se guarda en Shopify (almacen.py).
Los números se guardan siempre en el mismo formato (+58XXXXXXXXXX), así se reconocen aunque el cliente
los escriba con 0, sin 0, con +58, con guiones o espacios."""
import datetime

import almacen
import reglas

MAX_BLOQUEADOS = 2000
MENSAJE_POR_DEFECTO = "No pudimos procesar tu pedido. Si crees que es un error, escríbenos por WhatsApp."


def _lista(datos: dict) -> list[dict]:
    return [b for b in (datos or {}).get("telefonos", []) if isinstance(b, dict) and b.get("numero")]


def mensaje() -> str:
    return (almacen.leer_fraude() or {}).get("mensaje") or MENSAJE_POR_DEFECTO


def esta_bloqueado(telefono_e164: str) -> bool:
    return any(b["numero"] == telefono_e164 for b in _lista(almacen.leer_fraude()))


def para_panel() -> dict:
    datos = almacen.leer_fraude(forzar=True) or {}
    lista = _lista(datos)
    return {"telefonos": [{**b, "local": reglas.telefono_local(b["numero"])} for b in lista],
            "mensaje": datos.get("mensaje") or "", "mensaje_por_defecto": MENSAJE_POR_DEFECTO}


def agregar(texto: str, nota: str) -> tuple[dict, list[str], int]:
    """Agrega uno o varios números (separados por líneas, comas o espacios dobles). Devuelve (panel, no válidos, agregados)."""
    import re
    datos = dict(almacen.leer_fraude(forzar=True) or {})
    lista = _lista(datos)
    ya = {b["numero"] for b in lista}
    malos, nuevos = [], 0
    hoy = datetime.date.today().isoformat()
    for parte in [p.strip() for p in re.split(r"[\n,;]+", texto or "") if p.strip()]:
        numero = reglas.normalizar_telefono(parte)
        if not numero:
            malos.append(parte[:30])
        elif numero not in ya:
            lista.append({"numero": numero, "nota": reglas.limpiar(nota, 120), "fecha": hoy})
            ya.add(numero)
            nuevos += 1
    if nuevos:
        datos["telefonos"] = lista[-MAX_BLOQUEADOS:]
        almacen.guardar_fraude(datos)
    return para_panel(), malos, nuevos


def reemplazar(texto: str) -> tuple[dict, list[str]]:
    """La caja del menú es la lista completa: lo que queda escrito queda bloqueado; lo que se borra, se desbloquea."""
    import re
    datos = dict(almacen.leer_fraude(forzar=True) or {})
    anteriores = {b["numero"]: b for b in _lista(datos)}
    hoy = datetime.date.today().isoformat()
    nueva, vistos, malos = [], set(), []
    for parte in [p.strip() for p in re.split(r"[\n,;]+", texto or "") if p.strip()]:
        numero = reglas.normalizar_telefono(parte)
        if not numero:
            malos.append(parte[:30])
        elif numero not in vistos:
            vistos.add(numero)
            nueva.append(anteriores.get(numero) or {"numero": numero, "nota": "", "fecha": hoy})
    datos["telefonos"] = nueva[:MAX_BLOQUEADOS]
    almacen.guardar_fraude(datos)
    return para_panel(), malos


def quitar(numero: str) -> dict:
    datos = dict(almacen.leer_fraude(forzar=True) or {})
    e164 = reglas.normalizar_telefono(numero) or numero
    datos["telefonos"] = [b for b in _lista(datos) if b["numero"] != e164]
    almacen.guardar_fraude(datos)
    return para_panel()


def guardar_mensaje(texto: str) -> dict:
    datos = dict(almacen.leer_fraude(forzar=True) or {})
    datos["mensaje"] = reglas.limpiar(texto, 200)
    almacen.guardar_fraude(datos)
    return para_panel()
