#!/usr/bin/env python3
"""Medialive КП generator: data file (JSON/YAML) -> A4 PDF (HTML template + headless Chrome)."""
import argparse, hashlib, html, json, math, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from jinja2 import Environment, FileSystemLoader
from PIL import Image, ImageFont

NBSP = '\u00a0'
SEPS = {'nbsp': '\u00a0', 'space': ' ', 'thin': '\u2009', 'narrow_nbsp': '\u202f'}
FONT_FILES = {400: ROOT/'fonts/Adrianna-Regular.ttf', 600: ROOT/'fonts/Adrianna-Demibold.ttf', 700: ROOT/'fonts/Adrianna-Bold.ttf'}
_fonts = {}
WARN = []

def warn(msg):
    WARN.append(msg)
    print('WARNING:', msg, file=sys.stderr)

def text_width(text, size, weight=400):
    f = _fonts.get(weight) or _fonts.setdefault(weight, ImageFont.truetype(str(FONT_FILES[weight]), 1000))
    return f.getlength(text) * size / 1000.0

def markup(s):
    """Escape HTML, then: **bold** -> <b>, ^2 / ^3 -> <sup>, \n kept."""
    s = html.escape(str(s), quote=False)
    s = re.sub(r'\*\*(.+?)\*\*', r'<span class="b">\1</span>', s)
    # ^2 / ^3 -> real superscript characters (text stays «м²» when copied), styled to match the design
    s = re.sub(r'\^([23])', lambda m: '<span class="sup">' + {'2': '²', '3': '³'}[m.group(1)] + '</span>', s)
    s = re.sub(r'\^(\S)', r'<sup>\1</sup>', s)
    return s

def plain(s):
    return re.sub(r'\^(\S)', r'\1', str(s).replace('**', ''))

def md_width(s, size, weight=400):
    """width of a markup string, respecting **bold** segments (sup ≈ 6pt)."""
    w = 0
    for i, part in enumerate(re.split(r'\*\*', str(s))):
        part2 = re.sub(r'\^(\S)', '', part)
        w += text_width(part2, size, 700 if i % 2 else weight)
        w += len(re.findall(r'\^(\S)', part)) * 3.5
    return w

class Fmt:
    def __init__(self, sep):
        self.sep = SEPS.get(sep, sep)
    def num(self, v):
        if isinstance(v, (int, float)):
            if abs(v - round(v)) > 0.005:   # дробная цена (КП 091: 110 666,67) — с копейками
                s = f'{v:,.2f}'
                return s.replace(',', '\x00').replace('.', ',').replace('\x00', self.sep)
            v = round(v)
            return f'{v:,}'.replace(',', self.sep)
        return str(v)
    def rub(self, v):
        return self.num(v) + (' ' if self.sep == ' ' else NBSP) + '₽'

def load_data(p):
    p = Path(p)
    txt = p.read_text(encoding='utf-8')
    if p.suffix.lower() in ('.yaml', '.yml'):
        import yaml
        return yaml.safe_load(txt)
    return json.loads(txt)

# ---------------- images ----------------
DPI = 200
def prep_image(src, box_w, box_h, base, cache, focus=None, mode='cover'):
    """Crop (cover) to box aspect with optional focus [fx, fy] in 0..1, downscale to ~DPI, save JPEG."""
    if not src:
        return None
    sp = Path(src)
    if not sp.is_absolute():
        sp = (base / sp) if (base / sp).exists() else (ROOT / sp)
    if not sp.exists():
        warn(f'image not found: {src}')
        return None
    fx, fy = (focus or [0.5, 0.5])
    key = hashlib.md5(f'{sp}|{sp.stat().st_mtime}|{box_w}|{box_h}|{fx}|{fy}|{mode}|{DPI}'.encode()).hexdigest()[:16]
    out = cache / f'{key}.jpg'
    if not out.exists():
        im = Image.open(sp)
        if im.mode in ('RGBA', 'LA', 'P'):
            im = im.convert('RGBA'); bg = Image.new('RGB', im.size, (255, 255, 255)); bg.paste(im, mask=im.split()[3]); im = bg
        else:
            im = im.convert('RGB')
        W, H = im.size
        tw, th = round(box_w / 72 * DPI), round(box_h / 72 * DPI)
        if mode == 'cover':
            ar = box_w / box_h
            if W / H > ar:
                cw = H * ar; x0 = (W - cw) * fx; im = im.crop((round(x0), 0, round(x0 + cw), H))
            elif W / H < ar:
                ch = W / ar; y0 = (H - ch) * fy; im = im.crop((0, round(y0), W, round(y0 + ch)))
            if im.size[0] > tw:
                im = im.resize((tw, th), Image.LANCZOS)
            if im.size[0] < tw * 0.6:
                warn(f'low-resolution image {src}: {im.size[0]}px for {box_w}pt box (~{im.size[0]/box_w*72:.0f} dpi)')
        else:  # contain: just limit size
            s = min(1, tw / W, th / H)
            if s < 1:
                im = im.resize((round(W * s), round(H * s)), Image.LANCZOS)
        im.save(out, 'JPEG', quality=85, optimize=True, progressive=True, dpi=(DPI, DPI))
    return out.as_uri()

