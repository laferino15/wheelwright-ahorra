"""Avisos privados: operaciones reales con fixtures locales y limpieza."""
from pathlib import Path
from datetime import timedelta
from odoo.exceptions import AccessError,ValidationError
import secrets,requests
from lxml import html
assert env.cr.dbname=='wheelwright_ahorra_dev'
base='http://127.0.0.1:8070';tag='QA-AVISOS-'+secrets.token_hex(5)
users=env['res.users'];partners=env['res.partner'];stores=env['wah.merchant'];products=env['product.template'];orders=env['sale.order'];couriers=env['wah.courier'];sessions=[]
def refresh():env.cr.rollback();env.invalidate_all()
def denied(fn):
 try:
  with env.cr.savepoint():fn()
 except AccessError:return
 raise AssertionError('Se esperaba bloqueo de acceso')
def own(user):return env['wah.notice'].search([('recipient_id','=',user.id)])
def get(session,path):
 r=session.get(base+path,timeout=30);assert r.status_code==200,(path,r.status_code,r.text[-500:]);return r,html.fromstring(r.content)
def csrf(t):return t.xpath('//input[@name="csrf_token"]/@value')[0]
try:
 for role in ['buyer','merchant','courier-a','courier-b','other']:
  password=secrets.token_urlsafe(24)
  u=env['res.users'].with_context(no_reset_password=True,tracking_disable=True).create({'name':tag+' '+role,'login':tag+role+'@example.invalid','password':password,'group_ids':[(6,0,env.ref('base.group_portal').ids)]})
  users|=u;partners|=u.partner_id;env.cr.commit();session=requests.Session();session.trust_env=False;sessions.append(session)
  auth=session.post(base+'/web/session/authenticate',json={'jsonrpc':'2.0','method':'call','params':{'db':env.cr.dbname,'login':u.login,'password':password},'id':1},timeout=30).json();assert auth.get('result',{}).get('uid')==u.id
 buyer,merchant,a,b,other=users
 site=env['website'].browse(1)
 store=env['wah.merchant'].create({'name':tag,'owner_id':merchant.id,'website_id':site.id,'category_id':9,'street':'FICTICIO','phone':'000'})
 stores|=store;store.action_approve();partners|=store.partner_id
 product=env['product.template'].create({'name':tag+' producto','type':'consu','sale_ok':True,'list_price':100,'wah_store_id':store.partner_id.id,'website_id':site.id,'taxes_id':[(5,0,0)]});products|=product
 ca,cb=env['wah.courier'].create([{'name':tag+' A','phone':'000','user_id':a.id},{'name':tag+' B','phone':'000','user_id':b.id}]);couriers|=ca|cb
 day=env['sale.order']._wah_local_now().date()+timedelta(days=1)
 def make_order():
  order=env['sale.order'].with_context(send_email=False,tracking_disable=True,mail_notrack=True).create({'partner_id':buyer.partner_id.id,'website_id':site.id,'wah_delivery_date':day,'wah_delivery_window':'midday','order_line':[(0,0,{'product_id':product.product_variant_id.id,'product_uom_qty':1,'price_unit':100,'tax_ids':[(5,0,0)]})]});order.action_confirm();return order
 order=make_order();orders|=order;prep=order.wah_preparation_ids
 assert len(own(buyer))==1 and len(own(merchant))==1
 order._ensure_wah_preparations();assert len(own(merchant))==1
 order.write({'wah_courier_id':ca.id});order.action_wah_assign();order.action_wah_assign();assert len(own(a))==2
 prep.with_user(merchant).action_start();prep.with_user(merchant).action_start();assert len(own(buyer))==2
 prep.with_user(merchant).action_ready();assert len(own(buyer))==3 and len(own(a))==3
 assignment=own(a).filtered(lambda n:n.event_key.startswith('assignment/'))
 order.write({'wah_courier_id':cb.id});assert len(own(b))==3 and len(own(a))==4
 prep.action_collect();order.action_wah_dispatch();order.action_wah_dispatch();assert len(own(buyer))==4
 order.action_wah_deliver();assert len(own(buyer))==5
 receipt=order._wah_register_collection('cash',100,120,'');assert len(own(buyer))==6
 receipt._void('Anulación ficticia');assert len(own(buyer))==7
 cancelled=make_order();orders|=cancelled;cancelled.write({'wah_courier_id':cb.id});cancelled.action_wah_assign();cancelled._action_cancel()
 assert own(buyer).filtered(lambda n:n.order_id==cancelled and 'cancelled' in n.event_key)
 assert own(b).filtered(lambda n:n.order_id==cancelled and 'cancelled' in n.event_key)
 env.cr.commit()
 print('PASS: compra, preparación, listo, asignación, reasignación, retiro, entrega, cobro/anulación y cancelación; sin duplicados.')
 # Native ACL/rules; even another portal user cannot read or mutate an id.
 notice=own(buyer)[0]
 denied(lambda:notice.with_user(other).read(['title']))
 denied(lambda:notice.with_user(buyer).write({'is_read':True}))
 denied(lambda:env['wah.notice'].with_user(buyer).create({'title':'forjado'}))
 denied(lambda:notice.with_user(other)._mark_read())
 before=len(own(buyer))
 try:
  with env.cr.savepoint():
   env['wah.notice']._emit(buyer,site,'rollback/'+tag,'Ficticio','No debe persistir','buyer',order)
   raise ValidationError('rollback')
 except ValidationError:pass
 assert len(own(buyer))==before
 for idx,user in enumerate(users):
  response,t=get(sessions[idx],'/mis-avisos')
  assert 'Mis avisos' in response.text
  count=sessions[idx].get(base+'/mis-avisos/contador',timeout=30)
  assert count.status_code==200 and count.json()['unread']==len(own(user))
  assert 'no-store' in count.headers.get('Cache-Control','')
 response,t=get(sessions[0],'/mis-avisos')
 assert sessions[4].get(base+'/mis-avisos/'+str(notice.id)+'/abrir',timeout=30).status_code==404
 r=sessions[4].post(base+'/mis-avisos/'+str(notice.id)+'/leido',data={'csrf_token':csrf(get(sessions[4],'/mis-avisos')[1])},timeout=30);assert r.status_code==404
 assert sessions[0].get(base+'/mis-avisos/'+str(notice.id)+'/leido',timeout=30).status_code in (404,405)
 assert sessions[0].post(base+'/mis-avisos/'+str(notice.id)+'/leido',timeout=30).status_code==400
 refresh();assert not notice.is_read
 r=sessions[0].post(base+'/mis-avisos/'+str(notice.id)+'/leido',data={'csrf_token':csrf(t)},timeout=30);assert r.status_code==200
 refresh();assert notice.is_read
 # A previous assignee's link safely returns to their own list.
 r=sessions[2].get(base+'/mis-avisos/'+str(assignment.id)+'/abrir',allow_redirects=False,timeout=30)
 assert r.status_code in (302,303) and r.headers['Location']=='/mi-reparto'
 ca.write({'active':False});env.cr.commit()
 r=sessions[2].get(base+'/mis-avisos/'+str(assignment.id)+'/abrir',allow_redirects=False,timeout=30)
 assert r.status_code in (302,303) and r.headers['Location']=='/mis-avisos'
 ca.write({'active':True});env.cr.commit()
 response,t=get(sessions[0],'/mis-avisos')
 r=sessions[0].post(base+'/mis-avisos/leidos',data={'csrf_token':csrf(t)},timeout=30);assert r.status_code==200
 refresh();assert all(n.is_read for n in own(buyer))
 assert not any(n.is_read for n in own(merchant)), 'Marcar todo debe afectar solo al usuario actual'
 assert requests.get(base+'/mis-avisos/contador',allow_redirects=False,timeout=30).status_code in (302,303)
 print('PASS: contador privado, lectura explícita, CSRF, aislamiento, retorno seguro tras reasignación y rollback transaccional.')
 preview=Path('tmp/notices-preview');preview.mkdir(exist_ok=True)
 for filename,session in [('comercio.html',sessions[1]),('cliente.html',sessions[0]),('repartidor.html',sessions[2])]:
  r,t=get(session,'/mis-avisos')
  for script in t.xpath('//script'):script.getparent().remove(script)
  for token in t.xpath('//input[@name="csrf_token"]'):token.set('value','PREVIEW-SIN-SESION')
  t.find('head').insert(0,html.Element('base',href=base+'/'));(preview/filename).write_bytes(html.tostring(t,encoding='utf-8',method='html'))
finally:
 for session in sessions:
  try:session.get(base+'/web/session/logout?redirect=/web/login',timeout=20)
  except requests.RequestException:pass
 refresh()
 if orders:
  orders.wah_collection_ids.unlink();orders.write({'wah_route_state':'pending'});orders.wah_preparation_ids.write({'state':'ready'});pickings=orders.picking_ids;orders.action_unlock();orders.action_cancel();orders.wah_preparation_ids.unlink();pickings.unlink();orders.wah_route_event_ids.unlink();orders.unlink()
 products.exists().unlink();stores.exists().unlink();couriers.exists().unlink();users.exists().unlink();partners.exists().unlink();env.cr.commit()
 print('Fixtures y avisos ficticios eliminados; sesiones cerradas; sin mensajes externos.')
