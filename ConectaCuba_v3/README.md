# Mercado BETO Plus (ConectaCuba v3)

Mercado local en Flask, con cuentas de comprador, vendedor y administrador de bodega. El administrador general tiene una cuenta aprobada con `is_admin=true`.

## Desarrollo local

```sh
python -m venv .venv
# Activar el entorno virtual y ejecutar:
python -m pip install -r requirements.txt
python run.py
python -m unittest discover -v
```

La base SQLite local se crea en `instance/`, excluida de Git. Las pruebas utilizan bases temporales y no acceden a producción. Para iniciar sesión contra un entorno real, configurar Turnstile correctamente.

## Producción (Render / VPS)

- Directorio de trabajo: `ConectaCuba_v3`.
- Inicio: `gunicorn wsgi:app` (en VPS configurar puerto/proxy HTTPS).
- Health check: `/healthz` comprueba la conexión a la base de datos.
- Variables privadas: `SECRET_KEY` (aleatoria y exclusiva), `DATABASE_URL` (PostgreSQL), `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, `OWNER_WHATSAPP`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, y opcionalmente las tres variables `VAPID_*`.
- Establecer `APP_ENV=production` en alojamientos distintos de Render. Cookies seguras requieren HTTPS.
- El servidor accede a PostgreSQL directamente. No publicar las credenciales ni conceder acceso Data API a las tablas privadas.

## Administración y despliegue de esta revisión

1. Conservar una copia de seguridad de PostgreSQL y confirmar que existe una cuenta de administrador general activa con contraseña conocida. No enviar la contraseña por chat o Git.
2. Verificar que la configuración privada en Render contiene `SECRET_KEY` y `DATABASE_URL`. La aplicación rechaza una configuración insegura en producción.
3. Aplicar las migraciones aditivas de seguridad de la base de datos (en el proyecto Supabase de producción ya aplicadas; ver `docs/database-security.md`). No es necesario borrar ni recrear tablas existentes.
4. Desplegar y comprobar inicio de sesión, panel administrativo, inventario, publicación y PDF. Las sesiones previas se invalidan: volver a entrar por teléfono y contraseña. `/admin/login` también utiliza la cuenta real activa; se elimina la clave administrativa compartida.
5. Tras comprobar el despliegue, retirar la variable obsoleta `ADMIN_PASSWORD` si existiera. Cambiar las contraseñas que se hayan utilizado en bases publicadas y gestionar la rotación de `SECRET_KEY` desde el proveedor (cierra las sesiones). No reescribir el historial de Git ni eliminar datos de producción sin una copia y un procedimiento coordinado.

## Inventario y publicaciones

Las categorías se seleccionan al publicar o editar; los artículos antiguos sin categoría conservan una clasificación orientativa. El informe en pantalla, el PDF y el panel usan el mismo historial completo. Para sincronizar existencias, vincular explícitamente un producto de inventario con una publicación de la misma bodega, nombre y unidad. Las entradas y ventas actualizan la cantidad de esa publicación en la misma transacción; cuando el stock llega a cero deja de aparecer en el mercado. No se altera su precio ni su retirada manual. El historial financiero permanece protegido.
