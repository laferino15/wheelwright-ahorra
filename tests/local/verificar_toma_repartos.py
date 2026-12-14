"""Toma de repartos, tres comercios y competencia real entre repartidores."""
from pathlib import Path
from datetime import timedelta
import secrets, requests, threading
from lxml import html
from odoo import api, fields
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import SerializationFailure
assert env.cr.dbname=='wheelwright_ahorra_dev'
base='http://127.0.0.1:8070';tag='QA-TOMA-'+secrets.token_hex(5)
users=env['res.users'];partners=env['res.partner'];stores=env['wah.merchant'];products=env['product.template'];orders=env['sale.order'];couriers=env['wah.courier'];sessions=[]
site=env['website'].browse(1)
def refresh():env.cr.rollback();env.invalidate_all()
def get(session,path):
 r=session.get(base+path,timeout=35);assert r.status_code==200,(path,r.status_code,r.text[-400:]);return r,html.fromstring(r.content)
def csrf(tree):return tree.xpath('//input[@name="csrf_token"]/@value')[0]
def blocked(fn,exception=(AccessError,ValidationError)):
 try:
  with env.cr.savepoint():fn()
 except exception:return
 raise AssertionError('Se esperaba bloqueo')
def notice(order,prefix,user):return env['wah.notice'].search([('order_id','=',order.id),('event_key','=like',prefix+'%'),('recipient_id','=',user.id)])
def form_ids(tree):return [int(x.split('/')[-2]) for x in tree.xpath('//form[contains(@action,"/disponibles/")]/@action')]
def choose(session,order,decision):
 _,tree=get(session,'/mi-reparto/disponibles')
 return session.post(base+'/mi-reparto/disponibles/%s/elegir'%order.id,data={'csrf_token':csrf(tree) if tree.xpath('//input[@name="csrf_token"]') else csrf(get(session,'/mis-avisos')[1]),'decision':decision},timeout=35)
