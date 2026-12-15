"""Dónde se guardan las ofertas que se crean en el menú de la app.
- En la tienda (Render): dentro de Shopify, como dato propio de la app (no cuesta nada ni necesita base de datos).
- En el computador, sin llaves de Shopify: en el archivo datos_locales/ofertas.json (para probar).
Se guarda una copia en memoria para no preguntarle a Shopify en cada visita."""
import json
import logging
import threading
import time

import config
import reglas
import shopify

log = logging.getLogger("cod")
ARCHIVO_LOCAL = config.CARPETA / "datos_locales" / "ofertas.json"
CLAVE = "ofertas"
SEGUNDOS_MEMORIA = 60

_candado = threading.Lock()
_memoria = {"datos": None, "hora": 0.0}


def _usa_shopify() -> bool:
    return shopify.hay_llaves()


def _iniciales() -> dict:
    return {"version": 1, "productos": json.loads(json.dumps(reglas.OFERTAS_INICIALES))}


def leer(forzar: bool = False) -> dict:
    with _candado:
        if not forzar and _memoria["datos"] is not None and time.time() - _memoria["hora"] < SEGUNDOS_MEMORIA:
            return _memoria["datos"]
    try:
        if _usa_shopify():
            texto = shopify.leer_dato_app(CLAVE)
        else:
            texto = ARCHIVO_LOCAL.read_text(encoding="utf-8") if ARCHIVO_LOCAL.exists() else None
        datos = json.loads(texto) if texto else _iniciales()
    except (shopify.ErrorShopify, ValueError, OSError) as e:
        log.warning("No se pudieron leer las ofertas guardadas (%s); se usan las últimas conocidas", e)
        with _candado:
            return _memoria["datos"] or _iniciales()
    with _candado:
        _memoria.update(datos=datos, hora=time.time())
    return datos


def guardar_producto(producto_id: str, direccion: str, cfg: dict) -> dict:
    """Guarda la configuración de un producto (ya revisada con reglas.normalizar_config_producto)."""
    datos = json.loads(json.dumps(leer(forzar=True)))
    productos = datos.setdefault("productos", {})
    productos.pop(direccion, None)  # si había una configuración antigua por dirección, pasa a usar el número
    productos[str(producto_id)] = cfg
    texto = json.dumps(datos, ensure_ascii=False)
    if _usa_shopify():
        shopify.guardar_dato_app(CLAVE, texto)
    else:
        ARCHIVO_LOCAL.parent.mkdir(exist_ok=True)
        ARCHIVO_LOCAL.write_text(texto, encoding="utf-8")
    with _candado:
        _memoria.update(datos=datos, hora=time.time())
    return datos


# ---------- Integraciones (píxel de Meta, etc.) ----------
# Se guardan igual que las ofertas, en otro dato propio de la app ("integraciones").
# Ojo: aquí puede ir el token de la API de conversiones; nunca se manda al navegador.
CLAVE_INTEGRACIONES = "integraciones"
ARCHIVO_INTEGRACIONES = config.CARPETA / "datos_locales" / "integraciones.json"
_mem_int = {"datos": None, "hora": 0.0}


def leer_integraciones(forzar: bool = False) -> dict:
    with _candado:
        if not forzar and _mem_int["datos"] is not None and time.time() - _mem_int["hora"] < SEGUNDOS_MEMORIA:
            return _mem_int["datos"]
    try:
        if _usa_shopify():
            texto = shopify.leer_dato_app(CLAVE_INTEGRACIONES)
        else:
            texto = ARCHIVO_INTEGRACIONES.read_text(encoding="utf-8") if ARCHIVO_INTEGRACIONES.exists() else None
        datos = json.loads(texto) if texto else {}
    except (shopify.ErrorShopify, ValueError, OSError) as e:
        log.warning("No se pudieron leer las integraciones guardadas (%s)", e)
        with _candado:
            return _mem_int["datos"] or {}
    with _candado:
        _mem_int.update(datos=datos, hora=time.time())
    return datos


def guardar_integraciones(datos: dict) -> None:
    texto = json.dumps(datos, ensure_ascii=False)
    if _usa_shopify():
        shopify.guardar_dato_app(CLAVE_INTEGRACIONES, texto)
    else:
        ARCHIVO_INTEGRACIONES.parent.mkdir(exist_ok=True)
        ARCHIVO_INTEGRACIONES.write_text(texto, encoding="utf-8")
    with _candado:
        _mem_int.update(datos=datos, hora=time.time())


# ---------- Prevención de fraude (teléfonos bloqueados) ----------
CLAVE_FRAUDE = "fraude"
ARCHIVO_FRAUDE = config.CARPETA / "datos_locales" / "fraude.json"
_mem_fraude = {"datos": None, "hora": 0.0}


def leer_fraude(forzar: bool = False) -> dict:
    with _candado:
        if not forzar and _mem_fraude["datos"] is not None and time.time() - _mem_fraude["hora"] < SEGUNDOS_MEMORIA:
            return _mem_fraude["datos"]
    try:
        if _usa_shopify():
            texto = shopify.leer_dato_app(CLAVE_FRAUDE)
        else:
            texto = ARCHIVO_FRAUDE.read_text(encoding="utf-8") if ARCHIVO_FRAUDE.exists() else None
        datos = json.loads(texto) if texto else {}
    except (shopify.ErrorShopify, ValueError, OSError) as e:
        log.warning("No se pudo leer la lista de bloqueados (%s); se usa la última conocida", e)
        with _candado:
            return _mem_fraude["datos"] or {}
    with _candado:
        _mem_fraude.update(datos=datos, hora=time.time())
    return datos


def guardar_fraude(datos: dict) -> None:
    texto = json.dumps(datos, ensure_ascii=False)
    if _usa_shopify():
        shopify.guardar_dato_app(CLAVE_FRAUDE, texto)
    else:
        ARCHIVO_FRAUDE.parent.mkdir(exist_ok=True)
        ARCHIVO_FRAUDE.write_text(texto, encoding="utf-8")
    with _candado:
        _mem_fraude.update(datos=datos, hora=time.time())


# ---------- Diseño del botón ----------
CLAVE_DISENO = "diseno"
ARCHIVO_DISENO = config.CARPETA / "datos_locales" / "diseno.json"
_mem_diseno = {"datos": None, "hora": 0.0}


def leer_diseno(forzar: bool = False) -> dict:
    with _candado:
        if not forzar and _mem_diseno["datos"] is not None and time.time() - _mem_diseno["hora"] < SEGUNDOS_MEMORIA:
            return _mem_diseno["datos"]
    try:
        if _usa_shopify():
            texto = shopify.leer_dato_app(CLAVE_DISENO)
        else:
            texto = ARCHIVO_DISENO.read_text(encoding="utf-8") if ARCHIVO_DISENO.exists() else None
        datos = json.loads(texto) if texto else {}
    except (shopify.ErrorShopify, ValueError, OSError) as e:
        log.warning("No se pudo leer el diseño guardado (%s); se usa el último conocido", e)
        with _candado:
            return _mem_diseno["datos"] or {}
    with _candado:
        _mem_diseno.update(datos=datos, hora=time.time())
    return datos


def guardar_diseno(datos: dict) -> None:
    texto = json.dumps(datos, ensure_ascii=False)
    if _usa_shopify():
        shopify.guardar_dato_app(CLAVE_DISENO, texto)
    else:
        ARCHIVO_DISENO.parent.mkdir(exist_ok=True)
        ARCHIVO_DISENO.write_text(texto, encoding="utf-8")
    with _candado:
        _mem_diseno.update(datos=datos, hora=time.time())
