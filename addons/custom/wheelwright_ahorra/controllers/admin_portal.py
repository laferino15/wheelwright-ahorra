from odoo import fields, http
from odoo.http import request
from werkzeug.exceptions import NotFound
from .courier_portal import CourierAccountHome


class AdminHome(CourierAccountHome):
    def _is_marketplace_admin(self):
        user = request.env.user
        return user.has_group('base.group_user') and user.has_group('product.group_product_manager')

    def _admin_values(self):
        env = request.env
        website = request.website
        def count(model, domain):
            records = env[model]
            return records.search_count(domain) if records.has_access('read') else None

        site = [('website_id', '=', website.id)]
        sales = site + [('company_id', '=', website.company_id.id), ('state', '=', 'sale')]
        pending_stores = count('wah.merchant', site + [('state', '=', 'pending')])
        pending_products = count('wah.merchant.product', [('merchant_id.website_id', '=', website.id), ('state', '=', 'pending')])
        dispatch_pending = count('sale.order', sales + [('wah_route_state', '=', 'pending')])
        collect_pending = count('sale.order', sales + [('wah_route_state', '=', 'delivered'), ('wah_collection_state', '=', 'pending')])
        def action(xmlid):
            return '/odoo/action-%s' % env.ref('wheelwright_ahorra.' + xmlid).id
        tasks = [
            {'title': 'Comercios por aprobar', 'count': pending_stores, 'description': 'Revisá los datos de los locales que quieren sumarse.', 'url': action('merchant_action'), 'icon': 'fa-building-o'},
            {'title': 'Productos para revisar', 'count': pending_products, 'description': 'Validá las propuestas antes de publicarlas en la tienda.', 'url': action('merchant_product_action'), 'icon': 'fa-cubes'},
            {'title': 'Sin reparto asignado', 'count': dispatch_pending, 'description': 'Coordiná un repartidor para las compras confirmadas.', 'url': action('dispatch_action'), 'icon': 'fa-motorcycle'},
            {'title': 'Entregados por cobrar', 'count': collect_pending, 'description': 'Verificá los pedidos entregados cuyo cobro falta registrar.', 'url': action('dispatch_action'), 'icon': 'fa-money'},
        ]
        modules = [
            ('Comercios', 'Altas, datos de los locales y aprobación.', 'fa-building-o', 'merchant_action', 'wah.merchant'),
            ('Productos', 'Catálogo y propuestas pendientes de revisión.', 'fa-cubes', 'merchant_product_action', 'wah.merchant.product'),
            ('Pedidos y preparación', 'Seguimiento de cada local y solicitudes de retiro.', 'fa-shopping-bag', 'preparation_action', 'wah.preparation'),
            ('Reparto y cobros', 'Asignaciones, recorridos, entregas y pagos recibidos.', 'fa-motorcycle', 'dispatch_action', 'sale.order'),
            ('Repartidores', 'Equipo activo y cuentas vinculadas.', 'fa-id-card-o', 'courier_action', 'wah.courier'),
            ('Ofertas y promociones', 'Descuentos, vigencias y publicaciones.', 'fa-tags', 'offer_action', 'wah.offer'),
            ('Registros de cobro', 'Revisión de cobros e historial operativo.', 'fa-money', 'collection_action', 'wah.collection'),
            ('Liquidaciones', 'Comisiones y pagos a los comercios.', 'fa-exchange', 'settlement_action', 'wah.settlement'),
        ]
        recent = env['sale.order'].search(sales, order='date_order desc, id desc', limit=5) if env['sale.order'].has_access('read') else env['sale.order']
        return {
            'page_name': 'wah_admin', 'today': fields.Date.context_today(env.user), 'admin_tasks': [t for t in tasks if t['count'] is not None],
            'admin_modules': [{'title': title, 'description': description, 'icon': icon, 'url': action(xmlid)}
                              for title, description, icon, xmlid, model in modules if env[model].has_access('read')],
            'recent_orders': recent, 'dispatch_url': action('dispatch_action'),
            'active_stores': count('wah.merchant', site + [('state', '=', 'approved')]),
            'active_couriers': count('wah.courier', [('active', '=', True)]),
            'route_labels': dict(env['sale.order']._fields['wah_route_state'].selection),
            'pending_total': sum(t['count'] for t in tasks if t['count'] is not None),
        }

    @http.route()
    def home(self, **kw):
        if self._is_marketplace_admin():
            return request.render('wheelwright_ahorra.admin_home', self._admin_values())
        return super().home(**kw)

    @http.route('/mi-administracion', type='http', auth='user', website=True, methods=['GET'])
    def admin_home(self, **kw):
        if not self._is_marketplace_admin():
            raise NotFound()
        return request.render('wheelwright_ahorra.admin_home', self._admin_values())
