from odoo import http
from odoo.http import request
from odoo.exceptions import UserError, AccessError
from werkzeug.exceptions import NotFound
from odoo.addons.portal.controllers.portal import pager as portal_pager
from .courier_portal import CourierPortal, MerchantPickup


class SelfCourierPortal(CourierPortal):
    def _available_domain(self):
        try:
            return request.env['sale.order']._wah_available_domain(request.website)
        except AccessError:
            raise NotFound()

    def _available_page(self, page=1, error=False):
        domain = self._available_domain()
        orders = request.env['sale.order'].sudo()
        total = orders.search_count(domain)
        pager = portal_pager('/mi-reparto/disponibles', total=total, page=page, step=20)
        records = orders.search(domain, order='date_order, id', limit=20, offset=pager['offset'])
        cards = []
        for order in records:
            readiness = order._wah_pickup_readiness()
            cards.append({'id': order.id, 'name': order.name, 'label': order.wah_delivery_label,
                'amount': order.amount_total, 'currency': order.currency_id,
                'stores': order.wah_preparation_ids.mapped('store_name'), **readiness})
        return request.render('wheelwright_ahorra.courier_available', {
            'available_orders': cards, 'available_count': total, 'pager': pager,
            'error': error, 'page_name': 'courier_available'})

    @http.route()
    def routes(self, **kw):
        response = super().routes(**kw)
        response.qcontext['available_count'] = request.env['sale.order'].sudo().search_count(self._available_domain())
        return response

    @http.route(['/mi-reparto/disponibles', '/mi-reparto/disponibles/page/<int:page>'], type='http', auth='user', website=True, methods=['GET'])
    def available(self, page=1, **kw):
        return self._available_page(page)

    @http.route('/mi-reparto/disponibles/<int:order_id>/elegir', type='http', auth='user', website=True, methods=['POST'])
    def choose(self, order_id, decision=None, **post):
        self._available_domain()  # Comprueba cuenta activa antes de buscar el pedido.
        order = request.env['sale.order'].sudo().search([('id', '=', order_id),
            ('website_id', '=', request.website.id), ('company_id', '=', request.website.company_id.id)], limit=1)
        if not order:
            raise NotFound()
        try:
            with request.env.cr.savepoint():
                order.with_user(request.env.user)._wah_choose_available(request.website, decision)
            return request.redirect('/mi-reparto/%s?updated=1' % order.id if decision == 'accept' else '/mi-reparto/disponibles')
        except UserError as exc:
            return self._available_page(error=str(exc))

    @http.route('/mi-reparto/disponibles/estado', type='http', auth='user', website=True, methods=['GET'])
    def available_state(self, ids='', **kw):
        domain = self._available_domain()
        try:
            ids = [int(i) for i in ids.split(',')[:20] if i]
        except ValueError:
            ids = []
        orders = request.env['sale.order'].sudo()
        response = request.make_json_response({'count': orders.search_count(domain),
            'ids': sorted(orders.search(domain + [('id', 'in', ids)]).ids)})
        response.headers['Cache-Control'] = 'no-store, private'
        return response

    @http.route('/mi-reparto/<int:order_id>/estado-retiro', type='http', auth='user', website=True, methods=['GET'])
    def pickup_state(self, order_id, **kw):
        order = self._order(order_id)
        result = order._wah_pickup_readiness()
        result['state'] = order.wah_route_state
        result['pickups'] = [{'id': p.id, 'state': p.state,
            'label': dict(p._fields['state'].selection)[p.state]} for p in order.wah_preparation_ids]
        response = request.make_json_response(result)
        response.headers['Cache-Control'] = 'no-store, private'
        return response


class SelfMerchantPickup(MerchantPickup):
    def _pickup_info(self, prep):
        result = super()._pickup_info(prep)
        result.update(prep.sudo().order_id._wah_pickup_readiness())
        return result

    @http.route('/mi-comercio/pedidos/<int:preparation_id>/estado-retiro', type='http', auth='user', website=True, methods=['GET'])
    def merchant_pickup_state(self, preparation_id, **kw):
        prep = self._preparation(preparation_id)
        response = request.make_json_response(self._pickup_info(prep))
        response.headers['Cache-Control'] = 'no-store, private'
        return response


    @http.route('/mi-comercio/pedidos/<int:preparation_id>/demora', type='http', auth='user', website=True, methods=['POST'])
    def report_delay(self, preparation_id, reason='', **post):
        prep = self._preparation(preparation_id)
        try:
            with request.env.cr.savepoint():
                prep._wah_report_delay(reason)
        except UserError as error:
            return request.render('wheelwright_ahorra.merchant_preparation_detail', {
                'preparation': prep, 'pickup_info': self._pickup_info(prep), 'updated': False,
                'error': str(error), 'page_name': 'merchant_preparations'})
        return request.redirect('/mi-comercio/pedidos/%s?updated=1' % prep.id)
