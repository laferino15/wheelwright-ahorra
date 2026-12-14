from urllib.parse import urlsplit
from odoo import http
from odoo.http import request
from odoo.addons.auth_signup.controllers.main import AuthSignupHome


class WheelSignup(AuthSignupHome):
    @http.route()
    def web_login(self, *args, **kw):
        return super().web_login(*args, **kw)

    def _login_redirect(self, uid, redirect=None):
        path = urlsplit(redirect or '').path
        if path in ('', '/', '/my', '/my/home', '/web', '/odoo', '/web/login_successful'):
            user = request.env['res.users'].browse(uid)
            if not user._is_internal():
                courier = request.env['wah.courier'].sudo().search_count([
                    ('user_id', '=', uid), ('active', '=', True)])
                merchant = request.env['wah.merchant'].sudo().search_count([
                    ('owner_id', '=', uid), ('website_id', '=', request.website.id)])
                redirect = '/my/home' if courier or merchant else '/shop'
        return super()._login_redirect(uid, redirect=redirect)

    def _signup_destination(self):
        candidate = request.params.get('redirect') or ''
        if not isinstance(candidate, str) or not candidate.startswith('/') or candidate.startswith('//') or any(c in candidate for c in ('\\', '\r', '\n')):
            candidate = ''
        path = urlsplit(candidate).path if candidate else ''
        goal = request.params.get('signup_goal')
        if goal not in ('buy', 'sell'):
            goal = 'sell' if path == '/mi-comercio' or path.startswith('/mi-comercio/') else 'buy'
        if goal == 'sell':
            return goal, '/mi-comercio/registro'
        if path in ('/shop', '/ofertas', '/my/orders') or path.startswith('/shop/'):
            return goal, candidate
        return goal, '/shop'

    @http.route()
    def web_auth_signup(self, *args, **kw):
        # Keep invitation/token activation and password recovery in Odoo's native flow.
        if not (request.params.get('token') or request.session.get('auth_signup_token')):
            goal, destination = self._signup_destination()
            request.params['redirect'] = destination
            kw['redirect'] = destination
        return super().web_auth_signup(*args, **kw)

    def get_auth_signup_qcontext(self):
        context = super().get_auth_signup_qcontext()
        if request.httprequest.path == '/web/signup' and not context.get('token'):
            goal, destination = self._signup_destination()
            context.update(signup_goal=goal, redirect=destination)
        return context
