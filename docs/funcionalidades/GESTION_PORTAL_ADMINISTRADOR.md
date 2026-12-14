# Gestión operativa dentro del portal de administración

Versión 19.0.3.5.0. Entrada: /my/home o /mi-administracion con una cuenta interna que ya tenga el grupo de gestión de productos. No se otorgan permisos adicionales.

## Apartados

- Comercios: búsqueda por nombre, dueño o teléfono; filtro de aprobación; alta, edición de datos, cuenta propietaria y comisión; aprobar o solicitar cambios/suspender con motivo. El portal evita vincular una cuenta con dos comercios del mismo sitio.
- Productos de comercios: alta con imagen, presentación y precio final con impuestos; edición, envío a revisión, aprobación/publicación, rechazo motivado y ajuste independiente de stock/disponibilidad. Editar contenido de un producto aprobado lo retira hasta revisión y aprobación; cambiar stock conserva la aprobación.
- Catálogo: consulta de todos los productos de venta compartidos o del sitio; alta y edición de productos independientes, precio base antes de impuestos, imagen y publicación. Los productos vinculados a propuestas se gestionan desde la propuesta para conservar el circuito de revisión.
- Preparación: búsqueda por pedido/local y filtro de estado o retiro solicitado; detalle de artículos del local; comenzar, marcar listo, guardar observación y registrar retiro.
- Pedidos y reparto: búsqueda por número/cliente; filtros de reparto y entregados por cobrar; detalle de compra, destino, teléfono, horario, preparaciones, cobros e historial; planificación, asignación/reasignación de repartidor activo, generación de preparaciones faltantes, salida, entrega, cobro completo y cancelación antes del retiro con motivo.
- Repartidores: alta, edición, teléfono, cuenta vinculada y activación/inactivación. El equipo es compartido porque el modelo de repartidores no tiene sitio propio. No crea usuarios ni cambia sus credenciales.
- Ofertas: alta/edición, producto del catálogo, lista de precios, descuento, orden e inicio/fin en la zona horaria de la cuenta; publicar o pausar. Las ofertas publicadas deben pausarse antes de editar.
- Cobros: lista por estado, detalle del importe recibido, vuelto, medio, referencia, responsable y fecha; anulación motivada. El registro de un nuevo cobro se realiza desde el pedido completo.
- Liquidaciones: alta por comercio/período; generación y revisión del detalle, comisión y neto; confirmación, registro de pago previamente realizado y anulación de borradores/confirmadas con motivo. Los importes de liquidaciones pagadas conservan su snapshot.

Las listas tienen búsqueda, filtros y paginación de 20 registros. Las tarjetas de pendientes abren la lista filtrada correspondiente. Los accesos operativos y el detalle de últimas compras permanecen dentro del portal. Las aplicaciones generales y la configuración de Odoo siguen disponibles como acceso secundario.

## Controles

GET no ejecuta operaciones. POST conserva CSRF y utiliza campos/acciones explícitamente permitidos. Las operaciones de suspensión, entrega, cobro, cancelación, publicación y registro de pago requieren confirmación visible, comprobada también en servidor. Se reutilizan las acciones y bloqueos del modelo: no hay sudo en los controladores de gestión.

Los registros se buscan por ID dentro del sitio y compañía actuales, conservando las reglas de acceso. El catálogo compartido solo incluye productos de venta sin compañía o de la compañía del sitio; las liquidaciones se crean en esa compañía. Un cliente o repartidor portal no puede abrir estas rutas de administración. No se acepta un modelo, método arbitrario ni campos protegidos indicados por el navegador.

Registrar cobros o pagos a comercios no realiza transferencias bancarias ni genera asientos contables. La anulación conserva historial y no devuelve dinero. Se bloquean cobros duplicados, efectivo insuficiente, salida sin retiros, operaciones posteriores incompatibles y anulación de cobros que respaldan liquidaciones. Las devoluciones posteriores al retiro mantienen las limitaciones del módulo existente.

## Verificación

`verificar_gestion_admin_web.py`: recorrido HTTP con cuentas ficticias en wheelwright_ahorra_dev; nueve apartados, altas y edición, imágenes, aprobación, stock inválido, cancelación, preparación, asignación, bloqueo de salida incompleta, retiros, entrega, cobro con vuelto, duplicado rechazado, anulación, transferencia con referencia, liquidación con comisión, pago, invariabilidad histórica, ofertas con conversión horaria, búsquedas, filtros, paginación, aislamiento entre sitios, rechazo a cliente y CSRF. Cierra sesiones antes de eliminar cuentas y elimina solo sus fixtures, incluida su valoración de producto. No ejecutar esta prueba en producción ni mientras se opere la base local.

Revisión visual del HTML generado por HTTP en una vista temporal local sin modificar la sesión real; listado de pedidos y detalle móvil a 390 px sin desbordamiento de página. Las tablas y la navegación extensa tienen desplazamiento horizontal propio. Captura portal-administracion-pedidos.jpg con datos ficticios del ensayo, eliminados al terminar.
