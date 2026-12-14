# Ingreso y creación de cuenta

Versión 19.0.2.9.0. Las pantallas de ingreso, alta de cuenta y recuperación comparten la identidad visual de wheel-ahorra: marca verde y amarilla, ilustración de compras locales, formulario con etiquetas en español y adaptación a celular.

- Ingreso: http://127.0.0.1:8070/web/login
- Registro: http://127.0.0.1:8070/web/signup
- Recuperación: http://127.0.0.1:8070/web/reset_password

Las vistas heredan los formularios nativos de Odoo y conservan campos de autenticación, CSRF, destinos de redirección, tokens de invitación, errores y opciones de autenticación adicionales habilitadas. Se muestra directamente el formulario de ingreso en lugar del selector de usuarios recordados.

Las contraseñas mantienen los controles nativos para mostrar u ocultar el texto. Los botones tienen etiquetas accesibles y se distinguen los elementos enfocados al usar teclado.

La recuperación por correo conserva la configuración existente de Odoo; el diseño no configura SMTP ni envía mensajes por sí mismo.

Verificación: renderizado de ingreso y registro en navegador; navegación entre ambos manteniendo el destino /mi-comercio; revisión de registro a 390 px sin desbordamiento horizontal. No se crearon cuentas ni se modificaron contraseñas durante esta revisión visual.


## Destino después de crear cuenta (19.0.3.5.1)

El registro público permite elegir Comprar productos o Registrar mi comercio. La primera opción conduce a /shop y la segunda a /mi-comercio/registro. El acceso desde Quiero vender preselecciona comercio. Un destino genérico /my o /my/home ya no manda la cuenta recién creada al portal genérico. Se conservan destinos de compra como /shop/checkout. La elección no crea un comercio ni concede grupos administrativos. Las invitaciones con token y la recuperación mantienen el circuito nativo.

Verificación HTTP con cuatro altas ficticias: compra, comercio, destino genérico previo y cambio de comercio a compra; destinos externos descartados; error de contraseña conserva elección y no crea cuenta. Las sesiones se cerraron antes de eliminar las cuentas ficticias.


## Inicio del cliente (19.0.3.5.2)

Al iniciar sesión como cliente sin comercio ni reparto vinculado, el destino predeterminado es /shop. Los destinos genéricos /, /my, /my/home, /web y /odoo también conducen a la tienda para esas cuentas portal. Se conservan enlaces explícitos a pedidos, checkout y registro de comercio. Las cuentas de comercios y repartidores conservan sus portales; las cuentas internas mantienen el flujo de administración. No se modifican los permisos ni el acceso posterior a Mi cuenta.

Verificación HTTP con contraseñas aleatorias y tres cuentas ficticias: cliente normal, inicio desde / y /my/home, pedido explícito y alta de comercio explícita; comercio y repartidor mantienen sus destinos. Sesiones cerradas y datos ficticios eliminados al finalizar.
