"""Sesiones, alta de dueño y publicación clara. Fixtures locales eliminados."""
import secrets,requests
from urllib.parse import urlsplit,parse_qs
from pathlib import Path
from lxml import html
assert env.cr.dbname=='wheelwright_ahorra_dev'
base='http://127.0.0.1:8070';tag='QA-EXPERIENCIA-'+secrets.token_hex(5)
users=env['res.users'];partners=env['res.partner'];stores=env['wah.merchant'];proposals=env['wah.merchant.product'];products=env['product.template'];sessions=[]
def refresh():env.cr.rollback();env.invalidate_all()
def tree(r):assert r.status_code==200,(r.status_code,r.url,r.text[-400:]);return html.fromstring(r.content)
def csrf(t):return t.xpath('//input[@name="csrf_token"]/@value')[0]
def get(path,s=None):return (s or sessions[0]).get(base+path,timeout=35)
def action(section,rid,key,confirm=True):
 t=tree(get('/mi-administracion/'+section+'/'+str(rid)))
 data={'csrf_token':csrf(t),'action':key}
 if confirm:data['confirmed']='1'
 r=sessions[0].post(base+'/mi-administracion/'+section+'/'+str(rid)+'/accion',data=data,timeout=35)
 assert r.status_code==200,(key,r.status_code)
 if confirm:assert 'La operación se registró correctamente.' in r.text,(key,html.fromstring(r.content).xpath('//*[contains(@class,"alert-danger")]/text()'))
 else:assert 'Confirmá que revisaste' in r.text
 refresh();return r
