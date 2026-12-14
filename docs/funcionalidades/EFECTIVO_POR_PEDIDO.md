# Efectivo y vuelto por pedido

Versión 19.0.3.10.0. Compra local wheel-ahorra.

## Comportamiento

El efectivo se solicita en **Pago**, junto al medio elegido y al total vigente de la compra. Se retiró el importe opcional del formulario de dirección, porque una dirección guardada no debe determinar cómo se paga una compra nueva.

- La pantalla muestra el total del carrito actual, con productos, descuentos, impuestos y envío calculados por Odoo.
- Al elegir efectivo, **¿Con cuánto vas a pagar?** empieza vacío y es obligatorio. Se valida un importe finito, positivo y suficiente para cubrir el pedido, usando el redondeo de su moneda.
- El vuelto se muestra mientras se escribe y se calcula como efectivo indicado menos el total actual. También se muestra en la confirmación y en la ficha administrativa del pedido.
- Al elegir un medio distinto de efectivo, el campo se oculta, se deshabilita y se limpia. La transacción de ese medio no exige ni conserva efectivo residual.
- Cambiar nuevamente a efectivo exige ingresarlo otra vez. Volver mediante la caché de navegación también limpia el campo.
- Los campos de efectivo y proveedor tienen `copy=False`: copiar un pedido no los transfiere a la copia. Los datos de una compra confirmada se conservan en esa compra.

Ejemplo comprobado: una compra como invitado con efectivo indicado de $10.000, seguida por el registro de la cuenta y una nueva compra de $7.500, muestra el campo vacío. Ingresar nuevamente $10.000 produce un vuelto previsto de $2.500.

## Validación en el servidor

La creación de la transacción verifica acceso al pedido, sitio y compañía, que corresponda al carrito de la sesión y que el identificador y el total enviados pertenezcan a la compra actual. No acepta un monto guardado como sustituto de una entrada nueva de efectivo.

El proveedor real se valida en el flujo nativo de Odoo. Solo si corresponde a efectivo al recibir se exige efectivo. El pedido y la transacción guardan ese importe junto con el total validado. Antes de procesar la confirmación de efectivo se comprueba que esos valores sigan coincidiendo; si cambió el carrito o el medio elegido, hay que revisar el pago de nuevo.

Los intentos inválidos se revierten sin dejar transacciones incompletas y se restaura la referencia anterior de transacción de la sesión. La lógica no confirma cobros: el dinero efectivamente recibido y el vuelto entregado siguen registrándose desde el reparto.

## Pruebas realizadas

- `verificar_efectivo_por_pedido.py`: compra invitada, registro real de cuenta ficticia, compra nueva de $7.500, campo vacío y vuelta a pedir efectivo. Rechazo de vacío, cero, insuficiente, negativo, NaN e infinito; total viejo y pedido distinto; cambio del total después de crear una transacción; cálculo de vuelto y copia sin herencia. Medio de transferencia ficticio con método propio, sin activar ni modificar proveedores reales. Limpieza de cuentas, pedidos, transacciones, proveedor, método y avisos ficticios.
- `verificar_confirmacion_sin_pdf.py`: confirmación nativa de efectivo con los nuevos datos vinculados a la transacción; preparación visible y sin duplicados.
- `verificar_gestion_admin_web.py`: regresión administrativa de preparación, reparto, stock, cobro único, vuelto, anulación y liquidaciones.
- Revisión visual con el JavaScript real: vacío bloquea la confirmación, $7.499 es insuficiente para $7.500, $10.000 muestra $2.500 de vuelto, otro medio oculta el campo y volver a efectivo lo deja vacío. Vista a 390 px sin desbordamiento horizontal del documento.

La revisión visual usó una copia local con tokens invalidados, identificador de pedido cero y un servidor de vista previa que solo permite lectura, sin ejecutar pagos.
