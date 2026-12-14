"""Сборка презентации объекта по шаблону templates/presentation-template.pptx.

Использование:  python3 tools/build_pres.py spec.json out_dir
spec.json — данные объекта (см. SPEC_KEYS ниже). Результат: <name>.pptx и <name>.pdf.

Правила шаблона: шрифты, размеры, цвета и расположение не меняются —
подставляется только текст в существующие текстовые блоки и фото в рамки.
"""
import copy, json, os, subprocess, sys
from pptx import Presentation
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, 'templates', 'presentation-template.pptx')

# id текстовых блоков шаблона
S1 = dict(kicker=19, headline=20, tenant=17, address=18)
S2 = dict(area=33, price=36, map_label=38, map=39, flow_label=40, flow=41,
          loc=74, addr=76, tenant_label=77, tenant=78)
S2_CELLS = {  # (иконка, значение, подпись)
    'power': (45, 46, 47), 'ceiling': (50, 51, 52), 'entrances': (55, 56, 57),
    'ppm': (59, 60, 61), 'yield': (63, 64, 65), 'payback': (67, 68, 69),
    'index': (70, 71, 72)}
S3_ADV = [(87, 88), (89, 90), (91, 92)]


def shape(slide, sid):
    for sh in slide.shapes:
        if sh.shape_id == sid:
            return sh
    raise KeyError(sid)


def set_text(slide, sid, text):
    """Заменить текст, сохранив форматирование первого рана."""
    tf = shape(slide, sid).text_frame
    paras = tf.paragraphs
    p0 = paras[0]
    runs = p0.runs
    for r in runs[1:]:
        r._r.getparent().remove(r._r)
    for p in paras[1:]:
        p._p.getparent().remove(p._p)
    lines = str(text).split('\n')
    runs[0].text = lines[0]
    for ln in lines[1:]:  # доп. строки — копии первого абзаца
        np_ = copy.deepcopy(p0._p)
        tf._txBody.append(np_)
        from pptx.text.text import _Paragraph
        _Paragraph(np_, p0._parent).runs[0].text = ln


def remove(slide, sid):
    el = shape(slide, sid)._element
    el.getparent().remove(el)


def add_photo(slide, path, left, top, width, height, z=None, focus=0.5):
    """Фото с обрезкой «по заполнению» (cover), без искажения пропорций."""
    w, h = Image.open(path).size
    box = width / height
    img = w / h
    pic = slide.shapes.add_picture(path, left, top, width, height)
    if img > box:   # шире рамки — режем бока
        c = (1 - box / img) / 2
        pic.crop_left = pic.crop_right = c
    else:
        c = 1 - img / box          # сколько срезать по высоте всего
        pic.crop_top = c * focus
        pic.crop_bottom = c * (1 - focus)
    if z is not None:
        tree = slide.shapes._spTree
        tree.remove(pic._element)
        tree.insert(z, pic._element)
    return pic


def put_in_frame(slide, sid, path, focus=0.5):
    fr = shape(slide, sid)
    pic = add_photo(slide, path, fr.left, fr.top, fr.width, fr.height, focus=focus)
    tree = slide.shapes._spTree   # рамку поверх фото
    tree.remove(fr._element)
    tree.append(fr._element)
    return pic


def compose(paths, ratio, out, pad=0.07, gap=0.04):
    """Планы (одна или несколько картинок) на белом листе пропорции рамки,
    вписываются целиком, без обрезки."""
    if isinstance(paths, str):
        paths = [paths]
    ims = [Image.open(p).convert('RGB') for p in paths]
    W = 3000
    H = int(W / ratio)
    canvas = Image.new('RGB', (W, H), 'white')
    iw, ih = W * (1 - 2 * pad), H * (1 - 2 * pad)
    n = len(ims)
    cell_h = (ih - gap * H * (n - 1)) / n
    y = H * pad
    for im in ims:
        k = min(iw / im.width, cell_h / im.height)
        r = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
        canvas.paste(r, (int((W - r.width) / 2), int(y + (cell_h - r.height) / 2)))
        y += cell_h + gap * H
    os.makedirs(os.path.dirname(out), exist_ok=True)
    canvas.save(out)
    return out