try:
 for role in ['buyer','merchant1','merchant2','merchant3','courierA','courierB','courierC','other']:
  password=secrets.token_urlsafe(24)
  u=env['res.users'].with_context(no_reset_password=True,tracking_disable=True).create({'name':tag+' '+role,'login':tag+role+'@example.invalid','password':password,'tz':'America/Argentina/Buenos_Aires','group_ids':[(6,0,env.ref('base.group_portal').ids)]})
  users|=u;partners|=u.partner_id;env.cr.commit();s=requests.Session();s.trust_env=False;sessions.append(s)
  result=s.post(base+'/web/session/authenticate',json={'jsonrpc':'2.0','method':'call','params':{'db':env.cr.dbname,'login':u.login,'password':password},'id':1},timeout=30).json();assert result.get('result',{}).get('uid')==u.id
 buyer,m1,m2,m3,a,b,c,other=users
 for index,owner in enumerate([m1,m2,m3],1):
  store=env['wah.merchant'].create({'name':tag+' local '+str(index),'owner_id':owner.id,'website_id':site.id,'category_id':9,'street':'Dirección ficticia de QA','phone':'000'});stores|=store;store.action_approve();partners|=store.partner_id
  products|=env['product.template'].create({'name':tag+' producto '+str(index),'type':'consu','sale_ok':True,'list_price':100,'wah_store_id':store.partner_id.id,'website_id':site.id,'taxes_id':[(5,0,0)]})
 ca,cb,cc=env['wah.courier'].create([{'name':tag+' '+label,'phone':'000','user_id':u.id} for label,u in [('A',a),('B',b),('C',c)]]);couriers|=ca|cb|cc
 day=env['sale.order']._wah_local_now().date()+timedelta(days=1)
 def make_order():
  order=env['sale.order'].with_context(send_email=False,tracking_disable=True,mail_notrack=True).create({'partner_id':buyer.partner_id.id,'website_id':site.id,'wah_delivery_date':day,'wah_delivery_window':'afternoon','order_line':[(0,0,{'product_id':p.product_variant_id.id,'product_uom_qty':1,'price_unit':100,'tax_ids':[(5,0,0)]}) for p in products]});order.action_confirm();return order
 def prep_for(order,user):return order.wah_preparation_ids.filtered(lambda p:p.merchant_id.owner_id==user)
 order=make_order();orders|=order;assert len(order.wah_preparation_ids)==3
 for u in [a,b,c]:assert len(notice(order,'available/',u))==1
 for i,u in enumerate([m1,m2,m3],1):
  n=notice(order,'preparation/',u);assert len(n)==1 and products[i-1].name in n.body
  assert all(p.name not in n.body for p in products if p!=products[i-1])
 env.cr.commit()
 for s in sessions[4:7]:
  _,tree=get(s,'/mi-reparto/disponibles');assert order.id in form_ids(tree)
 assert sessions[7].get(base+'/mi-reparto/disponibles',timeout=30).status_code==404
 assert sessions[4].get(base+'/mi-reparto/%s'%order.id,timeout=30).status_code==404
 assert choose(sessions[6],order,'reject').status_code==200
 refresh();assert env['wah.courier.decline'].search_count([('order_id','=',order.id),('courier_id','=',cc.id)])==1
 assert order.id not in form_ids(get(sessions[6],'/mi-reparto/disponibles')[1])
 assert order.id in form_ids(get(sessions[4],'/mi-reparto/disponibles')[1])
 # Falta de CSRF y GET no pueden tomar un pedido.
 assert sessions[4].post(base+'/mi-reparto/disponibles/%s/elegir'%order.id,data={'decision':'accept'},timeout=30).status_code==400
 assert sessions[4].get(base+'/mi-reparto/disponibles/%s/elegir'%order.id,timeout=30).status_code in (404,405)
 r=choose(sessions[4],order,'accept');assert r.status_code==200 and '/mi-reparto/%s'%order.id in r.url
 refresh();assert order.wah_courier_id==ca and order.wah_courier_accepted_at and order.wah_route_state=='assigned'
 events=len(order.wah_route_event_ids);order.with_user(a)._wah_choose_available(site,'accept');assert len(order.wah_route_event_ids)==events
 env.cr.commit()
 assert order.id not in form_ids(get(sessions[5],'/mi-reparto/disponibles')[1])
 r=choose(sessions[5],order,'accept');assert r.status_code==200 and 'ya no está disponible' in r.text
 assert sessions[5].get(base+'/mi-reparto/%s'%order.id,timeout=30).status_code==404
 assert not notice(order,'pickup-ready/',a)
 for u in [m1,m2]:
  prep=prep_for(order,u);prep.with_user(u).action_start();prep.with_user(u).action_ready()
 assert order._wah_pickup_readiness()['ready']==2 and not order._wah_pickup_readiness()['can_pickup']
 first=prep_for(order,m1)
 blocked(lambda:order.with_user(a)._wah_courier_action(site,'pickup',preparation_id=first.id))
 blocked(first.action_collect)
 blocked(lambda:first.with_user(m1).action_request_pickup())
 blocked(order.action_wah_dispatch)
 assert not notice(order,'pickup-ready/',a)
 env.cr.commit()
 state=sessions[1].get(base+'/mi-comercio/pedidos/%s/estado-retiro'%first.id,timeout=30).json()
 assert state['courier']==ca.name and state['ready']==2 and not state['can_pickup']
 get(sessions[1],'/mi-comercio/pedidos/%s'%first.id)
 get(sessions[4],'/mi-reparto/%s'%order.id)
 last=prep_for(order,m3);last.with_user(m3).action_start();last.with_user(m3).action_ready();last.with_user(m3).action_ready()
 assert order._wah_pickup_readiness()['can_pickup'] and len(notice(order,'pickup-ready/',a))==1
 env.cr.commit()
 state=sessions[4].get(base+'/mi-reparto/%s/estado-retiro'%order.id,timeout=30).json();assert state['ready']==3 and state['can_pickup']
 # Retiro por comercio y por repartidor, ambos protegidos por la misma barrera.
 first.with_user(m1).action_request_pickup();first.with_user(m1).action_merchant_handoff()
 for prep in order.wah_preparation_ids.filtered(lambda p:p!=first):order.with_user(a)._wah_courier_action(site,'pickup',preparation_id=prep.id)
 order.with_user(a)._wah_courier_action(site,'depart');order.with_user(a)._wah_courier_action(site,'deliver');order.with_user(a)._wah_courier_action(site,'collect',method='cash',received=300)
 assert order.amount_total==300 and order.wah_collection_state=='collected'
 print('PASS: confirmación a tres comercios con sus productos, aviso a repartidores, rechazo personal, aceptación y privacidad; 2/3 bloquea y 3/3 habilita retiro con un solo aviso.')
 # Todos listos antes de asignar: texto pendiente y aviso al tomarlo.
 ready_order=make_order();orders|=ready_order
 for u in [m1,m2,m3]:
  prep=prep_for(ready_order,u);prep.with_user(u).action_start();prep.with_user(u).action_ready()
 env.cr.commit();rp=prep_for(ready_order,m1)
 state=sessions[1].get(base+'/mi-comercio/pedidos/%s/estado-retiro'%rp.id,timeout=30).json();assert not state['courier'] and not state['can_pickup']
 r,_=get(sessions[1],'/mi-comercio/pedidos/%s'%rp.id);assert 'Pendiente de asignación' in r.text
 assert choose(sessions[5],ready_order,'accept').status_code==200
 refresh();assert ready_order.wah_courier_id==cb and len(notice(ready_order,'pickup-ready/',b))==1
 state=sessions[1].get(base+'/mi-comercio/pedidos/%s/estado-retiro'%rp.id,timeout=30).json();assert state['courier']==cb.name and state['can_pickup']
 # Una incidencia de cualquier comercio mantiene bloqueado el retiro completo.
 issue=env['wah.incident'].with_user(m1)._report(None,site,'shortage','Faltante de prueba antes del retiro',rp.with_user(m1),rp.line_ids,1)
 assert not ready_order._wah_pickup_readiness()['can_pickup']
 blocked(lambda:ready_order.with_user(b)._wah_courier_action(site,'pickup',preparation_id=prep_for(ready_order,m2).id))
 # Concurrencia real bajo REPEATABLE READ; el segundo reintenta y ve la asignación ganadora.
 race=make_order();orders|=race;env.cr.commit()
 held=threading.Event();release=threading.Event();started=threading.Event();outcomes=[];registry=env.registry
 def win():
  with registry.cursor() as cr:
   e=api.Environment(cr,a.id,{})
   try:e['sale.order'].browse(race.id)._wah_choose_available(e['website'].browse(site.id),'accept');held.set();assert release.wait(15);cr.commit();outcomes.append('accepted')
   except Exception as exc:outcomes.append(type(exc).__name__+str(exc));held.set()
 def contend():
  started.set()
  for attempt in range(3):
   with registry.cursor() as cr:
    e=api.Environment(cr,b.id,{})
    try:e['sale.order'].browse(race.id)._wah_choose_available(e['website'].browse(site.id),'accept');cr.commit();outcomes.append('double');return
    except SerializationFailure:cr.rollback();continue
    except ValidationError:cr.rollback();outcomes.append('unavailable');return
    except Exception as exc:cr.rollback();outcomes.append(type(exc).__name__+str(exc));return
  outcomes.append('exhausted')
 ta=threading.Thread(target=win);ta.start();assert held.wait(15)
 tb=threading.Thread(target=contend);tb.start();assert started.wait(5);release.set();ta.join(20);tb.join(20)
 assert not ta.is_alive() and not tb.is_alive() and sorted(outcomes)==['accepted','unavailable'],outcomes
 refresh();assert race.wah_courier_id==ca and race.wah_route_state=='assigned'
 cb.write({'active':False});env.cr.commit();assert sessions[5].get(base+'/mi-reparto/disponibles',timeout=30).status_code==404
 cb.write({'active':True});env.cr.commit()
 # Dos últimos comercios marcan listo en transacciones superpuestas.
 simultaneous=make_order();orders|=simultaneous
 simultaneous.with_user(b)._wah_choose_available(site,'accept')
 for u in [m1,m2,m3]:prep_for(simultaneous,u).with_user(u).action_start()
 prep_for(simultaneous,m1).with_user(m1).action_ready()
 p2=prep_for(simultaneous,m2);p3=prep_for(simultaneous,m3);env.cr.commit()
 ready_held=threading.Event();ready_release=threading.Event();ready_started=threading.Event();ready_results=[];retries=[]
 def ready_first():
  with registry.cursor() as cr:
   e=api.Environment(cr,m2.id,{})
   try:e['wah.preparation'].browse(p2.id).action_ready();ready_held.set();assert ready_release.wait(15);cr.commit();ready_results.append('first')
   except Exception as exc:ready_results.append(type(exc).__name__+str(exc));ready_held.set()
 def ready_last():
  for attempt in range(3):
   with registry.cursor() as cr:
    e=api.Environment(cr,m3.id,{})
    try:
     assert e['wah.preparation'].browse(p3.id).state=='preparing'
     ready_started.set()
     e['wah.preparation'].browse(p3.id).action_ready();cr.commit();ready_results.append('last');return
    except SerializationFailure:cr.rollback();retries.append(attempt);continue
    except Exception as exc:cr.rollback();ready_results.append(type(exc).__name__+str(exc));return
  ready_results.append('exhausted')
 t1=threading.Thread(target=ready_first);t1.start();assert ready_held.wait(15)
 t2=threading.Thread(target=ready_last);t2.start();assert ready_started.wait(5);ready_release.set();t1.join(20);t2.join(20)
 assert not t1.is_alive() and not t2.is_alive() and sorted(ready_results)==['first','last'] and retries,(ready_results,retries)
 refresh();assert simultaneous._wah_pickup_readiness()['can_pickup'] and len(notice(simultaneous,'pickup-ready/',b))==1
 print('PASS: dos comercios terminan simultáneamente; reintento de snapshot viejo y un solo aviso de retiro completo.')
 # Vista previa estática, sin cookies ni tokens válidos.
 preview=Path('tmp/self-dispatch-preview');preview.mkdir(exist_ok=True)
 for filename,s,path in [('disponibles.html',sessions[6],'/mi-reparto/disponibles'),('comercio.html',sessions[1],'/mi-comercio/pedidos/%s'%rp.id),('repartidor.html',sessions[5],'/mi-reparto/%s'%ready_order.id)]:
  r,t=get(s,path)
  for script in t.xpath('//script'):script.getparent().remove(script)
  for token in t.xpath('//input[@name="csrf_token"]'):token.set('value','PREVIEW-SIN-SESION')
  t.find('head').insert(0,html.Element('base',href=base+'/'));(preview/filename).write_bytes(html.tostring(t,encoding='utf-8',method='html'))
 print('PASS: listo sin asignar, identidad actualizada por endpoint privado, incidente bloquea toda la compra y dos aceptaciones simultáneas asignan un solo repartidor.')
finally:
 for s in sessions:
  try:s.get(base+'/web/session/logout?redirect=/web/login',timeout=20)
  except requests.RequestException:pass
  s.close()
 refresh()
 if orders:
  env['wah.incident'].search([('order_id','in',orders.ids)]).unlink();orders.wah_collection_ids.unlink();orders.write({'wah_route_state':'pending'});orders.wah_preparation_ids.write({'state':'ready'});pickings=orders.picking_ids;orders.action_unlock();orders.action_cancel();orders.wah_preparation_ids.unlink();pickings.unlink();orders.wah_route_event_ids.unlink();orders.unlink()
 products.exists().unlink();stores.exists().unlink();couriers.exists().unlink();users.exists().unlink();partners.exists().unlink();env.cr.commit()
 print('Fixtures, rechazos y avisos de prueba eliminados. Sesiones privadas cerradas.')
