from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .delivery_windows import LOCAL_TZ, START_HOURS


class Merchant(models.Model):
    _inherit = 'wah.merchant'

    preparation_minutes = fields.Integer(string='Plazo de preparación (minutos)', default=30, required=True)

    @api.constrains('preparation_minutes')
    def _check_preparation_minutes(self):
        if any(not 1 <= merchant.preparation_minutes <= 1440 for merchant in self):
            raise ValidationError('El plazo debe ser de entre 1 y 1440 minutos.')


class Preparation(models.Model):
    _inherit = 'wah.preparation'

    preparation_minutes = fields.Integer(default=30, readonly=True)
    preparation_start = fields.Datetime(compute='_compute_preparation_deadline', store=True)
    preparation_deadline = fields.Datetime(compute='_compute_preparation_deadline', store=True, index=True)
    preparation_delay = fields.Char(readonly=True, copy=False)
    preparation_alerted_deadline = fields.Datetime(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            merchant = self.env['wah.merchant'].sudo().browse(vals.get('merchant_id'))
            vals['preparation_minutes'] = merchant.preparation_minutes or 30
        return super().create(vals_list)

    @api.depends('placed_at', 'preparation_minutes', 'order_id.wah_delivery_date', 'order_id.wah_delivery_window')
    def _compute_preparation_deadline(self):
        for prep in self:
            order = prep.sudo().order_id
            start = prep.placed_at
            deadline = start + timedelta(minutes=prep.preparation_minutes or 30)
            hour = START_HOURS.get(order.wah_delivery_window)
            if hour is not None and order.wah_delivery_date:
                local_slot = LOCAL_TZ.localize(datetime.combine(order.wah_delivery_date, time(hour)))
                slot = local_slot.astimezone(pytz.UTC).replace(tzinfo=None)
                deadline = max(start, slot - timedelta(minutes=30))
                start = max(start, deadline - timedelta(minutes=prep.preparation_minutes or 30))
            prep.preparation_start = start
            prep.preparation_deadline = deadline

    def _wah_timing(self):
        self.ensure_one()
        def local(value):
            return pytz.UTC.localize(value).astimezone(LOCAL_TZ).strftime('%d/%m %H:%M') if value else ''
        pending = self.state in ('received', 'preparing')
        return {'start': local(self.preparation_start), 'deadline': local(self.preparation_deadline),
                'late': bool(pending and self.preparation_deadline and self.preparation_deadline <= fields.Datetime.now()),
                'delay': self.preparation_delay or ''}

    def _wah_notice_delay(self, expired=False):
        self.ensure_one()
        order = self.sudo().order_id
        company = order.company_id
        managers = self.env['res.users'].sudo().search([
            ('active', '=', True), ('share', '=', False), ('company_ids', 'in', company.ids),
            ('all_group_ids', 'in', self.env.ref('product.group_product_manager').ids)])
        suffix = 'expired' if expired else 'reported'
        key = 'prep-deadline/%s/%s/%s' % (self.id, self.preparation_deadline, suffix)
        title = 'Plazo de preparación vencido' if expired else 'Demora informada por el comercio'
        detail = 'El comercio todavía está preparando.' if expired else self.preparation_delay
        self.env['wah.notice']._emit(managers, self.website_id, key, title,
            '%s · %s · %s' % (self.reference, self.store_name, detail), 'admin', order, self)

    def _wah_report_delay(self, reason):
        self.ensure_one()
        self.check_access('write')
        if self.merchant_id.owner_id.id != self.env.uid:
            raise AccessError('La preparación pertenece a otro comercio.')
        self.sudo().order_id._wah_lock_dispatch()
        self.invalidate_recordset()
        if self.state not in ('received', 'preparing'):
            raise ValidationError('Este comercio ya terminó de preparar el pedido.')
        reason = (reason or '').strip()
        if not 5 <= len(reason) <= 200:
            raise ValidationError('Ingresá un motivo de entre 5 y 200 caracteres.')
        self.sudo().write({'preparation_delay': reason})
        self.sudo()._wah_notice_delay()

    @api.model
    def _cron_wah_preparation_deadlines(self):
        candidates = self.sudo().search([
            ('state', 'in', ('received', 'preparing')), ('order_id.state', '=', 'sale'),
            ('preparation_deadline', '<=', fields.Datetime.now())])
        for prep in candidates:
            if prep.preparation_alerted_deadline != prep.preparation_deadline:
                prep._wah_notice_delay(expired=True)
                prep.write({'preparation_alerted_deadline': prep.preparation_deadline})


class Order(models.Model):
    _inherit = 'sale.order'

    def _wah_courier_summary(self, website, detail=False):
        result = super()._wah_courier_summary(website, detail=detail)
        if detail:
            timings = {prep.id: prep._wah_timing() for prep in self.sudo().wah_preparation_ids}
            for pickup in result['pickups']:
                pickup['timing'] = timings[pickup['id']]
        return result