# ---------------- layout ----------------
WORK_COLS = [61, 223, 386]
WORK_ROWS_Y = [150, 366.5, 582.9]
ROW_H = 187.1

def span_width(col, span):
    if span >= 3: return 474
    if span == 2: return 311 if col == 0 else 312
    return 149

def layout_works(pages, presets, base, cache, normalize):
    out = []
    for i, pg in enumerate(pages):
        if isinstance(pg, str):
            if pg not in presets:
                raise SystemExit(f'unknown works page preset: {pg}')
            pg = presets[pg]
        photos = []
        rows = pg['rows']
        if len(rows) > 3:
            warn(f'works page {i+1}: {len(rows)} rows, only 3 fit — extra rows dropped')
        for r, row in enumerate(rows[:3]):
            if isinstance(row, dict):
                items, ry, rdx = row['photos'], row.get('y'), row.get('dx', 0)
            else:
                items, ry, rdx = row, None, 0
            y = WORK_ROWS_Y[r] if (normalize or ry is None) else ry
            col = 0
            for it in items:
                if isinstance(it, str): it = {'src': it}
                span = int(it.get('span', 1))
                if col + span > 3:
                    warn(f'works page {i+1} row {r+1}: spans exceed 3 columns, photo {it["src"]} dropped'); continue
                x = WORK_COLS[col] + (0 if normalize else rdx)
                w = span_width(col, span)
                url = prep_image(it['src'], w, ROW_H, base, cache, it.get('focus'))
                photos.append(dict(url=url, x=x, y=y, w=w, h=ROW_H))
                col += span
        out.append(dict(title=pg.get('title', 'НАШИ РАБОТЫ'), photos=photos))
    return out

def check_table(name, rows, width, maxrows):
    if len(rows) > maxrows:
        warn(f'{name}: {len(rows)} rows, max {maxrows} fit — layout may overflow')
    for lab, val in rows:
        wl = md_width(lab, 9, 400); wv = md_width(val, 9, 600)
        if wl + wv + 8 > width:
            warn(f'{name}: row "{plain(lab)}" / "{plain(val)}" is too wide ({wl+wv:.0f}pt > {width-8:.0f}pt), label and value will overlap')

def wrap(md, size, maxw, weight=400):
    words = str(md).split(' ')
    lines, cur = [], ''
    for w in words:
        t = (cur + ' ' + w) if cur else w
        if cur and md_width(t.replace('**', '**'), size, weight) > maxw:
            lines.append(cur); cur = w
        else:
            cur = t
    lines.append(cur)
    # re-balance bold markers across wrapped lines
    fixed, open_b = [], False
    for ln in lines:
        if open_b: ln = '**' + ln
        if ln.count('**') % 2: ln += '**'; open_b = True
        else: open_b = False
        fixed.append(ln)
    return fixed

# Каркас / конструкция для монтажа -> «Оборудование» (Максим, 02.10.2026); работы и услуги — монтаж, доставка и т.п.
SERVICE_KEYWORDS = ('монтаж', 'доставк', 'пусконалад', 'работ', 'услуг', 'электрик',
                    'коммутац', 'настройк', 'обучен', 'демонтаж', 'проектир', 'подвес')
