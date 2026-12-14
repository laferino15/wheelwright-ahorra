from pathlib import Path
import requests,secrets
from lxml import html
assert env.cr.dbname=='wheelwright_ahorra_dev'
users=env['res.users'];partners=env['res.partner'];base='http://127.0.0.1:8070'
try:
 sessions=[]
 for role in ['admin','portal']:
  groups=[env.ref('base.group_portal').id] if role=='portal' else [env.ref(g).id for g in ['base.group_user','product.group_product_manager','sales_team.group_sale_manager']]
  password=secrets.token_urlsafe(26)
  u=env['res.users'].with_context(no_reset_password=True,tracking_disable=True).create({'name':'Administrador de prueba' if role=='admin' else 'Cliente de prueba','login':'admin-panel-'+secrets.token_hex(6)+'@example.invalid','password':password,'group_ids':[(6,0,groups)]})
  users|=u;partners|=u.partner_id;env.cr.commit()
  session=requests.Session();session.trust_env=False
  result=session.post(base+'/web/session/authenticate',json={'jsonrpc':'2.0','method':'call','params':{'db':env.cr.dbname,'login':u.login,'password':password},'id':1},timeout=30).json()
  assert result.get('result',{}).get('uid')==u.id
  sessions.append(session)
 admin,portal=sessions
 for path in ['/my','/my/home','/mi-administracion']:
  response=admin.get(base+path,timeout=30)
  assert response.status_code==200,(path,response.status_code,response.text[-1000:])
  assert 'Lo que necesita tu atención' in response.text and 'ADMINISTRACIÓN' in response.text
  assert 'Sus facturas' not in response.text
 tree=html.fromstring(response.content)
 links=tree.xpath('//section[contains(@class,"wah-admin-modules")]/a/@href')
 assert len(links)==9,links
 for link in links:
  result=admin.get(base+link,timeout=30);assert result.status_code==200,(link,result.status_code)
 for path in ['/my/home','/mi-administracion']:
  result=portal.get(base+path,timeout=30)
  if path=='/my/home':assert result.status_code==200 and 'Lo que necesita tu atención' not in result.text
  else:assert result.status_code==404,result.status_code
 assert requests.get(base+'/mi-administracion',allow_redirects=False,timeout=30).status_code in (302,303)
 # Save a self-contained preview without session data or scripts, using the public CSS assets.
 for script in tree.xpath('//script'):script.getparent().remove(script)
 head=tree.find('head');base_node=html.Element('base',href=base+'/');head.insert(0,base_node)
 preview=Path('tmp/admin-preview');preview.mkdir(exist_ok=True)
 (preview/'index.html').write_bytes(html.tostring(tree,encoding='utf-8',method='html'))
 print('PASS: /my, /my/home y /mi-administracion personalizados; nueve accesos de gestión válidos.')
 print('PASS: cliente y visitante sin acceso al panel; permisos nativos sin sudo.')
finally:
 env.cr.rollback();env.invalidate_all()
 for session in locals().get('sessions',[]):session.get(base+'/web/session/logout',timeout=20)
 users.sudo().exists().unlink();partners.sudo().exists().unlink();env.cr.commit()
 print('Sesiones cerradas y cuentas ficticias eliminadas.')
