"""Bổ sung ảnh cho các cặp SKU và Product_ID đã báo lỗi trong Hasaki DSS V1.2."""
import argparse
import collections
import csv
import io
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import tai_anh as t

PILOT = ('422212934', '422219683', '422416653', '422230865', '422208972')
VERSION = 'SUA_ANH_1'
Problem = t.Problem
Pause = t.Pause


def targets(root, items):
    with (root/'SUA_ANH'/'ma_loi.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    wanted = {t.krow(r): r for r in rows}
    if (len(rows) != 1508 or len(wanted) != len(rows)
            or tuple(r['SKU'] for r in rows[:5]) != PILOT
            or not all(k in items and items[k]['Image_Status'] == 'NO_CSV_ROW' for k in wanted)):
        raise Problem('Danh sách 1.508 mã không khớp với dữ liệu gốc. Giữ nguyên hai tệp CSV trong bộ V1.2.')
    return wanted


def meta_id(value, base):
    """Only normalise hints from HTML. Network requests still require the original HTTPS product ID."""
    if not value or not isinstance(value, str):
        return ''
    try:
        u = urlsplit(urljoin(base, value.strip()))
        if u.scheme not in ('http', 'https') or u.netloc.lower() not in t.PAGE_HOSTS:
            return 'NGOAI_TRANG'
        m = re.fullmatch(r'/san-pham/[^/]*-([0-9]+)(?:\.html?)?/?', unquote(u.path), re.I)
        return m.group(1) if m else 'KHONG_DOC_DUOC'
    except ValueError:
        return 'KHONG_DOC_DUOC'


def str_id(value):
    return str(value).strip() if isinstance(value, (str, int)) else ''


def visible_ids(seq):
    ids = sorted({s if re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,60}', s) else 'KHAC'
                  for s in seq if s})
    return '|'.join(ids[:16])


def product_images(x, base):
    for raw in t.image_strings(x.get('image')):
        url = t.img_url(raw, base)
        if url:
            yield url


def path_skus(url):
    filename = unquote(urlsplit(url).path).split('/')[-1]
    return set(re.findall(r'(?<![0-9A-Za-z])[0-9]{9}(?![0-9A-Za-z])', filename))


def short_link(s):
    """No query, fragment, credentials or non-public URLs in reports."""
    u = t.img_url(s)
    if not u:
        return ''
    v = urlsplit(u)
    return urlunsplit((v.scheme, v.netloc, v.path, '', ''))


