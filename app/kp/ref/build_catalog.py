import openpyxl, re, json, sys
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

RATE = float(sys.argv[1]); RATE_DATE = sys.argv[2]
src = openpyxl.load_workbook('/workspace/ref/source.xlsx', data_only=True).active
rows, seen = [], set()
for r in src.iter_rows(min_row=4, values_only=True):
    n, name, qty, unit, price = r[1:6]
    if not name or not isinstance(price,(int,float)): continue
    name = str(name).strip()
    if name in seen: continue
    seen.add(name); rows.append((name, unit, float(price)))

def cat(n):
    l = n.lower()
    if l.startswith('светодиодный модуль'): return 'Модули'
    if 'кейс' in l: return 'Прочее'
    if 'кабинет' in l or l.startswith('балка') or l.startswith('плашка'): return 'Кабинеты'
    if 'блок питания' in l or 'вентилятор' in l: return 'Питание'
    if 'приёмная карта' in l or 'приемная карта' in l: return 'Приёмные карты'
    if any(k in l for k in ['передающая карта','медиаконвертер','sfp','hub/']): return 'Передающие карты'
    if any(k in l for k in ['контроллер','процессор','novastar h ','проигрыватель']): return 'Контроллеры'
    if any(k in l for k in ['патчкорд','перемычка','разъем','кабель','шлейф']): return 'Кабели'
    return 'Прочее'

RES_FIX = {(1.53,320):208,(1.53,160):104}
mods, other = [], {}
mre = re.compile(r'Dahua (интерьерный|уличный) P([\d.]+) (\d+)[xXх](\d+)\s*(?:(\d+) Hz)?\s*(.*)', re.I)
for name, unit, p in rows:
    c = cat(name)
    if c == 'Модули':
        m = mre.search(name); env, pitch, w, h, hz, rest = m.groups()
        pitch=float(pitch); w=int(w); h=int(h)
        rx = RES_FIX.get((pitch,w), round(w/pitch)); ry = RES_FIX.get((pitch,h), round(h/pitch))
        per_m2 = 1e6/(w*h)
        feat = rest.strip().replace('Гибкий','гибкий')
        mods.append(dict(name=name, env='Интерьер' if env.startswith('инт') else 'Улица', pitch=pitch,
            w=w, h=h, hz=int(hz) if hz else None, feat=feat or '—', rx=rx, ry=ry,
            px_m2=round(rx*ry*per_m2), mod_m2=round(per_m2,2), usd=p, usd_m2=round(p*per_m2,2)))
    else:
        other.setdefault(c, []).append(dict(name=name, unit=unit or 'шт', usd=p))
mods.sort(key=lambda d:(d['env']!='Интерьер', d['w']*d['h']!=320*160, d['pitch'], d['feat']!='—', d['feat'], d['hz'] or 0))

json.dump(dict(source='Прайс поставщика (xlsx от Максима, 29.09.2026), цены в USD за шт., оплата по курсу ЦБ на день оплаты',
    usd_rate=RATE, usd_rate_date=RATE_DATE, modules=mods, other=other),
    open('/workspace/ref/catalog.json','w'), ensure_ascii=False, indent=1)

wb = openpyxl.Workbook()
H = Font(bold=True, color='FFFFFF'); HF = PatternFill('solid', fgColor='1F1F1F')
ps = wb.active; ps.title = 'Параметры'
ps['A1']='Курс USD, ₽'; ps['B1']=RATE
ps['A2']='Дата курса'; ps['B2']=RATE_DATE
ps['A3']='Примечание'; ps['B3']='Цены поставщика в USD, оплата по курсу ЦБ на день оплаты. Поменяйте курс в B1, рублёвые колонки пересчитаются.'
ps['A4']='Источник'; ps['B4']='Прайс поставщика от 29.09.2026 (xlsx), только позиции в наличии'
ps.column_dimensions['A'].width=16; ps.column_dimensions['B'].width=100
for c in ('A1','A2','A3','A4'): ps[c].font=Font(bold=True)

def sheet(title, headers, data, widths, rub_cols):
    ws = wb.create_sheet(title); ws.append(headers)
    for i,_ in enumerate(headers,1):
        c=ws.cell(1,i); c.font=H; c.fill=HF; c.alignment=Alignment(wrap_text=True, vertical='center')
    for rowi, d in enumerate(data, 2):
        ws.append(d)
        for usd_col, rub_col in rub_cols:
            ws.cell(rowi, rub_col, f'=ROUND({get_column_letter(usd_col)}{rowi}*Параметры!$B$1,0)').number_format='# ##0 ₽'
    for i,w in enumerate(widths,1): ws.column_dimensions[get_column_letter(i)].width=w
    ws.freeze_panes='B2'; ws.auto_filter.ref=ws.dimensions
    return ws