EQUIPMENT_KEYWORDS = ('каркас', 'конструкц', 'экран', 'процессор', 'контроллер', 'модул', 'кейс', 'ферма')
DEFAULT_SPLIT = [('equipment', 'Оборудование'), ('services', 'Работы и услуги')]

def cost_groups(cost):
    """cost.groups (explicit, used as-is) or cost.items (flat) auto-split into «Оборудование» / «Работы и услуги».
    An item may force its section with "section": "equipment" | "services". cost.split=false keeps one group."""
    if 'groups' in cost:
        return cost['groups']
    items = cost.get('items', [])
    split = cost.get('split', True)
    if not split:
        return [dict(title=cost.get('group_title', 'Оборудование'), items=items)]
    titles = dict(DEFAULT_SPLIT); titles.update(cost.get('section_titles', {}))
    def sec(it):
        if it.get('section'): return it['section']
        n = plain(it.get('name', '')).lower()
        if any(k in n for k in EQUIPMENT_KEYWORDS): return 'equipment'
        return 'services' if any(k in n for k in SERVICE_KEYWORDS) else 'equipment'
    out = []
    for key, _ in DEFAULT_SPLIT:
        its = [it for it in items if sec(it) == key]
        if its:
            out.append(dict(title=titles[key], items=its))
    return out

TERMS_W, TERMS_LH, TERMS_FS = 475, 17.6, 8
TERMS_BOTTOM = 828      # lowest baseline area for the terms block (original 066 layout ends at ~828pt)

def terms_height(terms):
    """Visual height of the terms block (pre-wrap, 8pt, 17.6pt line height, 475pt wide)."""
    n = 0
    for t in terms:
        for li, para in enumerate(str(t.get('text', '')).split('\n')):
            md = (f"**{t['label']}** " if (li == 0 and t.get('label')) else '') + para
            n += len(wrap(md, TERMS_FS, TERMS_W - 2))
    return n * TERMS_LH

