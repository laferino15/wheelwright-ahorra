# Toma directa de pedidos y retiro conjunto

Versión 19.0.3.9.0. Reemplaza la asignación obligatoria por administración como flujo habitual. El administrador conserva la coordinación excepcional existente.

## Flujo

1. Al confirmar una compra se crean las preparaciones por comercio. Cada dueño recibe un aviso privado con los productos y cantidades de su parte, y un enlace a su preparación. Los repartidores activos con cuenta habilitada para la compañía reciben un aviso de nuevo pedido disponible.
2. En **Mi reparto → Ver pedidos disponibles**, un repartidor puede **Aceptar pedido** o **Rechazar**. Puede aceptar mientras los comercios preparan. El primero que acepta queda asignado y con el recorrido aceptado, sin intervención del administrador.
3. Rechazar es personal: el pedido deja de aparecer para esa cuenta y sigue disponible para las demás. No cancela la compra ni libera pedidos ya tomados. No existe una devolución automática de un recorrido aceptado a la bandeja.
4. El comercio marca su parte como lista. Ve el repartidor y su teléfono o **Pendiente de asignación**. La información se actualiza cada 10 segundos con la página abierta.
5. Con todos los comercios listos, sin incidencias abiertas y con repartidor activo asignado, se habilitan los retiros y se envía un único aviso de compra completa lista a ese repartidor. Si todos terminan antes de la asignación, el aviso llega cuando alguien toma el pedido.
6. El repartidor registra cada retiro. Los productos ya retirados siguen contando como preparados para permitir los retiros siguientes. Una vez retiradas todas las partes, continúa la salida, entrega y cobro de la compra completa.

Ejemplo probado: un pedido de tres comercios queda bloqueado con dos listos; al terminar el tercero se habilita el retiro y llega un solo aviso.

## Consistencia y permisos

- La aceptación se resuelve bajo bloqueo de la fila del pedido. Un segundo intento concurrente vuelve a comprobar la asignación con el reintento transaccional nativo de Odoo; nunca reemplaza al ganador.
- La preparación usa una revisión interna del pedido. Esto obliga a renovar el snapshot transaccional cuando dos comercios terminan a la vez y evita perder el aviso final bajo PostgreSQL REPEATABLE READ.
- El bloqueo de retiro se aplica en el modelo, tanto a repartidores como al comercio y a administración. Ocultar o habilitar un botón en el navegador no cambia esta regla.
- Los faltantes pendientes de cualquier comercio bloquean el retiro de toda la compra. Resolver una incidencia vuelve a comprobar si corresponde avisar que el pedido está listo.
- La bandeja disponible muestra referencia, comercios, preparación, horario e importe. Los datos de contacto y domicilio del comprador se muestran únicamente al repartidor asignado.
- Los rechazos no tienen edición ni creación pública. Solo se generan desde el pedido con cuenta de repartidor verificada. Los POST usan CSRF y los endpoints de actualización son privados y sin caché.

## Pantallas y actualizaciones

- `/mi-reparto`: recorridos propios y acceso a disponibles.
- `/mi-reparto/disponibles`: aceptar/rechazar, paginación de 20 pedidos. Se revisa cada 10 segundos mientras la página está visible y se renueva si cambia la disponibilidad.
- Detalle del recorrido: progreso de locales y botones de retiro que se actualizan cada 10 segundos.
- Preparación del comercio: nombre del repartidor y habilitación de retiro actualizados cada 10 segundos.
- La campana mantiene su actualización de aproximadamente 30 segundos. Son avisos dentro del sistema; no se agregaron correo, WhatsApp ni notificaciones con el navegador cerrado.

Las compras anteriores que siguen confirmadas, sin repartidor y pendientes aparecen en la bandeja. No se generan avisos históricos al instalar esta versión. Los pedidos ya asignados conservan su repartidor.

## Pruebas locales

`verificar_toma_repartos.py` usa tres comercios y tres repartidores ficticios: confirmación con detalle separado, rechazo personal, privacidad, CSRF, aceptación antes de preparar, exclusión del resto, barrera 2/3 y habilitación 3/3, aviso idempotente, entrega/cobro, todos listos antes de asignar, incidencias y concurrencia real de aceptación y preparación. Cierra sus sesiones y elimina sus fixtures y avisos.

También se actualizaron las expectativas de avisos y del portal de reparto al nuevo flujo, y se comprobaron los circuitos administrativos existentes de stock, preparación, cobros y liquidaciones.
