"""Compra invitada -> registro -> compra nueva: efectivo vacío, total vigente y vuelto."""
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
import secrets, requests
from lxml import html
from odoo.exceptions import ValidationError
assert env.cr.dbname=='wheelwright_ahorra_dev'
base='http://127.0.0.1:8070';tag='QA-EFECTIVO-'+secrets.token_hex(5);email=tag+'@example.invalid'
users=env['res.users'];partners=env['res.partner'];orders=env['sale.order'];products=env['product.template'];stores=env['wah.merchant'];created_provider_ids=[];created_method_ids=[]
s=requests.Session();s.trust_env=False
site=env['website'].browse(1);provider=env['payment.provider'].search([('custom_mode','=','cash_on_delivery'),('state','=','enabled')],limit=1);assert provider
method=provider.payment_method_ids[:1];day=env['sale.order']._wah_local_now().date()+timedelta(days=1)
def refresh():env.cr.rollback();env.invalidate_all()
def get(path):
 r=s.get(base+path,timeout=35);assert r.status_code==200,(path,r.status_code,r.text[-400:]);return r,html.fromstring(r.content)
def csrf(t):return t.xpath('//input[@name="csrf_token"]/@value')[0]
def rpc(path,params):return s.post(base+path,json={'jsonrpc':'2.0','method':'call','params':params,'id':1},timeout=35).json()
def goodrpc(path,params):
 r=rpc(path,params);assert 'error' not in r,r;return r.get('result')
def address():
 path='/shop/address'
 for attempt in range(5):
  r,t=get(path)
  if '/shop/address' not in r.url:return
  form=t.xpath('//form[@name="address_form"]')[0]
  assert not form.xpath('.//input[@name="wah_cash_tendered"]'), 'El efectivo ya no pertenece a la dirección'
  data={i.get('name'):i.get('value','') for i in form.xpath('.//input[@name]') if i.get('type')!='checkbox'}
  for select in form.xpath('.//select[@name]'):
   options=select.xpath('./option[@selected]/@value')
   if options:data[select.get('name')]=options[0]
  data.update(name=tag+' vecino',phone='0000000000',street='FICTICIO - NO ENTREGAR',street2='',email=email,wah_delivery_notes='PRUEBA INTERNA SIN ENTREGA')
  result=s.post(base+'/shop/address/submit',data=data,timeout=35).json();assert result.get('redirectUrl'),result
  response,_=get(result['redirectUrl'])
  if '/shop/address' not in response.url:return
  path=response.url.removeprefix(base)
 raise AssertionError('No terminó la dirección')
def cart(product):
 goodrpc('/shop/cart/add',{'product_template_id':product.id,'product_id':product.product_variant_id.id,'quantity':1})
 address();r,t=get('/shop/payment')
 if '/shop/entrega' in r.url:
  r=s.post(base+'/shop/entrega',data={'csrf_token':csrf(t),'delivery_date':str(day),'delivery_window':'afternoon'},timeout=35);assert r.status_code==200
  t=html.fromstring(r.content)
 assert '/shop/payment' in r.url,r.url
 form=t.xpath('//form[@id="o_payment_form"]')[0];box=t.xpath('//*[@data-wah-payment]')[0]
 refresh()
 order=env['sale.order'].browse(int(box.get('data-order-id')))
 assert box.xpath('.//input[@name="wah_cash_tendered"]/@value')==['']
 assert float(box.get('data-total'))==order.amount_total
 return order,r,t

def params(order,token,amount, cash=None,payment_provider=None):
 p=payment_provider or provider
 return {'access_token':token,'provider_id':p.id,'payment_method_id':p.payment_method_ids[:1].id,'token_id':None,
  'amount':amount,'flow':'redirect','tokenization_requested':False,'landing_route':'/shop/payment/validate',
  'wah_checkout_order_id':order.id,'wah_checkout_total':str(amount),'wah_cash_tendered':cash}
def confirm(order,tx):
 r=s.post(base+'/payment/custom/process',data={'reference':tx.reference},allow_redirects=False,timeout=35);assert r.status_code in (302,303),(r.status_code,r.text[-300:])
 refresh();assert tx.state=='pending'
 with patch.object(type(env['sale.order']),'_send_order_notification_mail',return_value=None):tx.with_context(tracking_disable=True,mail_notrack=True)._post_process()
 env.cr.commit();refresh();assert order.state=='sale' and tx.is_post_processed
 r,t=get('/shop/payment/validate');assert '/shop/confirmation' in r.url,r.url
 return r,t

