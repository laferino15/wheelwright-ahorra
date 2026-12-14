"""Avisos privados: operaciones reales con fixtures locales y limpieza."""
from pathlib import Path
from datetime import timedelta
from odoo.exceptions import AccessError,ValidationError
import secrets,requests
from lxml import html
assert env.cr.dbname=='wheelwright_ahorra_dev'
base='http://127.0.0.1:8070';tag='QA-INC-'+secrets.token_hex(5)
users=env['res.users'];partners=env['res.partner'];stores=env['wah.merchant'];products=env['product.template'];orders=env['sale.order'];couriers=env['wah.courier'];sessions=[];caps=env['wah.delivery.capacity']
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
 for role in ['buyer','merchant','courier-a','courier-b','other','admin']:
  password=secrets.token_urlsafe(24)
  u=env['res.users'].with_context(no_reset_password=True,tracking_disable=True).create({'name':tag+' '+role,'login':tag+role+'@example.invalid','password':password,'group_ids':[(6,0,env.ref('base.group_portal').ids if role!='admin' else [env.ref(g).id for g in ['base.group_user','product.group_product_manager','sales_team.group_sale_manager']])]})
  users|=u;partners|=u.partner_id;env.cr.commit();session=requests.Session();session.trust_env=False;sessions.append(session)
  auth=session.post(base+'/web/session/authenticate',json={'jsonrpc':'2.0','method':'call','params':{'db':env.cr.dbname,'login':u.login,'password':password},'id':1},timeout=30).json();assert auth.get('result',{}).get('uid')==u.id
 buyer,merchant,a,b,other,admin=users

 site=env['website'].browse(1)
 store=env['wah.merchant'].create({'name':tag,'owner_id':merchant.id,'website_id':site.id,'category_id':9,'street':'FICTICIO','phone':'000'})
 stores|=store;store.action_approve();partners|=store.partner_id
 product=env['product.template'].create({'name':tag+' producto','type':'consu','sale_ok':True,'list_price':100,'wah_store_id':store.partner_id.id,'website_id':site.id,'taxes_id':[(5,0,0)]});products|=product
 ca,cb=env['wah.courier'].create([{'name':tag+' A','phone':'000','user_id':a.id},{'name':tag+' B','phone':'000','user_id':b.id}]);couriers|=ca|cb
 day=env['sale.order']._wah_local_now().date()+timedelta(days=1)
 def make_order():
  order=env['sale.order'].with_context(send_email=False,tracking_disable=True,mail_notrack=True).create({'partner_id':buyer.partner_id.id,'website_id':site.id,'wah_delivery_date':day,'wah_delivery_window':'midday','order_line':[(0,0,{'product_id':product.product_variant_id.id,'product_uom_qty':1,'price_unit':100,'tax_ids':[(5,0,0)]})]});order.action_confirm();return order

 def blocked(fn):
  try:
   with env.cr.savepoint():fn()
  except (ValidationError,AccessError):return
  raise AssertionError('Se esperaba bloqueo')
 order=make_order();orders|=order;prep=order.wah_preparation_ids
 inc=env['wah.incident'].with_user(merchant)
 shortage=inc._report(None,site,'shortage','Falta una unidad',prep.with_user(merchant),prep.line_ids,1)
 assert inc._report(None,site,'shortage','Falta una unidad',prep.with_user(merchant),prep.line_ids,1)==shortage
 blocked(lambda:prep.with_user(merchant).action_ready())
 denied(lambda:shortage.with_user(other).read(['reason']))
 denied(lambda:shortage.with_user(merchant).write({'state':'resolved'}))
 denied(lambda:shortage.with_user(merchant)._resolve('available','Stock conseguido'))
 blocked(lambda:inc._report(None,site,'shortage','Cantidad invalida',prep.with_user(merchant),prep.line_ids,float('nan')))
 blocked(lambda:inc._report(None,site,'shortage','Cantidad invalida',prep.with_user(merchant),prep.line_ids,2))
 env.cr.commit()
 for idx,path in [(1,'/mi-comercio/pedidos/%s'%prep.id),(1,'/mi-comercio/pedidos/%s/faltante'%prep.id),(1,'/mis-incidencias'),(5,'/mis-incidencias'),(5,'/mi-administracion/cupos')]:
  get(sessions[idx],path)
 assert sessions[4].get(base+'/mi-comercio/pedidos/%s/faltante'%prep.id,timeout=30).status_code==404
 assert sessions[1].get(base+'/mi-administracion/cupos',timeout=30).status_code==404
 r=sessions[5].post(base+'/mis-incidencias/%s/resolver'%shortage.id,data={'action':'available','reason':'Stock disponible','confirmed':'1'},timeout=30)
 assert r.status_code==400
 response,t=get(sessions[5],'/mis-incidencias')
 r=sessions[5].post(base+'/mis-incidencias/%s/resolver'%shortage.id,data={'action':'available','reason':'Producto original disponible','confirmed':'1','csrf_token':csrf(t)},timeout=30)
 assert r.status_code==200,(r.status_code,r.text[-300:])
 refresh();assert shortage.state=='resolved' and order.amount_total==100
 prep.with_user(merchant).action_start();prep.with_user(merchant).action_ready()
 order.write({'wah_courier_id':ca.id});order.action_wah_assign()
 order.with_user(a)._wah_courier_action(site,'accept');order.with_user(a)._wah_courier_action(site,'pickup',preparation_id=prep.id);order.with_user(a)._wah_courier_action(site,'depart')
 env.cr.commit()
 response,t=get(sessions[2],'/mi-reparto/%s/problema'%order.id)
 r=sessions[2].post(base+'/mi-reparto/%s/problema'%order.id,data={'reason':'Vecino ausente, no responde','csrf_token':csrf(t)},timeout=30);assert r.status_code==200
 refresh();failed=env['wah.incident'].search([('order_id','=',order.id),('kind','=','failed')]);assert failed.state=='open'
 blocked(lambda:order.action_wah_deliver())
 blocked(lambda:order._wah_register_collection('cash',100,100,''))
 denied(lambda:order.with_user(b)._wah_lock_courier_portal(site))
 failed.with_user(admin)._resolve('retry','Vecino acepta nuevo horario',day+timedelta(days=1),'afternoon')
 assert order.wah_route_state=='assigned' and prep.state=='collected' and order.amount_total==100
 assert order.wah_delivery_date==day+timedelta(days=1)
 order.action_wah_dispatch();order.action_wah_deliver();order._wah_register_collection('cash',100,100,'')
 # Cancelación completa antes del retiro.
 cancelled=make_order();orders|=cancelled;cp=cancelled.wah_preparation_ids
 ci=inc._report(None,site,'shortage','No hay reposición disponible',cp.with_user(merchant),cp.line_ids,1)
 ci.with_user(admin)._resolve('cancel','Cliente acepta cancelar la compra')
 assert cancelled.state=='cancel' and ci.state=='resolved'
 # Cupo exclusivo en un día sin pedidos reales.
 capday=day+timedelta(days=75)
 assert not env['sale.order'].search_count([('website_id','=',site.id),('wah_delivery_date','=',capday)])
 cap=env['wah.delivery.capacity'].create({'website_id':site.id,'day':capday,'window':'midday','limit':1});caps|=cap
 def draft():
  return env['sale.order'].with_context(send_email=False,tracking_disable=True).create({'partner_id':buyer.partner_id.id,'website_id':site.id,'wah_delivery_date':capday,'wah_delivery_window':'midday','order_line':[(0,0,{'product_id':product.product_variant_id.id,'product_uom_qty':1,'price_unit':100,'tax_ids':[(5,0,0)]})]})
 one=draft();two=draft();orders|=one|two
 one.action_confirm();blocked(two.action_confirm);assert two.state=='draft'
 assert not two._wah_slot_free(capday,'midday')
 one._action_cancel();two.action_confirm();assert two.state=='sale'
 cap.write({'limit':0});assert not one._wah_slot_free(capday,'midday')
 blocked(lambda:cap.with_user(merchant).write({'limit':99}))
 # Reprogramación hacia un turno cerrado hace rollback de estado, fecha e incidencia.
 retry=make_order();orders|=retry;rp=retry.wah_preparation_ids
 rp.action_start();rp.action_ready();retry.write({'wah_courier_id':cb.id});retry.action_wah_assign();retry.with_user(b)._wah_courier_action(site,'accept');rp.action_collect();retry.action_wah_dispatch()
 ri=env['wah.incident'].with_user(b)._report(retry.with_user(b),site,'failed','Cliente no estaba en domicilio')
 blocked(lambda:ri.with_user(admin)._resolve('retry','Reintento sin cupo disponible',capday,'midday'))
 assert retry.wah_route_state=='on_way' and ri.state=='open' and retry.wah_delivery_date==day
 env.cr.commit()
 # Configuración HTTP y aislamiento.
 response,t=get(sessions[5],'/mi-administracion/cupos')
 r=sessions[5].post(base+'/mi-administracion/cupos',data={'csrf_token':csrf(t),'day':str(capday),'window':'midday','limit':'2'},timeout=30);assert r.status_code==200
 refresh();assert cap.limit==2
 assert sessions[4].post(base+'/mis-incidencias/%s/resolver'%ri.id,data={'csrf_token':csrf(get(sessions[4],'/mis-avisos')[1]),'action':'retry','reason':'Manipulación rechazada','confirmed':'1','day':str(capday),'window':'midday'},timeout=30).status_code==404

 # Dos transacciones independientes compiten por el último lugar.
 import threading
 from odoo import api
 concurrent_day=capday+timedelta(days=1)
 concurrent_cap=env['wah.delivery.capacity'].create({'website_id':site.id,'day':concurrent_day,'window':'midday','limit':1});caps|=concurrent_cap
 first=draft();second=draft();orders|=first|second
 (first|second).write({'wah_delivery_date':concurrent_day})
 env.cr.commit()
 held=threading.Event();release=threading.Event();started=threading.Event();outcomes=[];registry=env.registry
 def winner():
  with registry.cursor() as cr:
   e=api.Environment(cr,1,{'send_email':False,'tracking_disable':True})
   try:
    e['sale.order'].browse(first.id).action_confirm();held.set();assert release.wait(15);cr.commit();outcomes.append('confirmed')
   except Exception as exc:outcomes.append(type(exc).__name__+str(exc));held.set()
 def contender():
  from psycopg2.errors import SerializationFailure
  started.set()
  for attempt in range(3):
   with registry.cursor() as cr:
    e=api.Environment(cr,1,{'send_email':False,'tracking_disable':True})
    try:e['sale.order'].browse(second.id).action_confirm();cr.commit();outcomes.append('overbooked');return
    except ValidationError:cr.rollback();outcomes.append('full');return
    except SerializationFailure:cr.rollback();continue
    except Exception as exc:cr.rollback();outcomes.append(type(exc).__name__+str(exc));return
  outcomes.append('retry-exhausted')
 ta=threading.Thread(target=winner);ta.start();assert held.wait(15)
 tb=threading.Thread(target=contender);tb.start();assert started.wait(5);release.set();ta.join(20);tb.join(20)
 assert not ta.is_alive() and not tb.is_alive() and sorted(outcomes)==['confirmed','full'],outcomes
 refresh();assert first.state=='sale' and second.state=='draft'
 print('PASS: dos transacciones independientes, un solo pedido confirmado para el último cupo.')
 print('PASS: faltantes, deduplicación, resolución, cancelación, entrega fallida, reprogramación, bloqueo de entrega/cobro, importes intactos.')
 print('PASS: cupos, cierre, liberación por cancelación, rollback de reprogramación sin cupo, ACL, CSRF y pantallas por rol.')
 preview=Path('tmp/incidents-preview');preview.mkdir(exist_ok=True)
 for filename,session,path in [('comercio.html',sessions[1],'/mis-incidencias'),('administracion.html',sessions[5],'/mis-incidencias'),('cupos.html',sessions[5],'/mi-administracion/cupos')]:
  r,t=get(session,path)
  for script in t.xpath('//script'):script.getparent().remove(script)
  for token in t.xpath('//input[@name="csrf_token"]'):token.set('value','PREVIEW-SIN-SESION')
  t.find('head').insert(0,html.Element('base',href=base+'/'));(preview/filename).write_bytes(html.tostring(t,encoding='utf-8',method='html'))
finally:
 for session in sessions:
  try:session.get(base+'/web/session/logout?redirect=/web/login',timeout=20)
  except requests.RequestException:pass
 refresh()
 if orders:
  env["wah.incident"].search([("order_id","in",orders.ids)]).unlink();orders.wah_collection_ids.unlink();orders.write({'wah_route_state':'pending'});orders.wah_preparation_ids.write({'state':'ready'});pickings=orders.picking_ids;orders.action_unlock();orders.action_cancel();orders.wah_preparation_ids.unlink();pickings.unlink();orders.wah_route_event_ids.unlink();orders.unlink()

 if caps:env.cr.execute('DELETE FROM wah_delivery_capacity WHERE id IN %s',(tuple(caps.ids),))
 products.exists().unlink();stores.exists().unlink();couriers.exists().unlink();users.exists().unlink();partners.exists().unlink();env.cr.commit()
 print('Fixtures y avisos ficticios eliminados; sesiones cerradas; sin mensajes externos.')
