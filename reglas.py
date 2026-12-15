"""Reglas de negocio del formulario. Todo lo que decide precios, validaciones y cómo se arma el pedido vive aquí."""
import csv
import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

# ---- Oficinas TEALCA (catálogo oficial de DroPanas) ----
# Archivo único: oficinas_tealca.csv (exportado de DroPanas GET /oficinas?carrier=tealca).
# Para actualizarlo, se reemplaza ese archivo por uno nuevo con las MISMAS columnas (ver LEEME.md).
# Estados, ciudades y oficinas del formulario salen de aquí, y las oficinas se buscan SIEMPRE por su número.
ARCHIVO_OFICINAS = Path(__file__).parent / "oficinas_tealca.csv"


def _norm(texto: str) -> str:
    return unicodedata.normalize("NFD", texto or "").encode("ascii", "ignore").decode().lower().strip()


def cargar_oficinas(ruta: Path = ARCHIVO_OFICINAS) -> list[dict]:
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        filas = [r for r in csv.DictReader(f) if (r.get("Oficina DroPanas ID") or "").strip()]
    oficinas = []
    for r in filas:
        oficinas.append({
            "id": int(r["Oficina DroPanas ID"]),
            "estado": r["Estado"].strip(), "estado_id": int(r["Estado DroPanas ID"]),
            "ciudad": r["Ciudad"].strip(), "ciudad_id": int(r["Ciudad DroPanas ID"]),
            "nombre_dropanas": r["Nombre en DroPanas"].strip(),
            "nombre": r["Nombre para el cliente"].strip(),
            "codigo": r["Código Tealca"].strip(),
            "direccion": r["Dirección"].strip(),
            "horario": r["Horario"].strip(),
        })
    return oficinas


OFICINAS = cargar_oficinas()
OFICINA_POR_ID = {o["id"]: o for o in OFICINAS}
ESTADO_ID = {o["estado"]: o["estado_id"] for o in OFICINAS}
CIUDAD_ID = {(o["estado"], o["ciudad"]): o["ciudad_id"] for o in OFICINAS}
ESTADOS = sorted(ESTADO_ID, key=_norm)
CIUDADES = {e: sorted({o["ciudad"] for o in OFICINAS if o["estado"] == e}, key=_norm) for e in ESTADOS}

# Código de cada estado en Shopify (ISO 3166-2:VE). Releasit lo usa así: "LECHERÍA - B" = Anzoátegui.
CODIGO_ESTADO = {
    "Distrito Capital": "A", "Anzoátegui": "B", "Apure": "C", "Aragua": "D", "Barinas": "E", "Bolívar": "F",
    "Carabobo": "G", "Cojedes": "H", "Falcón": "I", "Guárico": "J", "Lara": "K", "Mérida": "L", "Miranda": "M",
    "Monagas": "N", "Nueva Esparta": "O", "Portuguesa": "P", "Sucre": "R", "Táchira": "S", "Trujillo": "T",
    "Yaracuy": "U", "Zulia": "V", "La Guaira": "X", "Delta Amacuro": "Y", "Amazonas": "Z",
}

# Ocultar el botón de compra normal del tema ("Add to cart", cantidad y "Comprar ya") cuando nuestro botón cargó bien.
OCULTAR_CARRITO_TEMA = True

# Botón fijo abajo: cuando el cliente baja y el botón (debajo del precio) sale de la pantalla, aparece una barra
# fija en la parte de abajo con el mismo botón. Se esconde si el botón original está a la vista o el formulario abierto.
BOTON_FIJO = True

# ---- Diseño del botón (menú "Diseño") ----
# Colores del botón (bajo el precio, barra fija y "Confirmar pedido"), fondo de la barra fija y tipografía.
DISENO_POR_DEFECTO = {"color_boton": "#0d7a50", "color_texto": "#ffffff", "fondo_barra": "#ffffff", "fuente": "tema"}
# "tema" = la letra de la tienda. Las demás se cargan de Google Fonts.
FUENTES = ("tema", "Poppins", "Montserrat", "Roboto", "Open Sans", "Lato", "Nunito", "Inter", "Oswald", "Raleway")