sheet('Модули', ['Наименование','Среда','Шаг, мм','Модуль, мм','Частота, Гц','Исполнение','Разрешение модуля','Пикс/м²','Модулей на м²','Цена, $/шт','Цена, ₽/шт','Цена, $/м²','Цена, ₽/м²'],
    [[d['name'],d['env'],d['pitch'],f"{d['w']}×{d['h']}",d['hz'],d['feat'],f"{d['rx']}×{d['ry']}",d['px_m2'],d['mod_m2'],d['usd'],None,d['usd_m2'],None] for d in mods],
    [62,10,8,11,10,22,14,10,10,10,11,10,12], [(10,11),(12,13)])
for c in ['Контроллеры','Приёмные карты','Передающие карты','Кабинеты','Питание','Кабели','Прочее']:
    sheet(c, ['Наименование','Ед.','Цена, $','Цена, ₽'], [[d['name'],d['unit'],d['usd'],None] for d in other.get(c,[])], [75,6,11,12], [(3,4)])
wb.move_sheet('Параметры', offset=len(wb.sheetnames))
wb.save('/workspace/ref/Справочник_комплектующих.xlsx')
print(len(mods), {k:len(v) for k,v in other.items()}, sum(len(v) for v in other.values())+len(mods))

# ---- Избранное ----
import re as _re
def fav_mod(d):
    if (d['w'],d['h'])!=(320,160): return False
    if d['env']=='Интерьер': return d['pitch'] in (1.53,2.0,2.5,3.076,4.0)
    return d['pitch'] in (2.5,3.076,4.0,5.0)
FAV_OTHER = [
 ('Питание', lambda n: _re.search(r'Блок питания (40A|60A|80A) 5V', n)),
 ('Приёмные карты', lambda n: any(k in n for k in ['MRV416-N','MRV412-N','NV3210'])),
 ('Контроллеры', lambda n: _re.search(r'Novastar (VX|VC|TB|TU)', n)),
]
favm=[d for d in mods if fav_mod(d)]
favo=[(c,d) for c,f in FAV_OTHER for d in other.get(c,[]) if f(d['name'])]
for d in favm: d['fav']=True
for c,d in favo: d['fav']=True
json.dump(dict(source='Прайс поставщика (xlsx от Максима, 29.09.2026), цены в USD за шт., оплата по курсу ЦБ на день оплаты',
    usd_rate=RATE, usd_rate_date=RATE_DATE, modules=mods, other=other),
    open('/workspace/ref/catalog.json','w'), ensure_ascii=False, indent=1)
ws=wb.create_sheet('Избранное',0)
hdr=['Раздел','Наименование','Шаг, мм','Частота, Гц','Исполнение','Пикс/м²','Цена, $/шт','Цена, ₽/шт','Цена, $/м²','Цена, ₽/м²']
ws.append(hdr)
for i,_ in enumerate(hdr,1):
    c=ws.cell(1,i); c.font=H; c.fill=HF; c.alignment=Alignment(wrap_text=True, vertical='center')
r=2
for d in favm:
    ws.append([f"Модули · {d['env']}",d['name'],d['pitch'],d['hz'],d['feat'],d['px_m2'],d['usd'],None,d['usd_m2'],None])
    ws.cell(r,8,f'=ROUND(G{r}*Параметры!$B$1,0)').number_format='# ##0 ₽'
    ws.cell(r,10,f'=ROUND(I{r}*Параметры!$B$1,0)').number_format='# ##0 ₽'; r+=1
for c,d in favo:
    ws.append([c,d['name'],None,None,None,None,d['usd'],None,None,None])
    ws.cell(r,8,f'=ROUND(G{r}*Параметры!$B$1,0)').number_format='# ##0 ₽'; r+=1
for i,w in enumerate([20,62,8,10,14,10,10,11,10,12],1): ws.column_dimensions[get_column_letter(i)].width=w
ws.freeze_panes='C2'; ws.auto_filter.ref=ws.dimensions
wb.active=0
wb.save('/workspace/ref/Справочник_комплектующих.xlsx')
print('fav', len(favm), [(c,d['name']) for c,d in favo])
