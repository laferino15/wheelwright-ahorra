"""Incidencias operativas sin alterar importes ni dar acceso general a pedidos."""
import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class Incident(models.Model):
    _name = 'wah.incident'
    _description = 'Incidencia de preparación o entrega'
    _order = 'id desc'

    order_id = fields.Many2one('sale.order', required=True, ondelete='cascade', readonly=True)
    reference = fields.Char(related='order_id.name', store=True)
    preparation_id = fields.Many2one('wah.preparation', ondelete='cascade', readonly=True)
    line_id = fields.Many2one('wah.preparation.line', ondelete='restrict', readonly=True)
    website_id = fields.Many2one('website', required=True, readonly=True)
    company_id = fields.Many2one(related='website_id.company_id', store=True)
    reporter_id = fields.Many2one('res.users', required=True, readonly=True, ondelete='restrict')
    kind = fields.Selection([('shortage', 'Faltante'), ('failed', 'Entrega fallida')], required=True, readonly=True)
    quantity = fields.Float(string='Cantidad faltante', readonly=True)
    reason = fields.Text(string='Motivo', required=True, readonly=True)
    state = fields.Selection([('open', 'Pendiente'), ('resolved', 'Resuelta')], default='open', readonly=True)
    resolution = fields.Text(string='Resolución', readonly=True)
    resolved_at = fields.Datetime(readonly=True)
    resolved_by = fields.Many2one('res.users', readonly=True)

    @api.model_create_multi
    def create(self, values):
        if not self.env.su:
            raise AccessError('Informá la incidencia desde el pedido asignado.')
        return super().create(values)

    def write(self, values):
        if not self.env.su:
            raise AccessError('Usá las acciones de resolución de incidencias.')
        return super().write(values)

    def unlink(self):
        if not self.env.su:
            raise AccessError('Las incidencias se conservan en el historial.')
        return super().unlink()

    @api.model
    def _reason(self, reason):
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 1000:
            raise ValidationError('Escribí un motivo de entre 5 y 1000 caracteres.')
        return reason.strip()

    @api.model
    def _report(self, order, website, kind, reason, preparation=None, line=None, quantity=0):
        reason = self._reason(reason)
        uid = self.env.uid
        if kind == 'shortage':
            preparation.check_access('write')
            if preparation.merchant_id.owner_id.id != uid or preparation.website_id != website:
                raise AccessError('Esta preparación no pertenece a tu comercio.')
            order = preparation.sudo().order_id
            order._wah_lock_dispatch()
            preparation.invalidate_recordset()
            if preparation.state not in ('received', 'preparing', 'ready'):
                raise ValidationError('Solo podés informar faltantes antes del retiro.')
            if not line or line not in preparation.line_ids or not math.isfinite(quantity) or not 0 < quantity <= line.quantity:
                raise ValidationError('Elegí un producto del pedido y una cantidad válida.')
        elif kind == 'failed':
            order = order._wah_lock_courier_portal(website)
            if order.wah_route_state != 'on_way' or not order.wah_courier_accepted_at:
                raise ValidationError('Aceptá el recorrido y registrá la salida antes de informar una entrega fallida.')
        else:
            raise ValidationError('Tipo de incidencia inválido.')
        existing = self.sudo().search([('order_id', '=', order.id), ('kind', '=', kind),
                                      ('line_id', '=', line.id if line else False), ('state', '=', 'open')], limit=1)
        if existing:
            return existing
        incident = self.sudo().create({'order_id': order.id, 'website_id': website.id, 'reporter_id': uid,
            'kind': kind, 'reason': reason, 'preparation_id': preparation.id if preparation else False,
            'line_id': line.id if line else False, 'quantity': quantity})
        order._wah_dispatch_event('Incidencia %s: %s. %s' % (incident.id, dict(self._fields['kind'].selection)[kind], reason))
        incident._notify('report', 'Un pedido necesita atención', 'Se informó una incidencia. La administración coordinará la solución.')
        return incident

    def _notify(self, event, title, body):
        self.ensure_one()
        order = self.sudo().order_id
        recipients = [(order.partner_id.user_ids, 'buyer')]
        if event == 'report':
            managers = self.env['res.users'].sudo().search([
                ('active', '=', True), ('share', '=', False),
                ('company_ids', 'in', self.company_id.ids),
                ('all_group_ids', 'in', self.env.ref('product.group_product_manager').ids)])
            recipients.append((managers, 'admin'))
        if self.preparation_id:
            recipients.append((self.preparation_id.merchant_id.owner_id, 'merchant'))
        if order.wah_courier_id.active:
            recipients.append((order.wah_courier_id.user_id, 'courier'))
        for users, kind in recipients:
            self.env['wah.notice']._emit(users, self.website_id, 'incident/%s/%s/%s' % (self.id, event, kind),
                title, body, kind, order, self.preparation_id)

    def _resolve(self, action, reason, day=None, window=None):
        self.ensure_one()
        if not self.env.user._is_internal() or not self.env.user.has_group('product.group_product_manager'):
            raise AccessError('La administración debe resolver la incidencia.')
        self.check_access('read')
        reason = self._reason(reason)
        order = self.order_id
        order._wah_lock_dispatch()
        self.invalidate_recordset()
        if self.state != 'open':
            raise ValidationError('La incidencia ya fue resuelta.')
        with self.env.cr.savepoint():
            targets = self.search([('order_id', '=', order.id), ('state', '=', 'open')]) if action == 'cancel' else self
            if action == 'cancel' and self.kind == 'shortage':
                order._action_cancel()
            elif action == 'available' and self.kind == 'shortage':
                if order.state != 'sale' or self.preparation_id.state not in ('received', 'preparing', 'ready'):
                    raise ValidationError('El pedido ya no permite resolver este faltante.')
                # Solo se confirma disponibilidad del producto original. No hay sustitución implícita.
            elif action == 'retry' and self.kind == 'failed':
                if order.wah_route_state != 'on_way' or order.wah_collection_state == 'collected':
                    raise ValidationError('Solo se reprograman entregas en camino sin cobro registrado.')
                if not order._wah_window_is_available(day, window):
                    raise ValidationError('Elegí una fecha y franja futura disponibles.')
                order.sudo().write({'wah_route_state': 'assigned', 'wah_departed_at': False})
                order.write({'wah_delivery_date': day, 'wah_delivery_window': window})
            else:
                raise ValidationError('Elegí una resolución válida para esta incidencia.')
            targets.sudo().write({'state': 'resolved', 'resolution': reason, 'resolved_at': fields.Datetime.now(), 'resolved_by': self.env.uid})
            order._wah_dispatch_event('Incidencia %s resuelta (%s): %s' % (self.id, action, reason))
            for incident in targets:
                incident._notify('resolved', 'Incidencia resuelta', 'La administración resolvió la incidencia del pedido. Revisá su estado actualizado.')
        return True