def normalizar_diseno(d: dict) -> tuple[dict, list[str]]:
    d = d if isinstance(d, dict) else {}
    limpio, errores = dict(DISENO_POR_DEFECTO), []
    nombres = {"color_boton": "Color del botón", "color_texto": "Color del texto del botón", "fondo_barra": "Fondo de la barra fija"}
    for clave, nombre in nombres.items():
        valor = str(d.get(clave) or "").strip()
        if not valor:
            continue
        if clave == "fondo_barra" and valor == "transparente":  # barra fija sin fondo: solo flota el botón
            limpio[clave] = valor
        elif re.fullmatch(r"#[0-9a-fA-F]{6}", valor):
            limpio[clave] = valor.lower()
        else:
            errores.append(f"{nombre}: debe ser un color como #0d7a50")
    fuente = d.get("fuente") or "tema"
    if fuente in FUENTES:
        limpio["fuente"] = fuente
    else:
        errores.append("Tipografía no disponible")
    return limpio, errores


def diseno_de_producto(guardado: dict, producto_id: str = "", direccion: str = "") -> dict:
    """Diseño de un producto: el suyo propio si lo tiene; si no, el general.
    Guardado: {"general": {...}, "productos": {"<número de producto>": {...}}} (el formato viejo, plano, cuenta como general)."""
    guardado = guardado if isinstance(guardado, dict) else {}
    general = guardado.get("general") if "general" in guardado or "productos" in guardado else guardado
    propios = guardado.get("productos") or {}
    propio = propios.get(str(producto_id)) or propios.get(direccion or "")
    return normalizar_diseno(propio or general or {})[0]

# Forma de pago que muestra Shopify en el pedido (igual que Releasit).
PASARELA_COD = "Cash on Delivery (COD)"

# Entrega a domicilio (en vez de retiro en oficina TEALCA): estado -> lista de ciudades, o "*" = todo el estado.
ENTREGA_DOMICILIO = {"Distrito Capital": ["Caracas"], "Miranda": "*"}


def es_domicilio(estado: str, ciudad: str) -> bool:
    regla = ENTREGA_DOMICILIO.get(estado, [])
    return regla == "*" or ciudad in regla


def normalizar_cedula(texto: str) -> str | None:
    """Convierte 'v20.216.018', 'E-1234567', '20216018' (se asume V) en 'V-20216018'.
    Tipos que acepta DroPanas: V, E, P, J; número de 7 a 9 dígitos. None si no cumple."""
    t = re.sub(r"[\s.\-]", "", (texto or "").upper())
    letra = "V"
    if t[:1] in TIPOS_CEDULA:
        letra, t = t[0], t[1:]
    if re.fullmatch(r"\d{7,9}", t):
        return f"{letra}-{t}"
    return None


TIPOS_CEDULA = ("V", "E", "P", "J")


# Teléfonos venezolanos (regla DroPanas): móviles 04xx o fijos 02xx, 11 dígitos con el 0.
# Móviles: Movilnet (416, 426), Movistar (414, 424), Digitel (412, 422).
PREFIJOS_CELULAR = ("412", "414", "416", "422", "424", "426")

# Largos máximos que acepta DroPanas.
MAX_NOMBRE = 50
MAX_DIRECCION = 250
MAX_REFERENCIA = 300

# ---- Ofertas por cantidad (bundles y descuentos) ----
# Se crean y editan en el menú "Ofertas" de la app dentro de Shopify, y se guardan en Shopify (ver almacen.py).
# Esto de aquí es solo la configuración inicial, por si todavía no se ha guardado nada desde el menú.
OFERTAS_INICIALES: dict[str, dict] = {
    "ao-black-maca-potencia-brutal": {"activo": True, "ofertas": [
        {"cantidad": 1, "tipo": "precio", "valor": 37500},
        {"cantidad": 2, "tipo": "precio", "valor": 57500, "etiqueta": "Más vendido", "preseleccionada": True},
        {"cantidad": 3, "tipo": "precio", "valor": 65500, "etiqueta": "Mejor precio"},
    ]},
}

