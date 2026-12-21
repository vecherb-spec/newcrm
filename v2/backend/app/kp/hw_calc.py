#!/usr/bin/env python3
"""Hardware BOM + screen price for a MediaLive КП using data/hw_rules.json (Максим's rules, defaults for all КП).

  tools/hw_calc.py --size 3840x2080 --pitch 2.5 --env indoor [--mount monolith|cabinet_640|cabinet_960] [--hz 3840] [--rate 82.2281] [--out calc.json]
                   [--apply kp.json]   # writes screen price, «Светодиодный экран» line price, ЗИП/модули/БП/карты/управление into the КП data file
"""
import argparse, json, math, sys, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def load_rules(p=None):
    rules = json.load(open(p or ROOT / 'data/hw_rules.json'))
    from app.kp.catalog_store import ensure_catalog
    rules['catalog'] = str(ensure_catalog())
    return rules

def ceil_to(n, multiple):
    """Округление количества вверх до кратности multiple (1 или меньше — без изменения)."""
    if not multiple or multiple <= 1:
        return n
    r = n % multiple
    return n if r == 0 else n + (multiple - r)

def cbr_date_for_rate(rate):
    """Если переданный курс совпадает с сохранённым ЦБ — вернуть его дату."""
    try:
        d = json.load(open(ROOT / 'ref' / 'usd_rate.json'))
        if abs(float(d.get('cbr') or d.get('rate')) - float(rate)) < 1e-6:
            return d.get('date')
    except Exception:
        pass
    return None

def cbr_rate(rules):
    try:
        d = json.load(urllib.request.urlopen('https://www.cbr-xml-daily.ru/daily_json.js', timeout=15))
        return d['Valute']['USD']['Value'], d['Date'][:10]
    except Exception as e:
        print(f'WARNING: CBR rate fetch failed ({e}); fallback {rules["rate_fallback"]}', file=sys.stderr)
        mk = rules.get('rate_markup_pct', 0) or 0
        fb = rules['rate_fallback']
        return (fb / (1 + mk / 100) if mk else fb), 'fallback'

def split_axis(n, b, allow_absorb):
    """n modules along an axis, base block b. Returns list of block sizes: leftover absorbed into existing blocks
    (if allow_absorb and at least one full block) or added as an extra block."""
    k, r = divmod(n, b)
    if r == 0: return [b] * k
    if k == 0: return [n]
    if allow_absorb:
        base, extra = divmod(n, k)
        return [base + 1] * extra + [base] * (k - extra)
    return [b] * k + [r]

def psu_group_layout(nx, ny, max_modules, preferred):
    """Monolith PSU/card groups: 1 group = 1 БП = 1 карта, ≤ max_modules (интерьер: 10).
    Остатки по краям — свои группы, не вливаются. Сравниваем базовую группу из hw_rules
    и её поворот (интерьер: 2×5 и 5×2) и берём раскладку с меньшим числом групп, чтобы
    не плодить лишние из остатков. Цель — ceil(модули/max_modules), если сетка это позволяет.
    При ничьей сохраняем preferred (2×5 интерьер, 3×2 улица). Максим 19.11.2026, КП 124:
    15×24 модулей → 5×2, 3×12=36 групп, а не 2×5 с остатками = 40."""
    gw, gh = preferred
    shapes = [(gw, gh)]
    if (gh, gw) not in shapes:
        shapes.append((gh, gw))
    best = None
    for i, (bw, bh) in enumerate(shapes):
        if bw * bh > max_modules:
            continue
        cols, rows = split_axis(nx, bw, False), split_axis(ny, bh, False)
        groups = [c * r for c in cols for r in rows]
        if not groups or max(groups) > max_modules:
            continue
        n = len(groups)
        key = (n, -max(groups), i, bw, bh)
        if best is None or key < best[0]:
            best = (key, dict(cols=cols, rows=rows, groups=groups, gw=bw, gh=bh, n=n))
    if best is None:
        raise SystemExit(f'no PSU/card group layout for {nx}×{ny} with ≤{max_modules} modules per group')
    return best[1]

