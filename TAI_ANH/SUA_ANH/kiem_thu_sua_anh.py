"""Kiểm tra ngoại tuyến, không sử dụng ảnh hoặc tiến độ của người dùng trong thư mục kết quả."""
import contextlib
import csv
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sua_anh as s
t = s.t
ALL = t.load_rows(s.ROOT)
ERR = s.targets(s.ROOT, ALL)
KEYS = list(ERR)
R = ALL[KEYS[0]]
SKU, PID, URL, NAME = R['SKU'], R['Product_ID'], R['Product_URL'], R['Product_Name']
IMG = 'https://media.hcdn.vn/catalog/product/a/b/son.jpg'
IMG2 = 'https://media.hcdn.vn/catalog/product/a/b/son-khac.jpg'
PIC = (s.ROOT/'web/products/422217969.jpg').read_bytes()
TITLE = f'<title>{NAME} | Hasaki.vn</title>'
FAMILY = '<link rel="canonical" href="/san-pham/dong-son-9898.html">'
OG = f'<meta property="og:image" content="{IMG}">'
SKU_TAG = f'<meta itemprop="sku" content="{SKU}">'
BASE = {'@type':'Product', 'sku':SKU,'name':NAME, 'image':IMG}


def ld(x):
    return '<script type="application/ld+json">'+json.dumps(x)+'</script>'


def csvrows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


class Parser(unittest.TestCase):
    def test_catalogue(self):
        self.assertEqual(len(ERR), 1508)
        self.assertEqual(len(set(x['SKU'] for x in ERR.values())), 1508)
        self.assertEqual(sum(x['Reason']=='KHAC_MA_CANONICAL' for x in ERR.values()), 1501)
        self.assertTrue(all(x['Variant_Label'] for x in ERR.values() if x['Reason']=='KHAC_MA_CANONICAL'))

    def test_parent_with_exact_sku(self):
        content = TITLE + FAMILY + ld(BASE)
        with self.assertRaisesRegex(t.Problem,'KHAC_MA_CANONICAL'):
            t.extract(R,content,URL)
        self.assertEqual(s.extract(R,content,URL),(IMG,'JSON_LD_SKU'))

    def test_multiple_variants(self):
        group = {'@type':'ProductGroup','hasVariant':[dict(BASE,sku='422212933',image=IMG2),BASE]}
        self.assertEqual(s.extract(R,FAMILY+ld(group),URL)[0],IMG)

    def test_og_and_identity(self):
        self.assertEqual(s.extract(R,TITLE+FAMILY+SKU_TAG+OG+f'<meta property="og:url" content="{URL}">',URL)[0],IMG)

    def test_photo_filename_exact(self):
        photo = OG.replace('son.jpg', 'thumb-'+SKU+'-2020.jpg')
        self.assertEqual(s.extract(R,TITLE+FAMILY+photo,URL)[1],'OG_SKU_FILE')

    def test_no_title_only_override(self):
        i = {}
        with self.assertRaisesRegex(t.Problem,'CHO_DOI_CHIEU_SKU'):
            s.extract(R,TITLE+FAMILY+OG,URL,i)
        self.assertEqual(i['suggestion'],IMG)
        self.assertEqual(i['canonical'],'9898')

    def test_other_sku(self):
        for html in (ld(dict(BASE,sku='123456789')), SKU_TAG.replace(SKU,'123456789') + ld(BASE)):
            with self.assertRaisesRegex(t.Problem,'KHAC_SKU'):
                s.extract(R,TITLE+FAMILY+html+OG,URL)

    def test_other_id_redirect(self):
        with self.assertRaisesRegex(t.Problem,'KHAC_MA_SAN_PHAM'):
            s.extract(R,TITLE+ld(BASE),URL.replace(PID,'123'))

    def test_unusable_hints(self):
        with self.assertRaises(t.Problem):
            s.extract(R,'<link rel="canonical" href="https://example.org/">'+ld(BASE),URL)
        with self.assertRaises(t.Problem):
            s.extract(R,TITLE+FAMILY+OG.replace('https://media.hcdn.vn','http://example.org'),URL)
        self.assertEqual(s.extract(R,'<link rel="canonical" href="/san-pham">'+ld(BASE),URL)[0],IMG)

    def test_shared_or_conflicting_images(self):
        for obj in ([BASE,dict(BASE,sku='422212933')], [BASE,dict(BASE,image=IMG2)],
                    dict(BASE,image=IMG.replace('son.jpg','422212933-shop.jpg')),
                    dict(BASE, url='/san-pham/other-99999.html'),dict(BASE,name='Khác màu 6g')):
            with self.assertRaises(t.Problem):
                s.extract(R,TITLE+FAMILY+OG+ld(obj),URL)

    def test_meta_format(self):
        self.assertEqual(s.meta_id(URL.replace('https:', 'http:').replace('.html', '/?q=1'),URL), PID)
        self.assertEqual(s.short_link(IMG+'?s=123#secret'),IMG)

    def test_reject_untrusted_photo(self):
        with self.assertRaises(t.Problem):
            s.extract(R,TITLE+FAMILY+ld(dict(BASE, image='https://example.com/catalog/product/son.jpg')),URL)
        with self.assertRaises(t.Problem):
            t.image_type(b'<html>'+b' ' * 1024)