TIPOS_OFERTA = ("normal", "precio", "porcentaje")   # precio normal · precio fijo total · % de descuento
COLORES_ETIQUETA = ("negro", "verde", "rojo", "dorado", "morado", "azul")
MAX_OFERTAS = 6
MAX_CANTIDAD = 20

# WhatsApp que abre el botón final (el mismo desde donde Pancake escribe). Solo dígitos, con código de país.
WHATSAPP_CONFIRMACION = "584246875154"  # número de Pancake (0424-687.51.54), cambiado el 17-nov

ETIQUETAS_PEDIDO = ["COD", "Formulario Rebajitas"]
ORIGEN = "Formulario Rebajitas COD"


def _clave(texto: str) -> str:
    return unicodedata.normalize("NFD", texto or "").encode("ascii", "ignore").decode().upper().strip()


def _dinero(valor) -> Decimal:
    return Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalizar_config_producto(cfg: dict) -> tuple[dict, list[str]]:
    """Revisa la configuración de ofertas de un producto que viene del menú. Devuelve (config limpia, errores)."""
    errores = []
    ofertas_in = cfg.get("ofertas") if isinstance(cfg, dict) else None
    if not isinstance(ofertas_in, list):
        return {"activo": False, "ofertas": []}, ["Formato de ofertas no válido"]
    if len(ofertas_in) > MAX_OFERTAS:
        errores.append(f"Máximo {MAX_OFERTAS} ofertas por producto")
    limpias, cantidades = [], set()
    for n, o in enumerate(ofertas_in[:MAX_OFERTAS], start=1):
        o = o if isinstance(o, dict) else {}
        try:
            cantidad = int(o.get("cantidad", 0))
        except (TypeError, ValueError):
            cantidad = 0
        tipo = o.get("tipo") if o.get("tipo") in TIPOS_OFERTA else "normal"
        try:
            valor = float(o.get("valor") or 0)
        except (TypeError, ValueError):
            valor = -1
        if not 1 <= cantidad <= MAX_CANTIDAD:
            errores.append(f"Oferta {n}: la cantidad debe estar entre 1 y {MAX_CANTIDAD}")
        elif cantidad in cantidades:
            errores.append(f"Oferta {n}: ya hay otra oferta de {cantidad} unidades")
        cantidades.add(cantidad)
        if tipo == "precio" and valor <= 0:
            errores.append(f"Oferta {n}: escribe el precio total")
        if tipo == "porcentaje" and not 0 < valor < 100:
            errores.append(f"Oferta {n}: el descuento debe estar entre 1% y 99%")
        imagen = limpiar(o.get("imagen"), 500)
        if imagen and not imagen.startswith("https://"):
            errores.append(f"Oferta {n}: la imagen debe ser un enlace que empiece por https://")
            imagen = ""
        limpias.append({
            "cantidad": cantidad, "tipo": tipo, "valor": valor if tipo != "normal" else 0,
            "titulo": limpiar(o.get("titulo"), 60), "subtitulo": limpiar(o.get("subtitulo"), 80),
            "etiqueta": limpiar(o.get("etiqueta"), 30),
            "color": o.get("color") if o.get("color") in COLORES_ETIQUETA else "negro",
            "imagen": imagen, "preseleccionada": bool(o.get("preseleccionada")),
        })
    if sum(o["preseleccionada"] for o in limpias) > 1:
        primero = next(i for i, o in enumerate(limpias) if o["preseleccionada"])
        for i, o in enumerate(limpias):
            o["preseleccionada"] = i == primero
    limpias.sort(key=lambda o: o["cantidad"])
    return {"activo": bool(cfg.get("activo", True)) and bool(limpias), "ofertas": limpias}, errores


