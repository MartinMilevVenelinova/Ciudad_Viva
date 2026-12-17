"""Códigos estables para guardar en Firestore y etiquetas para presentar al vecino."""

TIPOS = [
    ("anuncio", "Anuncio"),
    ("incidencia", "Queja / Incidencia"),
    ("noticia", "Noticia"),
]

ESTADOS = [
    ("abierto", "Abierto"),
    ("progreso", "En progreso"),
    ("solucionado", "Solucionado"),
]

# La misma tabla dirige los botones y valida la transición en el servidor.
SIGUIENTE = {"abierto": "progreso", "progreso": "solucionado", "solucionado": "abierto"}

TEMATICAS = [
    {"id": clave, "nombre": nombre, "icono": clave, "color": color}
    for clave, nombre, color in [
        ("obras", "Obras e Infraestructura", "#FFE2CB"),
        ("limpieza", "Limpieza y Medio Ambiente", "#CCF1DD"),
        ("trafico", "Tráfico y Movilidad", "#D1E9FF"),
        ("cultura", "Cultura y Ocio", "#FBD5E6"),
        ("seguridad", "Seguridad y Convivencia", "#E6DCFF"),
        ("avisos", "Avisos y Noticias", "#FFF0BB"),
    ]
]
