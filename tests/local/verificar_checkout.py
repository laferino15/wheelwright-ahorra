"""Prueba local del formulario; no confirma pedidos ni ejecuta pagos."""
from pathlib import Path
import requests
from lxml import html

s = requests.Session()
s.trust_env = False
base = 'http://127.0.0.1:8070'
def get(path):
    r=s.get(base+path, timeout=25)
    assert r.status_code == 200, (path,r.status_code)
    return r, html.fromstring(r.content)

r, doc = get('/shop/milanesas-de-carne-1-kg-57')
product_id = int(doc.xpath('//input[@name="product_id"]/@value')[0])
result=s.post(base+'/shop/cart/add', json={'jsonrpc':'2.0','method':'call','params':{'product_template_id':57,'product_id':product_id,'quantity':1},'id':1}, timeout=25).json()
assert 'error' not in result, str(result)
r, doc = get('/shop/address')
assert doc.xpath('//form[contains(@class,"wah-checkout")]'), 'Formulario local no renderizado'
Path('formulario-verificado.html').write_text(r.text,encoding='utf-8')
form = doc.xpath('//form[@name="address_form"]')[0]
data={e.get('name'):e.get('value','') for e in form.xpath('.//input[@name]') if e.get('type')!='checkbox'}
assert not form.xpath('.//input[@name="wah_cash_tendered"]'), 'El efectivo se completa en el pago, no en la dirección'
data.update(name='PRUEBA TECNICA WHEEL-AHORRA',phone='0000000000',street='DOMICILIO DE PRUEBA - NO ENTREGAR',street2='Prueba interna',email='',wah_delivery_notes='PRUEBA: tocar timbre. NO PREPARAR NI ENTREGAR.')
print('PASS: dirección sin efectivo; el monto se solicita por pedido en el paso de pago')

data['wah_invoice']='1'
invoice=s.post(base+'/shop/address/submit',data=data,timeout=25).json()
assert invoice.get('invalid_fields'), invoice
print('PASS: factura con datos especificos conserva validacion fiscal')
data.pop('wah_invoice')
phone=data.pop('phone')
missing=s.post(base+'/shop/address/submit',data=data,timeout=25).json()
assert 'phone' in missing.get('invalid_fields',[]),missing
print('PASS: telefono obligatorio validado por servidor')
data['phone']=phone
res=s.post(base+'/shop/address/submit',data=data,timeout=25)
assert res.status_code==200,res.status_code
feedback=res.json()
assert feedback.get('redirectUrl'), str(feedback)
print('PASS: acepta compra particular sin correo ni documento')
r,doc=get(feedback['redirectUrl'])
print('Siguiente paso:',r.url)
r,payment=get('/shop/payment')
print('Pago HTTP:',r.status_code,'efectivo disponible:','Efectivo al recibir' in r.text)
assert 'Efectivo al recibir' in r.text
print('PASS: acceso a revisión y pago al recibir sin confirmar pedido')
Path('pago-verificado.html').write_text(r.text,encoding='utf-8')
