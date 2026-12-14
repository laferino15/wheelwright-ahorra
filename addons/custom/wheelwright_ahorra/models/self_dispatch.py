"""Toma voluntaria de repartos y barrera de retiro de la compra completa."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class CourierDecline(models.Model):
    _name = 'wah.courier.decline'
    _description = 'Pedido rechazado por un repartidor'

    order_id = fields.Many2one('sale.order', required=True, readonly=True, ondelete='cascade')
    courier_id = fields.Many2one('wah.courier', required=True, readonly=True, ondelete='cascade')
    website_id = fields.Many2one(related='order_id.website_id', store=True)
    company_id = fields.Many2one(related='order_id.company_id', store=True)
    _one_decline = models.Constraint('UNIQUE(order_id,courier_id)', 'El rechazo ya fue registrado.')

    @api.model_create_multi
    def create(self, vals):
        if not self.env.su:
            raise AccessError('Rechazá el pedido desde Mi reparto.')
        return super().create(vals)

    def write(self, vals):
        raise AccessError('Los rechazos se conservan en el historial.')

    def unlink(self):
        if not self.env.su:
            raise AccessError('Los rechazos se conservan en el historial.')
        return super().unlink()


class Order(models.Model):
    _inherit = 'sale.order'

    wah_readiness_revision = fields.Integer(default=0, copy=False, readonly=True,
        groups='product.group_product_manager')

    def _wah_touch_readiness(self):
        if self:
            self.env.cr.execute('UPDATE sale_order SET wah_readiness_revision=COALESCE(wah_readiness_revision,0)+1 WHERE id IN %s',
                                (tuple(sorted(self.ids)),))
            self.invalidate_recordset(['wah_readiness_revision'])

    @api.model
    def _wah_active_courier(self, website):
        courier = self.env['wah.courier'].sudo().search([
            ('user_id', '=', self.env.uid), ('active', '=', True)], limit=1)
        if not self.env.user.active or not courier or website.company_id not in self.env.user.company_ids:
            raise AccessError('Necesitás una cuenta de repartidor activa para este sitio.')
        return courier

    @api.model
    def _wah_available_domain(self, website):
        courier = self._wah_active_courier(website)
        rejected = self.env['wah.courier.decline'].sudo().search([
            ('courier_id', '=', courier.id), ('website_id', '=', website.id)]).mapped('order_id').ids
        return [('website_id', '=', website.id), ('company_id', '=', website.company_id.id),
                ('state', '=', 'sale'), ('wah_route_state', '=', 'pending'),
                ('wah_courier_id', '=', False), ('wah_preparation_ids', '!=', False), ('id', 'not in', rejected)]

    def _wah_choose_available(self, website, decision):
        self.ensure_one()
        courier = self._wah_active_courier(website)
        # La fila del pedido es el árbitro único. Una escritura concurrente provoca
        # el reintento transaccional nativo de Odoo, que vuelve a comprobar el dueño.
        self.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE', (self.id,))
        order = self.sudo()
        order.invalidate_recordset()
        self.env.cr.execute('SELECT id FROM wah_courier WHERE id=%s FOR SHARE', (courier.id,))
        courier.invalidate_recordset()
        if not courier.active or courier.user_id.id != self.env.uid:
            raise AccessError('La cuenta de repartidor ya no está habilitada.')
        if order.website_id != website or order.company_id != website.company_id or order.state != 'sale':
            raise AccessError('El pedido no pertenece a este sitio o ya está cerrado.')
        if decision == 'accept' and order.wah_route_state == 'assigned' and order.wah_courier_id == courier:
            return True
        if order.wah_route_state != 'pending' or order.wah_courier_id or not order.wah_preparation_ids:
            raise ValidationError('Este pedido ya no está disponible. Otro repartidor pudo haberlo tomado.')
        declines = self.env['wah.courier.decline'].sudo()
        declined = declines.search([('order_id', '=', order.id), ('courier_id', '=', courier.id)], limit=1)
        if decision == 'reject':
            if not declined:
                declines.create({'order_id': order.id, 'courier_id': courier.id})
                order._wah_dispatch_event('%s rechazó el pedido disponible.' % courier.name)
            return True
        if decision != 'accept' or declined:
            raise ValidationError('El pedido fue rechazado por tu cuenta o la acción no es válida.')
        order.write({'wah_courier_id': courier.id})
        order.action_wah_assign()
        self._wah_courier_action(website, 'accept')
        order._wah_dispatch_event('Asignación automática: %s tomó el pedido desde Mi reparto.' % courier.name)
        order._wah_notify_pickup_ready()
        for prep in order.wah_preparation_ids:
            self.env['wah.notice']._emit(prep.merchant_id.owner_id, website,
                'taken/%s/%s/%s' % (order.id, courier.id, prep.id), 'Repartidor asignado',
                '%s · %s tomó la compra. El retiro se habilita cuando todos los locales estén listos.' % (order.name, courier.name),
                'merchant', order, prep)
        return True

    def _wah_pickup_readiness(self):
        self.ensure_one()
        order = self.sudo()
        preps = order.wah_preparation_ids.filtered(lambda p: p.state != 'cancelled')
        preps.invalidate_recordset(['state'])
        ready = len(preps.filtered(lambda p: p.state in ('ready', 'collected', 'delivered')))
        issues = self.env['wah.incident'].sudo().search_count([('order_id', '=', order.id), ('state', '=', 'open')])
        return {'ready': ready, 'total': len(preps), 'all_ready': bool(preps) and ready == len(preps) and not issues,
                'can_pickup': bool(preps) and ready == len(preps) and not issues and order.state == 'sale'
                    and order.wah_route_state == 'assigned' and bool(order.wah_courier_id.active)}

    def _wah_require_all_ready(self):
        self.ensure_one()
        self.sudo()._wah_lock_dispatch()
        if not self._wah_pickup_readiness()['can_pickup']:
            raise ValidationError('El retiro se habilita cuando todos los comercios estén listos, sin incidencias pendientes y con un repartidor activo asignado.')

    def _wah_notify_pickup_ready(self):
        for order in self.sudo():
            if not order._wah_pickup_readiness()['can_pickup']:
                continue
            courier = order.wah_courier_id
            self.env['wah.notice']._emit(courier.user_id, order.website_id,
                'pickup-ready/%s/%s' % (order.id, courier.id), 'Ya podés retirar la compra completa',
                '%s · Todos los comercios terminaron de preparar su parte. Ya podés pasar a retirar.' % order.name,
                'courier', order)

    def action_confirm(self):
        pending = self.filtered(lambda o: o.state in ('draft', 'sent'))
        result = super().action_confirm()
        for order in pending.sudo().filtered(lambda o: o.website_id and o.state == 'sale' and not o.wah_courier_id):
            couriers = self.env['wah.courier'].sudo().search([('active', '=', True), ('user_id.active', '=', True),
                ('user_id.company_ids', 'in', order.company_id.ids)])
            self.env['wah.notice']._emit(couriers.mapped('user_id'), order.website_id,
                'available/%s' % order.id, 'Nuevo pedido disponible',
                '%s · Podés tomarlo mientras los comercios preparan los productos.' % order.name,
                'courier', order)
        return result

    def action_wah_assign(self):
        result = super().action_wah_assign()
        self._wah_notify_pickup_ready()
        return result

    def write(self, values):
        if 'wah_readiness_revision' in values and not self.env.su:
            raise AccessError('La revisión de preparación es interna.')
        result = super().write(values)
        if 'wah_courier_id' in values:
            self._wah_notify_pickup_ready()
        return result

    def _wah_courier_summary(self, website, detail=False):
        result = super()._wah_courier_summary(website, detail=detail)
        result.update(self._wah_pickup_readiness())
        return result


class Preparation(models.Model):
    _inherit = 'wah.preparation'

    def _transition(self, target, source, timestamp, manager_only=False):
        if target in ('ready', 'collected'):
            self.check_access('write')
            orders = self.sudo().mapped('order_id')
            orders._wah_lock_dispatch()
            # FOR UPDATE sin escritura no renueva snapshots REPEATABLE READ.
            # La revisión obliga a reintentar si otro local acaba de terminar.
            orders._wah_touch_readiness()
            if target == 'collected':
                for order in orders:
                    order._wah_require_all_ready()
        result = super()._transition(target, source, timestamp, manager_only)
        if target == 'ready':
            self.sudo().mapped('order_id')._wah_notify_pickup_ready()
        return result

    def action_request_pickup(self):
        order = self._wah_lock_merchant_pickup()
        order._wah_require_all_ready()
        return super().action_request_pickup()


class Incident(models.Model):
    _inherit = 'wah.incident'

    @api.model
    def _report(self, order, website, kind, reason, preparation=None, line=None, quantity=0):
        incident = super()._report(order, website, kind, reason, preparation, line, quantity)
        incident.sudo().order_id._wah_touch_readiness()
        return incident

    def _resolve(self, action, reason, day=None, window=None):
        result = super()._resolve(action, reason, day, window)
        self.order_id._wah_touch_readiness()
        self.order_id._wah_notify_pickup_ready()
        return result
