"""Gestión web del marketplace: campos y acciones explícitos, sin elevar permisos."""
import base64
import math
from datetime import datetime

import pytz
from psycopg2 import IntegrityError
from werkzeug.exceptions import NotFound
from odoo import fields, http
from odoo.http import request
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import email_normalize
from odoo.addons.portal.controllers.portal import pager as portal_pager
from .admin_portal import AdminHome


SECTIONS = {
    'comercios': ('wah.merchant', 'Comercios', 'name', ['name', 'owner_id', 'state', 'phone']),
    'productos': ('wah.merchant.product', 'Productos de comercios', 'name', ['name', 'merchant_id', 'price', 'state', 'stock_quantity', 'publication_status']),
    'catalogo': ('product.template', 'Catálogo de la tienda', 'name', ['name', 'list_price', 'is_published']),
    'preparaciones': ('wah.preparation', 'Preparación y retiros', 'reference', ['reference', 'store_name', 'state', 'pickup_requested_at', 'amount_total']),
    'pedidos': ('sale.order', 'Pedidos y reparto', 'name', ['name', 'partner_id', 'wah_delivery_label', 'wah_route_state', 'wah_collection_state', 'amount_total']),
    'repartidores': ('wah.courier', 'Repartidores', 'name', ['name', 'phone', 'user_id', 'active']),
    'ofertas': ('wah.offer', 'Ofertas y promociones', 'name', ['name', 'discount', 'date_start', 'date_end', 'state']),
    'cobros': ('wah.collection', 'Registros de cobro', 'name', ['name', 'order_id', 'method', 'amount', 'state']),
    'liquidaciones': ('wah.settlement', 'Liquidaciones', 'name', ['name', 'merchant_id', 'date_from', 'date_to', 'net_amount', 'state']),
}
ACTION_SECTIONS = dict(zip(
    ['merchant_action', 'merchant_product_action', 'preparation_action', 'dispatch_action', 'courier_action', 'offer_action', 'collection_action', 'settlement_action'],
    ['comercios', 'productos', 'preparaciones', 'pedidos', 'repartidores', 'ofertas', 'cobros', 'liquidaciones']))
FIELD_LABELS = {
    'publication_status':'Estado en tienda', 'name':'Nombre / número', 'owner_id':'Cuenta del dueño', 'state':'Estado', 'phone':'Teléfono',
    'merchant_id':'Comercio', 'price':'Precio final', 'stock_quantity':'Stock disponible',
    'list_price':'Precio base antes de impuestos', 'is_published':'Publicado', 'reference':'Referencia',
    'store_name':'Local', 'pickup_requested_at':'Retiro solicitado', 'amount_total':'Total',
    'partner_id':'Cliente', 'wah_delivery_label':'Entrega prevista', 'wah_route_state':'Reparto',
    'wah_collection_state':'Cobro', 'user_id':'Cuenta vinculada', 'active':'Activo',
    'discount':'Descuento (%)', 'date_start':'Inicio', 'date_end':'Fin', 'order_id':'Pedido',
    'method':'Medio de cobro', 'amount':'Importe', 'date_from':'Entrega desde', 'date_to':'Entrega hasta',
    'net_amount':'Neto al comercio', 'street':'Dirección', 'hours':'Horarios', 'description':'Descripción',
    'commission_rate':'Comisión (%)', 'preparation_deadline':'Hora límite', 'preparation_delay':'Demora informada', 'review_notes':'Observaciones de revisión', 'presentation':'Presentación',
    'available':'Venta habilitada', 'stock_tracking':'Control de cantidad', 'description_sale':'Descripción de venta',
    'website_id':'Sitio', 'merchant_note':'Observación del comercio', 'started_at':'Preparación iniciada',
    'ready_at':'Listo para retirar', 'collected_at':'Retiro / cobro registrado', 'wah_courier_id':'Repartidor',
    'wah_delivery_notes':'Indicaciones de entrega', 'partner_shipping_id':'Destinatario', 'received_amount':'Efectivo recibido',
    'change_amount':'Vuelto', 'actor_id':'Registrado por', 'void_reason':'Motivo de anulación',
    'gross_amount':'Productos con impuestos', 'commission_amount':'Comisión de plataforma',
    'payment_method':'Medio de pago al comercio', 'payment_reference':'Referencia del pago',
    'paid_at':'Pago registrado el', 'cancel_reason':'Motivo de anulación',
}


