"""Run with python -B kiem_thu.py. Uses temporary directories, no network or database."""
import csv, json, sys, shutil, unittest, tempfile, urllib.parse
from pathlib import Path
import tai_anh as t
ALL=t.load_rows(t.ROOT)
DEMO=next(r for r in ALL.values() if r['SKU']==t.SAMPLE[0])
URL=DEMO['Product_URL']
A='https://media.hcdn.vn/catalog/product/a/b/photo.jpg'
SAMPLE_BYTES=(t.ROOT/'web/products/422217969.jpg').read_bytes()

class Parser(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(ALL),6953)
        self.assertEqual(len([r for r in ALL.values() if t.img_url(r['Image_URL'])]),528)
        self.assertTrue(all(t.page_id(x['Product_URL'])==x['Product_ID'] for x in ALL.values()))
        self.assertEqual(len([x for x in ALL.values() if not x['SKU'].isdecimal()]),2)
    def test_main(self):
        text=f'<title>{DEMO["Product_Name"]} | Hasaki.vn</title><meta content="{A}" property="og:image">'
        self.assertEqual(t.extract(DEMO,text,URL),(A,'OG'))
    def test_structured(self):
        a={'@graph':[{'@type':'Product','sku':DEMO['SKU'],'image':[{'contentUrl':A}]}]}
        text=f'<script type="application/ld+json">{json.dumps(a)}</script>'
        self.assertEqual(t.extract(DEMO,text,URL),(A,'JSON_LD_SKU'))
    def test_skip_different_variant(self):
        text=f'<title>{DEMO["Product_Name"]}</title><meta property="og:image" content="{A}"><script type="application/ld+json">{{"@type":"Product","sku":"55555555","image":"{A}"}}</script>'
        with self.assertRaisesRegex(t.Problem,'KHAC_SKU'):t.extract(DEMO,text,URL)
    def test_reject_pages(self):
        for text,link in [('<img src="'+A+'">',URL),('<title>ABC</title><meta content="'+A+'" property="og:image">',URL),('',URL.replace('108736','108737')),('<link rel="canonical" href="/san-pham/other-777.html">',URL)]:
            with self.assertRaises(t.Problem):t.extract(DEMO,text,link)
    def test_file_types(self):
        self.assertEqual(t.image_type(SAMPLE_BYTES),'jpg')
        for data in (b'',b'<html>'+b'x'*1024,SAMPLE_BYTES[:500]):
            with self.assertRaises(t.Problem):t.image_type(data)
        for u in ['https://media.hcdn.vn/catalog/productno_selection','https://media.hcdn.vn/catalog/product','http://media.hcdn.vn/catalog/product/a.jpg','https://example.org/catalog/product/a.jpg','https://media.hcdn.vn/catalog/product/placeholder.jpg']:
            self.assertFalse(t.img_url(u))
    def test_robots(self):
        n=t.Net(1)
        n.raw=lambda *args:(b'User-agent: *\nDisallow: /san-pham/','text/plain',None)
        with self.assertRaises(t.Pause):n.get(URL,'page','108736')
    def test_redirect_recheck(self):
        n=t.Net(1)
        n.raw=lambda u,*_: (b'','text/plain',None) if u.endswith('robots.txt') else (b'','',URL.replace('108736','9999'))
        with self.assertRaisesRegex(t.Problem,'KHAC_MA'):n.get(URL,'page','108736')
    def test_page_to_image(self):
        class Net:
            def get(self,u,kind,*args):
                if kind=='image':return SAMPLE_BYTES,u
                return ('<title>'+DEMO['Product_Name']+'</title><meta property="og:image" content="'+A+'">').encode(),u
        self.assertEqual(t.get_photo(Net(),DEMO,'')[1:],('jpg',A,'OG'))

class FakeNet:
    def __init__(self,err='',stop=False):
        self.pages={r['Product_URL']:r for r in ALL.values()};self.err=err;self.stop=stop;self.calls=[]
    def get(self,url,kind,pid=''):
        self.calls.append(url)
        if self.stop:raise t.Pause('HTTP_429')
        if kind=='image':return SAMPLE_BYTES,url
        row=self.pages[url]
        if row['SKU']==self.err:raise t.Problem('HTTP_404')
        return (f'<title>{row["Product_Name"]} | Hasaki.vn</title><meta property="og:image" content="{A}">').encode(),url

class Process(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=Path(self.temp.name)/'TAI_ANH'
        self.products=self.base/'web/products';self.products.mkdir(parents=True)
        self.out=self.base/'KET_QUA'
        for f in ('Hasaki-DSS-Images.csv','mau_bao_cao.html'):
            shutil.copy(t.ROOT/f,self.base)
        for f in ('422217969.jpg','product-images.json'): shutil.copy(t.ROOT/'source/public/products'/f,self.products)
    def tearDown(self):self.temp.cleanup()
    def rows(self,name):
        with open(self.out/name,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
    def test_errors_resume(self):
        t.run(self.base,'sample',FakeNet(err='422212934'))
        self.assertEqual(len(self.rows('loi.csv')),1)
        self.assertEqual(len(self.rows('thu_4_sku.csv')),4)
        self.assertEqual(len(self.rows('tat_ca.csv')),6953)
        net=FakeNet();t.run(self.base,'retry',net)
        self.assertEqual(len(net.calls),2)
        self.assertEqual(len(self.rows('loi.csv')),0)
        self.assertEqual(len(self.rows('can_bo_sung.csv')),6948)
        net=FakeNet();t.run(self.base,'sample',net);self.assertFalse(net.calls)
        self.assertEqual(len(json.loads((self.products/'local-index.json').read_text())),4)
        self.assertTrue(all(x['Status']=='LOCAL' for x in self.rows('thu_4_sku.csv')))
        self.assertNotIn('/*ROWS*/',(self.out/'XEM_ANH.html').read_text(encoding='utf-8'))
    def test_pause(self):
        self.assertEqual(t.run(self.base,'all',FakeNet(stop=True),2),2)
        self.assertEqual(len(self.rows('loi.csv')),0)
        net=FakeNet();t.run(self.base,'all',net,1);self.assertEqual(len(net.calls),1)
    def test_manual(self):
        f=self.base/'ANH_THEM';f.mkdir();(f/'422212934.jpg').write_bytes(SAMPLE_BYTES)
        (f/'not-in-data.jpg').write_bytes(SAMPLE_BYTES);(f/'422286335.png').write_bytes(b'fake')
        net=FakeNet();t.run(self.base,'manual',net)
        self.assertFalse(net.calls);self.assertEqual(len(self.rows('loi.csv')),1)
        self.assertEqual(self.rows('thu_4_sku.csv')[0]['Status'],'LOCAL')
        self.assertEqual(len(json.loads((self.products/'local-index.json').read_text())),1)
    def test_deleted_file(self):
        t.run(self.base,'sample',FakeNet())
        (self.products/'offline/422212934--108736.jpg').unlink()
        net=FakeNet();t.run(self.base,'sample',net);self.assertEqual(len(net.calls),2)
if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    unittest.main(verbosity=2)
