import math

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class Order(models.Model):
    _inherit = 'sale.order'

    wah_checkout_provider_id = fields.Many2one('payment.provider', string='Medio elegido al confirmar',
        readonly=True, copy=False, ondelete='restrict')
    wah_cash_change = fields.Monetary(string='Vuelto previsto', compute='_compute_wah_cash_change')

    @api.depends('wah_cash_tendered', 'amount_total', 'wah_checkout_provider_id')
    def _compute_wah_cash_change(self):
        for order in self:
            order.wah_cash_change = (max(0, order.currency_id.round(order.wah_cash_tendered-order.amount_total))
                if order.wah_checkout_provider_id.custom_mode == 'cash_on_delivery' else 0)

    def _wah_validate_cash_input(self, raw):
        self.ensure_one()
        try:
            if isinstance(raw, bool) or raw is None or raw == '':
                raise ValueError()
            amount = float(str(raw).strip().replace(',', '.'))
            if not math.isfinite(amount) or amount <= 0:
                raise ValueError()
            amount = self.currency_id.round(amount)
        except (ValueError, TypeError, OverflowError):
            raise ValidationError('Ingresá con cuánto vas a pagar en efectivo para este pedido.')
        if self.currency_id.compare_amounts(amount, self.amount_total) < 0:
            raise ValidationError('El efectivo indicado debe cubrir el total de la compra actual.')
        return amount


class Transaction(models.Model):
    _inherit = 'payment.transaction'

    wah_cash_tendered = fields.Monetary(string='Efectivo indicado para esta transacción', readonly=True, copy=False)
    wah_cash_total = fields.Monetary(string='Total validado al indicar efectivo', readonly=True, copy=False)

    def _wah_check_cash_snapshot(self):
        for tx in self.filtered(lambda t: t.provider_code == 'custom' and t.provider_id.custom_mode == 'cash_on_delivery'):
            for order in tx.sale_order_ids.filtered(lambda o: o.website_id.wah_local_checkout and o.state in ('draft', 'sent')):
                order._wah_lock_dispatch(require_sale=False)
                order.invalidate_recordset(['amount_total', 'wah_cash_tendered', 'wah_checkout_provider_id'])
                order._wah_validate_cash_input(tx.wah_cash_tendered)
                compare = order.currency_id.compare_amounts
                if (compare(tx.amount, order.amount_total) or compare(tx.wah_cash_total, order.amount_total)
                        or compare(tx.wah_cash_tendered, order.wah_cash_tendered)
                        or order.wah_checkout_provider_id != tx.provider_id):
                    raise ValidationError('La compra o el medio de pago cambió. Volvé al pago e ingresá el efectivo para el pedido actual.')

    def _set_pending(self, *, state_message=None, extra_allowed_states=()):
        self._wah_check_cash_snapshot()
        return super()._set_pending(state_message=state_message, extra_allowed_states=extra_allowed_states)

    def _post_process(self):
        self._wah_check_cash_snapshot()
        return super()._post_process()
