# Avisos privados dentro de los portales

Versión 19.0.3.7.0. Acceso: /mis-avisos desde la campana de la tienda, comercio, reparto y administración.

## Comportamiento

- Comercio: nueva preparación de compra confirmada, retiro registrado, entrega registrada y cancelación antes del retiro.
- Repartidor: asignación, cambio de repartidor, local listo si ya tiene el pedido asignado y cancelación del recorrido.
- Cliente: confirmación de compra, preparación y listo por cada local, salida a reparto, entrega, cobro registrado, anulación de registro de cobro y cancelación.

Los avisos corresponden a movimientos posteriores a instalar la función. No se reconstruye ni se envía historial previo. Los compradores invitados sin una cuenta asociada al contacto no tienen un buzón de cuenta.

El contador se consulta cada 30 segundos aproximadamente mientras la página está visible, desde el mismo servidor y con la sesión actual. La lista tiene actualización manual, filtros Todos/Sin leer/Leídos, detalle y paginación de 20 registros. Marcar uno o todos como leídos es un POST con CSRF. Abrir detalle es un GET sin cambiar el estado leído. La cuenta administradora tiene acceso al buzón de sus propios avisos, no a los privados de otras personas; sus pendientes de gestión siguen en el panel principal.

No se envían mensajes por correo, SMS, WhatsApp ni notificaciones del sistema operativo. No hay avisos fuera del navegador cerrado ni alerta sonora. Las rutas de detalle mantienen las autorizaciones del portal. Al reasignar un pedido, el enlace del anterior repartidor vuelve a su lista; si su repartidor se desactivó vuelve al centro de avisos.

## Datos y seguridad

`wah.notice` guarda destinatario, sitio/compañía, evento, título, texto, referencias de pedido/preparación y estado/fecha de lectura. La ACL permite solo lectura a cuentas portal e internas, con regla global de destinatario propio y compañías habilitadas. La búsqueda HTTP agrega sitio actual y UID; no acepta destinatarios o textos del navegador. Creación y cambios se reservan a los hooks privados y al marcado de lectura propio.

Los avisos se crean en la misma transacción que la operación. Los movimientos revertidos no dejan avisos. Una clave única por evento/destinatario y comprobaciones idempotentes evitan duplicados. El contador solo devuelve el número de pendientes de la cuenta actual, con no-store/private. La generación usa elevación limitada en un helper privado no accesible por RPC, con destinatarios derivados del pedido/local/repartidor. Las lecturas del buzón usan permisos normales. La navegación verifica nuevamente la vinculación actual antes de redirigir.

## Verificación

`verificar_avisos.py`: cinco cuentas ficticias; confirmación, generación idempotente de preparaciones, estados repetidos, asignación/reasignación, listo, retiro, salida/entrega, cobro/anulación, cancelación, contador privado, lectura individual/todos, GET sin modificación, CSRF, ACL, rechazo de datos ajenos, retorno seguro de antiguo repartidor y de repartidor desactivado y rollback de aviso. Cuentas, pedidos y avisos ficticios eliminados al finalizar. La prueba integral de gestión con cobros y liquidaciones también pasó. Sintaxis JavaScript validada con Node.

Revisión visual del HTML generado por HTTP con datos ficticios y una vista local temporal, sin cambiar la sesión real del navegador: comercio y anchura móvil de 390 px sin desbordamiento de página. Captura avisos-comercio.jpg. La actualización periódica se implementa en notifications.js; no se agregan dependencias de WebSocket, cron o proveedores externos.
