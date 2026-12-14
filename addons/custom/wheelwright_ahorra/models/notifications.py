"""Avisos privados y transaccionales; no envía correo ni WhatsApp."""
from psycopg2.errors import UniqueViolation
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class Notice(models.Model):
    _name = 'wah.notice'
    _description = 'Aviso privado de wheel-ahorra'
    _order = 'create_date desc, id desc'

    recipient_id = fields.Many2one('res.users', required=True, readonly=True, index=True, ondelete='cascade')
    website_id = fields.Many2one('website', required=True, readonly=True, ondelete='cascade')
    company_id = fields.Many2one(related='website_id.company_id', store=True)
    title = fields.Char(required=True, readonly=True)
    body = fields.Char(readonly=True)
    event_key = fields.Char(required=True, readonly=True)
    kind = fields.Selection([('buyer','Compra'),('merchant','Comercio'),('courier','Reparto')], required=True, readonly=True)
    order_id = fields.Many2one('sale.order', readonly=True, ondelete='cascade')
    preparation_id = fields.Many2one('wah.preparation', readonly=True, ondelete='cascade')
    is_read = fields.Boolean(default=False, readonly=True, index=True)
    read_at = fields.Datetime(readonly=True)
    _one_event = models.Constraint('UNIQUE(recipient_id,event_key)', 'El aviso ya fue generado para esta cuenta.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError('Los avisos se generan desde las operaciones del sistema.')
        return super().create(vals_list)

    def write(self, values):
        if not self.env.su:
            raise AccessError('Usá las acciones de tus avisos para marcarlos como leídos.')
        return super().write(values)

    def unlink(self):
        if not self.env.su:
            raise AccessError('Los avisos no se eliminan desde el portal.')
        return super().unlink()

    @api.model
    def _emit(self, users, website, key, title, body, kind, order, preparation=False):
        # Private helper, never exposed as RPC. Recipients are derived by the hooks below.
        for user in users.sudo().filtered('active'):
            domain = [('recipient_id','=',user.id),('event_key','=',key)]
            if self.sudo().search_count(domain):
                continue
            try:
                with self.env.cr.savepoint():
                    self.sudo().create({'recipient_id':user.id,'website_id':website.id,'event_key':key,
                        'title':title,'body':body,'kind':kind,'order_id':order.id,
                        'preparation_id':preparation.id if preparation else False})
            except UniqueViolation:
                # A simultaneous retry may have committed the same event.
                pass

    def _mark_read(self):
        if any(n.recipient_id.id != self.env.uid for n in self.sudo()):
            raise AccessError('Este aviso no pertenece a tu cuenta.')
        self.filtered(lambda n:not n.is_read).sudo().write({'is_read':True,'read_at':fields.Datetime.now()})


class Preparation(models.Model):
    _inherit = 'wah.preparation'

    @api.model_create_multi
    def create(self, vals_list):
        preparations = super().create(vals_list)
        for prep in preparations.sudo():
            if prep.merchant_id and prep.order_id.state == 'sale':
                self.env['wah.notice']._emit(prep.merchant_id.owner_id,prep.website_id,
                    'preparation/%s/new' % prep.id,'Nuevo pedido para tu local',
                    '%s · Prepará los productos de tu local: %s' % (prep.reference, '; '.join('%g %s · %s' % (line.quantity, line.uom_name, line.name) for line in prep.line_ids)),'merchant',prep.order_id,prep)
        return preparations

    def _transition(self, target, source, timestamp, manager_only=False):
        changed = {p.id:p.state != target for p in self.sudo()}
        result = super()._transition(target,source,timestamp,manager_only=manager_only)
        for prep in self.sudo().filtered(lambda p:changed.get(p.id)):
            order = prep.order_id
            if target in ('preparing','ready'):
                title = 'Tu pedido está en preparación' if target == 'preparing' else 'Un local tiene tu pedido listo'
                self.env['wah.notice']._emit(order.partner_id.user_ids,prep.website_id,
                    'preparation/%s/%s' % (prep.id,target),title,
                    '%s · %s' % (order.name,prep.store_name),'buyer',order)
            if target == 'collected':
                self.env['wah.notice']._emit(prep.merchant_id.owner_id,prep.website_id,
                    'preparation/%s/collected' % prep.id,'Retiro registrado',
                    '%s · El retiro de los productos de tu local quedó registrado.' % order.name,'merchant',order,prep)
        return result


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _wah_notice_buyer(self, suffix, title, body):
        for order in self.sudo().filtered('website_id'):
            self.env['wah.notice']._emit(order.partner_id.user_ids,order.website_id,
                'order/%s/%s' % (order.id,suffix),title,order.name+' · '+body,'buyer',order)

    def action_confirm(self):
        pending = self.filtered(lambda o:o.state not in ('sale','cancel'))
        result = super().action_confirm()
        pending._wah_notice_buyer('confirmed','Compra confirmada','Los comercios recibieron tu pedido para preparar.')
        return result

    def _wah_notice_assignment(self, old_user=False):
        for order in self.sudo().filtered(lambda o:o.website_id and o.wah_route_state == 'assigned'):
            event = order.wah_route_event_ids[:1]
            if not event:
                continue
            self.env['wah.notice']._emit(order.wah_courier_id.user_id,order.website_id,
                'assignment/%s' % event.id,'Tenés un reparto asignado',
                '%s · Revisá los locales y el estado de preparación.' % order.name,'courier',order)
            if old_user and old_user != order.wah_courier_id.user_id:
                self.env['wah.notice']._emit(old_user,order.website_id,'reassigned/%s' % event.id,
                    'Un recorrido cambió de repartidor',order.name+' · Ya no está asignado a tu cuenta.','courier',order)

    def write(self, values):
        old_users = {o.id:o.wah_courier_id.user_id for o in self.sudo()} if 'wah_courier_id' in values else {}
        result = super().write(values)
        for order in self.sudo():
            if order.id in old_users and old_users[order.id] != order.wah_courier_id.user_id:
                order._wah_notice_assignment(old_users[order.id])
        return result

    def action_wah_assign(self):
        old = {o.id:o.wah_route_state for o in self.sudo()}
        result = super().action_wah_assign()
        self.filtered(lambda o:old[o.id] == 'pending')._wah_notice_assignment()
        return result

    def action_wah_dispatch(self):
        changed = self.filtered(lambda o:o.wah_route_state != 'on_way')
        result = super().action_wah_dispatch()
        changed._wah_notice_buyer('on_way','Tu compra está en camino','El repartidor salió con la compra completa.')
        return result

    def action_wah_deliver(self):
        changed = self.filtered(lambda o:o.wah_route_state != 'delivered')
        result = super().action_wah_deliver()
        changed._wah_notice_buyer('delivered','Entrega registrada','La entrega quedó registrada. El cobro se informa por separado.')
        for order in changed.sudo():
            for prep in order.wah_preparation_ids:
                self.env['wah.notice']._emit(prep.merchant_id.owner_id,order.website_id,
                    'preparation/%s/delivered' % prep.id,'Pedido entregado al cliente',
                    order.name+' · La entrega de la compra quedó registrada.','merchant',order,prep)
        return result

    def _wah_register_collection(self, method, amount, received, reference):
        receipt = super()._wah_register_collection(method,amount,received,reference)
        self._wah_notice_buyer('receipt/%s' % receipt.id,'Cobro registrado','Se registró el cobro completo de tu compra.')
        return receipt

    def _action_cancel(self):
        changed = self.filtered(lambda o:o.state != 'cancel')
        result = super()._action_cancel()
        changed._wah_notice_buyer('cancelled','Pedido cancelado','La compra fue cancelada antes del retiro.')
        for order in changed.sudo().filtered('website_id'):
            for prep in order.wah_preparation_ids:
                self.env['wah.notice']._emit(prep.merchant_id.owner_id,order.website_id,
                    'preparation/%s/cancelled' % prep.id,'Pedido cancelado',
                    order.name+' · No prepares ni entregues estos productos.','merchant',order,prep)
            self.env['wah.notice']._emit(order.wah_courier_id.user_id,order.website_id,
                'order/%s/cancelled/courier' % order.id,'Recorrido cancelado',
                order.name+' · No continúes con este recorrido.','courier',order)
        return result


class Collection(models.Model):
    _inherit = 'wah.collection'

    def _void(self, reason):
        result = super()._void(reason)
        for receipt in self:
            receipt.order_id._wah_notice_buyer('receipt/%s/void' % receipt.id,
                'Se anuló un registro de cobro','Revisá el estado del pedido. Esta anulación no realiza un reintegro de dinero.')
        return result
