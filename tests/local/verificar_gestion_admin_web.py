"""Prueba HTTP de la gestión integrada. Solo base local; fixtures propios eliminados."""
from pathlib import Path
from datetime import timedelta,datetime
import secrets,requests,json
from lxml import html
assert env.cr.dbname=='wheelwright_ahorra_dev'
base='http://127.0.0.1:8070';tag='QA-GESTION-'+secrets.token_hex(5)
users=env['res.users'];partners=env['res.partner'];orders=env['sale.order'];stores=env['wah.merchant'];proposals=env['wah.merchant.product'];catalog=env['product.template'];couriers=env['wah.courier'];offers=env['wah.offer'];settlements=env['wah.settlement'];sites=env['website'];sessions=[]
site=env['website'].browse(1);category=env['product.public.category'].search([('website_id','in',[False,site.id])],limit=1)
def refresh():env.cr.rollback();env.invalidate_all()
def get(path,session=None):
 r=(session or sessions[0]).get(base+path,timeout=35)
 assert r.status_code==200,(path,r.status_code,r.text[-800:])
 return r,html.fromstring(r.content)
csrf_cache=''
def token(tree):
 global csrf_cache
 found=tree.xpath('//input[@name="csrf_token"]/@value')
 if found:csrf_cache=found[0]
 assert csrf_cache
 return csrf_cache
def save(section,data,record_id=None,image=False):
 path='/mi-administracion/'+section+('/'+str(record_id) if record_id else '/nuevo')
 r,t=get(path)
 files={'image':('qa.png',image,'image/png')} if image else None
 r=sessions[0].post(base+path+'/guardar',data=dict(data,csrf_token=token(t)),files=files,timeout=35)
 assert r.status_code==200 and 'La operación se registró correctamente.' in r.text,(path,r.status_code,html.fromstring(r.content).xpath('//*[contains(@class,"alert-danger")]/text()'))
 refresh();return int(r.url.split('?')[0].rsplit('/',1)[-1])
def act(section,rid,action,values=None,ok=True):
 path='/mi-administracion/'+section+'/'+str(rid)
 _,t=get(path)
 r=sessions[0].post(base+path+'/accion',data=dict(values or {},csrf_token=token(t),action=action,confirmed='1'),timeout=35)
 assert r.status_code==200,(path,action,r.status_code,r.text[-700:])
 messages=html.fromstring(r.content).xpath('//*[contains(@class,"alert-danger")]/text()')
 if ok:assert 'La operación se registró correctamente.' in r.text,(path,action,messages)
 else:assert messages,(path,action,'Debía rechazar la acción')
 refresh();return r
