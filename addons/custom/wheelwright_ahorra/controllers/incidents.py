from datetime import date

from odoo import http
from odoo.http import request
from odoo.exceptions import UserError
from werkzeug.exceptions import NotFound
from odoo.addons.portal.controllers.portal import pager as portal_pager
from .notifications import Notifications
from .courier_portal import CourierPortal
from .merchant import MerchantPortal
from ..models.delivery_windows import WINDOWS
from ..models.capacity import lock_slot


class Incidents(http.Controller):
    def _admin(self):
        user = request.env.user
        return (user._is_internal() and user.has_group('product.group_product_manager')
                and request.website.company_id in request.env.companies)

    def _domain(self):
        domain = [('website_id', '=', request.website.id), ('company_id', 'in', request.env.companies.ids)]
        if not self._admin():
            domain += [('reporter_id', '=', request.env.uid)]
        return domain

    def _render(self, error=False, page=1):
        records = request.env['wah.incident']
        domain = self._domain()
        pager = portal_pager('/mis-incidencias', total=records.search_count(domain), page=page, step=20)
        return request.render('wheelwright_ahorra.incidents', {
            'incidents': records.search(domain, limit=20, offset=pager['offset']),
            'is_admin': self._admin(), 'notification_layout': Notifications()._layout(),
            'pager': pager, 'error': error, 'windows': WINDOWS, 'page_name': 'incidents'})

    @http.route(['/mis-incidencias', '/mis-incidencias/page/<int:page>'], type='http', auth='user', website=True, methods=['GET'])
    def index(self, page=1, **kw):
        return self._render(page=page)

    @http.route('/mi-comercio/pedidos/<int:preparation_id>/faltante', type='http', auth='user', website=True, methods=['GET', 'POST'])
    def shortage(self, preparation_id, **post):
        prep = MerchantPortal()._preparation(preparation_id)
        error = False
        if request.httprequest.method == 'POST':
            try:
                with request.env.cr.savepoint():
                    line = prep.line_ids.filtered(lambda l: str(l.id) == post.get('line_id'))
                    request.env['wah.incident']._report(None, request.website, 'shortage', post.get('reason'),
                        prep, line, float(post.get('quantity', '0')))
                return request.redirect('/mis-incidencias')
            except (UserError, ValueError, TypeError) as exc:
                error = str(exc) if isinstance(exc, UserError) else 'Revisá la cantidad faltante.'
        return request.render('wheelwright_ahorra.incident_report', {
            'prep': prep, 'route': False, 'error': error,
            'notification_layout': 'wheelwright_ahorra.merchant_layout', 'page_name': 'incidents'})

    @http.route('/mi-reparto/<int:order_id>/problema', type='http', auth='user', website=True, methods=['GET', 'POST'])
    def failed(self, order_id, **post):
        order = CourierPortal()._order(order_id)
        error = False
        if request.httprequest.method == 'POST':
            try:
                with request.env.cr.savepoint():
                    request.env['wah.incident']._report(order.with_user(request.env.user), request.website, 'failed', post.get('reason'))
                return request.redirect('/mis-incidencias')
            except UserError as exc:
                error = str(exc)
        return request.render('wheelwright_ahorra.incident_report', {
            'prep': False, 'route': order._wah_courier_summary(request.website), 'error': error,
            'notification_layout': 'wheelwright_ahorra.courier_layout', 'page_name': 'incidents'})

    @http.route('/mis-incidencias/<int:incident_id>/resolver', type='http', auth='user', website=True, methods=['POST'])
    def resolve(self, incident_id, **post):
        if not self._admin():
            raise NotFound()
        incident = request.env['wah.incident'].search(self._domain() + [('id', '=', incident_id)], limit=1)
        if not incident:
            raise NotFound()
        try:
            with request.env.cr.savepoint():
                if post.get('confirmed') != '1':
                    raise UserError('Confirmá la resolución antes de continuar.')
                day = date.fromisoformat(post['day']) if post.get('day') else None
                incident._resolve(post.get('action'), post.get('reason'), day, post.get('window'))
            return request.redirect('/mis-incidencias')
        except (UserError, ValueError) as exc:
            return self._render(str(exc) if isinstance(exc, UserError) else 'Revisá la fecha.')

    @http.route('/mi-administracion/cupos', type='http', auth='user', website=True, methods=['GET', 'POST'])
    def capacity(self, **post):
        if not self._admin():
            raise NotFound()
        error = False
        caps = request.env['wah.delivery.capacity']
        if request.httprequest.method == 'POST':
            try:
                with request.env.cr.savepoint():
                    day = date.fromisoformat(post.get('day', ''))
                    window = post.get('window')
                    limit = int(post.get('limit', ''))
                    if day < request.env['sale.order']._wah_local_now().date() or window not in dict(WINDOWS) or limit < 0:
                        raise ValueError()
                    lock_slot(request.env, request.website.id, day, window)
                    record = caps.search([('website_id', '=', request.website.id), ('day', '=', day), ('window', '=', window)], limit=1)
                    if record:
                        record.write({'limit': limit})
                    else:
                        caps.create({'website_id': request.website.id, 'day': day, 'window': window, 'limit': limit})
                return request.redirect('/mi-administracion/cupos')
            except (UserError, ValueError) as exc:
                error = str(exc) if isinstance(exc, UserError) else 'Revisá fecha, franja y cupo. Usá cero para cerrar el turno.'
        today = request.env['sale.order']._wah_local_now().date()
        records = caps.search([('website_id', '=', request.website.id), ('day', '>=', today)], limit=90)
        rows = []
        for cap in records:
            used = request.env['sale.order'].search_count([('website_id', '=', request.website.id),
                ('wah_delivery_date', '=', cap.day), ('wah_delivery_window', '=', cap.window), ('state', '=', 'sale')])
            rows.append({'cap': cap, 'used': used, 'free': max(0, cap.limit-used)})
        return request.render('wheelwright_ahorra.delivery_capacity', {
            'rows': rows, 'windows': WINDOWS, 'today': str(today), 'error': error, 'page_name': 'capacity'})
