# Protección de las tablas de Mercado BETO Plus

La aplicación usa Flask y la conexión PostgreSQL privada del servidor, no el Data API de Supabase para sus tablas comerciales. Las fotos se sirven desde el bucket público diseñado para ello.

El 15/12/2026 se aplicaron en Supabase dos migraciones aditivas:
- `secure_market_beto_private_tables`: habilita RLS y revoca privilegios de anon, authenticated y PUBLIC en las once tablas existentes; revoca privilegios automáticos de tablas y secuencias nuevas para anon/authenticated.
- `add_private_market_category_and_inventory_link`: crea las tablas `listing_category` y `inventory_listing_link` con claves externas y protección RLS, sin modificar datos existentes.

La verificación posterior confirma 13 tablas protegidas y cero permisos de lectura/escritura pública en los roles comprobados. RLS sin políticas es deliberado, pues el servidor usa la conexión privilegiada y aplica sus propios controles por usuario/bodega. Supabase puede mostrar un aviso informativo por no haber políticas, lo cual no constituye aquí una apertura de datos. No deshabilitar RLS para resolver un error de acceso; verificar primero el rol de conexión del backend.

El SQLite y los archivos compilados se excluyen del repositorio. La eliminación de la copia SQLite del árbol actual no borra el historial previo: si contiene credenciales o datos reales, rotarlos y coordinar una limpieza del historial de Git con respaldo y nueva clonación. La existencia de permisos antes de esta corrección no demuestra que alguien los haya utilizado.