def extract(row, text, final_url, info=None):
    info = {} if info is None else info
    pid, sku, name = row['Product_ID'], row['SKU'], row['Product_Name']
    # No other product ID, even if its title or a marketing tag agrees.
    if t.page_id(final_url) != pid:
        raise Problem('KHAC_MA_SAN_PHAM')
    info['final'] = pid
    p = t.ProductHTML()
    try:
        p.feed(text)
        p.close()
        items = list(t.products(p.ld))
    except (ValueError, AssertionError, RecursionError):
        raise Problem('HTML_LOI')
    canonical = meta_id(p.links.get('canonical'), final_url)
    ogid = meta_id(p.meta.get('og:url'), final_url)
    hints = [h for h in (canonical, ogid) if h]
    different = any(h != pid for h in hints)
    metas = {str_id(p.meta.get(a)) for a in ('product:retailer_item_id', 'sku', 'product:sku')} - {''}
    ids = {str_id(x.get('sku')) for x in items} - {''}
    titles = [v for v in (p.title, p.meta.get('og:title')) if v and v.strip()]
    title_ok = bool(titles) and all(t.good_name(v, name) for v in titles)
    info.update(canonical=canonical, og=ogid, meta=visible_ids(metas),
                json_sku=visible_ids(ids), name_match='CO' if title_ok else 'KHONG')
    if 'NGOAI_TRANG' in hints:
        raise Problem('TEN_MIEN_CANONICAL_KHAC')
    if metas - {pid, sku}:
        raise Problem('KHAC_SKU_META')
    if ids and sku not in ids:
        raise Problem('KHAC_SKU_JSONLD')

    exact = [x for x in items if str_id(x.get('sku')) == sku]
    other_photos = {short_link(u) for x in items if str_id(x.get('sku')) not in ('', sku)
                    for u in product_images(x, final_url)}
    # Use only the picture carried by the matching Product, never a sibling's first image.
    candidates = {}
    for x in exact:
        own_id = meta_id(x.get('url'), final_url)
        if own_id and own_id != pid:
            raise Problem('KHAC_MA_TRONG_JSONLD')
        product_id = str_id(x.get('productID'))
        if product_id.isdecimal() and product_id not in (pid, sku):
            raise Problem('KHAC_MA_TRONG_JSONLD')
        if x.get('name') and not t.good_name(x['name'], name):
            raise Problem('KHAC_TEN_BIEN_THE')
        photo = next(product_images(x, final_url), '')
        if not photo:
            continue
        if short_link(photo) in other_photos or path_skus(photo) - {sku}:
            raise Problem('ANH_TRUNG_HOAC_KHAC_BIEN_THE')
        candidates[short_link(photo)] = photo
    if len(candidates) > 1:
        raise Problem('NHIEU_ANH_CUNG_SKU')
    if candidates:
        return next(iter(candidates.values())), 'JSON_LD_SKU'
    if len(items) > 1 or (items and ids - {sku}):
        raise Problem('CAN_KIEM_TRA_BIEN_THE')
    if items:
        own_id = meta_id(items[0].get('url'), final_url)
        if own_id and own_id != pid:
            raise Problem('KHAC_MA_TRONG_JSONLD')
        if items[0].get('name') and not t.good_name(items[0]['name'], name):
            raise Problem('KHAC_TEN_BIEN_THE')
    # When hints disagree, do not assign a generic share card on name alone.
    # An exact filename SKU, or the current OG product ID plus explicit SKU, is required.
    if not title_ok:
        raise Problem('CHUA_XAC_MINH_TEN_VA_SKU')
    sources = []
    if items:
        sources.extend((u, 'JSON_LD') for u in product_images(items[0], final_url))
    for kind, raw in [('OG', p.meta.get('og:image:secure_url')), ('OG', p.meta.get('og:image')),
                      ('OG', p.meta.get('og:image:url')), ('TWITTER', p.meta.get('twitter:image')),
                      ('IMAGE_SRC', p.links.get('image_src'))]:
        u = t.img_url(raw, final_url)
        if u:
            sources.append((u, kind))
    has_sku = sku in metas or bool(exact)
    for u, kind in sources:
        codes = path_skus(u)
        if codes - {sku}:
            continue
        if codes == {sku}:
            return u, kind + '_SKU_FILE'
        if has_sku and (not different or (ogid == pid and kind == 'OG')):
            return u, kind + '_SKU'
        if not different and pid in hints and row_is_connection_retry(info):
            return u, kind + '_ID_TEN'
        if 'suggestion' not in info:
            info['suggestion'] = short_link(u)
    if info.get('suggestion'):
        raise Problem('CHO_DOI_CHIEU_SKU' if different else 'CHUA_XAC_MINH_SKU')
    if sources:
        raise Problem('ANH_TRUNG_HOAC_KHAC_BIEN_THE')
    raise Problem('KHONG_THAY_ANH_CHINH')


def row_is_connection_retry(info):
    return str(info.get('old_reason', '')).startswith('KET_NOI_')


def get_photo(net, row, info, assigned=None):
    page, landing = net.get(row['Product_URL'], 'page', row['Product_ID'])
    url, source = extract(row, page.decode('utf-8', 'replace'), landing, info)
    info.pop('suggestion', None)
    info['match'] = source
    def check_owner(candidate):
        key = short_link(candidate)
        if assigned and key and assigned.get(key, set()) - {t.krow(row)}:
            info['suggestion'] = key
            raise Problem('ANH_TRUNG_HOAC_KHAC_BIEN_THE')
    check_owner(url)
    data, image = net.get(url, 'image')
    if not t.img_url(image) or path_skus(image) - {row['SKU']}:
        raise Problem('URL_ANH_CHUYEN_HUONG_KHAC')
    check_owner(image)
    return data, t.image_type(data), short_link(image), source