class Fake:
    def __init__(self, err=None):
        self.err = err or {}
        self.pages = []
        self.images = []
        self.by_url={ALL[k]['Product_URL']:k for k in ERR}

    def get(self,url,kind,pid=''):
        if kind == 'image':
            self.images.append(url)
            return PIC, url
        k = self.by_url[url]
        r = ALL[k]
        assert pid == r['Product_ID']
        self.pages.append(k)
        code = self.err.get(k)
        if code=='pause':
            raise t.Pause('HTTP_429')
        if code=='network':
            raise t.Problem('KET_NOI_URLError')
        title = '<title>'+r['Product_Name']+' | Hasaki.vn</title>'
        data = dict(BASE,sku=r['SKU'],name=r['Product_Name'],image=IMG.replace('son.jpg',r['SKU']+'.jpg'))
        if code=='wrong':
            data['sku']='999999999'
        html = title+FAMILY+OG+('' if code == 'review' else ld(data))
        return html.encode('utf-8'), url


def make_root(base):
    root = base/'TAI_ANH'
    (root/'SUA_ANH').mkdir(parents=True)
    for file in ('ma_loi.csv','mau.html'):
        shutil.copy(s.HERE/file,root/'SUA_ANH')
    for file in ('mau_bao_cao.html','Hasaki-DSS-Images.csv'):
        shutil.copy(s.ROOT/file,root)
    p = root/'web/products'
    p.mkdir(parents=True)
    for file in ('422217969.jpg','product-images.json'):
        shutil.copy(s.ROOT/'source/public/products'/file,p)
    (p/'offline').mkdir()
    (root/'KET_QUA').mkdir()
    (root/'ANH_THEM').mkdir()
    with (root/'KET_QUA/tien_do.jsonl').open('wb') as f:
        for k,r in ERR.items():
            f.write(t.jdump({'key':k, 'status':'FAILED', 'why':r['Reason']})+b'\n')
    return root


