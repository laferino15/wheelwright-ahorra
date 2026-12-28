import base64
from werkzeug.exceptions import Forbidden, BadRequest
from odoo import fields, models, http
from odoo.http import request
from odoo.tools.mimetypes import guess_mimetype


class Merchant(models.Model):
    _inherit = 'wah.merchant'

    coop_enabled = fields.Boolean(copy=False, groups='product.group_product_manager')
    coop_courier_id = fields.Many2one('wah.courier', copy=False, ondelete='restrict',
                                     groups='product.group_product_manager')
    for slot in ('1', '2', '3'):
        locals()['coop_photo_' + slot] = fields.Image(max_width=1500, max_height=1100, copy=False)
        locals()['coop_title_' + slot] = fields.Char(size=54, copy=False)
        locals()['coop_category_' + slot] = fields.Many2one('product.public.category', copy=False)
    del slot


class Website(models.Model):
    _inherit = 'website'

    def _coop_store(self):
        return self.env['wah.merchant'].sudo().search([
            ('website_id', '=', self.id), ('state', '=', 'approved'), ('coop_enabled', '=', True)
        ], limit=1)


class Order(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        result = super().action_confirm()
        for order in self.sudo():
            if (order.state != 'sale' or not order.website_id or order.wah_courier_id
                    or order.wah_route_state != 'pending' or len(order.wah_preparation_ids) != 1):
                continue
            shop = order.wah_preparation_ids.merchant_id
            if not shop or shop != order.website_id._coop_store():
                continue
            driver = shop.coop_courier_id
            if driver.active and driver.user_id.active:
                order.wah_courier_id = driver
                order.action_wah_assign()
        return result


class Store(http.Controller):
    def _catalog(self, shop):
        offers = request.env['wah.merchant.product'].sudo().search([
            ('merchant_id', '=', shop.id), ('state', '=', 'approved'), ('available', '=', True)])
        products = request.env['product.template'].search(
            request.website.sale_product_domain() + [('id', 'in', offers.product_tmpl_id.ids),
                                                      ('is_published', '=', True)], order='id')
        offers = offers.filtered(lambda a: a.product_tmpl_id.id in products.ids)
        return products, offers

    @http.route('/cooperativa/foto/<int:slot>', type='http', auth='public', website=True, sitemap=False)
    def photo(self, slot):
        shop = request.website._coop_store()
        if not shop or slot not in (1, 2, 3):
            return request.not_found()
        raw = base64.b64decode(shop['coop_photo_' + str(slot)] or b'')
        mime = guess_mimetype(raw) if raw else ''
        if mime not in ('image/jpeg', 'image/png', 'image/webp'):
            return request.not_found()
        return request.make_response(raw, headers=[('Content-Type', mime), ('Cache-Control', 'no-cache')])

    @http.route('/cooperativa', type='http', auth='public', website=True, sitemap=False)
    def page(self, rubro='', **kw):
        shop = request.website._coop_store()
        if not shop:
            return request.not_found()
        products, offers = self._catalog(shop)
        categories = offers.category_id.sorted('sequence')
        selected = categories.filtered(lambda c: str(c.id) == rubro)
        if selected:
            ids = offers.filtered(lambda a: a.category_id == selected).product_tmpl_id.ids
            products = products.filtered(lambda p: p.id in ids)
        return request.render('wa_cooperativa.page', dict(
            shop=shop, categories=categories, selected=selected, products=products,
            prices=products._get_sales_prices(request.website) if products else {},
            units={a.product_tmpl_id.id: a.presentation for a in offers}))

    @http.route('/mi-comercio/banners', type='http', auth='user', website=True,
                methods=['GET', 'POST'], sitemap=False)
    def edit(self, **kw):
        shop = request.website._coop_store()
        if not shop or shop.owner_id.id != request.env.uid:
            raise Forbidden()
        categories = self._catalog(shop)[1].category_id.sorted('sequence')
        if request.httprequest.method == 'POST':
            vals = {}
            for slot in ('1', '2', '3'):
                title = kw.get('title' + slot, '').strip()
                category = kw.get('category' + slot, '')
                if not 1 <= len(title) <= 54 or category not in [''] + list(map(str, categories.ids)):
                    raise BadRequest()
                vals['coop_title_' + slot] = title
                vals['coop_category_' + slot] = int(category) if category else False
                upload = request.httprequest.files.get('image' + slot)
                if upload and upload.filename:
                    raw = upload.read(5000001)
                    if len(raw) > 5000000 or guess_mimetype(raw) not in ('image/jpeg', 'image/png'):
                        return request.render('wa_cooperativa.editor', dict(shop=shop, categories=categories,
                                                                          error=True, saved=False))
                    vals['coop_photo_' + slot] = base64.b64encode(raw)
            shop.write(vals)
            return request.redirect('/mi-comercio/banners?saved=1')
        return request.render('wa_cooperativa.editor', dict(shop=shop, categories=categories,
                                                           error=False, saved=kw.get('saved') == '1'))