def calcular_ofertas(cfg: dict | None, precio_lista: Decimal) -> list[dict]:
    """Ofertas con precios calculados SIEMPRE en el servidor.
    precio_lista = precio de 1 unidad en Shopify; 'antes' = lista × cantidad (el precio tachado)."""
    lista = _dinero(precio_lista)
    if not cfg or not cfg.get("activo") or not cfg.get("ofertas"):
        return [{"cantidad": 1, "precio": lista, "lista": lista, "antes": lista, "etiqueta": None, "color": "negro",
                 "titulo": "", "subtitulo": "", "imagen": "", "preseleccionada": True}]
    resultado = []
    for o in sorted(cfg["ofertas"], key=lambda x: int(x.get("cantidad", 1))):
        cantidad = int(o.get("cantidad", 1))
        antes = lista * cantidad
        tipo, valor = o.get("tipo", "normal"), Decimal(str(o.get("valor") or 0))
        if tipo == "precio" and valor > 0:
            precio = _dinero(valor)
        elif tipo == "porcentaje" and 0 < valor < 100:
            precio = _dinero(antes * (Decimal(100) - valor) / Decimal(100))
        else:
            precio = antes
        resultado.append({"cantidad": cantidad, "precio": precio, "lista": lista, "antes": max(antes, precio),
                          "etiqueta": o.get("etiqueta") or None, "color": o.get("color", "negro"),
                          "titulo": o.get("titulo", ""), "subtitulo": o.get("subtitulo", ""),
                          "imagen": o.get("imagen", ""), "preseleccionada": bool(o.get("preseleccionada"))})
    if not any(o["preseleccionada"] for o in resultado):
        resultado[0]["preseleccionada"] = True
    return resultado


def config_de_producto(todas: dict, producto_id: str, direccion: str = "") -> dict | None:
    """Busca la configuración de un producto por su número en Shopify o, si es antigua, por su dirección (handle)."""
    productos = (todas or {}).get("productos", {})
    return productos.get(str(producto_id)) or productos.get(direccion or "")


def normalizar_telefono(texto: str) -> str | None:
    """Convierte '4141234567', '04141234567', '+58 414-1234567' en '+584141234567'.
    Acepta móviles (412, 414, 416, 422, 424, 426) y fijos (2xx). None si no es un número venezolano."""
    digitos = re.sub(r"\D", "", texto or "")
    if digitos.startswith("58") and len(digitos) == 12:
        digitos = digitos[2:]
    if digitos.startswith("0") and len(digitos) == 11:
        digitos = digitos[1:]
    if len(digitos) == 10 and (digitos[:3] in PREFIJOS_CELULAR or digitos[0] == "2"):
        return "+58" + digitos
    return None


def telefono_local(e164: str) -> str:
    """'+584141234567' → '04141234567' (11 dígitos, como lo pide DroPanas)."""
    return "0" + e164.removeprefix("+58")


def limpiar(texto, largo=80) -> str:
    return re.sub(r"\s+", " ", str(texto or "")).strip()[:largo]


