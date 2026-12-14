from odoo import models
from odoo.http import request


class SessionRecovery(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _get_error_html(cls, env, code, values):
        if code == 400 and 'csrf' in str(values.get('error_message', '')).lower():
            path = request.httprequest.path
            if path.startswith(('/mi-comercio', '/mi-reparto', '/mi-administracion', '/web/login', '/web/signup', '/web/reset_password', '/mis-avisos', '/mis-incidencias')):
                retry = path
                for suffix in ('/accion', '/guardar', '/actualizar', '/enviar', '/retiro'):
                    if retry.endswith(suffix):
                        retry = retry[:-len(suffix)]
                        break
                if retry.endswith('/nuevo') and '/mi-comercio/' in retry:
                    retry = '/mi-comercio/productos/nuevo'
                if path.startswith('/mis-incidencias'):
                    retry = '/mis-incidencias'
                if path.startswith('/mis-avisos'):
                    retry = '/mis-avisos'
                if path.startswith('/mi-reparto/disponibles/') and path.endswith('/elegir'):
                    retry = '/mi-reparto/disponibles'
                values = dict(values, retry_url=retry)
                return code, env['ir.ui.view']._render_template('wheelwright_ahorra.session_expired', values)
        return super()._get_error_html(env, code, values)

    @classmethod
    def _post_dispatch(cls, response):
        super()._post_dispatch(response)
        if request.httprequest.path.startswith(('/web/login', '/web/signup', '/web/reset_password', '/my', '/mi-comercio', '/mi-reparto', '/mi-administracion', '/mis-avisos', '/mis-incidencias')):
            response.headers['Cache-Control'] = 'no-store, private'
