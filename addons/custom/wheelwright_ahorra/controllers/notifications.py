from odoo import http
from odoo.http import request
from werkzeug.exceptions import NotFound
from odoo.addons.portal.controllers.portal import pager as portal_pager


class Notifications(http.Controller):
    def _domain(self):
        return [('recipient_id','=',request.env.uid),('website_id','=',request.website.id)]

    def _own(self, notice_id):
        notice = request.env['wah.notice'].search(self._domain()+[('id','=',notice_id)],limit=1)
        if not notice:
            raise NotFound()
        return notice

    def _layout(self):
        user = request.env.user
        if user._is_internal() and user.has_group('product.group_product_manager'):
            return 'wheelwright_ahorra.admin_layout'
        if request.env['wah.courier'].sudo().search_count([('user_id','=',user.id),('active','=',True)]):
            return 'wheelwright_ahorra.courier_layout'
        if request.env['wah.merchant'].sudo().search_count([('owner_id','=',user.id),('website_id','=',request.website.id)]):
            return 'wheelwright_ahorra.merchant_layout'
        return 'website.layout'

    def _target(self, notice):
        order = notice.sudo().order_id
        uid = request.env.uid
        if notice.kind == 'admin':
            user = request.env.user
            if not user._is_internal() or not user.has_group('product.group_product_manager'):
                return '/mis-avisos'
            if notice.event_key.startswith('prep-deadline/') and notice.preparation_id:
                return '/mi-administracion/preparaciones/%s' % notice.preparation_id.id
            return '/mis-incidencias'
        if order and order.website_id != request.website:
            return '/mis-avisos'
        if notice.kind == 'courier':
            if notice.event_key.startswith('available/'):
                active = request.env['wah.courier'].sudo().search_count([('user_id','=',uid),('active','=',True)])
                return '/mi-reparto/disponibles' if active else '/mis-avisos'
            if order and order.wah_courier_id.user_id.id == uid and order.wah_courier_id.active and order.state == 'sale' and order.wah_route_state != 'cancelled':
                return '/mi-reparto/%s' % order.id
            active = request.env['wah.courier'].sudo().search_count([('user_id','=',uid),('active','=',True)])
            return '/mi-reparto' if active else '/mis-avisos'
        if notice.kind == 'merchant':
            prep = notice.sudo().preparation_id
            if prep and prep.merchant_id.owner_id.id == uid:
                return '/mi-comercio/pedidos/%s' % prep.id
            return '/mi-comercio'
        return '/my/orders/%s' % order.id if order and uid in order.partner_id.user_ids.ids else '/my/orders'

    @http.route(['/mis-avisos','/mis-avisos/page/<int:page>'],type='http',auth='user',website=True,methods=['GET'])
    def notices(self,page=1,status='all',**kw):
        status = status if status in ('all','unread','read') else 'all'
        domain = self._domain()
        if status != 'all':
            domain += [('is_read','=',status == 'read')]
        records = request.env['wah.notice']
        total = records.search_count(domain)
        pager = portal_pager('/mis-avisos',total=total,page=page,step=20,url_args={'status':status})
        notices = records.search(domain,limit=20,offset=pager['offset'])
        return request.render('wheelwright_ahorra.notifications',{
            'notices':notices,'status':status,'pager':pager,'total':total,
            'notification_layout':self._layout(),'page_name':'notifications'})

    @http.route('/mis-avisos/contador',type='http',auth='user',website=True,methods=['GET'])
    def counter(self,**kw):
        count = request.env['wah.notice'].search_count(self._domain()+[('is_read','=',False)])
        response = request.make_json_response({'unread':count})
        response.headers['Cache-Control']='no-store, private'
        return response

    @http.route('/mis-avisos/<int:notice_id>/abrir',type='http',auth='user',website=True,methods=['GET'])
    def open(self,notice_id,**kw):
        # Opening is read-only; marking read is an explicit CSRF-protected POST.
        return request.redirect(self._target(self._own(notice_id)))

    @http.route('/mis-avisos/<int:notice_id>/leido',type='http',auth='user',website=True,methods=['POST'])
    def mark_read(self,notice_id,**post):
        self._own(notice_id)._mark_read()
        return request.redirect('/mis-avisos')

    @http.route('/mis-avisos/leidos',type='http',auth='user',website=True,methods=['POST'])
    def mark_all(self,**post):
        request.env['wah.notice'].search(self._domain()+[('is_read','=',False)])._mark_read()
        return request.redirect('/mis-avisos')