def layout_cost(cost, fmt, terms_h=None):
    """Returns cells + dynamic positions for page 4. Raises if table cannot fit."""
    groups = cost_groups(cost)
    NAME_X, NUM_X, QTY_R, PRICE_R, SUM_R = 112, 83, 310, 420, 523
    NAME_W = cost.get('name_width', 158)
    total = 0
    taxable = 0
    exempt = 0
    computed = []
    for g in groups:
        items = []
        sub = 0
        for it in g['items']:
            qty = it.get('qty', 1)
            price = it.get('price')
            if isinstance(price, (int, float)):
                s = it.get('sum', qty * price if isinstance(qty, (int, float)) else price)
                sub += s
                if it.get('vat_exempt') or it.get('vat') is False:
                    exempt += s
                else:
                    taxable += s
            else:
                s = it.get('sum', price)
            items.append(dict(it, qty_text=it.get('qty_text', f'{fmt.num(qty)} {it.get("unit", "шт")}'.strip()),
                              price_text=fmt.num(price), sum_text=fmt.num(s)))
        total += sub
        computed.append(dict(g, items=items, subtotal=sub))

    def build(row_h, wrap_lh):
        cells, y = [], 245.5
        for gi, g in enumerate(computed):
            if gi: y += 8
            cells.append(dict(x=NUM_X, y=y, lh=18, fs=9, cls='db', color='#151324', align='left', html=html.escape(str(g.get('number', gi + 1)))))
            cells.append(dict(x=NAME_X, y=y + 0.5, lh=18, fs=9, cls='db', color='#151324', align='left', html=markup(g.get('title', ''))))
            y += 19.5
            for it in g['items']:
                lines = wrap(it['name'], 9, NAME_W)
                for li, ln in enumerate(lines):
                    cells.append(dict(x=NAME_X, y=y + li * wrap_lh, lh=row_h, fs=9, cls='', color=None, align='left', html=markup(ln)))
                for x, t in ((QTY_R, it['qty_text']), (PRICE_R, it['price_text']), (SUM_R, it['sum_text'])):
                    cells.append(dict(x=x, y=y, lh=row_h, fs=9, cls='', color=None, align='right', html=html.escape(t)))
                y += row_h + wrap_lh * (len(lines) - 1)
            if cost.get('show_group_subtotal', True):
                y += 2  # Figma original sits the bold subtotal ~2pt lower
                cells.append(dict(x=SUM_R, y=y, lh=row_h, fs=9, cls='b', color='#151324', align='right', html=html.escape(fmt.num(g['subtotal']))))
                y += row_h
        return cells, y

    vat_rate = cost.get('vat_rate', 22)
    rate_txt = fmt.num(vat_rate) if float(vat_rate).is_integer() else vat_rate
    summary = None  # custom totals box (VAT not charged on vat_exempt items)
    if exempt:
        # НДС только на позиции без vat_exempt; сумма строк total = exempt + taxable
        vat_amount = round(taxable * vat_rate / 100)
        with_vat = total + vat_amount
        vat_lines = []
        summary = [
            dict(label=cost.get('exempt_label', 'Стоимость экрана (НДС в цене) :'),
                 value=fmt.rub(exempt), style='item'),
            dict(label=cost.get('taxable_label', 'Остальное без НДС :'),
                 value=fmt.rub(taxable), style='item'),
            dict(label=cost.get('vat_amount_label', 'НДС {rate}% на остальное :').format(rate=rate_txt),
                 value=fmt.rub(vat_amount), style='item'),
            dict(label=cost.get('vat_label', 'ИТОГО'),
                 value=fmt.rub(with_vat), style='total'),
        ]
        # 3 строки по 26.1pt + правило + итого 14pt + поля (158, чтобы блок и условия помещались на странице)
        box_h = 158
    else:
        with_vat = round(total * (1 + vat_rate / 100))
        vat_amount = with_vat - total
        vat_lines = [(cost.get('vat_label', 'Стоимость с НДС {rate}%:').format(rate=rate_txt), fmt.rub(with_vat))]
        if cost.get('show_vat_amount'):
            amt = (cost.get('vat_amount_label', 'в т.ч. НДС {rate}%:').format(rate=vat_rate), fmt.rub(vat_amount))
            # vat_amount_first: show «НДС X%» (added on top) before «Стоимость с НДС» (total -> VAT -> total with VAT)
            if cost.get('vat_amount_first'):
                vat_lines.insert(0, amt)
            else:
                vat_lines.append(amt)
        box_h = 130 if len(vat_lines) == 1 else 150
    # УСН отдельной строкой: позиции без 7%, промежуточный итог + «УСН 7%» + итого.
    # По умолчанию не включается (нужен cost.usn_line). Печать/подпись в КП не ставим.
    if cost.get('usn_line'):
        rate = cost.get('usn_rate', 7)
        rate_txt = fmt.num(rate) if float(rate).is_integer() else rate
        grand = cost.get('total')
        if grand is None:
            grand = round(total * (1 + float(rate) / 100))
        usn_amt = cost.get('usn_amount', grand - total)
        if total + usn_amt != grand:
            usn_amt = grand - total
        vat_lines = []
        summary = [
            dict(label=cost.get('subtotal_label', 'Промежуточный итог'),
                 value=fmt.rub(total), style='item'),
            dict(label=cost.get('usn_label', 'УСН {rate}%').format(rate=rate_txt),
                 value=fmt.rub(usn_amt), style='item'),
            dict(label=cost.get('total_label', 'ИТОГО:'),
                 value=fmt.rub(grand), style='total'),
        ]
        box_h = 158
        with_vat = grand
        vat_amount = usn_amt
        vat_rate = rate  # for totals reporting only
        total = grand
    MAX_BOTTOM = 692  # card bottom limit so terms still fit above page end (3–4 term lines, as in the original)
    if terms_h is not None:
        # longer terms block: card must end so that rule + terms still fit above TERMS_BOTTOM
        MAX_BOTTOM = min(MAX_BOTTOM, TERMS_BOTTOM - terms_h - 66)
    done = False
    for row_h, wrap_lh in ((19.8, 11), (17, 10.5), (15, 10)):
        cells, table_bottom = build(row_h, wrap_lh)
        # strict = original Figma minimums (box at ≥490pt, card to ≥650pt); relaxed = shrink the empty space instead
        for strict in (True, False):
            box_y = max(490, table_bottom + 22) if strict else table_bottom + 22
            card_bottom = max(650, box_y + box_h + 30) if strict else box_y + box_h + 30
            if card_bottom <= MAX_BOTTOM:
                done = True; break
        if done: break
    if not done:
        raise SystemExit(f'cost table too long: needs card bottom {card_bottom:.0f}pt > {MAX_BOTTOM:.0f}pt. Reduce rows / shorten names / terms.')
    if row_h != 19.8:
        warn(f'cost table compacted to row height {row_h}pt to fit')
    return dict(cells=cells, box_y=box_y, box_h=box_h, card_h=card_bottom - 180,
                line_y=699.5 + (card_bottom - 650), summary=summary), dict(
        total=total, with_vat=with_vat, vat_amount=vat_amount, vat_rate=vat_rate,
        vat_lines=vat_lines, taxable=taxable, exempt=exempt, summary=summary)

