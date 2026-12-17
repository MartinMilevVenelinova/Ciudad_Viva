# Ciudad Viva

Tablón ciudadano multimedia para el caso práctico 2 de la UF2406. Django 5.2 sirve las páginas HTML y valida las peticiones. El servidor usa Firebase Admin para guardar hilos y respuestas en Cloud Firestore.

**Adjuntos en el despliegue gratuito.** La configuración de Render usa Firestore también para los archivos mientras el proyecto permanezca en Spark. Se pueden publicar y reproducir adjuntos de hasta 15 MB por archivo. Para evaluar el requisito específico de Firebase Storage hay que activar el servicio, publicar sus reglas y definir `FIREBASE_STORAGE_BUCKET`. El código de subida a Storage tiene prioridad cuando se configura el bucket.

![Ilustración del barrio](static/img/barrio.png)

## Probar la aplicación

**En Windows, abre `Abrir_Ciudad_Viva.bat` con doble clic.** Se abre la demo en [127.0.0.1:8026](http://127.0.0.1:8026/). Mantén abierta la consola mientras la utilizas. Si es la primera vez en otro equipo, el acceso crea un entorno virtual y descarga las dependencias de la demo. Se recomienda Python 3.11 o 3.12.

El acceso de Windows siempre abre la demo. Esta guarda los hilos y adjuntos en `.demo/` y carga seis ejemplos ficticios solo si el tablón está vacío. El pie de la página identifica el modo local. El despliegue de Render exige que esté desactivado. No se transfieren los ejemplos a Firebase.

<details>
<summary>Arranque manual para desarrollo</summary>

En PowerShell, desde la raíz de la aplicación, con Python 3.11 instalado, ejecuta las líneas en orden. Si ya existe el entorno puedes omitir la primera.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-demo.txt
.\.venv\Scripts\python.exe manage.py demo
```

En Linux o macOS el intérprete del entorno se encuentra en `.venv/bin/python`. El comando `python manage.py runserver` inicia la aplicación sin cargar ejemplos y respeta el modo de `.env`.

</details>

## Qué se puede comprobar

| Requisito | Comportamiento observable | Archivos principales |
| --- | --- | --- |
| RF-01 | Elige entre seis temáticas y tres tipos. La primera consulta crea las temáticas ausentes en Firestore. | `tablon/dominio.py`, `tablon/repositorio.py` |
| RF-02 | Publica o responde con varios adjuntos. Cada archivo se valida de forma independiente, hasta 15 MB inclusive. | `tablon/forms.py`, `tablon/archivos.py` |
| RF-03 | Arrastra archivos, revisa las vistas previas y quita los que quieras. En el detalle puedes ampliar fotos, reproducir vídeo y audio o descargar documentos. | `static/tablon.js`, `templates/partes/adjuntos.html` |
| RF-04 | Cada hilo pasa de Abierto a En progreso y después a Solucionado. El cierre exige resumen. Al reabrir se conserva la solución anterior en la conversación. | `tablon/views.py`, `tablon/repositorio.py` |
| RF-05 | Pulsa un contador para elegir el estado. Combínalo con el texto, el tipo y la temática. El buscador admite palabras sin tildes. | `templates/inicio.html`, `static/tablon.js`, `tablon/views.py` |

Los contadores respetan los filtros de texto, tipo y temática. Al pulsar un estado siguen mostrando cuántos hilos hay en los demás. El navegador consulta los cambios cada cinco segundos mientras la pestaña está visible y también recibe avisos de otras pestañas del mismo navegador. Las escrituras invalidan la caché del proceso. Un cambio hecho directamente en la consola de Firestore puede tardar hasta 30 segundos adicionales en verse.

Las portadas sin foto usan una ilustración de la temática. Las fotos reales se muestran con prioridad. El formato de vídeo o audio debe tener un códec compatible con el navegador. También se ofrece el enlace al archivo. Los marcadores se conservan en una cookie firmada de ese navegador.

## Persistencia y seguridad

- `tematicas/{tematicaId}` contiene nombre, icono y color. Cada documento de `hilos/{hiloId}` copia estos datos y conserva el identificador de la temática.
- `hilos/{hiloId}/respuestas/{respuestaId}` contiene las respuestas y los eventos de estado. Una transacción comprueba la transición y escribe el evento junto al cambio del hilo. Solo los mensajes de personas incrementan `total_respuestas`.
- `hilos/{hiloId}/{uuid}_{nombreArchivo}` identifica cada objeto en Storage. Se conservan el nombre original, el tamaño, el tipo, la URL de descarga y la ruta. Si falla el guardado, se intenta retirar los objetos recién subidos.
- En Spark, `tablon/spark.py` guarda cada archivo en `hilos/{hiloId}/adjuntos/{nombreSeguro}` y sus bytes en la subcolección `bloques`. Cada bloque ocupa como máximo 768 KiB. Las descargas de vídeo y audio admiten peticiones parciales HTTP. Los archivos consumen espacio y operaciones de Firestore. Esta opción se ha previsto para una práctica con pocos usuarios.
- Los permisos de cliente se definen en `firebase/firestore.rules` y `firebase/storage.rules`. Firestore rechaza el acceso directo. Storage restringe las altas directas al rol de moderador y comprueba ruta, tamaño, extensión y tipo MIME. El SDK de administración usa IAM y omite las reglas de cliente. Por eso Django valida cada fichero y comprueba una firma básica del formato.
- La aplicación es un tablón público sin cuentas. El nombre del autor lo escribe cada participante. Quien tenga el enlace con token puede descargar el adjunto. Usa únicamente información apta para publicar. Para abrirlo a una comunidad real convendría añadir moderación y controles contra abusos.
- `.env`, `claves/`, credenciales JSON, medios, pruebas locales y entornos virtuales quedan fuera de Git. `firebase.json` solo apunta a los dos ficheros de reglas.

## Pruebas

Con el entorno virtual activo, ejecuta en la raíz del proyecto lo siguiente.

```console
python manage.py test
```

La suite usa carpetas temporales para los flujos locales y dobles de prueba para las llamadas al SDK. Es independiente de la cuenta del alumno. Incluye las 16 extensiones, el límite de tamaño, fallos parciales, filtros, estados, respuestas simultáneas, protección CSRF, escape de HTML y descargas. La prueba contra un proyecto remoto y la publicación de sus reglas requieren credenciales reales.

## Conexión y entrega

Consulta [Firebase y Render](DESPLIEGUE.md) para conectar la nube y obtener los dos enlaces del examen. El repositorio de este proyecto es independiente de rescEU-Kit. El ZIP de fuentes no contiene credenciales ni el entorno virtual.