def card_layout(nx, ny, rx, ry, card, hz=3840):
    """Pick receiving-card blocks: base block = modules_per_card (any w×h factorisation); a leftover edge row/column is
    absorbed into existing cards (≤ max_modules_per_card, ≤ pixel limit) instead of adding cards."""
    target, mmax = card['modules_per_card'], card['max_modules_per_card']
    max_px = card['max_px'] if (hz or 0) >= 3840 else card['max_px_common']
    best = None
    shapes = []
    for t in range(target, 0, -1):          # 10 modules per card; smaller blocks only if the pixel limit forces it
        shapes += [(bw, t // bw, t) for bw in range(1, t + 1) if t % bw == 0]
    for bw, bh, t in shapes:
        if best is not None and t < best[2]: break
        for ax in (True, False):
            for ay in (True, False):
                cols, rows = split_axis(nx, bw, ax), split_axis(ny, bh, ay)
                mw, mh = max(cols), max(rows)
                ok = (mw * mh <= mmax and mw * rx <= card['max_w_px'] and mh * ry <= card['max_h_px'] and mw * rx * mh * ry <= max_px)
                if not ok: continue
                n = len(cols) * len(rows)
                key = (n, abs(mw * mh - target), abs(mw * rx - mh * ry))
                if best is None or key < best[0]:
                    best = (key, None, t)
                    best = (key, dict(block_base=f'{bw}×{bh}', cols=cols, rows=rows, cards=n, max_modules=mw * mh,
                                      max_block_px=f'{mw*rx}×{mh*ry}'), t)
    if best is None:
        raise SystemExit('no receiving-card layout fits the card limits')
    return best[1]

def lookup(table, S):
    for lim, v in table:
        if S < lim: return v
    return table[-1][1]

def choose_h_series(rules, items, total_px, video_inputs):
    """Серия H, если входов много (по умолчанию от 8). Самый дешёвый корпус, который тянет пиксели и входы."""
    spec = rules.get('h_series') or {}
    ok = []
    for model in spec.get('models') or []:
        name = model.get('name')
        if not name or name not in items:
            continue
        if int(model.get('max_inputs') or 0) < int(video_inputs):
            continue
        if int(model.get('capacity') or 0) < int(total_px):
            continue
        ok.append((float(items[name]['usd']), name, model))
    if not ok:
        raise SystemExit(f'no H-series processor fits {total_px} px and {video_inputs} inputs')
    _usd, name, model = min(ok)
    per = int(spec.get('inputs_per_card') or 4)
    card = spec.get('input_card')
    extra = []
    if per > 0 and card and card in items:
        qty = math.ceil(int(video_inputs) / per)
        extra.append((card, qty, items[card]['usd'], f'{video_inputs} входов, платы по {per}'))
    return name, extra, int(model.get('capacity') or 0), int(model.get('ports') or 1)

def calc(W, H, pitch, env='indoor', hz=None, rate=None, rules=None, module=None, processor=None, mount=None, placement='wall', video_inputs=1, rear_cover=False):
    R = rules or load_rules()
    if hz is None:
        hz = int(R.get('default_hz', 3840))
    if placement == 'suspended' and not mount: mount = 'cabinet_640'   # Максим 03.10.2026: подвес → A-серия 640×640 на балках
    sf = R.get('small_facade')   # Максим 03.10.2026: маленький уличный фасад → монолит на профиле 25×90 + оцинковка + уголки
    small_facade = bool(sf and placement == sf['placement'] and env == sf['env'] and W * H / 1e6 <= sf['max_area_m2'] and (mount in (None, sf['mount'])))
    if small_facade: mount = sf['mount']
    elif placement == 'facade' and not mount: mount = 'cabinet_960'
    mount = mount or R.get('default_mount', 'monolith')
    if mount not in R['psu'] or mount.startswith('_'):
        raise SystemExit(f'unknown mount: {mount}')
    flags = []
    cat = json.load(open(R['catalog']))
    items = {x['name']: x for g in cat['other'].values() for x in g}
    _aliases = {' '.join(str(name).casefold().replace('ё', 'е').split()): item for name, item in items.items()}

    def _catalog_item(name):
        if name in items:
            return items[name]
        found = _aliases.get(' '.join(str(name).casefold().replace('ё', 'е').split()))
        if found is not None:
            items[name] = found
        return found
    env_ru = 'Интерьер' if env == 'indoor' else 'Улица'
    if module:
        mod = next(m for m in cat['modules'] if m['name'] == module)
        if int(mod.get('hz') or 0) == 1920:
            raise SystemExit('модули 1920 Гц не используются: нужен 3840 Гц, если нет в прайсе — 7680 Гц')
    else:
        from app.kp.engine import pick_module
        try:
            mod = pick_module(cat['modules'], pitch, env, hz or 3840)
        except ValueError as error:
            raise SystemExit(str(error)) from error
    ps = R['psu'][mount][env]
    cab = None
    if mount == 'monolith':
        nx, ny = W // mod['w'], H // mod['h']
        if nx * mod['w'] != W or ny * mod['h'] != H:
            print(f'WARNING: {W}x{H} is not a whole number of {mod["w"]}x{mod["h"]} modules', file=sys.stderr)
    else:
        C = R['cabinets'][mount]; sz = C['size_mm']
        if C.get('indoor_only') and (env != 'indoor' or placement in ('window', 'facade')):   # Максим 03.10.2026: A-серия только для интерьерных модулей
            raise SystemExit(f'{mount}: алюминиевые кабинеты A-серии — только интерьерные модули (уличные не встают — другой шаг магнитов); '
                             f'для env={env}, placement={placement} не использовать (окно/фасад/улица → cabinet_960 или monolith)')
        fit = R['cabinets'].get('fit', 'ceil')
        f = (lambda v: max(1, math.ceil(v / sz - 1e-9))) if fit == 'ceil' else (lambda v: max(1, round(v / sz)))
        cx, cy = f(W), f(H)
        if (cx * sz, cy * sz) != (W, H):
            flags.append(f'размер {W}×{H} подогнан под сетку кабинетов {sz}×{sz} ({fit}): {cx*sz}×{cy*sz} мм')
            W, H = cx * sz, cy * sz
        nx, ny = cx * C['modules_w'], cy * C['modules_h']
        cab_name = C['name'][env]
        if rear_cover and C.get('name_freestanding'):
            cab_name = C['name_freestanding']
        elif placement == 'freestanding':
            if C.get('name_freestanding'): cab_name = C['name_freestanding']
            else: flags.append(f'отдельностоящий: для {mount} нет кабинета с задней крышкой в каталоге — взят «{cab_name}»')
        svc = C.get('service', {})
        cab = dict(type=mount, name=cab_name, cols=cx, rows=cy, count=cx * cy, placement=placement,
                   service=svc.get(placement, svc.get('default')))
        mult = C.get('order_multiple', 1)
        if mult > 1: cab['order_qty'] = math.ceil(cab['count'] / mult) * mult
        susp = C.get('suspended') if placement == 'suspended' else None
        if placement == 'suspended' and not susp: flags.append(f'подвес: для {mount} не заданы балки (cabinets.{mount}.suspended)')
        if susp:
            cab['beam'] = susp['beam']; cab['beams'] = cx * susp.get('beams_per_top_cabinet', 1); cab['magnets'] = bool(susp.get('magnets'))
        if C.get('_flag', {}).get(env): flags.append(C['_flag'][env])
        cards_ok = env in C.get('cards_confirmed', [])
        flags += [f for f in R['cabinets'].get('_flags_common', []) if not (cards_ok and f.startswith('1 приёмная карта на кабинет'))
                  and not (cab.get('magnets') and f.startswith('в кабинетном монтаже магниты'))]
    N = nx * ny; px_w, px_h = nx * mod['rx'], ny * mod['ry']
    n_mod_raw = math.ceil(N * (1 + R['zip_pct'] / 100) - 1e-9)
    n_mod = ceil_to(n_mod_raw, int(R.get('modules_order_multiple') or 1))
    card_blocks = None            # list of (w_px, h_px) per receiving card, for processor port packing
    if cab is None and 'group' in ps:
        # STRICT PSU groups (indoor monolith): base group gw×gh (2×5), edge leftovers = own smaller groups, ≤ max modules/PSU.
        # Cards: 1 per group, or the group is split into several cards if it exceeds the card pixel limit.
        preferred = tuple(ps['group']); rc = R['receiving_card']
        max_px = rc['max_px'] if (mod['hz'] or 0) >= 3840 else rc['max_px_common']
        gl = psu_group_layout(nx, ny, ps['max_modules_per_psu'], preferred)
        gw, gh, cols, rows, groups = gl['gw'], gl['gh'], gl['cols'], gl['rows'], gl['groups']
        card_blocks, per_group = [], []
        for c in cols:
            for r in rows:
                gpx = c * r * mod['rx'] * mod['ry']
                # 1 карта на группу ≤ max_modules, если пикселей группы ≤ max_px.
                # По стороне группа может быть шире 512 (P2.5 5×2 = 640×128), но это 81 920 пикс;
                # Максим 19.11.2026: 1 карта и 1 БП на 10 модулей, не резать группу по 512.
                # Если пикселей больше лимита карты (или формально больше 512×512 по площади max_px) — делим.
                if c * r <= ps['max_modules_per_psu'] and gpx <= max_px:
                    kx, ky = 1, 1
                else:
                    kx = math.ceil(c * mod['rx'] / rc['max_w_px'])
                    ky = max(math.ceil(r * mod['ry'] / rc['max_h_px']), math.ceil(gpx / kx / max_px))
                subc, subr = split_axis(c, math.ceil(c / kx), False), split_axis(r, math.ceil(r / ky), False)
                per_group.append(len(subc) * len(subr))
                card_blocks += [(a * mod['rx'], b * mod['ry']) for a in subc for b in subr]
        assert max(groups) <= ps['max_modules_per_psu']
        n_psu = len(groups) * ps['psu_per_group']
        big = max(card_blocks, key=lambda b: b[0] * b[1])
        from collections import Counter
        lay = dict(block_base=f'{gw}×{gh} (группа БП)', cols=cols, rows=rows, groups=groups, cards_per_group=per_group,
                   cards=len(card_blocks), max_modules=max(groups), max_block_px=f'{big[0]}×{big[1]}',
                   card_block_sizes={f'{w}×{h}': n for (w, h), n in Counter(card_blocks).items()})
        psu_note = (f'1 БП на группу ≤{ps["max_modules_per_psu"]} модулей: {len(cols)}×{len(rows)} групп '
                    f'(колонки {cols}, ряды {rows}), группы {min(groups)}–{max(groups)} модулей')
        if (gw, gh) != preferred:
            flags.append(f'раскладка групп {gw}×{gh} вместо базовой {preferred[0]}×{preferred[1]}: меньше групп ({len(groups)} вместо '
                         f'{len(split_axis(nx, preferred[0], False))*len(split_axis(ny, preferred[1], False))}, ceil({nx*ny}/{ps["max_modules_per_psu"]})={math.ceil(nx*ny/ps["max_modules_per_psu"])})')
        side_px = (gw * mod['rx'], gh * mod['ry'])
        if side_px[0] > rc['max_w_px'] or side_px[1] > rc['max_h_px']:
            flags.append(f'группа {gw}×{gh} = {side_px[0]}×{side_px[1]} пикс: сторона больше 512, но пикселей {side_px[0]*side_px[1]} ≤ {max_px} и модулей {gw*gh} ≤ {ps["max_modules_per_psu"]} — 1 карта на группу (Максим 19.11.2026)')
        if max(per_group) > 1:
            flags.append(f'группа {gw}×{gh} = {gw*mod["rx"]}×{gh*mod["ry"]} пикс > лимита карты — до {max(per_group)} карт на группу БП')
    elif cab is None:
        lay = card_layout(nx, ny, mod['rx'], mod['ry'], R['receiving_card'], mod['hz'])
        groups = [c * r for c in lay['cols'] for r in lay['rows']]      # one grouping for cards AND PSUs
        lay['groups'] = groups
        if 'psu_per_group' in ps:
            n_psu = len(groups) * ps['psu_per_group']
            psu_note = f'{ps["psu_per_group"]} БП на группу (= приёмной карте), группы {min(groups)}–{max(groups)} модулей'
        else:
            n_psu = sum(math.ceil(g / ps['modules_per_psu']) for g in groups)
            psu_note = f'по группам карт: ceil(модулей группы / {ps["modules_per_psu"]}) БП'
        card_blocks = [(c * mod['rx'], r * mod['ry']) for c in lay['cols'] for r in lay['rows']]
    else:
        C = R['cabinets'][mount]; rc = R['receiving_card']
        bw, bh = C['modules_w'] * mod['rx'], C['modules_h'] * mod['ry']
        max_px = rc['max_px'] if (mod['hz'] or 0) >= 3840 else rc['max_px_common']
        if bw > rc['max_w_px'] or bh > rc['max_h_px'] or bw * bh > max_px:
            flags.append(f'кабинет {bw}×{bh} пикс превышает лимит приёмной карты — нужна 2-я карта или другая карта')
        lay = dict(block_base=f'кабинет {C["modules_w"]}×{C["modules_h"]}', cols=[C['modules_w']] * cab['cols'],
                   rows=[C['modules_h']] * cab['rows'], cards=cab['count'] * (C['cards_per_cabinet'][env] if isinstance(C['cards_per_cabinet'], dict) else C['cards_per_cabinet']),
                   max_modules=C['modules'], max_block_px=f'{bw}×{bh}')
        n_psu = cab['count'] * ps['psu_per_cabinet']
        psu_note = f'{ps["psu_per_cabinet"]} БП на кабинет'
    if ps.get('_flag'): flags.append(ps['_flag'])
    mg = R['magnets']
    n_mag = n_mag_order = 0
    if cab is None or cab.get('magnets'):
        n_mag = mg['per_module'] * (n_mod if mg.get('include_zip') else N)
        n_mag_order = ceil_to(n_mag, int(mg.get('order_multiple') or 1))
    # processor: cheapest suitable from rules.processors (capacity + per-port 650k with card blocks split over ports)
    total_px = px_w * px_h
    proc_candidates = None
    h_extra = []
    h_cap = None
    h_ports = 1
    h_spec = R.get('h_series') or {}
    if not processor and int(video_inputs or 1) >= int(h_spec.get('min_inputs') or 8):
        processor, h_extra, h_cap, h_ports = choose_h_series(R, items, total_px, int(video_inputs))
        flags.append(f'серия H: {int(video_inputs)} входов')
    if not processor:
        ser = R.get('processor_series', {})
        series = ser.get(env) or (ser.get('outdoor') if placement in ser.get('placements_tb', []) else None)
        pool = [k for k in R['processors'] if not k.startswith('_')]
        if series:
            missing = [p for p in series if p not in items or p not in R['processors']]
            if missing: flags.append('нет в каталоге/правилах (пропущены): ' + ', '.join(m.replace('Контроллер ', '') for m in missing))
            pool = [p for p in series if p in pool]
        ok = []
        for p in pool:
            item = _catalog_item(p)
            spec = R['processors'].get(p)
            if item is None or not spec:
                continue
            if spec[0] >= total_px and spec[1] * 650000 >= total_px:
                ok.append((item['usd'], p))
        if not ok: raise SystemExit(f'no processor in {"series " + env if series else "processors"} fits {total_px} px')
        processor = min(ok)[1]
        proc_candidates = sorted(ok)
    if h_cap is not None:
        cap, ports = h_cap, h_ports
    else:
        got = R['processors'].get(processor, (0, 1))
        cap, ports = got[0], got[1]
    ports_used = max(1, math.ceil(total_px / 650000))
    if card_blocks:
        # whole receiving cards per port (≤ 650 000 px each): least-loaded greedy, smallest feasible port count
        sizes = sorted((w * h for w, h in card_blocks), reverse=True)
        for k in range(ports_used, len(sizes) + 1):
            load = [0] * k
            okp = True
            for sz in sizes:
                i = min(range(k), key=lambda j: load[j])
                if load[i] + sz > 650000: okp = False; break
                load[i] += sz
            if okp: ports_used = k; break
        if ports_used > ports:
            flags.append(f'{processor}: нужно {ports_used} портов, у процессора {ports}')
    zx = R.get('zip_extra', {}); zx_cards, zx_psu = int(zx.get('receiving_cards', 0)), int(zx.get('psu', 0))
    bom = [
        (mod['name'], n_mod, mod['usd'],
         f'{N} + {n_mod_raw - N} ЗИП ({R["zip_pct"]}%)' + (f', заказ кратно {R.get("modules_order_multiple")} → {n_mod}' if n_mod != n_mod_raw else '')),
    ]
    if cab:
        if cab['name'] in items:
            q = cab.get('order_qty', cab['count'])
            bom.append((cab['name'], q, items[cab['name']]['usd'], f'{cab["cols"]}×{cab["rows"]} кабинетов' + (f' (заказ кратно {q})' if q != cab['count'] else '')))
        else:
            flags.append(f'кабинет «{cab["name"]}» не найден в прайсе — не посчитан')
        if cab.get('beam'):
            if cab['beam'] in items:
                bom.append((cab['beam'], cab['beams'], items[cab['beam']]['usd'], f'балки подвеса: 1 на верхний кабинет ({cab["cols"]} колонок)'))
            else:
                flags.append(f'балка «{cab["beam"]}» не найдена в прайсе — не посчитана')
    bom += [
        (R['receiving_card']['name'], lay['cards'] + zx_cards, items[R['receiving_card']['name']]['usd'],
         f'{len(lay["cols"])}×{len(lay["rows"])} блоков, колонки {lay["cols"]}, ряды {lay["rows"]}, ≤{lay["max_modules"]} модулей / {lay["max_block_px"]} пикс на карту' + (f'; + {zx_cards} ЗИП' if zx_cards else '')),
        (ps['name'], n_psu + zx_psu, items[ps['name']]['usd'], psu_note + (f'; + {zx_psu} ЗИП' if zx_psu else '')),
        (processor, 1, (_catalog_item(processor) or items[processor])['usd'], f'{total_px:,} пикс; портов задействовано {ports_used} из {ports}'.replace(',', ' ')),
        (R['patch_cords']['name'], lay['cards'] * R['patch_cords']['per_card'], items[R['patch_cords']['name']]['usd'], '= числу приёмных карт'),
        (R['patch_cords']['processor_runs']['name'], ports_used, items[R['patch_cords']['processor_runs']['name']]['usd'], 'процессор → первая карта каждого порта'),
        (R['power_cables']['name'], ceil_to(n_psu * R['power_cables']['per_psu'], int(R['power_cables'].get('order_multiple') or 1)),
         items[R['power_cables']['name']]['usd'],
         f'= числу БП без ЗИП ({n_psu})' + (f', заказ кратно {R["power_cables"]["order_multiple"]}' if R['power_cables'].get('order_multiple') else '')),
    ]
    if cab is None or cab.get('magnets'):   # magnets: monolith, or front-magnetic cabinets (suspended A-series)
        mag_mult = int(mg.get('order_multiple') or 1)
        mag_note = f'{n_mag} шт ({mg["per_module"]}/модуль экрана без ЗИП)'
        if n_mag_order != n_mag:
            mag_note += f', заказ кратно {mag_mult} → {n_mag_order}'
        bom.insert(4, (mg['name'], n_mag_order, items[mg['name']]['usd'], mag_note))
    cbr_date = None
    if rate is None:
        cbr, cbr_date = cbr_rate(R)
        rate = cbr * (1 + (R.get('rate_markup_pct') or 0) / 100)
    else:
        cbr = rate / (1 + (R.get('rate_markup_pct') or 0) / 100) if (R.get('rate_markup_pct') or 0) else rate
        cbr_date = cbr_date_for_rate(cbr)
    if small_facade:
        bom += small_facade_bom(sf, items, W, H, nx, rate, flags)
    bom.extend(h_extra)
    vat = float(R.get('catalog_vat', 0.22))
    rows, usd = [], 0.0
    for name, q, u, note in bom:
        # u — цена catalog.json, уже с НДС
        s = q * u; usd += s
        rows.append(dict(
            name=name, qty=q, usd=u, usd_sum=round(s, 2),
            rub_unit=round(u * rate, 2), rub_sum=round(s * rate),
            rub_unit_no_vat=round(u / (1 + vat) * rate, 2),
            rub_sum_no_vat=round(s / (1 + vat) * rate),
            note=note,
        ))
    cost_vat = usd * rate
    cost_net = usd / (1 + vat) * rate
    price = round(cost_net * R['screen_markup'] / R['screen_round']) * R['screen_round']
    S = W * H / 1e6
    fr = R['lump_sums'][f'frame_{env}']
    frame = max(fr['min'], round(eval(fr['formula'], {'S': S}) / fr['round']) * fr['round'])
    if small_facade: frame = sf['composite']['frame']   # композитная задняя крышка → в КП «Каркас для монтажа»
    if cab and cab.get('beam'): frame = (R['cabinets'][cab['type']].get('suspended') or {}).get('frame', frame)   # подвес на балках — без каркаса
    res = dict(size=[W, H], grid=[nx, ny], modules=N, modules_with_zip=n_mod, resolution=[px_w, px_h], area_m2=round(S, 3),
               module=mod['name'], processor=processor, psu=ps['name'], psu_count=n_psu, card_layout=lay, rate=round(rate, 4),
               zip=dict(modules=n_mod - N, receiving_cards=zx_cards, psu=zx_psu),
               mount=mount,
               video_inputs=int(video_inputs or 1),
               **({'cabinets': cab} if cab else {}),
               bom=rows, usd_total=round(usd, 2), usd_total_net=round(usd / (1 + vat), 2),
               cost_rub=round(cost_vat), cost_rub_with_vat=round(cost_vat), cost_rub_catalog_with_vat=round(cost_vat),
               cost_rub_no_vat=round(cost_net),
               usd_total_catalog_with_vat=round(usd, 2),
               catalog_vat=vat, purchase_vat_included=True,
               cbr_rate=round(cbr, 4), cbr_date=cbr_date,
               rate_note=('каталог с НДС {0:.0f}%; курс ЦБ без +1%; закупка в итогах — с НДС; без НДС только для профита; '
                          'screen=round(закупка без НДС×{1}/1000)×1000').format(vat * 100, R['screen_markup']),
               screen_price=price,
               suggested=suggested_lumps(R, env, S, mod['pitch'], frame, placement, small_facade=sf if small_facade else None),
               env=env, placement=placement,
               processor_candidates=[dict(name=p, usd=u) for u, p in proc_candidates] if proc_candidates else None,
               flags=flags)
    return res

def pack_whips(pieces_mm, whip_mm):
    """First-fit decreasing: how many whips of whip_mm are needed to cut all pieces."""
    bins = []
    for p in sorted(pieces_mm, reverse=True):
        for i, b in enumerate(bins):
            if b + p <= whip_mm: bins[i] += p; break
        else: bins.append(p)
    return len(bins)

def small_facade_bom(sf, items, W, H, nx, rate, flags):
    """Максим 03.10.2026: маленький фасад — каркас из профиля 25×90 + оцинковка под магниты + уголки (в себестоимость экрана)."""
    pr, gv, cn = sf['profile'], sf['galvanized'], sf['corners']
    posts = max(0, math.ceil(W / 1000) - 1)                      # вертикальные стойки при ширине >1 м
    prof_pieces = [W, W, H, H] + [H] * posts
    n_prof = pack_whips(prof_pieces, pr['whip_m'] * 1000)
    prof_usd = items[pr['name']]['usd'] if pr['name'] in items else round(pr['rub'] / rate, 2)
    if pr['name'] not in items: flags.append(f'профиль 2590 нет в каталоге — цена p10.ru {pr["rub"]} ₽/хлыст ({pr["rub_date"]}) → {prof_usd} $')
    strips = gv['strips_per_module_column'] * nx
    n_gv = pack_whips([H] * strips, gv['whip_m'] * 1000)
    n_cn = cn['per_frame'] + cn['per_post'] * posts
    out = [(pr['name'], n_prof, prof_usd, f'каркас: периметр 2×({W}+{H}) мм' + (f' + {posts} стоек' if posts else '') + f' = {sum(prof_pieces)/1000:.2f} м → {n_prof} хлыст(а) по {pr["whip_m"]} м'),
           (gv['name'], n_gv, items[gv['name']]['usd'], f'оцинковка под магниты: {strips} полос × {H} мм = {strips*H/1000:.2f} м → {n_gv} хлыст(а) по {gv["whip_m"]:g} м'),
           (cn['name'], n_cn, items[cn['name']]['usd'], f'уголки каркаса: {cn["per_frame"]} угла' + (f' + {cn["per_post"]}×{posts} на стойки' if posts else ''))]
    for n in (gv['name'], cn['name']):
        if n not in items: raise SystemExit(f'small_facade: «{n}» нет в каталоге')
    return out

def fine_pitch(R, pitch, value):
    """×factor surcharge for fine pitch (< pitch_below_mm), rounded to `round`."""
    fp = R['lump_sums'].get('fine_pitch_install')
    if not fp or pitch >= fp['pitch_below_mm']: return value
    return int(round(value * fp['factor'] / fp['round']) * fp['round'])

def suggested_lumps(R, env, S, pitch, frame, placement='wall', small_facade=None):
    L = R['lump_sums']
    base_install = lookup(L[f'install_{env}'], S)
    base_chef = L.get('chef_install', {}).get(env, 0)
    if small_facade and small_facade.get('chef_install'):   # Максим 03.10.2026 22:24: фасад на профиле 25×90 — шеф-монтаж 30 000
        base_chef = small_facade['chef_install']
    win = L.get('window') if placement == 'window' else None
    if win and S <= win.get('small_max_area_m2', 0):   # Максим 03.10.2026: шеф-монтаж маленького окна 20 000
        base_chef = win.get('chef_install_small', base_chef)
    fp = L.get('fine_pitch_install', {})
    out = dict(install=fine_pitch(R, pitch, base_install) if 'install' in fp.get('applies_to', []) else base_install,
               chef_install=fine_pitch(R, pitch, base_chef) if 'chef_install' in fp.get('applies_to', []) else base_chef,
               frame=frame, delivery=lookup(L[f'delivery_{env}'], S))
    mid = L.get('indoor_mid')   # Максим 03.10.2026: интерьер ~15 м² — каркас 25 000, доставка 25 000
    if mid and env == mid.get('env', 'indoor') and mid.get('frame_min_area_m2', mid['min_area_m2']) <= S <= mid['max_area_m2']:
        out['frame'] = mid.get('frame', out['frame'])   # Максим 03.10.2026 17:20: каркас 25 000 с 10 м²
    elif mid and env == mid.get('env', 'indoor') and S < mid.get('frame_min_area_m2', mid['min_area_m2']) and mid.get('frame_cap_below'):
        out['frame'] = min(out['frame'], mid['frame'])   # меньший экран не дороже большего
    if mid and env == mid.get('env', 'indoor') and mid['min_area_m2'] <= S <= mid['max_area_m2']:
        out['delivery'] = mid.get('delivery', out['delivery'])
        out['indoor_mid_note'] = f'интерьер {mid["min_area_m2"]}–{mid["max_area_m2"]} м²: каркас {out["frame"]}, доставка {out["delivery"]}'
    sm = L.get('delivery_small_no_install')
    if sm and S <= sm['max_area_m2']:
        out['delivery_no_install'] = sm['value']   # маленький экран без монтажа (Деловые линии), без города
    if out['install'] != base_install:
        out['fine_pitch_note'] = f'шаг {pitch} < {fp["pitch_below_mm"]} мм: монтаж {base_install} ×{fp["factor"]} = {out["install"]}, шеф-монтаж {base_chef} → {out["chef_install"]}'
    return out

def apply_to_kp(res, kp_path, R=None):
    R = R or load_rules()
    d = json.load(open(kp_path))
    br = R.get('brightness', {}).get(res.get('env'))
    if br:
        for r in d['screen']['params']:
            if r[0].startswith('Яркость'): r[1] = str(br)
    pname = res['processor']
    for it in (d['cost'].get('items') or [i for g in d['cost'].get('groups', []) for i in g['items']]):
        if it['name'].startswith(('Видеопроцессор', 'Контроллер')): it['name'] = pname
    d['screen']['price'] = res['screen_price']
    c = d['cost']
    for it in (c.get('items') or [i for g in c.get('groups', []) for i in g['items']]):
        if it['name'].startswith('Светодиодный экран'): it['price'] = res['screen_price']
    z = res.get('zip', {}); zc, zp = z.get('receiving_cards', 0), z.get('psu', 0)
    zip_txt = f'{z.get("modules", res["modules_with_zip"] - res["modules"])} мод.' + (f' + {zc} карта' if zc else '') + (f' + {zp} БП' if zp else '')
    upd = {'ЗИП комплект': zip_txt,
           'Количество модулей': f'{res["modules_with_zip"]} ({res["modules"]} + {res["modules_with_zip"] - res["modules"]} ЗИП)',
           'Количество БП': f'{res["psu_count"] + zp} ({res["psu_count"]} + {zp} ЗИП)' if zp else str(res['psu_count']),
           'Количество приемных карт': f'{res["card_layout"]["cards"] + zc} ({res["card_layout"]["cards"]} + {zc} ЗИП)' if zc else str(res['card_layout']['cards']),
           'Управление': res['processor'].replace('Видеопроцессор ', '').replace('Контроллер ', '')}
    if res.get('cabinets', {}).get('service'): upd['Обслуживание'] = res['cabinets']['service']
    for r in d['additional']['params']:
        if r[0] in upd: r[1] = upd[r[0]]
    # all calc-determined rows (cabinet row added/removed, mount word, module pitch/resolution, screen size/area…) — tools/kp_sync.py
    import sys as _sys; _sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools.kp_sync import sync
    changed, warns = sync(d, res, R)
    for label, old, new in changed: print(f'apply: «{label}»: «{old}» → «{new}»')
    for label, msg in warns: print(f'apply WARNING: {label}: {msg}')
    json.dump(d, open(kp_path, 'w'), ensure_ascii=False, indent=2)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--size', required=True); ap.add_argument('--pitch', type=float, required=True)
    ap.add_argument('--env', default='indoor', choices=['indoor', 'outdoor']); ap.add_argument('--hz', type=int, default=None, help='по умолчанию 3840 из hw_rules.json')
    ap.add_argument('--rate', type=float, help='курс ЦБ ₽/USD без надбавки (по умолчанию курс ЦБ на сегодня, без +1%%)')
    ap.add_argument('--mount', choices=['monolith', 'cabinet_640', 'cabinet_960'], help='default: hw_rules.default_mount (monolith)')
    ap.add_argument('--placement', default='wall', choices=['wall', 'freestanding', 'window', 'facade', 'suspended'], help='facade ≤2 м² → монолит на профиле 25×90 + оцинковка + уголки (small_facade), больше → cabinet_960 фронтальные; freestanding → кабинеты с задней крышкой; window/facade → контроллер TB-серии; suspended → A-серия 640×640 + балки подвеса, без каркаса')
    ap.add_argument('--module'); ap.add_argument('--processor'); ap.add_argument('--out'); ap.add_argument('--apply')
    a = ap.parse_args()
    W, H = map(int, a.size.lower().replace('х', 'x').split('x'))
    res = calc(W, H, a.pitch, a.env, a.hz, a.rate, module=a.module, processor=a.processor, mount=a.mount, placement=a.placement)
    R = load_rules()
    for r in res['bom']:
        print(f"{r['name'][:58]:58} {r['qty']:4} × ${r['usd']:>7} = ${r['usd_sum']:>9.2f} {r['rub_sum']:>9,} ₽  {r['note']}".replace(',', ' '))
    print((f"USD с НДС {res['usd_total']:.2f} × {res['rate']} = {res['cost_rub']:,} ₽ с НДС "
           f"(без НДС {res['cost_rub_no_vat']:,} ₽) → ×{R['screen_markup']:.2f} → {res['screen_price']:,} ₽; "
           f"suggested {res['suggested']}").replace(',', ' '))
    for f in res['flags']: print('FLAG:', f)
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False, indent=1)
    if a.apply: apply_to_kp(res, a.apply, R=R); print('applied to', a.apply)

if __name__ == '__main__':
    main()
