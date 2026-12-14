# Ejecutado por el shell de Odoo en un proceso separado del servidor HTTP.
import ctypes
import logging
import os

from odoo import api, SUPERUSER_ID

logger = logging.getLogger('wheel-ahorra.deadlines')
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.OpenProcess.restype = ctypes.c_void_p
kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
handle = kernel.OpenProcess(0x00100000, False, int(os.environ['WAH_DEADLINE_SERVER_PID']))
if not handle:
    raise OSError(ctypes.get_last_error(), 'No se encuentra el servidor local')
registry = env.registry
cron_id = env.ref('wheelwright_ahorra.cron_preparation_deadlines').id
env.cr.close()
try:
    while kernel.WaitForSingleObject(handle, 60000) == 258:
        try:
            with registry.cursor() as cr:
                api.Environment(cr, SUPERUSER_ID, {})['ir.cron'].browse(cron_id).method_direct_trigger()
        except Exception:
            logger.exception('No se pudo revisar el plazo de preparación')
finally:
    kernel.CloseHandle(handle)