def validar_datos(datos: dict) -> tuple[dict, dict]:
    """Revisa lo que escribió el cliente. Devuelve (datos limpios, errores por campo).
    Retiro en oficina: la oficina se busca por su número (Oficina DroPanas ID) y de ella salen estado y ciudad.
    Domicilio: estado y ciudad deben estar en el catálogo (para tener sus IDs de DroPanas)."""
    limpio = {
        "nombre": limpiar(datos.get("nombre"), MAX_NOMBRE),
        "apellido": limpiar(datos.get("apellido"), MAX_NOMBRE),
        "telefono": normalizar_telefono(datos.get("telefono", "")),
        "estado": limpiar(datos.get("estado"), 40),
        "ciudad": limpiar(datos.get("ciudad"), 60),
        "cedula": normalizar_cedula(datos.get("cedula", "")),
        "direccion": limpiar(datos.get("direccion"), 1000),
        "referencia": limpiar(datos.get("referencia"), 1000),
        "oficina": None,
    }
    errores = {}
    if not limpio["nombre"]:
        errores["nombre"] = "Escribe tu nombre"
    if not limpio["apellido"]:
        errores["apellido"] = "Escribe tu apellido"
    if not limpio["telefono"]:
        errores["telefono"] = "Revisa el número: debe ser venezolano, ej. 0414 123 4567"
    if not limpio["cedula"]:
        errores["cedula"] = "Revisa la cédula: de 7 a 9 números, ej. 20216018"

    limpio["domicilio"] = es_domicilio(limpio["estado"], limpio["ciudad"])
    if limpio["domicilio"]:
        if (limpio["estado"], limpio["ciudad"]) not in CIUDAD_ID:
            errores["ciudad"] = "Selecciona tu ciudad"
        if not limpio["direccion"]:
            errores["direccion"] = "Escribe la dirección de entrega"
        elif len(limpio["direccion"]) > MAX_DIRECCION:
            errores["direccion"] = f"La dirección es muy larga (máximo {MAX_DIRECCION} letras)"
        if len(limpio["referencia"]) > MAX_REFERENCIA:
            errores["referencia"] = f"El punto de referencia es muy largo (máximo {MAX_REFERENCIA} letras)"
    else:
        limpio["direccion"] = limpio["referencia"] = ""
        try:
            oficina = OFICINA_POR_ID.get(int(str(datos.get("oficina_id", "")).strip()))
        except ValueError:
            oficina = None
        if not oficina:
            errores["oficina"] = "Elige la oficina donde vas a retirar"
            if limpio["estado"] not in ESTADO_ID:
                errores["estado"] = "Selecciona tu estado"
            elif (limpio["estado"], limpio["ciudad"]) not in CIUDAD_ID:
                errores["ciudad"] = "Selecciona tu ciudad"
        else:
            limpio["oficina"] = oficina
            limpio["estado"], limpio["ciudad"] = oficina["estado"], oficina["ciudad"]
    if limpio["estado"] in ESTADO_ID and (limpio["estado"], limpio["ciudad"]) in CIUDAD_ID:
        limpio["estado_id"] = ESTADO_ID[limpio["estado"]]
        limpio["ciudad_id"] = CIUDAD_ID[(limpio["estado"], limpio["ciudad"])]
    return limpio, errores


UTM_CAMPOS = [("utm_term", "UTM term"), ("utm_content", "UTM content"), ("utm_campaign", "UTM campaign"),
              ("utm_medium", "UTM medium"), ("utm_source", "UTM source")]


def direccion_cliente(datos: dict) -> str:
    """Dirección del cliente para DroPanas (máx. 250): en domicilio la que escribió; en retiro, la de la oficina Tealca."""
    return (datos["direccion"] if datos["domicilio"] else datos["oficina"]["direccion"])[:MAX_DIRECCION]


def nota_dropanas(datos: dict) -> str:
    """Primera línea de la NOTA del pedido, acordada con el puente POS Cake → DroPanas (no cambiar sin avisar):
    DROPANAS transportadora=tealca oficina=701 estado=23 ciudad=487 cedula=V-20216018
    Claves fijas, en ese orden, separadas por un espacio; los valores nunca llevan espacios; si falta un dato: FALTA."""
    def numero(valor):
        texto = str(valor if valor is not None else "")
        return texto if texto.isdigit() else "FALTA"
    of = datos.get("oficina") or {}
    cedula = re.sub(r"\s", "", datos.get("cedula") or "")
    return " ".join([
        "DROPANAS",
        "transportadora=" + ("domicilio" if datos.get("domicilio") else "tealca"),
        "oficina=" + numero(of.get("id")),
        "estado=" + numero(datos.get("estado_id")),
        "ciudad=" + numero(datos.get("ciudad_id")),
        "cedula=" + (cedula if re.fullmatch(r"[VEPJ]-\d{7,9}", cedula) else "FALTA"),
    ])