class AdminManagement(AdminHome):
    def _is_marketplace_admin(self):
        return super()._is_marketplace_admin() and request.website.company_id in request.env.companies

    @http.route()
    def home(self, **kw):
        return super().home(**kw)

    @http.route()
    def admin_home(self, **kw):
        return super().admin_home(**kw)

    def _admin_values(self):
        values = super()._admin_values()
        for item in values['admin_tasks'] + values['admin_modules']:
            action_id = int(item['url'].rsplit('-', 1)[-1])
            for xmlid, section in ACTION_SECTIONS.items():
                if request.env.ref('wheelwright_ahorra.' + xmlid).id == action_id:
                    item['url'] = '/mi-administracion/' + section
                    break
        for task in values['admin_tasks']:
            task['url'] += '?status=' + ('por_cobrar' if task['title'] == 'Entregados por cobrar' else 'pending')
        values['dispatch_url'] = '/mi-administracion/pedidos'
        values['admin_modules'].insert(2, {'title': 'Catálogo de la tienda', 'description': 'Productos publicados y precios base del catálogo.', 'icon': 'fa-th-large', 'url': '/mi-administracion/catalogo'})
        return values

    def _section(self, section):
        if not self._is_marketplace_admin() or section not in SECTIONS:
            raise NotFound()
        model, title, search, columns = SECTIONS[section]
        records = request.env[model].with_context(active_test=False) if section == 'repartidores' else request.env[model]
        records.check_access('read')
        return records, title, search, columns

    def _scope(self, section):
        website = request.website
        site = [('website_id', '=', website.id)]
        return {
            'comercios': site, 'productos': [('merchant_id.website_id', '=', website.id)],
            'catalogo': [('website_id', 'in', [False, website.id]), ('company_id', 'in', [False, website.company_id.id]), ('sale_ok', '=', True)],
            'preparaciones': site + [('order_id.company_id', '=', website.company_id.id)],
            'pedidos': site + [('company_id', '=', website.company_id.id), ('state', 'in', ['sale', 'cancel'])],
            'repartidores': [], 'ofertas': site + [('company_id', '=', website.company_id.id)],
            'cobros': [('order_id.website_id', '=', website.id), ('order_id.company_id', '=', website.company_id.id)],
            'liquidaciones': [('merchant_id.website_id', '=', website.id), ('company_id', '=', website.company_id.id)],
        }[section]

    def _record(self, section, record_id):
        records = self._section(section)[0]
        record = records.search(self._scope(section) + [('id', '=', record_id)], limit=1)
        if not record:
            raise NotFound()
        return record

    def _label(self, record, name):
        if name == 'stock_quantity' and not record.stock_tracking:
            return 'Sin control de cantidad'
        if name == 'publication_status':
            if record.state != 'approved':
                return {'draft':'Borrador','pending':'En revisión','rejected':'Requiere cambios'}.get(record.state,'Sin aprobar')
            if record.merchant_id.state != 'approved': return 'Comercio sin aprobar'
            if not record.available: return 'Venta pausada'
            if record.stock_tracking and record.stock_quantity <= 0: return 'Agotado'
            return 'Visible para comprar' if record.product_tmpl_id.is_published else 'Sin publicar'
        value = record[name]
        field = record._fields[name]
        if field.type == 'selection':
            return dict(field._description_selection(record.env)).get(value, '—')
        if field.type == 'boolean':
            return 'Sí' if value else 'No'
        if field.type in ('many2one', 'many2many', 'one2many'):
            return ', '.join(value.mapped('display_name')) or '—'
        if field.type == 'datetime':
            return fields.Datetime.context_timestamp(record, value).strftime('%d/%m/%Y %H:%M') if value else '—'
        if field.type == 'date':
            return value.strftime('%d/%m/%Y') if value else '—'
        if field.type in ('float', 'monetary'):
            result = f'{value:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')
            if field.type == 'monetary':
                result = record[field.currency_field or 'currency_id'].name + ' ' + result
            return result
        return str(value) if value is not False and value is not None else '—'

    def _options(self, section, name):
        env = request.env
        if name in ('merchant_id',):
            records = env['wah.merchant'].search(self._scope('comercios'))
        elif name in ('owner_id', 'user_id'):
            records = env['res.users'].search([('active', '=', True)], order='name')
        elif name == 'category_id':
            records = env['product.public.category'].search([('website_id', 'in', [False, request.website.id])], order='name')
        elif name == 'product_id':
            records = env['product.template'].search(self._scope('catalogo'), order='name')
        elif name == 'pricelist_id':
            records = request.website.pricelist_ids
            records.check_access('read')
        elif name == 'wah_courier_id':
            records = env['wah.courier'].search([('active', '=', True)], order='name')
        else:
            return []
        return [(r.id, (r.name + ' · ' + r.login) if name in ('owner_id', 'user_id') else r.display_name) for r in records]

    def _fields(self, section, record=False, posted=None):
        if section == 'catalogo' and record and request.env['wah.merchant.product'].search_count([('product_tmpl_id', '=', record.id)]):
            return []
        # Each tuple is name, label, input type, required. No arbitrary fields from the request.
        specs = {
            'comercios': [('name','Nombre','text',True),('owner_id','Cuenta del dueño','select',True),('category_id','Rubro','select',True),('street','Dirección','text',True),('phone','Teléfono','text',True),('hours','Horarios','text',False),('description','Descripción','textarea',False),('commission_rate','Comisión de la plataforma (%)','number',True),('preparation_minutes','Plazo de preparación (minutos)','number',False),('review_notes','Observaciones de revisión','textarea',False),('logo','Logo (JPG, PNG o WebP, hasta 5 MB)','file',False)],
            'productos': [('merchant_id','Comercio','select',True),('name','Nombre','text',True),('presentation','Presentación','text',True),('category_id','Categoría','select',True),('price','Precio final al cliente, con impuestos','number',True),('description','Descripción','textarea',False),('review_notes','Observaciones de revisión','textarea',False),('image','Imagen (JPG, PNG o WebP, hasta 5 MB)','file',False)],
            'catalogo': [('name','Nombre del producto','text',True),('list_price','Precio base antes de impuestos','number',True),('description_sale','Descripción de venta','textarea',False),('is_published','Publicado en la tienda','checkbox',False),('image_1920','Imagen (JPG, PNG o WebP, hasta 5 MB)','file',False)],
            'repartidores': [('name','Nombre','text',True),('phone','Teléfono','text',True),('user_id','Cuenta para Mi reparto','select',False),('active','Repartidor activo','checkbox',False)],
            'ofertas': [('product_id','Producto del catálogo','select',True),('pricelist_id','Lista de precios','select',True),('discount','Descuento (%)','number',True),('date_start','Inicio (hora de tu cuenta)','datetime-local',True),('date_end','Fin (hora de tu cuenta)','datetime-local',False),('sequence','Orden de aparición','number',True)],
            'liquidaciones': [('merchant_id','Comercio','select',True),('date_from','Entrega desde','date',True),('date_to','Entrega hasta','date',True)],
        }.get(section, [])
        if not record and section == 'comercios':
            specs = [(n, 'Cuenta existente (o completá el nuevo dueño abajo)' if n == 'owner_id' else label, kind, False if n == 'owner_id' else required) for n,label,kind,required in specs]
            specs[2:2] = [('new_owner_name','Nuevo dueño: nombre y apellido','text',False),('new_owner_email','Nuevo dueño: correo de acceso','email',False)]
        if record and section == 'productos':
            specs = [s for s in specs if s[0] != 'merchant_id']
        if record and ((section == 'ofertas' and record.state == 'published') or
                       (section == 'liquidaciones' and (record.state != 'draft' or record.line_ids))):
            return []
        result = []
        for name, label, kind, required in specs:
            default = {'active': True, 'commission_rate': 0, 'preparation_minutes': 30, 'sequence': 10, 'date_from': fields.Date.context_today(request.env.user), 'date_to': fields.Date.context_today(request.env.user)}.get(name, '')
            value = record[name] if record else default
            if kind == 'select':
                value = value.id if value else ''
            elif kind == 'datetime-local':
                value = fields.Datetime.context_timestamp(request.env.user, value).strftime('%Y-%m-%dT%H:%M') if value else ''
            elif kind == 'date':
                value = str(value) if value else ''
            if posted is not None and kind != 'file':
                value = posted.get(name, '') if kind != 'checkbox' else posted.get(name) == '1'
            result.append({'name': name, 'label': label, 'type': kind, 'required': required,
                           'value': value if value is not False else '', 'options': self._options(section, name) if kind == 'select' else []})
        return result

    def _parse_fields(self, section, record, post):
        specs = self._fields(section, record)
        if not specs:
            raise ValidationError('Este registro no admite edición en su estado actual.')
        values = {}
        for spec in specs:
            name, kind = spec['name'], spec['type']
            if kind == 'file':
                upload = request.httprequest.files.get(name)
                if upload and upload.filename:
                    content = upload.read(5 * 1024 * 1024 + 1)
                    if len(content) > 5 * 1024 * 1024 or upload.mimetype not in ('image/jpeg','image/png','image/webp'):
                        raise ValidationError('Usá imágenes JPG, PNG o WebP de hasta 5 MB.')
                    values[name] = base64.b64encode(content)
                continue
            value = post.get(name) or ''
            if not isinstance(value, str):
                raise ValidationError('El formato del campo no es válido: ' + spec['label'])
            value = value.strip()
            if kind == 'checkbox':
                values[name] = value == '1'
                continue
            if spec['required'] and not value:
                raise ValidationError('Completá: ' + spec['label'])
            if name == 'preparation_minutes' and not value:
                continue
            if kind == 'select':
                if value and value not in {str(i) for i, label in spec['options']}:
                    raise ValidationError('La selección no está disponible: ' + spec['label'])
                value = int(value) if value else False
            elif kind == 'number':
                value = self._number(value)
                if name in ('sequence', 'preparation_minutes'):
                    if not value.is_integer():
                        raise ValidationError('Ingresá un número entero para ' + spec['label'])
                    value = int(value)
            elif kind == 'date':
                value = fields.Date.to_date(value) if value else False
            elif kind == 'datetime-local':
                if value:
                    local = datetime.strptime(value, '%Y-%m-%dT%H:%M')
                    zone = pytz.timezone(request.env.user.tz or 'UTC')
                    value = zone.localize(local, is_dst=None).astimezone(pytz.UTC).replace(tzinfo=None)
                else:
                    value = False
            elif len(value) > (4000 if kind == 'textarea' else 200):
                raise ValidationError('El texto es demasiado largo: ' + spec['label'])
            values[name] = value
        if section == 'comercios' and not record:
            owner_name=values.pop('new_owner_name','')
            owner_email=values.pop('new_owner_email','')
            if values.get('owner_id') and (owner_name or owner_email):
                raise ValidationError('Elegí una cuenta existente o completá un nuevo dueño, no ambas opciones.')
            if not values.get('owner_id'):
                email=email_normalize(owner_email)
                if not owner_name or not email:
                    raise ValidationError('Seleccioná una cuenta existente o completá nombre y correo del nuevo dueño.')
                if request.env['res.users'].sudo().with_context(active_test=False).search_count(['|',('login','=ilike',email),('email','=ilike',email)]):
                    raise ValidationError('Ese correo ya tiene una cuenta. Seleccionala en Cuenta existente; no se modificó su acceso.')
                owner=request.env['res.users'].sudo().with_context(no_reset_password=True,tracking_disable=True).create({
                    'name':owner_name,'login':email,'email':email,
                    'group_ids':[(6,0,request.env.ref('base.group_portal').ids)],
                    'company_id':request.website.company_id.id,'company_ids':[(6,0,request.website.company_id.ids)]})
                owner.partner_id.signup_prepare()
                values['owner_id']=owner.id
        if section == 'comercios' and values.get('owner_id'):
            others = request.env['wah.merchant'].search(self._scope('comercios') + [('owner_id', '=', values['owner_id']), ('id', '!=', record.id if record else 0)], limit=1)
            if others:
                raise ValidationError('Esta cuenta ya administra otro comercio en el sitio.')
        return values

    def _number(self, value):
        try:
            result = float(str(value).replace(',', '.'))
        except (ValueError, TypeError):
            raise ValidationError('Ingresá un número válido.')
        if not math.isfinite(result):
            raise ValidationError('Ingresá un número finito.')
        return result

    def _base(self, section):
        return {'section': section, 'section_title': SECTIONS[section][1],
                'nav_sections': [(key, info[1]) for key, info in SECTIONS.items() if request.env[info[0]].has_access('read')],
                'base_url': '/mi-administracion/' + section}

    @http.route(['/mi-administracion/<string:section>', '/mi-administracion/<string:section>/page/<int:page>'], type='http', auth='user', website=True, methods=['GET'])
    def management_list(self, section, q='', status='', page=1, **kw):
        model, title, search, columns = self._section(section)
        domain = self._scope(section)
        q = str(q)[:200]
        if q:
            searchable = {
                'comercios': ['name','owner_id.name','phone'], 'productos': ['name','merchant_id.name'],
                'preparaciones': ['reference','store_name'], 'pedidos': ['name','partner_id.name'],
                'cobros': ['name','order_id.name'], 'liquidaciones': ['name','merchant_id.name'],
            }.get(section, [search])
            domain += ['|'] * (len(searchable) - 1) + [(name, 'ilike', q) for name in searchable]
        state_field = 'wah_route_state' if section == 'pedidos' else 'state'
        statuses = model._fields[state_field]._description_selection(model.env) if state_field in model._fields else []
        if section == 'pedidos':
            statuses += [('por_cobrar', 'Entregados por cobrar')]
        if section == 'productos':
            statuses += [('agotados', 'Sin stock'), ('pausados', 'Venta pausada')]
        if section == 'preparaciones':
            statuses += [('retiro', 'Retiro solicitado')]
        if section == 'repartidores':
            statuses = [('activos','Activos'),('inactivos','Inactivos')]
        if section == 'catalogo':
            statuses = [('publicados','Publicados'),('ocultos','Sin publicar')]
        if status not in {s[0] for s in statuses}:
            status = ''
        special = {
            'por_cobrar': [('state','=','sale'),('wah_route_state','=','delivered'),('wah_collection_state','=','pending')],
            'agotados': [('stock_tracking','=',True),('stock_quantity','<=',0)], 'pausados': [('available','=',False)],
            'retiro': [('state','=','ready'),('pickup_requested_at','!=',False)],
            'activos': [('active','=',True)], 'inactivos': [('active','=',False)],
            'publicados': [('is_published','=',True)], 'ocultos': [('is_published','=',False)],
        }
        if status:
            domain += special.get(status, [(state_field, '=', status)])
        try:
            page = max(1, int(page))
        except (ValueError, TypeError):
            page = 1
        base = '/mi-administracion/' + section
        total = model.search_count(domain)
        pager = portal_pager(base, total=total, page=page, step=20, url_args={'q':q,'status':status})
        records = model.search(domain, limit=20, offset=pager['offset'], order='id desc')
        values = self._base(section)
        values.update(q=q, status=status, statuses=statuses, pager=pager, total=total,
                      columns=[FIELD_LABELS[c] if c in FIELD_LABELS else model._fields[c].string for c in columns],
                      rows=[{'id':r.id, 'cells':[self._label(r,c) for c in columns]} for r in records],
                      can_create=section in ('comercios','productos','catalogo','repartidores','ofertas','liquidaciones') and model.has_access('create'))
        return request.render('wheelwright_ahorra.admin_management_list', values)

    def _detail(self, section, record=False, error=False, post=None, updated=False):
        values = self._base(section)
        fields_spec = self._fields(section, record, post)
        record_fields = list(SECTIONS[section][3])
        extra = {
            'comercios':['street','hours','description','commission_rate','review_notes'],
            'productos':['presentation','description','available','stock_tracking','review_notes'],
            'catalogo':['description_sale','website_id'], 'preparaciones':['preparation_deadline','preparation_delay','merchant_note','started_at','ready_at','collected_at'],
            'pedidos':['wah_courier_id','wah_delivery_notes','partner_shipping_id'],
            'cobros':['received_amount','change_amount','reference','actor_id','collected_at','void_reason'],
            'liquidaciones':['gross_amount','commission_amount','payment_method','payment_reference','paid_at','cancel_reason'],
        }.get(section, [])
        info = [((FIELD_LABELS[c] if c in FIELD_LABELS else record._fields[c].string), self._label(record,c)) for c in record_fields + extra] if record else []
        invitation_url = False
        if record and section == 'comercios' and record.owner_id.partner_id.sudo().signup_type == 'signup' and not record.owner_id.login_date:
            invitation_url = record.owner_id.partner_id.sudo().with_context(relative_url=True)._get_signup_url_for_action(url='/mi-comercio/registro')[record.owner_id.partner_id.id]
        actions = []
        def add(key, title, inputs=None, warning=''):
            actions.append({'key':key,'title':title,'inputs':inputs or [],'warning':warning})
        def inp(name,label,kind='text',value='',options=None,required=True):
            return {'name':name,'label':label,'type':kind,'required':required,'value':value,'options':options or []}
        line_headers, lines, history, related = [], [], [], []
        if record:
            if section == 'pedidos':
                partner = record.partner_shipping_id
                info += [('Dirección de entrega', partner._display_address() or 'Sin dirección registrada'), ('Teléfono del cliente', partner.phone or '—'), ('Efectivo indicado por el cliente', self._label(record,'wah_cash_tendered'))]
            if section == 'catalogo':
                proposal = request.env['wah.merchant.product'].search([('product_tmpl_id', '=', record.id)] + self._scope('productos'), limit=1)
                if proposal:
                    related = [('Gestionar producto y stock del comercio', '/mi-administracion/productos/%s' % proposal.id)]
            if section in ('comercios','productos'):
                if record.state != 'approved' and (section == 'comercios' or record.state == 'pending'):
                    add('approve','Aprobar comercio' if section == 'comercios' else ('Aprobar y publicar producto' if record.available else 'Aprobar manteniendo venta pausada'))
                if section == 'productos' and record.state == 'pending' and not record.available:
                    add('approve_sell','Aprobar y habilitar venta',warning='Aprueba el contenido y habilita la venta. Si el stock está agotado no se podrá comprar.')
                if section == 'productos' and record.state == 'approved':
                    add('pause_sale' if record.available else 'enable_sale','Pausar venta' if record.available else 'Habilitar venta',warning='Conserva la aprobación, el precio y el stock actual.')
                if record.state != 'rejected':
                    add('reject','Solicitar cambios / suspender',[inp('reason','Motivo de revisión','textarea')], 'Se retirarán de la tienda los productos afectados.')
                if section == 'productos':
                    if record.state in ('draft','rejected'):
                        add('submit','Enviar producto a revisión')
                    add('stock','Actualizar stock',[inp('stock_tracking','Controlar cantidad','checkbox',record.stock_tracking),inp('stock_quantity','Cantidad disponible','number',record.stock_quantity),inp('available','Habilitado para vender','checkbox',record.available)],'La cantidad reemplaza el disponible actual; no se suma. No cambia la aprobación.')
            elif section == 'preparaciones':
                if record.state == 'received': add('start','Comenzar preparación')
                if record.state == 'preparing': add('ready','Marcar listo para retirar')
                if record.state == 'ready': add('pickup','Registrar retiro del local')
                if record.state not in ('cancelled','delivered'): add('note','Guardar observación',[inp('merchant_note','Observación para el retiro','textarea',record.merchant_note or '',required=False)])
                line_headers=['Producto','Cantidad','Subtotal']; lines=[[l.name,str(l.quantity)+' '+(l.uom_name or ''),self._label(l,'amount_total')] for l in record.line_ids]
                related=[('Compra completa', '/mi-administracion/pedidos/%s' % record.order_id.id)]
            elif section == 'pedidos':
                if record.state == 'sale':
                    if record.wah_route_state in ('pending','assigned'):
                        add('schedule','Guardar planificación',[inp('wah_delivery_date','Fecha de entrega','date',str(record.wah_delivery_date or '')),inp('wah_delivery_window','Franja','select',record.wah_delivery_window or '',record._fields['wah_delivery_window']._description_selection(record.env)),inp('wah_delivery_notes','Indicaciones','textarea',record.wah_delivery_notes or '',required=False)])
                        add('assign','Asignar repartidor',[inp('wah_courier_id','Repartidor activo','select',record.wah_courier_id.id or '',self._options(section,'wah_courier_id'))])
                        if not record.wah_preparation_ids: add('generate','Generar preparaciones faltantes')
                    if record.wah_route_state == 'assigned': add('depart','Marcar en camino',warning='Deben estar registrados los retiros de todos los locales.')
                    if record.wah_route_state == 'on_way': add('deliver','Registrar entrega completa',warning='Confirmá que el cliente recibió toda la compra. El cobro se registra por separado.')
                    if record.wah_route_state == 'delivered' and record.wah_collection_state == 'pending':
                        add('collect','Registrar cobro recibido',[inp('method','Medio','select','cash',[('cash','Efectivo'),('transfer','Transferencia verificada')]),inp('received_amount','Efectivo recibido (solo efectivo)','number',record.amount_total),inp('reference','Referencia de transferencia verificada','text','',required=False)],'Total a registrar: '+self._label(record,'amount_total')+'. Esta acción no mueve dinero bancario.')
                    if record.wah_route_state in ('pending','assigned'):
                        add('cancel','Cancelar pedido',[inp('reason','Motivo de cancelación','textarea')], 'Se cancelará la compra y se restituirá el stock según los controles existentes. Solo antes del retiro.')
                line_headers=['Producto','Cantidad','Subtotal'];lines=[[l.name,str(l.product_uom_qty),self._label(l,'price_total')] for l in record.order_line if not l.display_type]
                related=[('Preparación de '+p.store_name,'/mi-administracion/preparaciones/%s' % p.id) for p in record.wah_preparation_ids]
                related += [('Cobro '+c.name,'/mi-administracion/cobros/%s' % c.id) for c in record.wah_collection_ids]
                history=[self._label(e,'occurred_at')+' · '+e.actor_id.name+' · '+e.description for e in record.wah_route_event_ids]
            elif section == 'ofertas':
                add('pause','Pausar oferta') if record.state == 'published' else add('publish','Publicar oferta',warning='Se aplicará el descuento en la lista de precios seleccionada durante su vigencia.')
            elif section == 'cobros':
                if record.state == 'posted':add('void','Anular registro de cobro',[inp('reason','Motivo de anulación','textarea')], 'No devuelve dinero. Se conservan responsable y motivo; se bloquea si respalda una liquidación.')
                related=[('Ver pedido','/mi-administracion/pedidos/%s' % record.order_id.id)]
            elif section == 'liquidaciones':
                if record.state == 'draft':
                    if not record.line_ids:add('generate','Generar detalle del período')
                    else:add('confirm','Confirmar liquidación',warning='Revisá el detalle y las comisiones antes de confirmar.')
                if record.state == 'confirmed':add('pay','Registrar pago realizado',[inp('payment_method','Medio de pago','select','cash',[('cash','Efectivo'),('transfer','Transferencia verificada')]),inp('payment_reference','Referencia o recibo')], 'Confirma un pago que ya realizaste al comercio. No ejecuta transferencias.')
                if record.state in ('draft','confirmed'):add('cancel','Anular liquidación',[inp('reason','Motivo de anulación','textarea')], 'Libera los pedidos para otra liquidación y conserva el historial.')
                line_headers=['Pedido','Productos','Comisión (%)','Comisión','Neto'];lines=[[l.order_id.name,self._label(l,'gross_amount'),self._label(l,'commission_rate'),self._label(l,'commission_amount'),self._label(l,'net_amount')] for l in record.line_ids]
        values.update(invitation_url=invitation_url, record=record, error=error, updated=updated, form_fields=fields_spec,
                      detail_title=record.display_name if record else 'Nuevo registro', info=info, actions=actions,
                      line_headers=line_headers, lines=lines, history=history, related=related,
                      save_url='/mi-administracion/%s/%s/guardar' % (section,record.id if record else 'nuevo'),
                      image_field={'comercios':'logo','productos':'image','catalogo':'image_1920'}.get(section),
                      can_edit_record=not record or record.has_access('write'))
        return request.render('wheelwright_ahorra.admin_management_detail',values)

    @http.route('/mi-administracion/<string:section>/nuevo', type='http', auth='user', website=True, methods=['GET'])
    def management_new(self, section, **kw):
        model = self._section(section)[0]
        if section not in ('comercios','productos','catalogo','repartidores','ofertas','liquidaciones'):
            raise NotFound()
        model.check_access('create')
        return self._detail(section)

    @http.route('/mi-administracion/<string:section>/<int:record_id>', type='http', auth='user', website=True, methods=['GET'])
    def management_detail(self, section, record_id, **kw):
        return self._detail(section,self._record(section,record_id),updated=kw.get('updated')=='1')

    @http.route(['/mi-administracion/<string:section>/<int:record_id>/guardar', '/mi-administracion/<string:section>/nuevo/guardar'], type='http', auth='user', website=True, methods=['POST'])
    def management_save(self, section, record_id=None, **post):
        model = self._section(section)[0]
        record = self._record(section,record_id) if record_id else False
        try:
            with request.env.cr.savepoint():
                vals=self._parse_fields(section,record,post)
                if record:
                    record.check_access('write')
                    # Content edits of approved proposals must be reviewed and republished,
                    # whereas stock has its own operation that preserves approval.
                    if section=='productos' and record.state=='approved':record.action_reject()
                    record.write(vals)
                    if section=='comercios' and record.state=='approved':record.action_approve()
                else:
                    if section in ('comercios','ofertas','catalogo'):vals['website_id']=request.website.id
                    if section=='catalogo':vals.update(sale_ok=True,type='consu')
                    model=model.with_company(request.website.company_id)
                    record=model.create(vals)
            return request.redirect('/mi-administracion/%s/%s?updated=1' % (section,record.id))
        except (UserError,AccessError,ValueError,IntegrityError,pytz.InvalidTimeError) as error:
            message='La cuenta o el registro ya está vinculado. Revisá los datos.' if isinstance(error,IntegrityError) else str(error)
            return self._detail(section,record if record_id else False,error=message,post=post)

    @http.route('/mi-administracion/<string:section>/<int:record_id>/accion', type='http', auth='user', website=True, methods=['POST'])
    def management_action(self, section, record_id, action=None, **post):
        record=self._record(section,record_id)
        try:
            with request.env.cr.savepoint():
                self._perform(section,record,action,post)
            return request.redirect('/mi-administracion/%s/%s?updated=1' % (section,record.id))
        except (UserError,AccessError,ValueError,IntegrityError) as error:
            return self._detail(section,record,error='Revisá los datos: el registro ya existe.' if isinstance(error,IntegrityError) else str(error))

    def _perform(self, section, record, action, post):
        # This dispatcher is private; all callers must use the guarded HTTP route.
        record.check_access('write' if section!='cobros' else 'read')
        if action in ('reject','deliver','collect','cancel','publish','void','confirm','pay','approve_sell','enable_sale','pause_sale') and post.get('confirmed') != '1':
            raise ValidationError('Confirmá que revisaste la operación antes de continuar.')
        def reason():
            value=(post.get('reason') or '').strip()
            if not 3<=len(value)<=1000:raise ValidationError('Indicá un motivo de entre 3 y 1000 caracteres.')
            return value
        if section in ('comercios','productos'):
            if action=='approve':return record.action_approve()
            if action=='reject':
                note=reason();record.action_reject();return record.write({'review_notes':note})
            if section=='productos':
                if action=='approve_sell':
                    record.action_approve()
                    return record.action_update_stock(record.stock_tracking,record.stock_quantity,True)
                if action in ('enable_sale','pause_sale'):
                    if record.state != 'approved':raise ValidationError('El producto debe estar aprobado.')
                    return record.action_update_stock(record.stock_tracking,record.stock_quantity,action=='enable_sale')
                if action=='submit':return record.action_submit()
                if action=='stock':return record.action_update_stock(post.get('stock_tracking')=='1',post.get('stock_quantity','0').replace(',','.'),post.get('available')=='1')
        elif section=='preparaciones':
            if action=='start':return record.action_start()
            if action=='ready':return record.action_ready()
            if action=='pickup':return record.action_collect()
            if action=='note':return record.action_save_note(post.get('merchant_note') or '')
        elif section=='pedidos':
            if action=='assign':
                choice=post.get('wah_courier_id','')
                if choice not in {str(i) for i,label in self._options(section,'wah_courier_id')}:raise ValidationError('Elegí un repartidor activo.')
                record.write({'wah_courier_id':int(choice)});return record.action_wah_assign()
            if action=='schedule':
                window=post.get('wah_delivery_window')
                if window not in dict(record._fields['wah_delivery_window']._description_selection(record.env)):raise ValidationError('Elegí una franja válida.')
                day=fields.Date.to_date(post.get('wah_delivery_date'))
                if not day:raise ValidationError('Elegí una fecha.')
                notes=post.get('wah_delivery_notes') or ''
                if len(notes)>2000:raise ValidationError('Las indicaciones son demasiado largas.')
                return record.write({'wah_delivery_date':day,'wah_delivery_window':window,'wah_delivery_notes':notes})
            if action=='generate':return record.action_wah_generate_preparations()
            if action=='depart':return record.action_wah_dispatch()
            if action=='deliver':return record.action_wah_deliver()
            if action=='collect':return record._wah_register_collection(post.get('method'),record.amount_total,self._number(post.get('received_amount','0')),post.get('reference') or '')
            if action=='cancel':
                note=reason();record._action_cancel();return record._wah_dispatch_event('Cancelación desde el portal. Motivo: '+note)
        elif section=='ofertas':
            if action=='publish':return record.action_publish()
            if action=='pause':return record.action_pause()
        elif section=='cobros' and action=='void':return record._void(reason())
        elif section=='liquidaciones':
            if action=='generate':return record.action_generate()
            if action=='confirm':return record.action_confirm()
            if action=='pay':
                if post.get('payment_method') not in ('cash','transfer'):raise ValidationError('Elegí un medio de pago.')
                reference=(post.get('payment_reference') or '').strip()
                if not reference or len(reference)>200:raise ValidationError('Ingresá una referencia de hasta 200 caracteres.')
                record.write({'payment_method':post['payment_method'],'payment_reference':reference});return record.action_pay()
            if action=='cancel':record.write({'cancel_reason':reason()});return record.action_cancel()
        raise ValidationError('La acción no corresponde a este apartado.')