try:
 for role in ['admin','cliente']:
  password=secrets.token_urlsafe(24)
  groups=env.ref('base.group_portal').ids if role=='cliente' else [env.ref(g).id for g in ['base.group_user','product.group_product_manager','sales_team.group_sale_manager']]
  u=env['res.users'].with_context(no_reset_password=True,tracking_disable=True).create({'name':tag+' '+role,'login':tag+role+'@example.invalid','password':password,'tz':'America/Argentina/Buenos_Aires','group_ids':[(6,0,groups)]})
  users|=u;partners|=u.partner_id;env.cr.commit();s=requests.Session();s.trust_env=False
  auth=s.post(base+'/web/session/authenticate',json={'jsonrpc':'2.0','method':'call','params':{'db':env.cr.dbname,'login':u.login,'password':password},'id':1},timeout=30).json();assert auth.get('result',{}).get('uid')==u.id
  sessions.append(s)
 for section in ['comercios','productos','catalogo','preparaciones','pedidos','repartidores','ofertas','cobros','liquidaciones']:
  get('/mi-administracion/'+section)
  assert sessions[1].get(base+'/mi-administracion/'+section,timeout=30).status_code==404
 r,t=get('/my/home');Path('tmp/gestion-home-check.html').write_text(r.text,encoding='utf-8');assert not t.xpath('//main//a[starts-with(@href,"/odoo/action-")]'),t.xpath('//main//a[starts-with(@href,"/odoo/action-")]/@href')
 mid=save('comercios',{'name':tag,'owner_id':users[1].id,'category_id':category.id,'street':'PRUEBA NO OPERAR','phone':'000000','hours':'Prueba','description':'Ficticio','commission_rate':'10','review_notes':''})
 stores|=env['wah.merchant'].browse(mid)
 get('/mi-administracion/comercios?q='+tag+'&status=pending')
 assert stores.state=='pending'
 act('comercios',mid,'approve');assert stores.state=='approved';partners|=stores.partner_id
 source=env['product.template'].search([('image_1920','!=',False)],limit=1)
 import base64
 pid=save('productos',{'merchant_id':mid,'name':tag+' Producto','presentation':'unidad','category_id':category.id,'price':'100','description':'Ficticio','review_notes':''},image=base64.b64decode(source.image_1920))
 proposals|=env['wah.merchant.product'].browse(pid)
 act('productos',pid,'submit');act('productos',pid,'approve');catalog|=proposals.product_tmpl_id
 act('productos',pid,'stock',{'stock_tracking':'1','stock_quantity':'10','available':'1'});assert proposals.stock_quantity==10 and proposals.state=='approved'
 act('productos',pid,'stock',{'stock_tracking':'1','stock_quantity':'-1','available':'1'},ok=False);assert proposals.stock_quantity==10
 get('/mi-administracion/catalogo/'+str(catalog.id))
 assert 'Gestionar producto y stock del comercio' in get('/mi-administracion/catalogo/'+str(catalog.id))[0].text
 # Two confirmed purchases exercise cancellation and the full delivery/collection/settlement circuit.
 day=env['sale.order']._wah_local_now().date()+timedelta(days=1)
 for n in range(2):
  order=env['sale.order'].with_context(send_email=False,tracking_disable=True,mail_notrack=True).create({'partner_id':users[1].partner_id.id,'website_id':site.id,'wah_delivery_date':day,'wah_delivery_window':'midday','order_line':[(0,0,{'product_id':catalog.product_variant_id.id,'product_uom_qty':1,'price_unit':100,'tax_ids':[(5,0,0)]})]})
  order.action_confirm();orders|=order
 env.cr.commit()
 cid=save('repartidores',{'name':tag+' Repartidor','phone':'000000','active':'1'})
 couriers|=env['wah.courier'].browse(cid)
 current=orders[0];cancelled=orders[1]
 prep=current.wah_preparation_ids
 act('pedidos',cancelled.id,'cancel',{'reason':'Cancelación ficticia de prueba'});assert cancelled.state=='cancel'
 act('pedidos',current.id,'assign',{'wah_courier_id':cid});assert current.wah_route_state=='assigned'
 act('pedidos',current.id,'depart',ok=False)
 act('preparaciones',prep.id,'start');act('preparaciones',prep.id,'ready');act('preparaciones',prep.id,'note',{'merchant_note':'Observación ficticia'});act('preparaciones',prep.id,'pickup')
 act('pedidos',current.id,'depart');act('pedidos',current.id,'deliver');assert current.wah_collection_state=='pending'
 act('pedidos',current.id,'collect',{'method':'cash','received_amount':'120','reference':''});assert current.wah_collection_state=='collected'
 receipt=current.wah_collection_ids;assert receipt.change_amount==20 and receipt.actor_id==users[0]
 act('pedidos',current.id,'collect',{'method':'cash','received_amount':'120'},ok=False);assert len(current.wah_collection_ids)==1
 act('cobros',receipt.id,'void',{'reason':'Anulación de prueba'});assert receipt.state=='void'
 act('pedidos',current.id,'collect',{'method':'transfer','received_amount':'0','reference':'QA-REFERENCIA'})
 receipt=current.wah_collection_ids.filtered(lambda c:c.state=='posted')
 lid=save('liquidaciones',{'merchant_id':mid,'date_from':str(day),'date_to':str(day)})
 settlements|=env['wah.settlement'].browse(lid)
 act('liquidaciones',lid,'generate');assert settlements.net_amount==90 and len(settlements.line_ids)==1
 act('cobros',receipt.id,'void',{'reason':'Debe bloquear por liquidación'},ok=False)
 act('liquidaciones',lid,'confirm');act('liquidaciones',lid,'pay',{'payment_method':'transfer','payment_reference':'QA-PAGO-REALIZADO'});assert settlements.state=='paid'
 act('liquidaciones',lid,'pay',{'payment_method':'transfer','payment_reference':'QA-DUPLICADO'},ok=False)
 # Promociones: browser local time must round-trip without UTC drift.
 start=(env['sale.order']._wah_local_now()-timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M')
 oid=save('ofertas',{'product_id':catalog.id,'pricelist_id':site.pricelist_ids[:1].id,'discount':'20','date_start':start,'date_end':'','sequence':'10'})
 offers|=env['wah.offer'].browse(oid)
 act('ofertas',oid,'publish');assert offers.state=='published';act('ofertas',oid,'pause');assert offers.state=='paused'
 # Edit forms and state-dependent controls.
 save('comercios',{'name':tag,'owner_id':users[1].id,'category_id':category.id,'street':'PRUEBA EDITADA','phone':'000001','hours':'Prueba','description':'Ficticio','commission_rate':'12','review_notes':''},mid)
 assert stores.street=='PRUEBA EDITADA' and stores.commission_rate==12
 save('productos',{'name':tag+' Producto editado','presentation':'unidad','category_id':category.id,'price':'120','description':'Ficticio editado','review_notes':''},pid)
 assert proposals.state=='rejected' and not proposals.product_tmpl_id.is_published
 act('productos',pid,'submit');act('productos',pid,'approve');assert proposals.state=='approved'
 assert settlements.net_amount==90, 'La liquidación pagada conserva su snapshot'
 extra_id=save('catalogo',{'name':tag+' Catalogo independiente','list_price':'5','description_sale':'Ficticio'})
 catalog|=env['product.template'].browse(extra_id)
 assert not env['product.template'].browse(extra_id).is_published
 save('repartidores',{'name':tag+' Repartidor editado','phone':'000002','user_id':users[1].id,'active':'1'},cid)
 assert couriers.user_id==users[1] and couriers.phone=='000002'
 assert offers.date_start.strftime('%Y-%m-%dT%H:%M')==(datetime.strptime(start,'%Y-%m-%dT%H:%M')+timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M')
 print('PASS: edición de comercio, producto, catálogo y repartidor; precios históricos y zona horaria preservados.')
 # Search, paging, CSRF, whitelists, cross-site access and no GET side effects.
 get('/mi-administracion/catalogo/page/2');get('/mi-administracion/pedidos?status=por_cobrar')
 foreign_site=env['website'].create({'name':tag+' otro sitio','domain':'http://qa-isolation.invalid','company_id':site.company_id.id});sites|=foreign_site
 foreign=env['wah.merchant'].create({'name':tag+' ajeno','owner_id':users[1].id,'website_id':foreign_site.id,'category_id':category.id,'street':'FICTICIO','phone':'000'})
 stores|=foreign;env.cr.commit()
 assert sessions[0].get(base+'/mi-administracion/comercios/'+str(foreign.id),timeout=30).status_code==404
 assert sessions[0].post(base+'/mi-administracion/productos/'+str(pid)+'/accion',data={'action':'stock','stock_quantity':'999'},timeout=30).status_code==400
 before=proposals.stock_quantity
 act('productos',pid,'__getattribute__',ok=False);assert proposals.stock_quantity==before
 assert sessions[1].post(base+'/mi-administracion/pedidos/'+str(current.id)+'/accion',data={'action':'deliver'},timeout=30).status_code in (400,404)
 r,t=get('/mi-administracion/pedidos/'+str(current.id))
 assert 'Historial de movimientos' in r.text and not t.xpath('//main//a[starts-with(@href,"/odoo/action-")]')
 # QA preview, no account credentials/session data, includes only static generated HTML.
 for script in t.xpath('//script'):script.getparent().remove(script)
 t.find('head').insert(0,html.Element('base',href=base+'/'))
 preview=Path('tmp/gestion-preview');preview.mkdir(exist_ok=True);(preview/'pedido.html').write_bytes(html.tostring(t,encoding='utf-8',method='html'))
 for section in ['comercios','productos','pedidos','liquidaciones']:
  r,t=get('/mi-administracion/'+section+'?q='+tag if section not in ('pedidos','liquidaciones') else '/mi-administracion/'+section)
  for script in t.xpath('//script'):script.getparent().remove(script)
  t.find('head').insert(0,html.Element('base',href=base+'/'));(preview/(section+'.html')).write_bytes(html.tostring(t,encoding='utf-8',method='html'))
 print('PASS: nueve apartados y formularios; aprobación, stock y aislamiento.')
 print('PASS: compra, preparación, asignación, retiros, entrega, cobro único, anulación y vuelto.')
 print('PASS: liquidación, comisión, confirmación y pago registrado; bloqueo de duplicados y anulación de cobro reservado.')
 print('PASS: ofertas, filtros, paginación, CSRF, acciones permitidas y alcance por sitio.')
finally:
 refresh()
 for s in sessions:
  try:s.get(base+'/web/session/logout',timeout=20)
  except requests.RequestException:pass
 # Strictly identified fictitious records; immutable settlement history is removed only in QA cleanup.
 if settlements:
  env.cr.execute('DELETE FROM wah_settlement_line WHERE settlement_id IN %s',(tuple(settlements.ids),));env.cr.execute('DELETE FROM wah_settlement WHERE id IN %s',(tuple(settlements.ids),))
 if orders:
  orders.wah_collection_ids.sudo().unlink();orders.sudo().write({'wah_route_state':'pending'});orders.wah_preparation_ids.sudo().write({'state':'ready'})
  pickings=orders.picking_ids;orders.action_unlock();orders.action_cancel();orders.wah_preparation_ids.sudo().unlink();pickings.unlink();orders.wah_route_event_ids.sudo().unlink();orders.unlink()
 if offers:offers.sudo().exists().action_pause();offers.sudo().exists().unlink()
 proposals.sudo().exists().unlink();catalog.sudo().exists().unlink();stores.sudo().exists().unlink();couriers.sudo().exists().unlink();sites.sudo().exists().unlink();env['product.value'].sudo().search([('user_id','in',users.ids)]).unlink();users.sudo().exists().unlink();partners.sudo().exists().unlink();env.cr.commit()
 print('Sesiones cerradas y fixtures eliminados. No hay movimientos reales ni correos enviados.')