def safe_csv(path, rows):
    fp = io.StringIO(newline='')
    writer = csv.writer(fp)
    for row in rows:
        writer.writerow(["'" + v if isinstance(v, str) and v.lstrip().startswith(('=', '+', '-', '@')) else v
                         for v in row])
    try:
        t.atomic(path, fp.getvalue().encode('utf-8-sig'))
    except PermissionError:
        print('Đóng Excel rồi chạy 10_XEM_KET_QUA.cmd để xuất lại', path.name)


def html_data(x):
    return t.jdump(x).decode('utf-8').replace('<', r'\u003c').replace('>', r'\u003e')


def save_reports(root, mode, items, wanted, local, protected, manual, state, details, fresh, message):
    result = root / 'KET_QUA'
    keys = [k for k in wanted if mode != 'pilot' or items[k]['SKU'] in PILOT]
    rows = []
    diag = [['SKU', 'Product_ID', 'Product_Name', 'Variant_Label', 'Reason_Before', 'Status',
             'Reason_After', 'Landing_ID', 'Canonical_ID', 'OG_ID', 'Meta_SKU', 'JSON_LD_SKU',
             'Title_OK', 'Source', 'Product_URL', 'Image_Local', 'Review_URL', 'Checked_At']]
    for k in keys:
        r, old = items[k], wanted[k]
        ev = state.get(k, {})
        last = details.get(k, {})
        i = last.get('info', {})
        path = local.get(k, '')
        reason = ''
        if path:
            status = 'NEW' if k in fresh else 'LOCAL'
        elif k in protected:
            status, reason = 'SKIP', 'GIU_CAU_HINH_RIENG'
        elif r['SKU'] in manual:
            status, reason = 'SKIP', 'CO_TEP_ANH_THEM'
        elif not last:
            status = 'PENDING'
        elif last['status'] == 'PAUSE':
            status, reason = 'PENDING', 'TAM_DUNG'
        else:
            status, reason = 'FAILED', last.get('why') or 'KIEM_TRA_TEP'
        review = short_link(i.get('suggestion', '')) if status == 'FAILED' else ''
        source = ev.get('source', '') if path else i.get('match', '')
        rows.append([r['SKU'], r['Product_ID'], r['Product_Name'], r['Product_URL'],
                     '../web' + path if path else '', status, reason, review, old['Variant_Label'], source])
        diag.append([r['SKU'], r['Product_ID'], r['Product_Name'], old['Variant_Label'], old['Reason'], status,
                     reason, i.get('final', ''), i.get('canonical', ''), i.get('og', ''), i.get('meta', ''),
                     i.get('json_sku', ''), i.get('name_match', ''), source, r['Product_URL'], path, review,
                     last.get('time', '')])
    safe_csv(result / 'doi_chieu_anh.csv', diag)
    viewer = (root/'SUA_ANH'/'mau.html').read_text(encoding='utf-8')
    payload = {'rows':rows, 'pilot':mode == 'pilot', 'message':message, 'moment':time.strftime('%d/%m/%Y %H:%M:%S')}
    t.atomic(result/'XEM_SUA_ANH.html', viewer.replace('/*DATA*/', html_data(payload)).encode('utf-8'))
    counts = collections.Counter(r[5] for r in rows)
    print('\nĐợt này tải mới', len(fresh), 'ảnh. Có tệp trên máy', counts['LOCAL'] + counts['NEW'], '/', len(rows))
    print('Cần đối chiếu', counts['FAILED'], '| Đang chờ', counts['PENDING'], '| Giữ nguyên cấu hình', counts['SKIP'])
    print('Mở KET_QUA\\XEM_SUA_ANH.html và kiểm tra ảnh. Bảng chi tiết ở KET_QUA\\doi_chieu_anh.csv.')
    if mode == 'pilot' and not (counts['LOCAL'] + counts['NEW']):
        print('Cả 5 mã đều chưa có tệp. Tạm dừng ở đây để kiểm tra doi_chieu_anh.csv.')


