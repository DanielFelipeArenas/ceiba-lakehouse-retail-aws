import os
import re
from calendar import monthrange
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import parse_qsl
from database import get_connection
from validators import validate_sales_filters, validate_catalog_filters
from responses import success, error

Q = Path(__file__).parent / 'queries'
BOGOTA = timezone(timedelta(hours=-5))

def parse(event, allowed):
    result = {}
    for k,v in parse_qsl(event.get('rawQueryString',''), keep_blank_values=True, strict_parsing=True):
        if k not in allowed or k in result or not v.strip() or v.lower() == 'all':
            raise ValueError(f'Invalid parameter: {k}')
        result[k] = v
    return result

def require(flag):
    from handler import DataUnavailable
    if os.getenv(flag) != 'true':
        raise DataUnavailable()

def ready(p):
    from handler import validate_data_readiness
    validate_data_readiness(p)

def run(p, *names):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = '5s'")
            validate_catalog_filters(cur,p)
            if p.get('storeId') is not None:
                cur.execute('SELECT EXISTS(SELECT 1 FROM dw.dim_tienda WHERE cod_tienda=%s) AS valid',(p['storeId'],))
                if not cur.fetchone()['valid']: raise ValueError('Unknown storeId')
            out=[]
            for name in names:
                cur.execute((Q / (name+'.sql')).read_text(encoding='utf-8'),p)
                out.append(cur.fetchall())
            return out

def sales_mix(event):
    p=validate_sales_filters(event); ready(p); require('PAYMENT_DATA_VERIFIED')
    sales,payments=run(p,'mix_channels','mix_payments')
    channels={}
    for r in sales:
        k=r['channelId']; c=channels.setdefault(k,dict(channelId=k,channelName=r['channelName'],netSales=0,byDepartment=[]))
        c['netSales']+=r['netSales']; c['byDepartment'].append({k:r[k] for k in ('departmentId','departmentName','netSales')})
    return success(dict(byChannel=sorted(channels.values(),key=lambda x:(-x['netSales'],x['channelId'])),paymentDataStatus='available',byPaymentMethod=payments))

def sales_targets(event):
    p=parse(event,{'month','departmentId','zoneId','storeFormat'})
    m=p.get('month','')
    if not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])',m): raise ValueError('Invalid month')
    start=date.fromisoformat(m+'-01'); end=start.replace(day=monthrange(start.year,start.month)[1])
    from urllib.parse import urlencode
    p=validate_sales_filters({'rawQueryString':urlencode(dict({k:v for k,v in p.items() if k!='month'},startDate=start,endDate=end))})
    p['month']=m; ready(p); require('TARGET_DATA_VERIFIED')
    return success(run(p,'sales_targets')[0])

def sales_map(event):
    p=validate_sales_filters(event,('groupBy',)); group=p['groupBy'] or 'municipality'
    if group not in ('municipality','department','zone'): raise ValueError('Invalid groupBy')
    ready(p); rows=run(p,'sales_map')[0]; groups={}; unmapped=0
    for r in rows:
        gid,name={'municipality':('municipalityId','municipalityName'),'department':('departmentId','departmentName'),'zone':('zoneId','zoneName')}[group]
        k=r[gid]
        if not k or not r[name]: unmapped+=r['netSales']; continue
        g=groups.setdefault(k,dict(geographyId=k,geographyName=r[name],departmentId=r['departmentId'],departmentName=r['departmentName'],latitude=None,longitude=None,netSales=0,coordinateSource='unavailable'))
        g['netSales']+=r['netSales']
        if g['departmentId']!=r['departmentId']: g['departmentId']=g['departmentName']=None
        if g['latitude'] is None and r['latitude'] is not None and r['longitude'] is not None and -90<=r['latitude']<=90 and -180<=r['longitude']<=180:
            g.update(latitude=r['latitude'],longitude=r['longitude'],coordinateSource='representativeStore')
    return success(dict(groupBy=group,items=sorted(groups.values(),key=lambda x:(-x['netSales'],x['geographyId'])),unmappedNetSales=unmapped))

def products(event):
    p=validate_sales_filters(event,('limit',)); limit=p['limit']
    if limit is not None and (not re.fullmatch(r'[0-9]{1,4}',limit) or not 1<=int(limit)<=1000): raise ValueError('Invalid limit')
    ready(p); require('BRAND_DATA_VERIFIED'); cats,brands,share=run(p,'product_categories','product_brands','product_share'); n=int(limit) if limit else None
    return success(dict(topCategories=cats[:n],topBrands=brands[:n],privateLabelSharePercent=share[0]['share'],brandDataStatus='available',privateLabelDataStatus='available'))