def preview(filename,response):
 # Copia visual con JS real; se eliminan tokens y rutas de transacción válidos.
 t=html.fromstring(response.content)
 for inp in t.xpath('//input[@name="csrf_token"]'):inp.set('value','PREVIEW-SIN-SESION')
 for el in t.xpath('//*[@data-access-token]'):el.set('data-access-token','PREVIEW-SIN-SESION')
 for el in t.xpath('//*[@data-transaction-route]'):el.set('data-transaction-route','/shop/payment/transaction/0')
 for el in t.xpath('//*[@data-wah-payment]'):el.set('data-order-id','0')
 for script in t.xpath('//script[not(@src)]'):
  if script.text:
   import re
   script.text=re.sub(r'(csrf_token\s*[:=]\s*[\'\"])[^\'\"]+',r'\1PREVIEW-SIN-SESION',script.text)
 t.find('head').insert(0,html.Element('base',href=base+'/'))
 folder=Path('tmp/cash-preview');folder.mkdir(exist_ok=True);(folder/filename).write_bytes(html.tostring(t,encoding='utf-8',method='html'))
try:
 owner=env['res.users'].with_context(no_reset_password=True,tracking_disable=True).create({'name':tag+' comercio','login':tag+'owner@example.invalid','group_ids':[(6,0,env.ref('base.group_portal').ids)]});users|=owner;partners|=owner.partner_id
 store=env['wah.merchant'].create({'name':tag,'owner_id':owner.id,'website_id':site.id,'category_id':9,'street':'FICTICIO','phone':'000'});stores|=store;store.action_approve();partners|=store.partner_id
 for price in [5000,7500]:products|=env['product.template'].create({'name':tag+' producto '+str(price),'type':'consu','sale_ok':True,'is_published':True,'list_price':price,'wah_store_id':store.partner_id.id,'website_id':site.id,'taxes_id':[(5,0,0)]})
 env.cr.commit()
 first,r,t=cart(products[0]);orders|=first;partners|=first.partner_id;assert first.amount_total==5000
 # Simula el dato legado guardado antes del registro. El campo de pago sigue vacío.
 first.write({'wah_cash_tendered':10000});env.cr.commit()
 r,t=get('/shop/payment');assert t.xpath('//input[@name="wah_cash_tendered"]/@value')==['']
 p=params(first,t.xpath('//form[@id="o_payment_form"]/@data-access-token')[0],first.amount_total,10000)
 goodrpc('/shop/payment/transaction/%s'%first.id,p);refresh();tx=first.transaction_ids.sorted('id')[-1]
 assert tx.wah_cash_tendered==10000 and first.wah_cash_change==5000
 confirm(first,tx)
 # Alta real de cuenta en la misma sesión que compró como invitada.
 r,t=get('/web/signup');password=secrets.token_urlsafe(24)
 r=s.post(base+'/web/signup',data={'csrf_token':csrf(t),'name':tag+' vecino','login':email,'password':password,'confirm_password':password,'signup_goal':'buy'},timeout=35)
 assert r.status_code==200 and '/web/signup' not in r.url,(r.status_code,r.url)
 refresh();buyer=env['res.users'].search([('login','=',email)],limit=1);assert buyer;users|=buyer;partners|=buyer.partner_id
 second,r,t=cart(products[1]);orders|=second;partners|=second.partner_id
 assert second.id!=first.id and second.amount_total==7500 and second.wah_cash_tendered==0 and not second.wah_checkout_provider_id
 token=t.xpath('//form[@id="o_payment_form"]/@data-access-token')[0];p=params(second,token,7500)
 before=len(second.transaction_ids)
 for cash in [None,'',0,7499,'NaN','Infinity',-1]:
  result=rpc('/shop/payment/transaction/%s'%second.id,dict(p,wah_cash_tendered=cash));assert 'error' in result,(cash,result)
  refresh();assert len(second.transaction_ids)==before and second.state=='draft'
 for bad in [dict(p,wah_cash_tendered=10000,wah_checkout_order_id=first.id),dict(p,wah_cash_tendered=10000,wah_checkout_total='5000')]:
  assert 'error' in rpc('/shop/payment/transaction/%s'%second.id,bad)
 assert 'error' in rpc('/shop/payment/transaction/%s'%first.id,params(first,first.access_token,5000,10000))
 goodrpc('/shop/payment/transaction/%s'%second.id,dict(p,wah_cash_tendered=10000));refresh();tx2=second.transaction_ids.sorted('id')[-1]
 assert second.wah_cash_change==2500 and first.wah_cash_tendered==10000 and first.wah_cash_change==5000
 # Si cambia el total después de crear la transacción, no se confirma con valores viejos.
 line=second.order_line.filtered(lambda l:not l.is_delivery and not l.display_type);line.write({'price_unit':8000})
 try:
  with env.cr.savepoint():tx2._set_pending()
 except ValidationError:pass
 else:raise AssertionError('Se permitió confirmar un importe viejo')
 line.write({'price_unit':7500});env.cr.commit()
 confirmed,_=confirm(second,tx2);assert 'Vuelto previsto' in confirmed.text
 assert second.wah_cash_tendered==10000 and second.wah_cash_change==2500
 # Copiar un pedido no hereda efectivo ni proveedor.
 copied=second.copy();orders|=copied;assert copied.wah_cash_tendered==0 and not copied.wah_checkout_provider_id
 print('PASS: compra invitada de 5000 con efectivo 10000, registro y nueva compra de 7500 con campo vacío; efectivo obligatorio, vuelto 2500 y pedidos independientes.')
 # Medio no efectivo: proveedor de transferencia ficticio, sin procesar ni cobrar.
 source=env['payment.provider'].search([('custom_mode','=','wire_transfer')],limit=1);assert source
 fake_method=source.with_context(active_test=False).payment_method_ids[:1].copy({'name':tag+' transferencia','code':'qa_wire_'+tag[-8:],'active':True,'provider_ids':[(5,0,0)]});created_method_ids.append(fake_method.id)
 other=source.copy({'name':tag+' transferencia','state':'enabled','is_published':True,'website_id':site.id,'company_id':site.company_id.id,'payment_method_ids':[(6,0,fake_method.ids)]});created_provider_ids.append(other.id)
 env.cr.commit()
 third,r,t=cart(products[1]);orders|=third;partners|=third.partner_id
 radios=t.xpath('//input[@name="o_payment_radio"]');assert any(int(radio.get('data-provider-id'))==other.id for radio in radios)
 preview('pago.html',r)
 p3=params(third,t.xpath('//form[@id="o_payment_form"]/@data-access-token')[0],third.amount_total,10000,other)
 goodrpc('/shop/payment/transaction/%s'%third.id,p3);refresh()
 assert third.wah_cash_tendered==0 and third.wah_cash_change==0 and third.wah_checkout_provider_id==other
 assert not third.transaction_ids.wah_cash_tendered
 print('PASS: transferencia no requiere efectivo y descarta importes residuales; total cambiado y pantalla de otro pedido se rechazan. Sin cobros ni transferencias reales.')