def update_inventory(root, items, wanted, local, original, state):
    """Refresh the existing 01–07 overview without re-importing or overwriting any image."""
    result = root/'KET_QUA'
    output, cards = [], []
    for k, r in items.items():
        ev = state.get(k, {})
        rawurl = original.get(k, '')
        image = local.get(k, '')
        if not image and k == t.TORRIDEN and rawurl == '/products/422217969.jpg' and (root/'web/products/422217969.jpg').is_file():
            image = rawurl
        src = ev.get('source', '') if k in local else ('ORIGINAL' if image else '')
        url = ev.get('url') or (rawurl if rawurl.startswith('https://') else '')
        why = '' if image else ev.get('why', '') or (wanted[k]['Reason'] if k in wanted and k not in original else '')
        status = 'LOCAL' if image else ('SKIP' if rawurl == '' and k in original else ('FAILED' if why else ('URL_ONLY' if url else 'PENDING')))
        output.append([r['SKU'], r['Product_ID'], r['Product_Name'], r['Product_URL'], url, image, status, src, why])
        cards.append([r['SKU'], r['Product_ID'], r['Product_Name'], r['Product_URL'],
                      '../web'+image if image else '', status, why])
    output.sort(key=lambda r: t.SAMPLE.index(r[0]) if r[0] in t.SAMPLE else 10)
    cards.sort(key=lambda r: t.SAMPLE.index(r[0]) if r[0] in t.SAMPLE else (10 if r[5] == 'LOCAL' else 11))
    headers = ['SKU','Product_ID','Product_Name','Product_URL','Image_URL','Image_Local','Status','Source','Reason']
    for filename, subset in [('tat_ca',output), ('loi',[r for r in output if r[6]=='FAILED']),
                             ('can_bo_sung',[r for r in output if r[6]!='LOCAL']),
                             ('thu_4_sku',[r for r in output if r[0] in t.SAMPLE])]:
        safe_csv(result/(filename+'.csv'), [headers]+subset)
    template = (root/'mau_bao_cao.html').read_text(encoding='utf-8')
    t.atomic(result / 'XEM_ANH.html', template.replace('/*ROWS*/',html_data(cards)).encode('utf-8'))


def read_map(path):
    if not path.is_file():
        return {}
    obj = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(obj, dict) or not all(isinstance(v, str) for v in obj.values()):
        raise Problem('Cần kiểm tra định dạng tệp ' + path.name)
    return obj


