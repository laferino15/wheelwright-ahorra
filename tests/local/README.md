# Pruebas locales de wheel-ahorra

Scripts para ejecutar mediante `odoo-bin shell` en una base local de desarrollo
preparada. No son pruebas para ejecutar en producción. Se protege explícitamente
el nombre de base `wheelwright_ahorra_dev`.

- `verificar_liquidaciones.py`: comisiones, liquidaciones, pago, anulación, permisos y vistas; revierte toda la transacción.
- `verificar_reparto.py`: verificaciones del modelo; revierte su transacción.
- `verificar_reparto_web.py`: vistas, RPC y portal con fixtures temporales.
- `probar_jornada_completa.py`: última verificación integral aprobada. Usa HTTP/RPC
  contra `127.0.0.1:8070`, tres comercios, cuatro compradores, seis productos y
  seis pedidos; incluye confirmaciones concurrentes de la última unidad.

Los scripts web crean y eliminan datos de prueba. No ejecutarlos mientras haya
usuarios operando: la jornada compara el catálogo y los pedidos anteriores al
finalizar. Requieren `requests` y `lxml` en el entorno Python de Odoo.
La jornada exige el proveedor COD habilitado con ID 25, sitio ID 1 y categorías
9, 10 y 15 del entorno local; revisar estas precondiciones en otra base.
No contiene contraseñas: las cuentas ficticias usan claves aleatorias en memoria.
El postproceso COD se ejecuta desde el proceso de pruebas con las notificaciones
de pedido suprimidas. No verifica cobros bancarios, entregas físicas ni el envío
de correos. Los informes generados junto al script están excluidos de Git.

Para ejecutarlos desde la consola de Odoo, abrir el archivo por ruta absoluta
con `exec(compile(open(r"RUTA/archivo.py", encoding="utf-8").read(), "prueba", "exec"))`.
El resultado de la última jornada está en `docs/pruebas/RESULTADO_JORNADA.md`.

## Portales propios (19.0.3.3.0)

`verificar_portal_comercios_web.py` verifica secciones, CSRF, stock sin perder aprobación y aislamiento de productos de otro comercio. Crea y elimina cuentas ficticias. `verificar_portal_reparto.py` verifica preparación, retiro, entrega y cobro con rollback. Ejecutarlos únicamente en desarrollo sin usuarios operando.

## Gestión integrada (19.0.3.5.0)

`verificar_gestion_admin_web.py` cubre el circuito HTTP completo del administrador con datos ficticios y limpieza; `verificar_portal_admin.py` comprueba el inicio, nueve accesos y rechazo de visitantes/clientes. La prueba integral confirma entregas y registros de cobro/pago ficticios y elimina sus registros inmutables solo en su limpieza identificada. Usar únicamente en la base local de desarrollo, sin usuarios operando.

`verificar_avisos.py`: eventos de compra, preparación y reparto, idempotencia, ACL, lectura y CSRF. Ejecutar solo en desarrollo; crea y elimina fixtures.

- verificar_incidencias_cupos.py: faltantes, entregas fallidas, reprogramación, permisos, CSRF y competencia real por el último cupo. Solo base local, sesiones privadas y limpieza de fixtures.

- verificar_toma_repartos.py: tres comercios, aceptación/rechazo, barrera de retiro, avisos y concurrencia real de aceptación y preparación; fixtures y sesiones privados eliminados.

- verificar_efectivo_por_pedido.py: compra invitada, registro y nueva compra; efectivo vacío y obligatorio, total vigente, vuelto, otros medios y limpieza limitada a fixtures propios.
