from odoo.http import request
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.addons.l10n_ar.controllers.portal import L10nARPortalAccount


class LocalCheckout(WebsiteSale):
    def _get_search_options(self, *args, **kwargs):
        options = super()._get_search_options(*args, **kwargs)
        if request.website.is_view_active('website_sale.filter_products_price'):
            # Retain the shopper's currency. The standard domain uses untaxed list_price.
            options['wah_bounds'] = (kwargs.get('min_price', 0), kwargs.get('max_price', 0))
            options.update(min_price=0, max_price=0)
        return options

    def _shop_lookup_products(self, options, post, search, website):
        term, count, products = super()._shop_lookup_products(options, post, search, website)
        if 'wah_bounds' not in options or not products:
            return term, count, products

        # Match the price rendered by website_sale, including taxes and pricelist rules.
        currency = website.currency_id
        prices = {
            pid: currency.round(vals['price_reduce'])
            for pid, vals in products._get_sales_prices(website).items()
        }
        low, high = min(prices.values()), max(prices.values())
        start, end = options['wah_bounds']
        start = start if low <= start <= high else low
        end = end if end and low <= end <= high else high
        if start > end:
            start, end = low, high
        if start > low or end < high:
            products = products.filtered(lambda p: start <= prices[p.id] <= end)
        # Keep the pre-pagination bounds local to this search, including empty results.
        products = products.with_context(wah_price_bounds=(low, high, start, end))
        return term, len(products), products

    def _get_additional_shop_values(self, values, **post):
        extra = super()._get_additional_shop_values(values, **post)
        bounds = values['search_product'].env.context.get('wah_price_bounds')
        if bounds:
            low, high, start, end = bounds
            extra.update(available_min_price=low, available_max_price=high,
                         min_price=start, max_price=end)
            # Odoo may have clamped the pager to the untaxed maximum.
            if post.get('min_price') != start and start > low:
                post['min_price'] = start
                extra['pager'] = request.website.pager(
                    url=self._get_shop_path(values['category']), total=values['search_count'],
                    page=values['pager']['page']['num'], step=values['ppg'], scope=5, url_args=post,
                )
        return extra


    def _wah_local(self):
        return bool(request.website.wah_local_checkout and request.httprequest.path.startswith('/shop/'))

    def _get_default_country(self, **kwargs):
        if self._wah_local():
            return request.env.ref('base.ar')
        return super()._get_default_country(**kwargs)

    def _prepare_address_form_values(self, partner_sudo, *args, **kwargs):
        values = super()._prepare_address_form_values(partner_sudo, *args, **kwargs)
        if self._wah_local():
            country = request.env.ref('base.ar')
            state = request.env['res.country.state'].sudo().search([
                ('country_id', '=', country.id), ('name', '=', 'Santa Fe')], limit=1)
            values.update(wah_country=country, wah_state=state)
        return values

    def _create_or_update_address(self, partner_sudo, **kwargs):
        if not self._wah_local():
            return super()._create_or_update_address(partner_sudo, **kwargs)
        country = request.env.ref('base.ar')
        state = request.env['res.country.state'].sudo().search([
            ('country_id', '=', country.id), ('name', '=', 'Santa Fe')], limit=1)
        # La zona de entrega del piloto se establece también del lado servidor.
        kwargs.update(city='Wheelwright', zip='2722', country_id=str(country.id), state_id=str(state.id))
        invoice = kwargs.get('wah_invoice') == '1'
        if not invoice and not partner_sudo:
            kwargs.update(
                l10n_ar_afip_responsibility_type_id=str(request.env.ref('l10n_ar.res_CF').id),
                l10n_latam_identification_type_id=str(request.env.ref('l10n_ar.it_Sigd').id),
                vat='', company_name='',
            )
        notes = (kwargs.get('wah_delivery_notes') or '').strip()
        if len(notes) > 1000:
            return partner_sudo, {'invalid_fields': ['wah_delivery_notes'], 'messages': ['Las observaciones pueden tener hasta 1000 caracteres.']}
        partner, feedback = super()._create_or_update_address(partner_sudo, **kwargs)
        if not partner and not feedback.get('redirectUrl'):
            # El controlador nativo detiene el avance usando invalid_fields.
            # Asegurar que un error de validación sin campos no avance con partner vacío.
            feedback['invalid_fields'] = feedback.get('invalid_fields') or ['name']
        if not feedback.get('invalid_fields') and not feedback.get('messages'):
            request.cart.sudo().write({
                'wah_delivery_notes': notes,
                'wah_invoice_requested': invoice,
            })
        return partner, feedback


class LocalAddressRules(L10nARPortalAccount):
    def _wah_local(self):
        return bool(request.website.wah_local_checkout and request.httprequest.path.startswith('/shop/'))

    def _get_mandatory_billing_address_fields(self, country_sudo):
        required = super()._get_mandatory_billing_address_fields(country_sudo)
        if self._wah_local():
            required.discard('email')
            if request.params.get('wah_invoice') != '1':
                required.discard('vat')
        return required

    def _get_mandatory_delivery_address_fields(self, country_sudo):
        required = super()._get_mandatory_delivery_address_fields(country_sudo)
        if self._wah_local():
            required.discard('email')
        return required