def validate(d):
    """Cross-check screen/module arithmetic and warn about inconsistencies (does not change data)."""
    v = d.get('validate') or {}
    try:
        W, H = d['screen_size_mm']; mw, mh = v['module_size_mm']; rw, rh = v['module_resolution']
    except (KeyError, TypeError, ValueError):
        return
    nx, ny = W / mw, H / mh
    if abs(nx - round(nx)) > 1e-6 or abs(ny - round(ny)) > 1e-6:
        warn(f'screen {W}x{H} is not a whole number of {mw}x{mh} modules ({nx:.2f} x {ny:.2f})')
    nx, ny = round(nx), round(ny)
    g = math.gcd(W, H)
    print(f'check: modules {nx}x{ny}={nx*ny}, resolution {nx*rw}x{ny*rh}, area {W*H/1e6:.2f} m², aspect {W//g}:{H//g} (≈{W/H:.3f}), pitch {mw/rw:.3f} mm', file=sys.stderr)
    if 'modules' in v and v['modules'] != nx * ny:
        warn(f'module count {v["modules"]} != computed {nx*ny}')
    if 'aspect' in v:
        a, b = map(float, str(v['aspect']).split(':'))
        if abs(a / b - W / H) > 0.03:
            warn(f'aspect ratio "{v["aspect"]}" does not match {W}x{H} (≈{W/H:.2f}:1, e.g. {W//g}:{H//g})')

