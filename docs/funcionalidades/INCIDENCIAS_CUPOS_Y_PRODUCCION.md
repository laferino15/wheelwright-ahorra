# Incidencias, cupos y preparación de producción

Módulo 19.0.3.8.0. Entorno local de desarrollo. No se publicó en Internet.

## Comercio: faltantes

En Pedidos → Ver preparación → **Informar un faltante**, seleccionar el producto de ese pedido, cantidad y motivo. La cantidad debe ser finita, positiva y no superar lo comprado. Solo el dueño actual puede informar faltantes antes del retiro. Un reenvío del mismo faltante pendiente no duplica el reporte.

El comercio consulta sus reportes en **Mis incidencias**. Un faltante abierto impide marcar listo o registrar el retiro. La administración ve todos los reportes del sitio en **Incidencias** y recibe un aviso privado. Comprador y comercio también reciben el aviso correspondiente.

La administración registra el acuerdo, confirma la operación y elige:

- El producto original está disponible: se continúa sin cambiar productos ni importes.
- Cancelar la compra completa: solo antes de cualquier retiro y sin cobro registrado, usando la cancelación nativa que restaura las reservas de stock. Se cierran todas las incidencias de esa compra.

Una cancelación desde otra pantalla también cierra los reportes abiertos. Las incidencias y sus resoluciones conservan fecha, autor y motivo; no se editan libremente desde el portal.

**Límite actual:** no hay reemplazos de productos, aceptación digital del comprador ni reintegros parciales. Esos flujos necesitan propuesta, consentimiento, nuevo total y ajuste de stock/cobro como una operación completa. No se interpreta una observación del comercio como consentimiento del cliente.

## Repartidor: entrega fallida y reprogramación

En un recorrido aceptado y en camino aparece **No pude entregar**. El repartidor informa el motivo; no marca entregado ni registra un cobro por informar el problema.

Con la incidencia abierta, se bloquean salida, entrega y cobro. Administración coordina con el vecino, registra el acuerdo y elige una fecha/franja futura con lugar. La reprogramación vuelve el pedido a asignado y conserva repartidor, productos ya retirados e importe. El repartidor vuelve a registrar la salida y luego la entrega. No se registra un segundo retiro ni se devuelve stock automáticamente.

Si el turno está cerrado o lleno, toda la reprogramación se revierte y la incidencia sigue pendiente. Cada nuevo intento fallido resuelto permite un nuevo reporte con historial separado. No se permite cancelar mercadería ya retirada: la devolución física y el reintegro necesitan un flujo posterior.

## Administración: cupos

**Cupos de entrega** permite crear o actualizar un máximo por sitio, fecha y franja. No se aplica ningún límite por defecto a la operación existente.

- Sin registro para un turno: sin límite configurado.
- Cupo cero: cerrado para nuevas compras; conserva compras existentes.
- Cupo positivo: cuenta compras confirmadas, incluidas las ya entregadas de esa fecha.
- Los carritos no ocupan lugares; la confirmación vuelve a comprobar disponibilidad.
- Cancelar una compra libera lugar. Reprogramar mueve la ocupación al nuevo turno.

El checkout deshabilita turnos completos, cerrados o iniciados. El control se aplica también en el modelo, no solo en la pantalla. Una escritura de revisión del sitio serializa transacciones de capacidad y fuerza el reintento nativo de Odoo ante snapshots viejos de PostgreSQL REPEATABLE READ. No se debe capturar y ocultar una excepción de serialización dentro de una integración externa: debe reintentarse la transacción completa.

La serialización actual es por sitio, para priorizar consistencia. Si el volumen lo exige, puede particionarse con filas de control por turno persistentes y pruebas de concurrencia equivalentes.

## Operación preparada

`respaldar_sistema.ps1` usa el comando nativo `odoo-bin db dump` para incluir PostgreSQL y filestore. Valida el ZIP, dump no vacío, manifiesto, nombre de base y presencia del filestore; genera SHA-256. La configuración privada se lee desde archivo y no se imprime. Permite parametrizar rutas, base y destino; no elimina copias ni programa tareas. El respaldo incluye datos privados: no se incorpora al repositorio.

`verificar_salud.ps1` comprueba login y tienda por HTTP, registra duración y devuelve salida no exitosa si falla alguna ruta. Es una comprobación básica de disponibilidad, no una prueba de compra ni una medición de capacidad. No crea alertas externas ni un monitoreo permanente.

Para una copia consistente de base y archivos, ejecutar el respaldo en una ventana sin escrituras o detener brevemente el servicio. Una copia verificada por ZIP no sustituye una prueba de restauración aislada.

## Pendiente de infraestructura

El responsable indicó que todavía no hay servidor ni dominio elegidos. Quedan por definir y ejecutar:

1. Dominio, titular y acceso DNS; servidor para Odoo 19 y PostgreSQL, región y responsable operativo.
2. Separación de desarrollo, pruebas y producción; catálogo, precios y stock reales aprobados antes de vender. La farmacia actual contiene datos simulados y no acredita inventario real.
3. Servicio de inicio automático con reinicio ante fallo y límites de recursos medidos. El arranque local actual no equivale a este servicio.
4. Proxy HTTPS con certificado válido, cabeceras de proxy, base URL pública y cierre de puertos internos/gestor público de bases.
5. Correo de dominio para activación y recuperación de contraseña, y prueba real de recepción.
6. Respaldos automáticos a almacenamiento privado externo, retención, permisos y restauración periódica; definir cuánto dato se acepta perder y cuánto puede durar una caída.
7. Monitoreo externo con destinatario de alertas, logs con rotación y espacio en disco.
8. Prueba de compra con varios comercios, falta de stock, entrega fallida y liquidación; prueba de carga sobre el servidor elegido antes de fijar cupos comerciales.

No se contrataron servicios, no se cambió DNS ni se configuró envío de mensajes externos. Los costos y el tamaño final se definirán al elegir infraestructura y medir carga.

## Verificación realizada el 20/11/2026

- `verificar_incidencias_cupos.py`: flujo completo de faltantes y entregas fallidas, deduplicación, permisos entre cuentas, CSRF, cancelación, reprogramación y conservación de importes. Dos transacciones independientes compitieron por un cupo: se confirmó exactamente una compra. Todos los fixtures y sus sesiones se eliminaron.
- `verificar_gestion_admin_web.py`: regresión de los nueve apartados originales, stock, preparación, reparto, cobro único, anulación, vuelto, liquidaciones y ofertas. Sin movimientos comerciales reales ni mensajes externos.
- Revisión visual de administración, comercio a 390 px y cupos; sin desbordamiento horizontal del contenido del comercio.
- Respaldo local ZIP de PostgreSQL y filestore con validación y SHA-256. Restauración real en base temporal neutralizada: módulo 19.0.3.8.0, conteos coincidentes e imágenes presentes. La base temporal fue eliminada; la original se conservó.
- Login y tienda respondieron HTTP 200. No se configuraron límites comerciales reales: los cupos usados fueron solo fixtures de prueba.

El respaldo local no es una copia externa ni un servicio automático. Falta desplegar esas operaciones en la infraestructura elegida.