finally:
 try:s.get(base+'/web/session/logout?redirect=/web/login',timeout=20)
 except requests.RequestException:pass
 s.close();refresh()
 # Incluye carritos creados por HTTP aunque un intento se interrumpa antes de agregarlos a orders.
 orders|=env['sale.order'].search([('order_line.product_id','in',products.product_variant_ids.ids)])
 partners|=orders.partner_id|orders.partner_shipping_id|orders.partner_invoice_id
 found=env['res.users'].search([('login','=',email)]);users|=found;partners|=found.partner_id
 if orders:
  env['wah.incident'].search([('order_id','in',orders.ids)]).unlink();orders.wah_collection_ids.unlink();orders.transaction_ids.unlink();orders.write({'wah_route_state':'pending'});orders.wah_preparation_ids.write({'state':'ready'});pickings=orders.picking_ids;orders.action_unlock();orders.action_cancel();orders.wah_preparation_ids.unlink();pickings.unlink();orders.wah_route_event_ids.unlink();orders.unlink()
 products.exists().unlink();stores.exists().unlink();created_providers=env['payment.provider'].browse(created_provider_ids).exists();assert all(record.name.startswith(tag) and record.custom_mode=='wire_transfer' for record in created_providers);created_providers.unlink();created_methods=env['payment.method'].browse(created_method_ids).exists();assert all(record.name.startswith(tag) for record in created_methods);created_methods.unlink();users.exists().unlink();partners=partners.filtered(lambda record:(record.name or '').startswith(tag) or (record.parent_id.name or '').startswith(tag));partners.exists().unlink();env.cr.commit()
 print('Fixtures, cuentas, carritos, transacciones y avisos de prueba eliminados; sesión privada cerrada.')