class Preparation(models.Model):
    _inherit = 'wah.preparation'

    def _transition(self, target, source, timestamp, manager_only=False):
        if target in ('ready', 'collected'):
            self.check_access('write')
            # Serializar con los reportes y cancelaciones tomando siempre primero el pedido.
            self.sudo().mapped('order_id')._wah_lock_dispatch()
            if self.env['wah.incident'].sudo().search_count([('preparation_id', 'in', self.ids), ('state', '=', 'open')]):
                raise ValidationError('Hay un faltante pendiente. La administración debe resolverlo antes del retiro.')
        return super()._transition(target, source, timestamp, manager_only)


class Order(models.Model):
    _inherit = 'sale.order'

    def _action_cancel(self):
        result = super()._action_cancel()
        incidents = self.env['wah.incident'].sudo().search([('order_id', 'in', self.ids), ('state', '=', 'open')])
        incidents.write({'state': 'resolved', 'resolution': 'Pedido cancelado antes del retiro.',
                         'resolved_at': fields.Datetime.now(), 'resolved_by': self.env.uid})
        for incident in incidents:
            incident._notify('resolved', 'Pedido cancelado', 'La compra fue cancelada antes del retiro. La incidencia quedó cerrada.')
        return result

    def _wah_check_incidents(self):
        self._wah_lock_dispatch()
        if self.env['wah.incident'].sudo().search_count([('order_id', 'in', self.ids), ('state', '=', 'open')]):
            raise ValidationError('El pedido tiene una incidencia pendiente. Resolvela antes de continuar.')

    def action_wah_dispatch(self):
        self._wah_check_incidents()
        return super().action_wah_dispatch()

    def action_wah_deliver(self):
        self._wah_check_incidents()
        return super().action_wah_deliver()

    def _wah_register_collection(self, method, amount, received, reference):
        self._wah_check_incidents()
        return super()._wah_register_collection(method, amount, received, reference)


class Notice(models.Model):
    _inherit = 'wah.notice'

    kind = fields.Selection(selection_add=[('admin', 'Administración')], ondelete={'admin': 'cascade'})