def sales_by_time(event):
    p=validate_sales_filters(event,('storeId','dayType'))
    if p['dayType'] not in (None,'regular','holiday'): raise ValueError('Invalid dayType')
    ready(p); return success(run(p,'sales_by_time')[0])

def filter_options(event):
    parse(event,set()); require('CATALOG_DATA_VERIFIED')
    rows=run({},'filter_options')[0]; out={k:[] for k in ('zones','departments','storeFormats','channels')}
    for r in rows: out[r['kind']].append(dict(id=r['id'],name=r['name']))
    return success(out)

def open_status(event):
    p=parse(event,{'departmentId','zoneId','storeFormat','storeId','asOf'})
    if p.get('departmentId') and not re.fullmatch(r'[0-9]{2}',p['departmentId']): raise ValueError('Invalid departmentId')
    now=datetime.now(BOGOTA); instant=now
    if 'asOf' in p:
        try: instant=datetime.fromisoformat(p['asOf'].replace('Z','+00:00'))
        except ValueError: raise ValueError('Invalid asOf')
        if instant.tzinfo is None: raise ValueError('asOf requires timezone')
        instant=instant.astimezone(BOGOTA)
    if instant.date()!=now.date(): return error(400,'UNSUPPORTED_DATE','Only current Colombian date is supported')
    require('SCHEDULE_DATA_VERIFIED')
    from handler import DataUnavailable
    if os.getenv('SCHEDULE_SNAPSHOT_DATE')!=now.date().isoformat(): raise DataUnavailable()
    for k in ('departmentId','zoneId','storeFormat','storeId'): p.setdefault(k,None)
    rows=run(p,'open_status')[0]; stores={}
    for r in rows: stores.setdefault(r['storeId'],[]).append(r)
    out=[]
    # Source status and weekday convention must be confirmed before evaluating hours.
    active=os.getenv('STORE_ACTIVE_STATUS'); closed=os.getenv('STORE_CLOSED_STATUS'); convention=os.getenv('SCHEDULE_WEEKDAY_CONVENTION')
    for records in stores.values():
        r=records[0]; item={k:r[k] for k in ('storeId','storeName','departmentId','departmentName','zoneId','storeFormat')}; item.update(status='unknown',opensAt=None,closesAt=None,isOpen24Hours=None,scheduleSource='unknown')
        if (r['fecha_apertura'] and instant.date()<r['fecha_apertura']) or (closed and r['estado']==closed): item['status']='closed'
        elif active and r['estado']==active and convention in ('iso','sunday0','monday0') and not r['fecha_cierre']:
            day=lambda d: d.isoweekday() if convention=='iso' else (d.isoweekday()%7 if convention=='sunday0' else d.weekday())
            today=next((x for x in records if x['dia_semana']==day(instant.date())),None); prev=next((x for x in records if x['dia_semana']==day(instant.date()-timedelta(days=1))),None); clock=instant.time()
            def valid(x): return x and (x['es_24h'] or (x['hora_apertura'] is not None and x['hora_cierre'] is not None and x['hora_apertura']!=x['hora_cierre']))
            def overnight(x): return valid(x) and not x['es_24h'] and x['hora_apertura']>x['hora_cierre'] and clock<x['hora_cierre']
            def show(x,status):
                item.update(status=status,scheduleSource='weekly',isOpen24Hours=x['es_24h'],opensAt=x['hora_apertura'].strftime('%H:%M') if x['hora_apertura'] else None,closesAt=x['hora_cierre'].strftime('%H:%M') if x['hora_cierre'] else None)
            if overnight(prev): show(prev,'open')
            elif valid(today):
                a,b=today['hora_apertura'],today['hora_cierre']; opened=today['es_24h'] or (a<=clock<b if a<b else clock>=a)
                if opened or valid(prev): show(today,'open' if opened else 'closed')
        out.append(item)
    return success(dict(asOf=instant.isoformat(),stores=out))

EXTRA_ROUTES={
 'GET /v1/kpis/sales-mix':sales_mix,'GET /v1/kpis/sales-targets':sales_targets,
 'GET /v1/kpis/sales-map':sales_map,'GET /v1/kpis/products':products,
 'GET /v1/kpis/sales-by-time':sales_by_time,'GET /v1/stores/open-status':open_status,
 'GET /v1/kpis/filter-options':filter_options}
