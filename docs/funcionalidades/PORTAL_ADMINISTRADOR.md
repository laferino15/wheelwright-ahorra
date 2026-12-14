# Inicio propio del administrador

Versión 19.0.3.4.0. Las rutas /my y /my/home muestran el panel personalizado a usuarios internos con el grupo de gestión de productos, que ya administra wheel-ahorra. Acceso directo: /mi-administracion. Los portales de clientes, comercios y repartidores mantienen sus destinos.

El panel muestra pendientes acumulados del sitio actual: comercios por aprobar, productos pendientes, pedidos confirmados pendientes de reparto y pedidos entregados con cobro pendiente. Cuenta comercios aprobados del sitio y repartidores activos del equipo (el modelo de repartidores es global). Incluye las últimas cinco compras confirmadas del sitio y accesos a ocho áreas de gestión.

Los accesos abren las acciones administrativas existentes; las tarjetas no aplican filtros nuevos sobre las listas de destino. Los indicadores se actualizan al abrir o actualizar el panel. No se añaden ACLs, escrituras operativas ni consultas con sudo. Se respetan permisos de lectura y reglas de registro; se omiten secciones de modelos sin acceso. El cambio no reemplaza los formularios operativos del backend.

Verificación HTTP: /my, /my/home y /mi-administracion; ocho acciones de destino; rechazo del acceso de cliente y visitante. Cuentas ficticias cerradas antes de eliminarlas. Revisión visual del HTML generado en una vista temporal local, sin modificar la sesión real del navegador, y prueba móvil a 390 px sin desbordamiento horizontal. Captura portal-administrador.jpg con nombre ficticio de prueba. No se efectuaron compras, entregas, cobros ni liquidaciones.
