from pathlib import Path
import secrets,requests
from lxml import html
assert env.cr.dbname=='wheelwright_ahorra_dev'
base='http://127.0.0.1:8070';prefix='qa-signup-'+secrets.token_hex(5);sessions=[]
try:
 cases=[('', 'buy','/shop'),('?redirect=/mi-comercio/registro','sell','/mi-comercio/registro'),('?redirect=/my/home','buy','/shop'),('?redirect=/mi-comercio/registro','buy','/shop')]
 for n,(query,goal,destination) in enumerate(cases):
  s=requests.Session();s.trust_env=False;sessions.append(s)
  r=s.get(base+'/web/signup'+query,timeout=30);assert r.status_code==200
  tree=html.fromstring(r.content)
  assert tree.xpath('//select[@name="signup_goal"]')
  csrf=tree.xpath('//input[@name="csrf_token"]/@value')[0]
  redirect=tree.xpath('//input[@name="redirect"]/@value')[0]
  password=secrets.token_urlsafe(26)
  r=s.post(base+'/web/signup'+query,data={'csrf_token':csrf,'name':'PRUEBA DESTINO '+str(n),'login':prefix+str(n)+'@example.invalid','password':password,'confirm_password':password,'redirect':redirect,'signup_goal':goal},timeout=40)
  assert r.status_code==200 and r.url.split('?')[0]==base+destination,(n,r.status_code,r.url,html.fromstring(r.content).xpath('//*[contains(@class,"alert-danger")]/text()'))
  print('PASS: alta',goal,'->',destination)
 s=requests.Session();sessions.append(s)
 for query,target in [('?redirect=https://example.invalid','/shop'),('?redirect=//example.invalid','/shop'),('?redirect=/shop/checkout','/shop/checkout')]:
  t=html.fromstring(s.get(base+'/web/signup'+query,timeout=30).content)
  assert t.xpath('//input[@name="redirect"]/@value')[0]==target
 print('PASS: destino de checkout preservado y redirecciones externas descartadas.')
 # Invalid passwords must retain choice and not create an account.
 t=html.fromstring(s.get(base+'/web/signup?redirect=/mi-comercio/registro',timeout=30).content)
 r=s.post(base+'/web/signup',data={'csrf_token':t.xpath('//input[@name="csrf_token"]/@value')[0],'name':'PRUEBA ERROR','login':prefix+'error@example.invalid','password':'test-one','confirm_password':'test-two','signup_goal':'sell'},timeout=30)
 t=html.fromstring(r.content);assert t.xpath('//select[@name="signup_goal"]/option[@value="sell"]/@selected')
 env.cr.rollback();env.invalidate_all();assert not env['res.users'].search_count([('login','=',prefix+'error@example.invalid')])
 print('PASS: los errores conservan la elección sin crear cuentas ni comercios.')
 # Safe static preview without the browser session or usable form tokens.
 r=s.get(base+'/web/signup',timeout=30);t=html.fromstring(r.content)
 for script in t.xpath('//script'):script.getparent().remove(script)
 for token in t.xpath('//input[@name="csrf_token"]'):token.set('value','PREVIEW-SIN-SESION')
 t.find('head').insert(0,html.Element('base',href=base+'/'))
 Path('tmp/signup-preview').mkdir(exist_ok=True);Path('tmp/signup-preview/index.html').write_bytes(html.tostring(t,encoding='utf-8',method='html'))
finally:
 for s in sessions:
  try:s.get(base+'/web/session/logout?redirect=/web/login',timeout=20)
  except requests.RequestException:pass
 env.cr.rollback();env.invalidate_all()
 users=env['res.users'].search([('login','=like',prefix+'%@example.invalid')]);partners=users.partner_id
 assert all(u.has_group('base.group_portal') and not u.has_group('base.group_user') for u in users)
 users.unlink();partners.exists().unlink();env.cr.commit()
 print('Cuentas ficticias eliminadas y sesiones cerradas. Sin comercios creados ni permisos administrativos otorgados.')