def armar_pedido(datos: dict, variante_id: str, oferta: dict, moneda: str, ip: str, utm: dict | None = None) -> dict:
    """Arma el pedido tal como se envía a Shopify (orderCreate).
    En "Información adicional" van los datos exactos que necesita el puente Pancake → DroPanas
    (Oficina/Estado/Ciudad DroPanas ID, teléfono de 11 dígitos, cédula V-…), además de los de Releasit.
    Pago pendiente por "Cash on Delivery (COD)" y envío "Gratis"."""
    dinero = lambda valor: {"shopMoney": {"amount": f"{valor:.2f}", "currencyCode": moneda}}
    of = datos["oficina"]
    direccion = {
        "firstName": datos["nombre"],
        "lastName": datos["apellido"],
        "address1": direccion_cliente(datos),
        "address2": f"C.I. {datos['cedula']}",
        "city": datos["ciudad"],
        "provinceCode": CODIGO_ESTADO[datos["estado"]],
        "countryCode": "VE",
        "phone": datos["telefono"],
    }
    utm = utm or {}
    atributos = [{"key": nombre, "value": limpiar(utm.get(campo), 150)} for campo, nombre in UTM_CAMPOS if limpiar(utm.get(campo))]
    atributos += [
        {"key": "Country code", "value": "VE"},
        {"key": "Nombre", "value": datos["nombre"]},
        {"key": "Apellido", "value": datos["apellido"]},
        {"key": "Teléfono", "value": telefono_local(datos["telefono"])},
        {"key": "Cédula", "value": datos["cedula"]},
        {"key": "Estado", "value": datos["estado"].upper()},
        {"key": "Ciudad", "value": datos["ciudad"]},
        {"key": "Tipo de entrega", "value": "Entrega a domicilio" if datos["domicilio"] else "Retiro en oficina TEALCA"},
    ]
    # "Dirección" = dirección del cliente para DroPanas: la que escribió (domicilio) o la de la oficina donde retira.
    atributos += [{"key": "Dirección", "value": direccion_cliente(datos)}]
    if datos["domicilio"]:
        if datos["referencia"]:
            atributos += [{"key": "Punto de referencia", "value": datos["referencia"]}]
    else:
        atributos += [{"key": "Oficina de TEALCA", "value": of["nombre"]},
                      {"key": "Oficina DroPanas ID", "value": str(of["id"])}]
    atributos += [
        {"key": "Estado DroPanas ID", "value": str(datos["estado_id"])},
        {"key": "Ciudad DroPanas ID", "value": str(datos["ciudad_id"])},
        {"key": "IP address", "value": ip or "desconocida"},
    ]
    pedido = {
        "currency": moneda,
        "financialStatus": "PENDING",
        "phone": datos["telefono"],
        "lineItems": [{
            "variantId": f"gid://shopify/ProductVariant/{variante_id}",
            "quantity": oferta["cantidad"],
            "requiresShipping": True,  # sin esto Shopify marca "No se requiere envío" (pedido #3805)
            "priceSet": dinero(oferta["lista"]),
        }],
        "shippingAddress": direccion,
        "billingAddress": direccion,
        "shippingLines": [{"title": "Entrega a domicilio" if datos["domicilio"] else "Gratis", "priceSet": dinero(0)}],
        "transactions": [{"kind": "SALE", "status": "PENDING", "gateway": PASARELA_COD, "amountSet": dinero(oferta["precio"])}],
        "note": nota_dropanas(datos),  # primera línea de la nota: datos para el puente POS Cake → DroPanas
        "tags": ETIQUETAS_PEDIDO + (["DOMICILIO"] if datos["domicilio"] else ["TEALCA"]),
        "customAttributes": atributos,
    }
    descuento = oferta["antes"] - oferta["precio"]
    if descuento > 0:
        pedido["discountCode"] = {"itemFixedDiscountCode": {
            "code": f"OFERTA {oferta['cantidad']} UNIDADES", "amountSet": dinero(descuento)}}
    return pedido
