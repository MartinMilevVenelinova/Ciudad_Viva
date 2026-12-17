# Firebase y Render

Este proyecto se puede probar en el equipo antes de abrir cuentas. Para la entrega se necesitan un repositorio remoto y una web con Firebase operativo. El modo demo sirve para trabajar en local.

## Costes que conviene conocer

[Render Free](https://render.com/docs/free) ofrece alojamiento sin coste dentro de sus límites. Se suspende tras 15 minutos de inactividad y puede tardar alrededor de un minuto en arrancar. El sistema de archivos local es efímero. Por eso los datos de la web publicada se guardan en Firebase.

[Firebase Storage exige el plan Blaze](https://firebase.google.com/docs/storage/faqs-storage-changes-announced-sept-2024). Para activarlo hay que vincular facturación. Hay cuotas gratuitas según la región y el consumo, con posibles cargos al superarlas. Las alertas de presupuesto avisan del gasto y no lo bloquean. Si el curso no permite vincular facturación, consulta con el docente si dispone de un proyecto para las prácticas antes de activar Storage.

## Preparar el proyecto de Google

<details>
<summary>Crear Ciudad Viva en Firebase</summary>

En la [consola de Firebase](https://console.firebase.google.com/) elige crear un proyecto y escribe **Ciudad Viva**. Anota el ID que propone Google. El proyecto no utiliza Analytics. La creación inicial se puede hacer sin activar facturación.

</details>

<details>
<summary>Crear Firestore</summary>

Dentro de Ciudad Viva, abre Firestore Database y crea la base de datos predeterminada `(default)` en modo nativo, con edición Standard y reglas de producción. Selecciona la ubicación teniendo en cuenta dónde se alojarán los datos. No hay que rellenar las seis temáticas manualmente.

[Guía de Firestore](https://firebase.google.com/docs/firestore/quickstart)

</details>

<details>
<summary>Preparar Storage después de aceptar las condiciones de facturación</summary>

En Storage, inicia la configuración del contenedor predeterminado. Comprueba los precios de la ubicación elegida antes de aceptar. Copia el nombre exacto del contenedor, sin el prefijo `gs://`. Los nuevos suelen terminar en `.firebasestorage.app`.

[Guía de Storage](https://firebase.google.com/docs/storage/web/start)

</details>

<details>
<summary>Publicar las reglas de este proyecto</summary>

En la pestaña Reglas de Firestore publica el contenido de `firebase/firestore.rules`. En la pestaña Reglas de Storage publica `firebase/storage.rules`. Comprueba que cada fichero corresponde al servicio correcto y que el proyecto seleccionado es Ciudad Viva. Al publicarlas se sustituyen las reglas anteriores de ese servicio.

Si ya usas Firebase CLI, puedes efectuar la misma operación desde la raíz del repositorio. Sustituye el identificador por el de Ciudad Viva.

```console
firebase deploy --only firestore:rules,storage --project ID_DE_CIUDAD_VIVA
```

[Documentación de reglas](https://firebase.google.com/docs/rules/manage-deploy)

</details>

<details>
<summary>Conectar Django</summary>

En Configuración del proyecto, en Cuentas de servicio, obtén una credencial privada para Firebase Admin. Usa una cuenta dedicada con los permisos mínimos necesarios sobre los datos de Firestore y los objetos de ese contenedor. Guarda el JSON en `claves/servicio.json`. Nunca pegues la clave en el chat, el README ni el repositorio. También puedes usar Application Default Credentials si ya tienes configurado ese entorno.

Instala las dependencias completas dentro del entorno virtual.

```console
python -m pip install -r requirements.txt
```

Mantén el valor aleatorio de `SECRET_KEY` si la demo ya creó el fichero `.env`. Incorpora estos valores con el nombre real de tu contenedor.

```dotenv
DEBUG=1
MODO_DEMO=0
FIREBASE_CREDENTIALS=claves/servicio.json
FIREBASE_STORAGE_BUCKET=ID_DE_CIUDAD_VIVA.firebasestorage.app
```

Usa `python manage.py runserver` con el entorno activo. El acceso de Windows fuerza la demo de forma intencionada y no sirve para probar la conexión real. Al abrir el tablón remoto por primera vez debe aparecer vacío y la colección `tematicas` debe contener seis documentos.

[Credenciales de Firebase Admin](https://firebase.google.com/docs/admin/setup) · [Autorización del servidor](https://firebase.google.com/docs/firestore/security/get-started)

</details>

## Publicación

<details>
<summary>Repositorio y servicio web</summary>

Publica este directorio como un repositorio propio en GitHub. Comprueba con `git ls-files` que no aparecen `.env` ni credenciales. En Render, conecta ese repositorio como Blueprint. El fichero `render.yaml` configura un servicio web Free, define el arranque con Gunicorn y recoge los recursos estáticos con WhiteNoise. Introduce el valor real de `FIREBASE_STORAGE_BUCKET` cuando se solicite.

En la configuración del servicio, abre Environment y añade un **Secret File** llamado `servicio.json` con la credencial privada de Firebase Admin. La ruta configurada es `/etc/secrets/servicio.json`. Guarda los cambios y vuelve a desplegar. Hasta que esté configurado el secreto no se podrán consultar los datos remotos. El nombre del dominio se incorpora desde la variable de Render. Mantén `DEBUG=0` y `MODO_DEMO=0`.

[Despliegue de Django](https://render.com/docs/deploy-django) · [Archivos secretos](https://render.com/docs/configure-environment-variables)

</details>

<details>
<summary>Verificación previa a entregar los enlaces</summary>

- Publica desde la URL de Render un hilo de prueba con dos archivos pequeños.
- Confirma en la consola de Firebase que existen el documento del hilo y los dos objetos en Storage.
- Responde desde otro navegador con una foto. Verifica que la respuesta está dentro de la subcolección del hilo.
- Avanza a En progreso, soluciona con resumen y vuelve a abrir. Comprueba los tres eventos, los contadores y los filtros.
- Recarga y revisa que siguen funcionando las descargas. Abre la URL del repositorio con los permisos que tendrá el profesor.
- En el apartado 2.6 del enunciado pega la URL del repositorio GitHub y la URL HTTPS de la web de Render. Una dirección local solo funciona en el propio equipo.

</details>
