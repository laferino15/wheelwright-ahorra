# Plazos de preparación

Versión 19.0.3.11.0.

Cada comercio tiene un plazo configurable de preparación, de 1 a 1440 minutos, con valor inicial de 30 minutos. La preparación guarda ese plazo al crearse y calcula un inicio sugerido y una hora límite usando la franja de entrega y el horario de Argentina.

El comercio ve el plazo en su pedido y puede informar una demora con un motivo de entre 5 y 200 caracteres mientras está recibido o en preparación. Administración recibe el aviso; el repartidor ve el horario y la demora al consultar su recorrido.

El cron `wheelwright_ahorra.cron_preparation_deadlines` revisa cada minuto los pedidos confirmados pendientes de preparación. Genera un aviso administrativo por preparación y vencimiento, sin duplicar ese aviso. Informar una demora no cambia importes, no registra un retiro y no cancela el pedido.

Para desarrollo Windows, `scripts/local/iniciar_sistema.ps1` usa los auxiliares del mismo directorio para ejecutar ese cron con un proceso separado ligado al servidor. Las rutas y la base del script son las del entorno local y deben adaptarse en otro equipo. En producción debe configurarse la ejecución normal de cron de Odoo.