def delete_slide(prs, idx):
    sldIdLst = prs.slides._sldIdLst
    sid = sldIdLst[idx]
    prs.part.drop_rel(sid.rId)
    sldIdLst.remove(sid)


def dup_slide(prs, src):
    """Копия слайда (только фигуры и фон) в конец презентации."""
    new = prs.slides.add_slide(src.slide_layout)
    for sh in list(new.shapes):
        sh._element.getparent().remove(sh._element)
    bg = src._element.cSld.bg
    if bg is not None:
        new._element.cSld.insert(0, copy.deepcopy(bg))
    tree = new.shapes._spTree
    for el in src.shapes._spTree.iterchildren():
        if el.tag.split('}')[-1] in ('sp', 'pic', 'grpSp', 'cxnSp', 'graphicFrame'):
            tree.append(copy.deepcopy(el))
    return new


def build(spec, out_dir):
    prs = Presentation(TEMPLATE)
    s1, s2, s3, s4, s5, s6 = prs.slides
    ph = spec['photos']
    fc = spec.get('focus', {})

    # --- 1. Обложка: фото под тёмной плашкой (плашка = shape 16, не трогаем)
    add_photo(s1, ph['cover'], 0, 0, prs.slide_width, prs.slide_height, z=2,
              focus=fc.get('cover', 0.5))
    set_text(s1, S1['kicker'], spec.get('kicker', 'КОММЕРЧЕСКАЯ НЕДВИЖИМОСТЬ'))
    set_text(s1, S1['headline'], spec.get('headline', 'ГОТОВЫЙ АРЕНДНЫЙ БИЗНЕС'))
    set_text(s1, S1['tenant'], spec['cover_tenant'])
    set_text(s1, S1['address'], spec['cover_address'])
    if spec.get('headline', '').count('\n') >= 2:   # заголовок в 3 строки — сдвигаем текст ниже
        for sid in (S1['tenant'], S1['address']):
            shape(s1, sid).top += 900000

    # --- 2. Коммерческие показатели
    set_text(s2, S2['area'], spec['area'])
    set_text(s2, S2['price'], spec['price'])
    for k in ('map_label', 'map', 'flow_label', 'flow', 'loc', 'addr',
              'tenant_label', 'tenant'):
        if k in spec:
            set_text(s2, S2[k], spec[k])
    if spec.get('price_label'):
        set_text(s2, 35, spec['price_label'])
    if spec.get('area_label'):
        set_text(s2, 32, spec['area_label'])
    if spec.get('loc_label'):
        set_text(s2, 73, spec['loc_label'])
    # ячейки заполняются по порядку слотов (без пустых «дыр»); пустые хвосты убираются
    cells = spec.get('cells', {})
    labels = {'power': 'Электричество', 'ceiling': 'Высота потолков', 'entrances': 'Входы',
              'ppm': 'Стоимость за м²', 'yield': 'Доходность', 'payback': 'Окупаемость',
              'index': 'Индексация'}
    items = []
    for key in S2_CELLS:
        v = cells.get(key)
        if v:
            items.append((key, v if isinstance(v, list) else [v, labels[key]]))
    slots = list(S2_CELLS.values())
    pos = [(shape(s2, ic).left, shape(s2, ic).top) for ic, _, _ in slots]
    used_icons = set()
    for i, (key, (v, l)) in enumerate(items):
        _, val, lab = slots[i]
        set_text(s2, val, v); set_text(s2, lab, l)
        icon = shape(s2, S2_CELLS[key][0])        # иконка «своего» показателя
        icon.left, icon.top = pos[i]
        used_icons.add(S2_CELLS[key][0])
    for i, (ic, val, lab) in enumerate(slots):
        if i >= len(items):
            remove(s2, val); remove(s2, lab)
        if ic not in used_icons:
            remove(s2, ic)
    put_in_frame(s2, 79, ph['s2'], fc.get('s2', 0.5))

    # --- 3. Преимущества
    adv = spec['advantages']
    for i, (ic, tx) in enumerate(S3_ADV):
        if i < len(adv):
            set_text(s3, tx, adv[i])
        else:
            remove(s3, ic); remove(s3, tx)
    ph94 = shape(s3, 94)
    pic = add_photo(s3, ph['s3'], ph94.left, ph94.top, ph94.width, ph94.height,
                    focus=fc.get('s3', 0.5))
    remove(s3, 94)
    tree = s3.shapes._spTree
    for sid in (93,):
        el = shape(s3, sid)._element
        tree.remove(el); tree.append(el)

    # --- 5. Планировки (только готовые/перерисованные в стиле образцов)
    plans = spec.get('plans')
    if plans:
        set_text(s5, 123, plans.get('title', 'План помещения'))
        set_text(s5, 124, plans.get('area', spec['area']))
        set_text(s5, 125, plans.get('label', 'План этажа'))
        if plans.get('single'):  # один план на всю ширину слайда
            a, b = shape(s5, 126), shape(s5, 127)
            l, t = a.left, b.top
            w, h = b.left + b.width - l, b.height
            src = compose(plans['single'], w / h, os.path.join(out_dir, '_plan_single.png'), pad=0.03)
            add_photo(s5, src, l, t, w, h)
            for sid in (126, 127, 125):
                remove(s5, sid)
        for sid, key in (() if plans.get('single') else ((126, 'left'), (127, 'right'))):
            fr = shape(s5, sid)
            src = compose(plans[key], fr.width / fr.height,
                          os.path.join(out_dir, f'_plan_{key}.png'))
            put_in_frame(s5, sid, src)

    # --- 4. ЖК (только если есть данные)
    zk = spec.get('zk')
    if zk:
        set_text(s4, 104, f"ЖК «{zk['name']}»")
        set_text(s4, 106, f"«{zk['name']}»")
        set_text(s4, 109, zk['developer'])
        set_text(s4, 112, zk['flats'])
        set_text(s4, 115, zk['residents'])
        if zk.get('map'):
            set_text(s4, 116, zk['map'])
        else:
            remove(s4, 116)
        p102 = shape(s4, 102)
        add_photo(s4, ph['zk'], p102.left, p102.top, p102.width, p102.height)
        remove(s4, 102)
        tree = s4.shapes._spTree
        for sid in (101, 103, 104, 105, 106):
            el = shape(s4, sid)._element
            tree.remove(el); tree.append(el)

    # --- 6. Галерея: по 2 фото на слайд; 4–6 фото → 2–3 слайда
    gal = ph.get('gallery', [])
    gf = fc.get('gallery', [])
    drop = [] if zk else [3]
    if not plans:
        drop = [4] + drop
    pairs = [gal[i:i + 2] for i in range(0, len(gal) - 1, 2)]
    if pairs:
        slides = [s6] + [dup_slide(prs, s6) for _ in pairs[1:]]
        for k, (sl, pair) in enumerate(zip(slides, pairs)):
            for j, (sid, path) in enumerate(zip((136, 137), pair)):
                f = gf[2 * k + j] if 2 * k + j < len(gf) else 0.5
                put_in_frame(sl, sid, path, f)
    else:
        drop = [5] + drop
    for i in sorted(drop, reverse=True):
        delete_slide(prs, i)

    os.makedirs(out_dir, exist_ok=True)
    name = spec['file_name']
    pptx = os.path.join(out_dir, name + '.pptx')
    prs.save(pptx)
    subprocess.run(['soffice', '--headless', '--convert-to', 'pdf', '--outdir',
                    out_dir, pptx], check=True, capture_output=True, timeout=300)
    return os.path.join(out_dir, name + '.pdf')


if __name__ == '__main__':
    spec = json.load(open(sys.argv[1]))
    print(build(spec, sys.argv[2]))