class Process(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_root(Path(self.tmp.name))
        self.result = self.root/'KET_QUA'
        self.products = self.root/'web/products'
        self.cache = self.products/'offline'
        self.env = patch.dict(os.environ, {'DSS_ORIGINAL':str(self.root/'missing')})
        self.env.start()
        self.addCleanup(self.env.stop)

    def work(self,mode,net,limit=0):
        with contextlib.redirect_stdout(io.StringIO()):
            return s.run(self.root,mode,net,limit)

    def test_pilot_then_resume(self):
        old=(self.result/'tien_do.jsonl').read_bytes()
        net=Fake({KEYS[1]:'review',KEYS[2]:'wrong'})
        self.assertEqual(self.work('pilot',net),0)
        self.assertEqual(net.pages,KEYS[:5])
        self.assertEqual(len(net.images),3)
        self.assertEqual(len(csvrows(self.result/'doi_chieu_anh.csv')),5)
        self.assertEqual(len(csvrows(self.result/'loi.csv')),1505)
        self.assertEqual(len(csvrows(self.result/'tat_ca.csv')),6953)
        self.assertEqual((self.result/'TRUOC_SUA_ANH/tien_do.jsonl').read_bytes(),old)
        self.assertTrue((self.result/'tien_do.jsonl').read_bytes().startswith(old))
        self.assertNotIn('/*DATA*/',(self.result/'XEM_SUA_ANH.html').read_text(encoding='utf-8'))
        net=Fake()
        self.work('fix',net,2)
        self.assertEqual(net.pages,KEYS[5:7])
        self.assertEqual(len(csvrows(self.result/'doi_chieu_anh.csv')),1508)

    def test_pause_and_restart(self):
        self.assertEqual(self.work('pilot',Fake({KEYS[0]:'pause'})),2)
        self.assertFalse(list(self.cache.iterdir()))
        net=Fake()
        self.assertEqual(self.work('pilot',net),0)
        self.assertEqual(net.pages,KEYS[:5])
        net=Fake()
        self.work('pilot',net)
        self.assertFalse(net.pages)

    def test_cross_sku_url_already_assigned(self):
        already = IMG.replace('son.jpg',SKU+'.jpg')
        (self.products/'product-images.json').write_bytes(t.jdump({KEYS[3]:already}))
        net=Fake()
        self.work('pilot',net,1)
        self.assertFalse(net.images)
        diag = csvrows(self.result/'doi_chieu_anh.csv')
        self.assertEqual(diag[0]['Reason_After'], 'ANH_TRUNG_HOAC_KHAC_BIEN_THE')

    def test_do_not_overwrite(self):
        saved = self.cache/(KEYS[0].replace('|','--')+'.jpg')
        saved.write_bytes(PIC+b'keep')
        (self.root/'ANH_THEM'/(s.PILOT[1]+'.jpg')).write_bytes(PIC)
        (self.products/'product-images.json').write_bytes(t.jdump({KEYS[2]:'',KEYS[3]:IMG}))
        index = self.products/'local-index.json'
        index.write_bytes(t.jdump({'123456789|1':'/products/offline/123456789--1.png'}))
        net=Fake()
        self.work('pilot',net)
        self.assertEqual(net.pages,[KEYS[4]])
        self.assertEqual(saved.read_bytes(),PIC+b'keep')
        self.assertIn('123456789|1',s.read_map(index))
        self.assertEqual(len(s.read_map(index)),3)

    def test_stop_after_ten(self):
        net=Fake({k:'wrong' for k in KEYS[:10]})
        self.assertEqual(self.work('fix',net,20),2)
        self.assertEqual(net.pages,KEYS[:10])
        self.assertFalse(net.images)
        net=Fake()
        self.work('fix',net,1)
        self.assertEqual(net.pages,[KEYS[10]])

    def test_offline_and_missing_log(self):
        (self.result/'tien_do.jsonl').unlink()
        net=Fake()
        self.work('review',net)
        self.assertFalse(net.pages or net.images)
        self.work('pilot',net)
        self.assertEqual(net.pages,KEYS[:5])

    def test_all_1508(self):
        net=Fake()
        self.assertEqual(self.work('fix',net),0)
        self.assertEqual(net.pages,KEYS)
        self.assertEqual(len(s.read_map(self.products/'local-index.json')),1508)
        self.assertEqual(len(csvrows(self.result/'loi.csv')),0)
        net=Fake()
        self.work('fix',net)
        self.assertFalse(net.images or net.pages)


if __name__=='__main__':
    unittest.main(verbosity=2)