try:
 password=secrets.token_urlsafe(24)
 manager=env['res.users'].with_context(no_reset_password=True,tracking_disable=True).create({'name':tag+' admin','login':tag+'admin@example.invalid','password':password,'group_ids':[(6,0,[env.ref(g).id for g in ['base.group_user','product.group_product_manager','sales_team.group_sale_manager']])]})
 users|=manager;partners|=manager.partner_id;env.cr.commit()
 s=requests.Session();s.trust_env=False;sessions.append(s)
 r=s.post(base+'/web/session/authenticate',json={'jsonrpc':'2.0','method':'call','params':{'db':env.cr.dbname,'login':manager.login,'password':password},'id':1},timeout=30).json();assert r.get('result',{}).get('uid')==manager.id
 # Error recovery: HTTP 400 remains and no original operation runs.
 anon=requests.Session();sessions.append(anon)
 r=anon.post(base+'/web/login',data={'login':'not-sent@example.invalid','password':'not-submitted','csrf_token':'invalid'},timeout=30)
 assert r.status_code==400 and 'Esta pestaña necesita actualizarse' in r.text
 assert html.fromstring(r.content).xpath('//a[@href="/web/login"]')
 assert 'no-store' in get('/web/login',anon).headers.get('Cache-Control','')
 r=s.post(base+'/mi-administracion/comercios/nuevo/guardar',data={'csrf_token':'invalid','name':tag},timeout=30)
 assert r.status_code==400 and '/mi-administracion/comercios/nuevo' in r.text
 refresh();assert not env['wah.merchant'].search_count([('name','=',tag)])
 print('PASS: CSRF rechaza sin ejecutar y muestra recuperación; formularios privados sin caché.')
 t=tree(get('/mi-administracion/comercios/nuevo'))
 assert t.xpath('//input[@name="new_owner_email"]')
 assert not t.xpath('//select[@name="owner_id"]/@required')
 data={'csrf_token':csrf(t),'name':tag,'owner_id':'','new_owner_name':tag+' dueño','new_owner_email':tag+'owner@example.invalid','category_id':'9','street':'Dirección ficticia','phone':'000000','commission_rate':'0'}
 r=s.post(base+'/mi-administracion/comercios/nuevo/guardar',data=data,timeout=35)
 t=tree(r);assert 'La operación se registró correctamente.' in r.text, t.xpath('//*[contains(@class,"alert-danger")]/text()')
 refresh();store=env['wah.merchant'].search([('name','=',tag)]);stores|=store
 owner=store.owner_id;users|=owner;partners|=owner.partner_id
 assert owner.has_group('base.group_portal') and not owner.has_group('base.group_user')
 invite=t.xpath('//input[@aria-label="Enlace privado de activación del dueño"]/@value')[0]
 assert parse_qs(urlsplit(invite).query)['redirect']==['/mi-comercio/registro']
 assert not env['mail.mail'].search_count([('email_to','ilike',owner.login)])
 # A duplicate email must not create a second account or commerce.
 t=tree(get('/mi-administracion/comercios/nuevo'));data['csrf_token']=csrf(t);data['name']=tag+' duplicado'
 r=s.post(base+'/mi-administracion/comercios/nuevo/guardar',data=data,timeout=30);assert 'Ese correo ya tiene una cuenta' in r.text
 refresh();assert not env['wah.merchant'].search_count([('name','=',tag+' duplicado')])
 action('comercios',store.id,'approve');partners|=store.partner_id
 # Activate the temporary owner's account using the native invitation flow.
 owner_session=requests.Session();owner_session.trust_env=False;sessions.append(owner_session)
 t=tree(owner_session.get(invite,timeout=30));password2=secrets.token_urlsafe(24)
 data={n:t.xpath('//input[@name="'+n+'"]/@value')[0] for n in ['csrf_token','token','redirect']}
 data.update(name=owner.name,login=owner.login,password=password2,confirm_password=password2)
 r=owner_session.post(invite,data=data,timeout=40);assert r.status_code==200 and '/mi-comercio' in r.url
 refresh();assert owner.login_date
 assert 'Enlace privado de activación del dueño' not in get('/mi-administracion/comercios/'+str(store.id)).text
 print('PASS: alta del dueño, enlace privado, activación nativa, grupos portal y duplicados bloqueados; no envío automático al crear.')
 image=env['product.template'].search([('image_1920','!=',False)],limit=1).image_1920
 proposal=env['wah.merchant.product'].create({'merchant_id':store.id,'name':tag+' producto','presentation':'unidad','category_id':9,'price':100,'image':image,'state':'pending','available':False,'stock_tracking':True,'stock_quantity':5})
 proposals|=proposal;env.cr.commit()
 r=get('/mi-administracion/productos/'+str(proposal.id));assert 'Aprobar manteniendo venta pausada' in r.text and 'Aprobar y habilitar venta' in r.text
 action('productos',proposal.id,'approve_sell',confirm=False);assert proposal.state=='pending'
 action('productos',proposal.id,'approve_sell');products|=proposal.product_tmpl_id
 assert proposal.state=='approved' and proposal.available and proposal.product_tmpl_id.is_published
 assert 'Visible para comprar' in get('/mi-administracion/productos/'+str(proposal.id)).text
 assert 'Visible para comprar' in get('/mi-comercio/productos',owner_session).text
 action('productos',proposal.id,'pause_sale');assert proposal.state=='approved' and not proposal.available and not proposal.product_tmpl_id.is_published
 assert 'Venta pausada' in get('/mi-comercio/productos',owner_session).text
 action('productos',proposal.id,'enable_sale');assert proposal.available and proposal.stock_quantity==5
 proposal.action_update_stock(True,0,True);env.cr.commit()
 assert 'Agotado' in get('/mi-comercio/productos',owner_session).text
 assert 'Estado en tienda' in get('/mi-administracion/productos').text
 print('PASS: aprobación explícita con venta, pausa sin perder aprobación, stock conservado y estado claro visible/pausado/agotado.')
 # Fresh HTML for visual inspection, without usable form or invitation tokens.
 preview=Path('tmp/experience-preview');preview.mkdir(exist_ok=True)
 for filename,path in [('nuevo-comercio.html','/mi-administracion/comercios/nuevo'),('producto.html','/mi-administracion/productos/'+str(proposal.id))]:
  t=tree(get(path))
  for script in t.xpath('//script'):script.getparent().remove(script)
  for token in t.xpath('//input[@name="csrf_token"]'):token.set('value','PREVIEW-SIN-SESION')
  t.find('head').insert(0,html.Element('base',href=base+'/'));(preview/filename).write_bytes(html.tostring(t,encoding='utf-8',method='html'))
finally:
 for session in sessions:
  try:session.get(base+'/web/session/logout?redirect=/web/login',timeout=20)
  except requests.RequestException:pass
 refresh();products|=proposals.exists().product_tmpl_id;partners|=stores.exists().partner_id
 proposals.exists().unlink();products.exists().unlink();stores.exists().unlink()
 env['product.value'].search([('user_id','in',users.ids)]).unlink();users.exists().unlink();partners.exists().unlink();env.cr.commit()
 print('Cuentas, comercios y productos ficticios eliminados; sesiones cerradas.')