def build_context(d, base, cache):
    fmt = Fmt(d.get('options', {}).get('thousands_separator', 'space'))
    normalize = bool(d.get('options', {}).get('normalize_layout', False))
    validate(d)
    W, H = d['screen_size_mm']
    cov = d['cover']
    size_text = cov.get('size_text', f'{W} x {H} мм.')
    cover = dict(slogan=cov.get('slogan', '/  Создаем яркие впечатления!'),
                 subtitle=cov.get('subtitle', 'Продажа и аренда светодиодных экранов'),
                 title=markup(cov.get('title', 'КОММЕРЧЕСКОЕ\nПРЕДЛОЖЕНИЕ')).replace('\n', '<br>'),
                 screen_label=cov.get('screen_label', 'СВЕТОДИОДНЫЙ ЭКРАН'), size_text=size_text,
                 model_text=cov.get('model_prefix', 'МОДЕЛЬ') + ' ' + d['model'],
                 image_url=prep_image(cov.get('image'), 475, 251, base, cache, cov.get('image_focus')))
    if text_width(cover['model_text'], 26, 600) > 475:
        warn('model name too long for cover')

    m, a, s = d['module'], d['additional'], d['screen']
    mrows = [(markup(l), markup(v)) for l, v in m['params']]
    arows = [(markup(l), markup(v)) for l, v in a['params']]
    srows = [(markup(l), markup(v)) for l, v in s['params']]
    check_table('module params', m['params'], 215.1, 8)
    check_table('additional info', a['params'], 216, 8)
    check_table('screen params', s['params'], 235.1, 23)

    # page 2 cards grow with row count
    c1h = max(230, 75.5 + 18 * len(mrows) + 18)
    c2h = max(230, 75.5 + 18 * len(arows) + 18)
    card1 = dict(x=46, y=180, h=c1h)
    card2 = dict(x=46 if normalize else 42, y=180 + c1h + 36, h=c2h)
    if card2['y'] + c2h > 745:
        warn('page 2: cards overflow the bottom rule — too many module/additional rows')
    # page 3
    tbl_bottom = 255.5 + 18 * len(srows)
    body_bottom = max(685, tbl_bottom + 30)
    scr = dict(body_x=46 if normalize else 50, body_y=180 if normalize else 185,
               body_h=body_bottom - (180 if normalize else 185), price_y=561, line_y=729.5 + (body_bottom - 685))
    price_text = fmt.num(s['price'])
    psize = 20
    while text_width(price_text, psize, 700) > 136 and psize > 12:
        psize -= 1
    screen = dict(title=s.get('title', 'Параметры экрана'), rows=srows, price_text=price_text, price_size=psize,
                  price_label=s.get('price_label', 'Стоимость экрана:'),
                  image_url=prep_image(s.get('image'), 160, 181.5, base, cache, s.get('image_focus')))
    module = dict(title=m.get('title', 'Параметры модуля'), rows=mrows,
                  image_url=prep_image(m.get('image'), 204, 134, base, cache, m.get('image_focus')))
    additional = dict(title=a.get('title', 'Дополнительная информация'), rows=arows,
                      image_url=prep_image(a.get('image'), 204, 134, base, cache, mode='contain') if a.get('image') else None)

    kp = d['kp']
    if not kp.get('valid_until') and kp.get('date'):
        import datetime as _dt
        kp['valid_until'] = (_dt.datetime.strptime(kp['date'], '%d.%m.%Y') + _dt.timedelta(days=int(d.get('valid_days', 14)))).strftime('%d.%m.%Y')
    raw_terms = resolve_terms(d, base)
    c = d['cost']
    Lcost, totals = layout_cost(c, fmt, terms_height(raw_terms))
    if 'total' in c and c['total'] != totals['total']:
        warn(f'cost.total in data ({c["total"]}) != computed sum ({totals["total"]}); using computed')
    cost = dict(page_title=c.get('page_title', 'СТОИМОСТЬ ПРОЕКТА'),
                headers=c.get('headers', [[82, '№'], [112, 'Наименование'], [252, 'Кол-во'], [326, 'Цена за ед., руб'], [456.5, 'Сумма, руб']]),
                total_label=c.get('total_label', 'ИТОГОВАЯ СТОИМОСТЬ ПРОЕКТА'), total_text=fmt.rub(totals['total']),
                vat_lines=totals['vat_lines'], summary=totals.get('summary'))
    terms = [dict(label=t.get('label', ''), text=markup(t['text'])) for t in raw_terms]

    presets = {}
    pf = d.get('works_presets_file', 'data/works_presets.json')
    pp = (base / pf) if (base / pf).exists() else ROOT / pf
    if pp.exists():
        presets = load_data(pp)
    works = layout_works(d.get('works_pages', []), presets, base, cache, normalize)

    return dict(doc_title=(f'КП № {kp["number"]} — Medialive' if kp.get('number') else 'КП — Medialive'), css_url=(ROOT / 'templates/kp.css').as_uri(),
                logo_svg=(ROOT / 'assets/logo.svg').read_text(), arrow_svg=(ROOT / 'assets/arrow.svg').read_text(),
                kp=kp, contacts=d.get('contacts', '+7 926 335 39 35  |  info@medialive.ru'),
                tech_title=d.get('tech_title', 'ТЕХНИЧЕСКИЕ ПАРАМЕТРЫ'),
                cover=cover, module=module, additional=additional, screen=screen, cost=cost, terms=terms,
                works_pages=works, L=dict(card1=card1, card2=card2, screen=scr, cost=Lcost)), totals

def resolve_terms(d, base):
    """terms: explicit list (as before) or omitted -> preset 'default' from data/terms_presets.json.
    A list item may be a preset-term name (string) instead of {label, text}. Texts are .format()-ed with
    kp.* fields plus terms_vars (prepay, rest, rest_days, lead_time, warranty, fx_threshold)."""
    pf = d.get('terms_presets_file', 'data/terms_presets.json')
    pp = (base / pf) if (base / pf).exists() else ROOT / pf
    P = load_data(pp) if pp.exists() else {}
    terms = d.get('terms', d.get('terms_preset', 'default'))
    if isinstance(terms, str):
        terms = P.get('presets', {}).get(terms, [])
    v = dict(P.get('vars', {})); v.update(d.get('kp', {})); v.update(d.get('terms_vars', {}))
    out = []
    for t in terms:
        if isinstance(t, str):
            if t not in P.get('terms', {}):
                raise SystemExit(f'unknown term preset: {t}')
            t = P['terms'][t]
        out.append(dict(label=str(t.get('label', '')).format(**v), text=str(t['text']).format(**v)))
    return out