def run(root, mode, net, limit=0):
    items = t.load_rows(root)
    wanted = targets(root, items)
    result = root / 'KET_QUA'
    result.mkdir(exist_ok=True)
    products = root / 'web' / 'products'
    if not (products/'product-images.json').is_file() or not (root/'mau_bao_cao.html').is_file():
        raise Problem('Cần đặt thư mục SUA_ANH bên trong bộ TAI_ANH đã dùng trước đó.')
    cache = products / 'offline'
    cache.mkdir(exist_ok=True)
    index = products / 'local-index.json'
    previous = read_map(index)
    original = read_map(products/'product-images.json')
    other = Path(os.getenv('DSS_ORIGINAL', str(root.parent/'ANH_HASAKI/web/products')))
    previously_configured = read_map(other/'product-images.json')
    protected = set(original) | set(previously_configured)
    manual_dir = root / 'ANH_THEM'
    manual = {f.stem for f in manual_dir.iterdir() if f.suffix.lower()[1:] in t.EXT+('jpeg',)} if manual_dir.is_dir() else set()
    journal = result / 'tien_do.jsonl'
    tracking = result / 'sua_anh.jsonl'
    state = t.read_state(journal)
    details = t.read_state(tracking)
    assigned = collections.defaultdict(set)
    for catalog in (original, previously_configured, {k:ev.get('url','') for k,ev in state.items() if ev.get('status') == 'OK'}):
        for key, value in catalog.items():
            if value and value.startswith('https://') and short_link(value):
                assigned[short_link(value)].add(key)
    local, fresh = {}, set()
    for f in cache.iterdir():
        if not f.is_file() or f.is_symlink() or f.suffix[1:] not in t.EXT:
            continue
        k = f.stem.replace('--','|',1)
        if k in items and f.stat().st_size >= 128:
            address = '/products/offline/' + f.name
            preferred = previous.get(k) or state.get(k, {}).get('file')
            if k not in local or preferred == address:
                local[k] = address
    # Keep originals of the inventory and the progress file from before the first run.
    backup = result / 'TRUOC_SUA_ANH'
    if not backup.exists():
        backup.mkdir()
        for f in (index, journal, result/'loi.csv', result/'tat_ca.csv', result/'can_bo_sung.csv', result/'thu_4_sku.csv', result/'XEM_ANH.html'):
            if f.is_file():
                shutil.copyfile(f, backup/f.name)
    def publish():
        # Preserve earlier mappings even if a file was temporarily inaccessible.
        merged = dict(previous)
        merged.update(local)
        if previous != merged or not index.exists():
            t.atomic(index, t.jdump(merged))
            previous.update(merged)
    def record(k, status, info, source='', url='', reason=''):
        rec = {'key': k, 'status':status, 'source':source, 'url':url,
               'file':local.get(k, ''), 'why':reason, 'time':time.strftime('%Y-%m-%d %H:%M:%S'),
               'version':VERSION, 'info':info}
        line = t.jdump(rec) + b'\n'
        with tracking.open('ab') as f:
            f.write(line)
        details[k] = rec
        if status != 'PAUSE':
            with journal.open('ab') as f:
                f.write(line)
            state[k] = rec
    def include(k):
        if mode == 'review' or k in local or k in protected or items[k]['SKU'] in manual:
            return False
        if mode == 'pilot':
            return items[k]['SKU'] in PILOT
        # A second run continues with untouched rows. Permanent mismatches wait for visual review.
        last = details.get(k, {})
        if last.get('version') != VERSION or last.get('status') != 'FAILED':
            return True
        return last.get('why', '').startswith(('KET_NOI_', 'HTTP_5'))
    todo = [k for k in wanted if include(k)]
    todo.sort(key=lambda k: details.get(k, {}).get('status') == 'FAILED')
    if limit:
        todo = todo[:limit]
    print('Số mã sẽ kiểm tra qua mạng trong lượt này', len(todo), flush=True)
    rc, bad, message = 0, 0, ''
    try:
        for pos, k in enumerate(todo, 1):
            row = items[k]
            info = {'old_reason': wanted[k]['Reason']}
            try:
                data, suffix, link, source = get_photo(net, row, info, assigned)
                filename = k.replace('|', '--') + '.' + suffix
                dest = cache / filename
                if dest.exists() or dest.is_symlink():
                    raise Problem('DA_CO_TEP_CAN_KIEM_TRA')
                t.atomic(dest, data)
                local[k] = '/products/offline/' + filename
                fresh.add(k)
                assigned[link].add(k)
                record(k, 'OK', info, source, link)
                bad = 0
                print(f'[{pos}/{len(todo)}] OK  {row["SKU"]}  {source}')
            except Pause as exc:
                record(k, 'PAUSE', info, reason='TAM_DUNG')
                message = 'Đã tạm dừng theo phản hồi máy chủ. ' + str(exc)
                rc = 2
                break
            except (Problem, ValueError, RecursionError) as exc:
                why = str(exc) if isinstance(exc, Problem) else 'DU_LIEU_TRANG_LOI'
                record(k, 'FAILED', info, reason=why)
                bad += 1
                print(f'[{pos}/{len(todo)}] KIỂM TRA  {row["SKU"]}  {why}')
            if pos % 10 == 0 or mode == 'pilot':
                publish()
            if bad >= 10 and pos < len(todo):
                message = 'Dừng sau 10 mã liên tiếp chưa lấy được ảnh. Kiểm tra doi_chieu_anh.csv trước khi tiếp tục.'
                rc = 2
                break
    except KeyboardInterrupt:
        rc, message = 2, 'Đã dừng theo yêu cầu. Tiến độ đã được giữ lại.'
    finally:
        publish()
        if message:
            print(message)
        save_reports(root, mode, items, wanted, local, protected, manual, state, details, fresh, message)
        update_inventory(root, items, wanted, local, original, state)
    return rc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['pilot', 'fix', 'review'])
    parser.add_argument('--limit', type=int, default=0)
    args = parser.parse_args()
    with t.single_process(ROOT/'.dang_chay'):
        return run(ROOT, args.mode, t.Net(1.5), max(0,args.limit))


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    try:
        sys.exit(main())
    except (Problem, KeyError, TypeError, OSError, ValueError) as exc:
        print('Không thể tiếp tục.', exc)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(2)
