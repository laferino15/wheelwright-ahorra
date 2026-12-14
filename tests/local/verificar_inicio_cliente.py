import requests,secrets
from lxml import html
assert env.cr.dbname=='wheelwright_ahorra_dev'
base='http://127.0.0.1:8070';users=env['res.users'];stores=env['wah.merchant'];couriers=env['wah.courier'];partners=env['res.partner'];sessions=[];password=secrets.token_urlsafe(24)
try:
 for role in ['cliente','comercio','repartidor']:
  u=env['res.users'].with_context(no_reset_password=True,tracking_disable=True).create({'name':'QA destino '+role,'login':'qa-login-'+secrets.token_hex(6)+'@example.invalid','password':password,'group_ids':[(6,0,env.ref('base.group_portal').ids)]})
  users|=u;partners|=u.partner_id
 stores=env['wah.merchant'].create({'name':'QA LOGIN COMERCIO','owner_id':users[1].id,'website_id':1,'category_id':9,'street':'FICTICIO','phone':'000'})
 couriers=env['wah.courier'].create({'name':'QA LOGIN REPARTIDOR','phone':'000','user_id':users[2].id});env.cr.commit()
 cases=[(users[0],None,'/shop'),(users[0],'/','/shop'),(users[0],'/my/home?','/shop'),(users[0],'/my/orders','/my/orders'),(users[0],'/mi-comercio/registro','/mi-comercio/registro'),(users[1],None,'/mi-comercio'),(users[2],None,'/mi-reparto')]
 for user,target,expected in cases:
  session=requests.Session();session.trust_env=False;sessions.append(session)
  r=session.get(base+'/web/login',timeout=30);t=html.fromstring(r.content)
  data={'login':user.login,'password':password,'csrf_token':t.xpath('//input[@name="csrf_token"]/@value')[0]}
  if target is not None:data['redirect']=target
  r=session.post(base+'/web/login',data=data,timeout=30)
  assert r.status_code==200 and r.url.split('?')[0]==base+expected,(target,expected,r.status_code,r.url)
  print('PASS:',user.name,target,'->',expected)
finally:
 for session in sessions:
  try:session.get(base+'/web/session/logout?redirect=/web/login',timeout=20)
  except requests.RequestException:pass
 env.cr.rollback();env.invalidate_all();stores.exists().unlink();couriers.exists().unlink();users.exists().unlink();partners.exists().unlink();env.cr.commit()
 print('Sesiones cerradas y cuentas ficticias eliminadas.')