def find_chrome():
    for c in ('google-chrome', 'chromium', 'chromium-browser', 'google-chrome-stable'):
        p = shutil.which(c)
        if p: return p
    raise SystemExit('Chrome/Chromium not found')

def render_pdf(html_path, pdf_path):
    with tempfile.TemporaryDirectory() as prof:
        cmd = [find_chrome(), '--headless=new', '--no-sandbox', '--disable-gpu', '--no-pdf-header-footer',
               '--allow-file-access-from-files', f'--user-data-dir={prof}', '--virtual-time-budget=10000',
               '--run-all-compositor-stages-before-draw', f'--print-to-pdf={pdf_path}', Path(html_path).as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if not Path(pdf_path).exists():
            raise SystemExit('Chrome failed:\n' + r.stderr[-3000:])

# ---- file name rule (Максим 03.10.2026): «Medialive КП <W×H> P<шаг, запятая> <тип>.pdf» ----
# Без номера КП, города и имени клиента. Бренд — «Medialive» (l маленькая). Одинаковые имена допустимы (Drive позволяет).
FILE_BRAND = 'Medialive'
def kp_type(d):
    """Тип для имени файла: явное поле kp_type, иначе по «Тип монтажа» / IP."""
    if d.get('kp_type'): return d['kp_type']
    mount = next((r[1] for r in d.get('additional', {}).get('params', []) if r[0] == 'Тип монтажа'), '').lower()
    ip = next((r[1] for r in d.get('screen', {}).get('params', []) if r[0].startswith('Степень защиты')), '')
    for key, t in (('окно', 'в окно'), ('отдельностоящ', 'отдельностоящий'), ('фасад', 'фасад'), ('пилон', 'пилон'), ('прокат', 'прокатный'), ('рентал', 'рентал')):
        if key in mount: return t
    m = re.search(r'IP\s*(\d)(\d)', ip)
    if m and int(m.group(1)) >= 5 and int(m.group(2)) >= 4: return 'уличный'
    return 'интерьерный'

def kp_file_name(d):
    W, H = d['screen_size_mm']
    pitch = next((r[1] for r in d['module']['params'] if r[0].startswith('Шаг пикселя')), '')
    pitch = str(pitch).strip().replace('.', ',')
    return f'{FILE_BRAND} КП {W}×{H} P{pitch} {kp_type(d)}.pdf'

def default_out_name(d):
    """output_name: явное имя (legacy, напр. kp066) или «auto»/нет поля → правило kp_file_name."""
    n = d.get('output_name')
    return kp_file_name(d) if not n or n == 'auto' else n

PDF_AUTHOR = 'Medialive'
def set_pdf_meta(pdf, title):
    """Title/Author в Info и XMP (бренд «Medialive», Максим 03.10.2026). Без pikepdf — молча пропускаем."""
    try:
        import pikepdf
    except ImportError:
        warn('pikepdf not installed — PDF Author not set'); return
    with pikepdf.open(pdf, allow_overwriting_input=True) as p:
        p.docinfo['/Title'] = title; p.docinfo['/Author'] = PDF_AUTHOR
        with p.open_metadata(set_pikepdf_as_editor=False) as m:
            m['dc:title'] = title; m['dc:creator'] = [PDF_AUTHOR]
        p.save(pdf)

def sync_from_calc(d, dp, calc_path=None):
    """Hardware rows (page 2 cabinets / mount / ЗИП / counts / controller, module pitch & resolution, page 3 size /
    resolution / aspect / area / brightness / refresh) always come from the КП's calc, never from a template КП
    (tools/kp_sync.py). The data file is not rewritten; every corrected row is printed as a WARNING."""
    from tools.kp_sync import find_calc_strict, sync
    cp, why = find_calc_strict(d, dp, calc_path)
    if not cp:
        if (d.get('kp') or {}).get('number') and d.get('output_name', 'auto') == 'auto':
            warn(f'hardware rows NOT synced from calc ({why}) — check page 2/3 by hand')
        return None
    changed, warns = sync(d, json.loads(Path(cp).read_text(encoding='utf-8')))
    for label, old, new in changed:
        warn(f'row «{label}» from calc {cp.name} / module_specs.json: «{old}» → «{new}»' if new is not None else f'row «{label}» «{old}» removed (calc {cp.name} has no cabinets)')
    for label, msg in warns: warn(f'{label}: {msg}')
    return cp

def main():
    ap = argparse.ArgumentParser(description='Generate Medialive КП PDF from a data file')
    ap.add_argument('data'); ap.add_argument('-o', '--out')
    ap.add_argument('--html', help='also keep the intermediate HTML at this path')
    ap.add_argument('--print-name', action='store_true', help='print the default PDF file name and exit')
    ap.add_argument('--purchase-png', action='store_true',
                    help='also render the internal purchase list (себестоимость) PNG «Закупка <PDF name>.png» next to the PDF (tools/purchase_list.py)')
    ap.add_argument('--calc', help='calc json for --purchase-png (default: data `calc` key or calc_<КП номер>.json next to the data file / in data/leads)')
    ap.add_argument('--no-pdf', action='store_true', help='with --purchase-png: only the PNG, do not (re)render the PDF')
    args = ap.parse_args()
    dp = Path(args.data).resolve()
    d = load_data(dp)
    if args.print_name:
        print(default_out_name(d)); return
    def _cost_items(data):
        c = (data.get('cost') or {})
        return c.get('items') or [i for g in c.get('groups', []) for i in g.get('items', [])]
    for it in _cost_items(d):
        nm = str(it.get('name', '')).replace('**', '')
        if nm.startswith('Доставка') and nm != 'Доставка':
            warn(f'строка доставки «{nm}» — Максим 15.11.2026: в КП всегда просто «Доставка», без города (город в заявке может быть неточным)')
    out = Path(args.out) if args.out else ROOT / 'out' / default_out_name(d)
    if args.no_pdf:
        if not args.purchase_png: raise SystemExit('--no-pdf needs --purchase-png')
        from tools.purchase_list import make as purchase_png
        purchase_png(dp, calc_path=args.calc, pdf_path=out); return
    base = dp.parent
    sync_from_calc(d, dp, args.calc)
    cache = ROOT / 'build/img_cache'; cache.mkdir(parents=True, exist_ok=True)
    ctx, totals = build_context(d, base, cache)
    env = Environment(loader=FileSystemLoader(str(ROOT / 'templates')), autoescape=True, trim_blocks=False)
    out_html = env.get_template('kp.html.j2').render(**ctx)
    out.parent.mkdir(parents=True, exist_ok=True)
    hp = Path(args.html) if args.html else ROOT / 'build' / (out.stem + '.html')
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text(out_html, encoding='utf-8')
    if out.exists(): out.unlink()
    render_pdf(hp, out)
    set_pdf_meta(out, ctx['doc_title'])
    if totals.get('exempt'):
        print((f'total lines {totals["total"]:,} ₽; exempt {totals["exempt"]:,} ₽; '
               f'taxable {totals["taxable"]:,} ₽ + VAT {totals["vat_rate"]}% {totals["vat_amount"]:,} ₽; '
               f'grand {totals["with_vat"]:,} ₽').replace(',', ' '))
    else:
        print(f'total {totals["total"]:,} ₽; with VAT {totals["vat_rate"]}%: {totals["with_vat"]:,} ₽ (VAT {totals["vat_amount"]:,} ₽)'.replace(',', ' '))
    print(f'wrote {out} ({out.stat().st_size/1e6:.2f} MB)')
    if args.purchase_png:
        from tools.purchase_list import make as purchase_png
        purchase_png(dp, calc_path=args.calc, pdf_path=out)
    if WARN:
        print(f'{len(WARN)} warning(s)', file=sys.stderr)

if __name__ == '__main__':
    main()
