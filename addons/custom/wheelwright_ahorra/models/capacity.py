from odoo import api, fields, models
from odoo.exceptions import ValidationError, AccessError
from .delivery_windows import WINDOWS


def lock_slot(env, website_id, day, window):
    # Odoo usa REPEATABLE READ: un advisory lock solo no renueva el snapshot.
    # Una escritura real fuerza SerializationFailure en snapshots viejos; el
    # reintento transaccional nativo de Odoo vuelve a contar con datos actuales.
    env.cr.execute('UPDATE website SET wah_capacity_revision=COALESCE(wah_capacity_revision,0)+1 WHERE id=%s', (website_id,))
    env['website'].browse(website_id).invalidate_recordset(['wah_capacity_revision'])


class Website(models.Model):
    _inherit = 'website'

    wah_capacity_revision = fields.Integer(default=0, copy=False, groups='product.group_product_manager')


class Capacity(models.Model):
    _name = 'wah.delivery.capacity'
    _description = 'Cupo de entregas por fecha y franja'
    _order = 'day, window'

    website_id = fields.Many2one('website', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='website_id.company_id', store=True)
    day = fields.Date(string='Fecha', required=True)
    window = fields.Selection(WINDOWS, string='Franja', required=True)
    limit = fields.Integer(string='Máximo de pedidos (0 cierra la franja)', required=True)
    _one_slot = models.Constraint('UNIQUE(website_id, day, "window")', 'Ya existe un cupo para esa fecha y franja.')

    @api.constrains('limit')
    def _check_limit(self):
        if any(r.limit < 0 for r in self):
            raise ValidationError('El cupo no puede ser negativo.')

    @api.model_create_multi
    def create(self, values):
        for val in sorted(values, key=lambda v: (v.get('website_id', 0), str(v.get('day', '')), v.get('window', ''))):
            lock_slot(self.env, val.get('website_id'), val.get('day'), val.get('window'))
        return super().create(values)

    def write(self, values):
        if {'website_id', 'day', 'window'} & values.keys():
            raise ValidationError('La fecha y franja de un cupo son inalterables. Creá otro cupo.')
        for r in self.sorted('id'):
            lock_slot(self.env, r.website_id.id, r.day, r.window)
        return super().write(values)

    def unlink(self):
        raise AccessError('Para cerrar una franja, fijá su cupo en cero.')


class Order(models.Model):
    _inherit = 'sale.order'

    def _wah_slot_free(self, day, window):
        self.ensure_one()
        cap = self.env['wah.delivery.capacity'].sudo().search([
            ('website_id', '=', self.website_id.id), ('day', '=', day), ('window', '=', window)], limit=1)
        if not cap:
            return True  # Sin configuración se conserva el funcionamiento previo.
        occupied = self.sudo().search_count([('website_id', '=', self.website_id.id),
            ('wah_delivery_date', '=', day), ('wah_delivery_window', '=', window),
            ('state', '=', 'sale'), ('id', '!=', self.id)])
        return occupied < cap.limit

    def _wah_has_valid_delivery_window(self):
        return super()._wah_has_valid_delivery_window() and self._wah_slot_free(self.wah_delivery_date, self.wah_delivery_window)

    def _wah_lock_check_capacity(self):
        for order in self.sorted('id'):
            if order.website_id and order.wah_delivery_date and order.wah_delivery_window:
                lock_slot(self.env, order.website_id.id, order.wah_delivery_date, order.wah_delivery_window)
                if not order._wah_slot_free(order.wah_delivery_date, order.wah_delivery_window):
                    raise ValidationError('La franja elegida está completa o cerrada. Elegí otra fecha u horario.')

    def action_confirm(self):
        candidates = self.filtered(lambda o: o.state in ('draft', 'sent'))
        slots = {(o.website_id.id, str(o.wah_delivery_date), o.wah_delivery_window)
                 for o in candidates if o.website_id and o.wah_delivery_date and o.wah_delivery_window}
        for site, day, window in sorted(slots):
            lock_slot(self.env, site, day, window)
        for order in candidates.sorted('id'):
            order._wah_lock_check_capacity()
            # Confirmar uno por vez para que el siguiente cuente el lugar recién ocupado.
            super(Order, order).action_confirm()
        return True

    def write(self, values):
        if not {'wah_delivery_date', 'wah_delivery_window'} & values.keys():
            return super().write(values)
        with self.env.cr.savepoint():
            if self:
                self.env.cr.execute('SELECT id FROM sale_order WHERE id IN %s ORDER BY id FOR UPDATE', (tuple(sorted(self.ids)),))
            result = super().write(values)
            self.filtered(lambda o: o.state == 'sale')._wah_lock_check_capacity()
            return result
