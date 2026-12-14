import math

from odoo import http
from odoo.http import request
from odoo.exceptions import ValidationError
from odoo.addons.website_sale.controllers.payment import PaymentPortal


class CashCheckout(PaymentPortal):
    @http.route()
    def shop_payment_transaction(self, order_id, access_token, wah_cash_tendered=None,
                                 wah_checkout_order_id=None, wah_checkout_total=None, **kwargs):
        if not request.website.wah_local_checkout:
            return super().shop_payment_transaction(order_id, access_token, **kwargs)
        order = self._document_check_access('sale.order', order_id, access_token)
        if (order.website_id != request.website or order.company_id != request.website.company_id
                or not request.cart or request.cart.id != order.id or order.state not in ('draft', 'sent')):
            raise ValidationError('Esta pantalla no corresponde a tu carrito actual. Volvé al pago para confirmar la compra nueva.')
        previous_tx = request.session.get('__website_sale_last_tx_id')
        try:
            with request.env.cr.savepoint():
                order._wah_lock_dispatch(require_sale=False)
                order.invalidate_recordset()
                try:
                    posted_total = float(wah_checkout_total)
                    same_order = int(wah_checkout_order_id) == order.id
                    if not math.isfinite(posted_total) or not same_order:
                        raise ValueError()
                except (ValueError, TypeError, OverflowError):
                    raise ValidationError('Actualizá la pantalla de pago para revisar el total del pedido actual.')
                if order.currency_id.compare_amounts(posted_total, order.amount_total):
                    raise ValidationError('El total de la compra cambió. Actualizá el pago antes de confirmar.')
                # La selección real la valida el flujo nativo, incluidos tokens y proveedor.
                result = super().shop_payment_transaction(order_id, access_token, **kwargs)
                tx = request.env['payment.transaction'].sudo().browse(request.session['__website_sale_last_tx_id'])
                if order not in tx.sale_order_ids:
                    raise ValidationError('La transacción no corresponde al pedido actual.')
                cash = (order._wah_validate_cash_input(wah_cash_tendered)
                        if tx.provider_code == 'custom' and tx.provider_id.custom_mode == 'cash_on_delivery' else 0)
                tx.write({'wah_cash_tendered': cash, 'wah_cash_total': order.amount_total if cash else 0})
                order.write({'wah_cash_tendered': cash, 'wah_checkout_provider_id': tx.provider_id.id})
                return result
        except Exception:
            if previous_tx:
                request.session['__website_sale_last_tx_id'] = previous_tx
            else:
                request.session.pop('__website_sale_last_tx_id', None)
            raise
