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

def ready(p, cursor):
    from handler import validate_data_readiness
    validate_data_readiness(p, cursor)

def run(p, *names, include_publication=False, include_coverage=False):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SET LOCAL statement_timeout = '5s'"
            )

            if "startDate" in p and "endDate" in p:
                ready(p, cur)

            validate_catalog_filters(cur, p)

            if p.get("storeId") is not None:
                cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM dw.dim_tienda
                        WHERE cod_tienda = %s
                    ) AS valid
                    """,
                    (p["storeId"],)
                )

                if not cur.fetchone()["valid"]:
                    raise ValueError("Unknown storeId")

            out = []
            publication = None

            if include_publication:
                from handler import DataUnavailable

                cur.execute("""
                    SELECT fecha_corte
                    FROM dw.control_publicacion
                    WHERE singleton = true
                """)

                publication = cur.fetchone()

                if not publication:
                    raise DataUnavailable()

            coverage = None
            if include_coverage and os.getenv("SALES_DATA_VERIFIED") == "true":
                from handler import DataUnavailable, get_sales_coverage
                try:
                    start, end = get_sales_coverage(cur)
                    coverage = {"startDate": start.isoformat(), "endDate": end.isoformat()}
                except DataUnavailable:
                    pass

            for name in names:
                query = (Q / (name + ".sql")).read_text(
                    encoding="utf-8"
                )

                cur.execute(query, p)
                out.append(cur.fetchall())

            if include_coverage:
                return coverage, out

            if include_publication:
                return publication, out

            return out

def sales_mix(event):
    p=validate_sales_filters(event); require('PAYMENT_DATA_VERIFIED')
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
    p['month']=m; require('TARGET_DATA_VERIFIED')
    return success(run(p,'sales_targets')[0])

def sales_map(event):
    p=validate_sales_filters(event,('groupBy',)); group=p['groupBy'] or 'municipality'
    if group not in ('municipality','department','zone'): raise ValueError('Invalid groupBy')
    rows=run(p,'sales_map')[0]; groups={}; unmapped=0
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
    require('BRAND_DATA_VERIFIED'); cats,brands,share=run(p,'product_categories','product_brands','products_share'); n=int(limit) if limit else None
    return success(dict(topCategories=cats[:n],topBrands=brands[:n],privateLabelSharePercent=share[0]['share'],brandDataStatus='available',privateLabelDataStatus='available'))

def sales_by_time(event):
    p=validate_sales_filters(event,('storeId','dayType'))
    if p['dayType'] not in (None,'regular','holiday'): raise ValueError('Invalid dayType')
    return success(run(p,'sales_by_time')[0])

def filter_options(event):
    parse(event,set()); require('CATALOG_DATA_VERIFIED')
    coverage = None
    if os.getenv('SALES_DATA_VERIFIED') == 'true':
        coverage, results = run({}, 'filter_options', include_coverage=True)
    else:
        results = run({}, 'filter_options')
    out = {k: [] for k in ('zones', 'departments', 'storeFormats', 'channels')}
    for row in results[0]:
        out[row['kind']].append(dict(id=row['id'], name=row['name']))
    out['salesCoverage'] = coverage
    return success(out)


def open_status(event):
    from handler import DataUnavailable

    p = parse(
        event,
        {
            "departmentId",
            "zoneId",
            "storeFormat",
            "storeId",
            "asOf"
        }
    )

    if p.get("departmentId") and not re.fullmatch(
        r"[0-9]{2}", p["departmentId"]
    ):
        raise ValueError("Invalid departmentId")

    now = datetime.now(BOGOTA)
    instant = now

    if "asOf" in p:
        try:
            instant = datetime.fromisoformat(
                p["asOf"].replace("Z", "+00:00")
            )
        except ValueError:
            raise ValueError("Invalid asOf")

        if instant.tzinfo is None:
            raise ValueError("asOf requires timezone")

        instant = instant.astimezone(BOGOTA)

    if instant.date() != now.date():
        return error(
            400,
            "UNSUPPORTED_DATE",
            "Only current Colombian date is supported"
        )

    require("SCHEDULE_DATA_VERIFIED")

    active = os.getenv("STORE_ACTIVE_STATUS")
    closed = os.getenv("STORE_CLOSED_STATUS")
    convention = os.getenv("SCHEDULE_WEEKDAY_CONVENTION")

    if (
        not active
        or not closed
        or active == closed
        or convention not in ("iso", "sunday0", "monday0")
    ):
        raise DataUnavailable()

    for key in (
        "departmentId",
        "zoneId",
        "storeFormat",
        "storeId"
    ):
        p.setdefault(key, None)

    publication, results = run(
        p,
        "open_status",
        include_publication=True
    )

    snapshot_date = publication["fecha_corte"]

    if snapshot_date is None or snapshot_date > instant.date():
        raise DataUnavailable()

    rows = results[0]

    stores = {}

    for row in rows:
        stores.setdefault(row["storeId"], []).append(row)

    def weekday(value):
        if convention == "iso":
            return value.isoweekday()

        if convention == "sunday0":
            return value.isoweekday() % 7

        return value.weekday()

    def no_service(schedule):
        return (
            schedule is not None
            and schedule["es_24h"] is False
            and schedule["hora_apertura"] is None
            and schedule["hora_cierre"] is None
        )

    def valid_schedule(schedule):
        return (
            schedule is not None
            and (
                schedule["es_24h"] is True
                or (
                    schedule["es_24h"] is False
                    and schedule["hora_apertura"] is not None
                    and schedule["hora_cierre"] is not None
                    and schedule["hora_apertura"]
                    != schedule["hora_cierre"]
                )
            )
        )

    clock = instant.time()
    out = []

    for records in stores.values():
        row = records[0]

        item = {
            key: row[key]
            for key in (
                "storeId",
                "storeName",
                "departmentId",
                "departmentName",
                "zoneId",
                "storeFormat"
            )
        }

        item.update(
            status="unknown",
            opensAt=None,
            closesAt=None,
            isOpen24Hours=None,
            scheduleSource="unknown"
        )

        def show_schedule(schedule, status):
            opening = schedule["hora_apertura"]
            closing = schedule["hora_cierre"]

            item.update(
                status=status,
                scheduleSource="weekly",
                isOpen24Hours=schedule["es_24h"],
                opensAt=(
                    opening.strftime("%H:%M")
                    if opening is not None
                    else None
                ),
                closesAt=(
                    closing.strftime("%H:%M")
                    if closing is not None
                    else None
                )
            )

        if (
            row["fecha_apertura"]
            and instant.date() < row["fecha_apertura"]
        ):
            item["status"] = "closed"

        elif (
            row["estado"] == closed
            or (
                row["fecha_cierre"]
                and instant.date() >= row["fecha_cierre"]
            )
        ):
            item["status"] = "closed"

        elif row["estado"] == active:
            today = next(
                (
                    schedule
                    for schedule in records
                    if schedule["dia_semana"]
                    == weekday(instant.date())
                ),
                None
            )

            previous = next(
                (
                    schedule
                    for schedule in records
                    if schedule["dia_semana"]
                    == weekday(
                        instant.date() - timedelta(days=1)
                    )
                ),
                None
            )

            overnight = (
                valid_schedule(previous)
                and not previous["es_24h"]
                and previous["hora_apertura"]
                > previous["hora_cierre"]
                and clock < previous["hora_cierre"]
                and (
                    row["fecha_apertura"] is None
                    or row["fecha_apertura"]
                    <= instant.date() - timedelta(days=1)
                )
            )

            previous_known = (
                valid_schedule(previous)
                or no_service(previous)
                or row["fecha_apertura"] == instant.date()
            )

            if overnight:
                show_schedule(previous, "open")

            elif no_service(today):
                if previous_known:
                    show_schedule(today, "closed")

            elif valid_schedule(today):
                if today["es_24h"]:
                    show_schedule(today, "open")

                else:
                    opening = today["hora_apertura"]
                    closing = today["hora_cierre"]

                    if opening < closing:
                        opened = opening <= clock < closing
                    else:
                        opened = clock >= opening

                    if opened:
                        show_schedule(today, "open")
                    elif previous_known:
                        show_schedule(today, "closed")

        out.append(item)

    return success(
        dict(
            asOf=instant.isoformat(),
            scheduleSnapshotDate=snapshot_date.isoformat(),
            isEstimated=True,
            stores=out
        )
    )


EXTRA_ROUTES={
 'GET /v1/kpis/sales-mix':sales_mix,'GET /v1/kpis/sales-targets':sales_targets,
 'GET /v1/kpis/sales-map':sales_map,'GET /v1/kpis/products':products,
 'GET /v1/kpis/sales-by-time':sales_by_time,'GET /v1/stores/open-status':open_status,
 'GET /v1/kpis/filter-options':filter_options}
