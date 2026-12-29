"""Hasaki DSS V1.2. Standard library only. No login, database or model access."""
import argparse, base64, collections, contextlib, csv, html, http.client, io, json, os, re
import socket, ssl, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request, urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SAMPLE = ('422212934','422222940','249400086','422286335')
TORRIDEN = '422217969|116985'
EXT = ('jpg','png','gif','webp')
UA = 'HasakiDSSImageCollector/1.0 (product image inventory)'
IMAX = 8*1024*1024
PAGE_HOSTS = {'hasaki.vn','www.hasaki.vn'}
IMAGE_HOSTS = PAGE_HOSTS | {'media.hcdn.vn','img.hcdn.vn','cdn.hcdn.vn'}
class Problem(Exception): pass
class Pause(Problem): pass

def krow(row):
    return row['SKU']+'|'+row['Product_ID']

def page_id(url):
    u=urllib.parse.urlsplit(url)
    m=re.fullmatch(r'/san-pham/[^/]*-([0-9]+)\.html/?',u.path)
    if u.scheme=='https' and u.netloc.lower() in PAGE_HOSTS and m:
        return m.group(1)
    return ''

def norm(x):
    v=unicodedata.normalize('NFKD',html.unescape(str(x)).casefold().replace('đ','d'))
    return ' '.join(re.findall('[a-z0-9]+',v))

def good_name(got, expected):
    # Allow an official page title suffix but not a different shade or size.
    got=re.sub(r'\s*(?:[|–-]\s*)?hasaki(?:\.vn)?\s*$','',str(got),flags=re.I)
    return bool(got) and norm(got)==norm(expected)

def img_url(x,base='https://hasaki.vn/'):
    if not isinstance(x,str): return ''
    s=html.unescape(x).strip()
    if not s or any(ord(t)<32 for t in s) or '\\' in s:return ''
    try:u=urllib.parse.urlsplit(urllib.parse.urljoin(base,s))
    except ValueError:return ''
    if u.scheme!='https' or u.netloc.lower() not in IMAGE_HOSTS:return ''
    path=urllib.parse.unquote(u.path).lower()
    if not re.search(r'\.(png|gif|jpe?g|webp)$',path):return ''
    if re.search(r'(?:^|[-_/])(placeholder|no[_-]?(?:selection|image|photo)|favicon|default_image|logo|sprite)(?:[./_-]|$)',path):return ''
    if not path.startswith('/catalog/product/') and not path.startswith('/media/catalog/product/'):return ''
    return urllib.parse.urlunsplit(('https',u.netloc,urllib.parse.quote(u.path,safe="/-_.~%"),u.query,''))

def image_type(data):
    if not (128<=len(data)<=IMAX):raise Problem('KICH_THUOC_ANH')
    if data.startswith(b'\xff\xd8\xff') and b'\xff\xd9' in data[-256:]:return 'jpg'
    if data.startswith(b'\x89PNG\r\n\x1a\n') and data[12:16]==b'IHDR' and b'IEND' in data[-50:]:return 'png'
    if data[:6] in (b'GIF87a',b'GIF89a') and data[-1:]==b';':return 'gif'
    if data[:4]==b'RIFF' and data[8:12]==b'WEBP' and 8+int.from_bytes(data[4:8],'little')<=len(data):return 'webp'
    raise Problem('TEP_KHONG_PHAI_ANH_HOAC_BI_THIEU')

class ProductHTML(HTMLParser):
    def __init__(self):
        super().__init__();self.ld=[];self.meta={};self.links={};self.title='';self.reading='';self.parts=[]
    def handle_starttag(self,tag,attrs):
        a={key:(val or '') for key,val in attrs}
        if tag=='meta':
            key=(a.get('property') or a.get('name') or a.get('itemprop') or '').lower()
            if a.get('content'):self.meta.setdefault(key,a['content'])
        if tag=='link' and a.get('href'):
            self.links.setdefault(a.get('rel','').lower(),a['href'])
        if tag=='title' or (tag=='script' and 'ld+json' in a.get('type','').lower()):
            self.reading=tag;self.parts=[]
    def handle_data(self,text):
        if self.reading:self.parts.append(text)
    def handle_endtag(self,tag):
        if self.reading!=tag:return
        s=''.join(self.parts).strip()
        if tag=='title':self.title=s
        if tag=='script':
            try:self.ld.append(json.loads(s))
            except (ValueError, RecursionError):pass
        self.reading=''
def products(o):
    if isinstance(o,list):
        for v in o:yield from products(v)
    if isinstance(o,dict):
        types=o.get('@type','')
        if not isinstance(types,list):types=[types]
        if any(str(i).split('/')[-1].casefold()=='product' for i in types):yield o
        for name in ('@graph','mainEntity','hasVariant'):
            if name in o:yield from products(o[name])
def image_strings(x):
    if isinstance(x,list):
        for v in x: yield from image_strings(v)
    elif isinstance(x,dict):
        for key in ('url','contentUrl','@id'):
            if key in x:yield from image_strings(x[key])
    elif isinstance(x,str):yield x

def extract(row,text,final_url):
    pid,sku=row['Product_ID'],row['SKU']
    if page_id(final_url)!=pid:raise Problem('KHAC_MA_SAN_PHAM')
    p=ProductHTML()
    try:p.feed(text);p.close()
    except (ValueError,AssertionError,RecursionError):raise Problem('HTML_LOI')
    for u in (p.links.get('canonical'),p.meta.get('og:url')):
        if u and page_id(urllib.parse.urljoin(final_url,u))!=pid:raise Problem('KHAC_MA_CANONICAL')
    meta_sku=p.meta.get('product:retailer_item_id') or p.meta.get('sku')
    if meta_sku and str(meta_sku).strip() not in (sku,pid):raise Problem('KHAC_SKU_META')
    items=list(products(p.ld))
    exact=[x for x in items if str(x.get('sku','')).strip()==sku]
    if not exact and any(str(x.get('sku') or '').strip() for x in items):raise Problem('KHAC_SKU_JSONLD')
    # A public web page may contain several variants. Never use another variant's image.
    match=False
    for x in (exact or items):
        if x.get('url'):
            url=urllib.parse.urljoin(final_url,str(x['url']))
            if page_id(url) and page_id(url)!=pid:continue
        if not exact and not good_name(x.get('name',''),row['Product_Name']):continue
        match=True
        for s in image_strings(x.get('image')):
            u=img_url(s,final_url)
            if u:return u,'JSON_LD_SKU' if exact else 'JSON_LD_NAME'
    if len(items)>1 or (items and not match):raise Problem('CAN_KIEM_TRA_BIEN_THE')
    same=any(good_name(t,row['Product_Name']) for t in (p.title,p.meta.get('og:title','')))
    if not same and not match and meta_sku!=sku:raise Problem('CHUA_XAC_MINH_TEN_VA_SKU')
    for name,v in [('OG',p.meta.get('og:image:secure_url')),('OG',p.meta.get('og:image')),('OG',p.meta.get('og:image:url')),('TWITTER',p.meta.get('twitter:image')),('IMAGE_SRC',p.links.get('image_src'))]:
        u=img_url(v,final_url)
        if u:return u,name
    raise Problem('KHONG_THAY_ANH_CHINH')

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

class Net:
    """Serial, public HTTPS only. Throttles per origin and checks redirects and robots before requests."""
    def __init__(self,delay):
        self.delay=max(1.0,delay);self.last={};self.policies={}
        self.opener=urllib.request.build_opener(NoRedirect())
    def wait(self,host,delay):
        pause=self.last.get(host,0)+max(delay,self.delay)-time.monotonic()
        if pause>0:time.sleep(pause)
        self.last[host]=time.monotonic()
    def raw(self,url,limit,delay=0):
        host=urllib.parse.urlsplit(url).netloc.lower()
        self.wait(host,delay)
        req=urllib.request.Request(url,headers={'User-Agent':UA,'Accept':'text/html,application/xhtml+xml,image/jpeg,image/webp,image/png,image/gif,text/plain','Accept-Encoding':'identity'})
        try:
            with self.opener.open(req,timeout=18) as r:
                if r.status!=200:raise Problem('HTTP_'+str(r.status))
                content=r.read(limit+1)
                if len(content)>limit:raise Problem('QUA_DUNG_LUONG')
                return content,r.headers.get_content_type().lower(),None
        except urllib.error.HTTPError as err:
            with err:
                code=err.code
                if code in (301,302,303,307,308) and err.headers.get('Location'):
                    return b'','',urllib.parse.urljoin(url,err.headers['Location'])
                if code in (401,403,429):
                    wait=err.headers.get('Retry-After','')
                    raise Pause(host+' HTTP_'+str(code)+(' Retry-After '+wait[:50] if wait else ''))
                raise Problem('HTTP_'+str(code))
        except (http.client.HTTPException,urllib.error.URLError,ssl.SSLError,socket.timeout,OSError,ValueError,UnicodeError) as e:
            raise Problem('KET_NOI_'+type(e).__name__) from e
    def policy(self,host):
        if host in self.policies:return self.policies[host]
        rb=urllib.robotparser.RobotFileParser()
        url='https://'+host+'/robots.txt'
        for _ in range(4):
            try:data,mime,redirect=self.raw(url,1024*1024)
            except Pause:raise
            except Problem as e:
                if str(e) in ('HTTP_404','HTTP_410'):data,mime,redirect=b'','text/plain',None
                else:raise Pause('ROBOTS_'+host+' '+str(e))
            if not redirect:break
            u=urllib.parse.urlsplit(redirect)
            if u.scheme!='https' or u.netloc not in (PAGE_HOSTS if host in PAGE_HOSTS else {host}) or u.path!='/robots.txt':raise Pause('ROBOTS_REDIRECT_'+host)
            url=redirect
        else:raise Pause('ROBOTS_VONG_LAP')
        if 'html' in mime or b'<html' in data[:800].lower():raise Pause('ROBOTS_KHONG_DOC_DUOC_'+host)
        rb.parse(data.decode('utf-8-sig','replace').splitlines())
        self.policies[host]=rb
        return rb
    def get(self,url,kind,pid=''):
        for _ in range(5):
            if kind=='page' and (not pid or page_id(url)!=pid):raise Problem('KHAC_MA_SAN_PHAM')
            if kind=='image':
                url=img_url(url)
                if not url:raise Problem('URL_ANH_KHONG_HOP_LE')
            host=urllib.parse.urlsplit(url).netloc.lower();policy=self.policy(host)
            if not policy.can_fetch(UA,url):raise Pause('ROBOTS_TU_CHOI_'+host)
            rate=policy.request_rate(UA);delay=policy.crawl_delay(UA) or 0
            if rate and rate.requests:delay=max(delay,rate.seconds/rate.requests)
            data,mime,redirect=self.raw(url,IMAX if kind=='image' else 5*1024*1024,delay)
            if redirect:url=redirect;continue
            if kind=='page' and mime not in ('text/html','application/xhtml+xml'):raise Problem('KHONG_PHAI_TRANG_SAN_PHAM')
            if kind=='image' and mime not in ('image/jpeg','image/jpg','image/png','image/webp','image/gif','application/octet-stream'):raise Problem('SAI_LOAI_ANH')
            return data,url
        raise Problem('QUA_NHIEU_CHUYEN_HUONG')

def get_photo(net,r,prior):
    error=''
    if prior and img_url(prior):
        try:
            raw,u=net.get(prior,'image')
            return raw,image_type(raw),u,'DIRECT'
        except Pause:raise
        except Problem as e:
            error=str(e)
            if error.startswith('KET_NOI_'):raise
    page,landing=net.get(r['Product_URL'],'page',r['Product_ID'])
    url,source=extract(r,page.decode('utf-8','replace'),landing)
    if url==prior and error:raise Problem(error)
    raw,u=net.get(url,'image')
    return raw,image_type(raw),u,source

def atomic(path,data):
    temp=path.with_name(path.name+'.part')
    temp.write_bytes(data)
    for i in range(5):
        try:temp.replace(path);return
        except PermissionError:
            if i==4:raise
            time.sleep(.2)

def jdump(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode('utf-8')

@contextlib.contextmanager
def single_process(path):
    with open(path,'a+b') as lock:
        if not lock.tell():lock.write(b'0');lock.flush()
        lock.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:raise Problem('Đang có một tiến trình khác. Hãy chờ hoặc đóng tiến trình cũ.')
        yield

def load_rows(root):
    with (root/'Hasaki-DSS-Images.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    seen=set()
    for r in rows:
        if not re.fullmatch('[A-Za-z0-9_-]{1,100}',r['SKU']) or not re.fullmatch('[0-9]+',r['Product_ID']) or r['Product_ID']!=page_id(r['Product_URL']) or r['SKU'] in seen:
            raise Problem('Bảng SKU có dòng trùng hoặc không hợp lệ. Dùng lại bản CSV gốc trong ZIP.')
        seen.add(r['SKU'])
    if not rows:raise Problem('Thiếu danh mục đầu vào.')
    return {krow(i):i for i in rows}

def read_base(root,items,products):
    src=Path(os.getenv('DSS_ORIGINAL',str(root.parent/'ANH_HASAKI/web/products'))) / 'product-images.json'
    out=products/'product-images.json'
    if not src.exists():src=out
    existing=json.loads(src.read_text(encoding='utf-8-sig'))
    if not isinstance(existing,dict):raise Problem('Sai định dạng product-images.json.')
    for k,v in existing.items():
        if k not in items or not isinstance(v,str):raise Problem('Kiểm tra product-images.json. Có mã không thuộc bản V1.2.')
    if src!=out:atomic(out,jdump(existing))
    return existing

def report_csv(path,rows):
    fp=io.StringIO(newline='')
    cw=csv.writer(fp)
    cw.writerow(['SKU','Product_ID','Product_Name','Product_URL','Image_URL','Image_Local','Status','Source','Reason'])
    for row in rows:cw.writerow(row)
    try:atomic(path,fp.getvalue().encode('utf-8-sig'))
    except PermissionError:print('Đóng Excel rồi chạy lại 05 để xuất',path.name)

def read_state(journal):
    state={}
    if journal.is_file():
        with journal.open(encoding='utf-8') as f:
            for s in f:
                try:
                    ev=json.loads(s);state[ev['key']]=ev
                except (ValueError,KeyError,TypeError):continue
    return state

def run(root,mode,net,limit=0):
    result=root/'KET_QUA';result.mkdir(exist_ok=True)
    manual=root/'ANH_THEM';manual.mkdir(exist_ok=True)
    products_dir=root/'web'/'products';cache=products_dir/'offline';cache.mkdir(exist_ok=True,parents=True)
    items=load_rows(root)
    original=read_base(root,items,products_dir)
    journal=result/'tien_do.jsonl';state=read_state(journal)
    local={};known={};index=products_dir/'local-index.json'
    old=json.loads(index.read_text(encoding='utf-8-sig')) if index.exists() else {}
    for file in cache.iterdir():
        if file.is_file() and not file.is_symlink() and file.suffix[1:] in EXT:
            k=file.stem.replace('--','|',1)
            if k in items and file.stat().st_size>=128:
                address='/products/offline/'+file.name
                preferred=state.get(k,{}).get('file') or old.get(k)
                if k not in local or preferred==address:local[k]=address
    def event(k,status,src='',url='',reason=''):
        rec={'key':k,'status':status,'source':src,'url':url,'file':local.get(k,''),'why':reason,'time':time.strftime('%Y-%m-%d %H:%M:%S')}
        with journal.open('ab') as f:f.write(jdump(rec)+b'\n')
        state[k]=rec
    def commit(k,data,suffix,link,src):
        filename=k.replace('|','--')+'.'+suffix
        atomic(cache/filename,data)
        local[k]='/products/offline/'+filename
        event(k,'OK',src,link)
    def publish():
        atomic(index,jdump(local))
    def final():
        publish()
        output=[];htmlrows=[]
        for k,r in items.items():
            ev=state.get(k,{});rawurl=original.get(k,'')
            image=local.get(k) or known.get(k,'')
            src=ev.get('source','') if k in local else ('ORIGINAL' if image else '')
            url=ev.get('url') or (rawurl if rawurl.startswith('https://') else '')
            why=ev.get('why','')
            status='LOCAL' if image else ('SKIP' if rawurl=='' and k in original else ('FAILED' if why else ('URL_ONLY' if url else 'PENDING')))
            output.append([r['SKU'],r['Product_ID'],r['Product_Name'],r['Product_URL'],url,image,status,src,why])
            loc=('../web'+image) if image.startswith('/products/') else ''
            htmlrows.append([r['SKU'],r['Product_ID'],r['Product_Name'],r['Product_URL'],loc,status,why])
        output.sort(key=lambda r: SAMPLE.index(r[0]) if r[0] in SAMPLE else 10)
        htmlrows.sort(key=lambda r:SAMPLE.index(r[0]) if r[0] in SAMPLE else (10 if r[5]=='LOCAL' else 11))
        report_csv(result/'tat_ca.csv',output)
        report_csv(result/'can_bo_sung.csv',[r for r in output if r[6]!='LOCAL'])
        report_csv(result/'loi.csv',[r for r in output if r[6]=='FAILED'])
        report_csv(result/'thu_4_sku.csv',[r for r in output if r[0] in SAMPLE])
        viewer=(root/'mau_bao_cao.html').read_text(encoding='utf-8')
        payload=jdump(htmlrows).decode().replace('<','\\u003c').replace('>','\\u003e')
        atomic(result/'XEM_ANH.html',viewer.replace('/*ROWS*/',payload).encode('utf-8'))
        count=collections.Counter(r[6] for r in output)
        print('\nĐã có ảnh trên máy: %d/%d | Chưa có ảnh trên máy: %d | Gặp lỗi: %d' % (count['LOCAL'],len(items),len(items)-count['LOCAL'],count['FAILED']))
        print('Mở KET_QUA/XEM_ANH.html để đối chiếu. Làm mới trang DSS bằng Ctrl + F5.')
    for k,v in original.items():
        if v.startswith('data:image/'):
            # A manual selection in the old tool takes precedence over website images.
            try:
                b=base64.b64decode(v.split(',',1)[1],validate=True)
                ext=image_type(b)
                if k not in local or state.get(k,{}).get('source')!='MANUAL':
                    commit(k,b,ext,'','OLD_MANUAL')
            except (ValueError,IndexError,Problem):print('Ảnh thủ công không hợp lệ',k)
        elif k==TORRIDEN and v=='/products/422217969.jpg' and (products_dir/'422217969.jpg').is_file():known[k]=v
    additions=collections.defaultdict(list)
    bysku={r['SKU']:k for k,r in items.items()}
    for f in manual.iterdir():
        if f.is_file() and not f.is_symlink() and f.suffix.lower().lstrip('.') in EXT+('jpeg',):
            if f.stem not in bysku:print('Tên tệp không khớp SKU, bỏ qua',f.name);continue
            additions[bysku[f.stem]].append(f)
    for k,files in additions.items():
        if len(files)!=1:
            print('Có hơn một ảnh cho SKU, bỏ qua',k);continue
        try:
            if files[0].stat().st_size>IMAX:raise Problem('TEP_TREN_8_MB')
            b=files[0].read_bytes()
            commit(k,b,image_type(b),'','MANUAL')
            print('Đã gắn tệp thủ công',files[0].name)
        except Problem as e:
            print('Tệp lỗi',k,e)
            if k not in local and k not in known:event(k,'FAILED',reason=str(e))
    publish()
    def include(k):
        if mode=='manual' or k in known or k in local or (k in original and not original[k]):return False
        if mode=='sample':return items[k]['SKU'] in SAMPLE
        if mode=='retry':return state.get(k,{}).get('status')=='FAILED'
        if mode=='links':return bool(img_url(original.get(k,'')))
        return state.get(k,{}).get('status')!='FAILED'
    todo=[k for k in items if include(k)]
    todo.sort(key=lambda k:(not bool(original.get(k)),items[k]['SKU'] not in SAMPLE))
    if limit:todo=todo[:limit]
    print('Số SKU cần thử trong lượt này:',len(todo))
    bad=0;ok=0;rc=0
    try:
        for i,k in enumerate(todo,1):
            r=items[k];before=original.get(k,'')
            try:
                raw,suffix,u,src=get_photo(net,r,before)
                commit(k,raw,suffix,u,src)
                bad=0;ok+=1
                print(f'[{i}/{len(todo)}] OK   {r["SKU"]}  {src}')
            except Pause as e:
                # Leave the current item pending for the same command on the next run.
                print(f'TẠM DỪNG tại {r["SKU"]}. Lý do: {e}')
                atomic(result/'tam_dung.txt',(k+' '+str(e)).encode('utf-8-sig'))
                rc=2;break
            except (Problem,ValueError,RecursionError) as e:
                reason=str(e) if isinstance(e,Problem) else 'DU_LIEU_TRANG_LOI'
                bad+=1;event(k,'FAILED',reason=reason)
                print(f'[{i}/{len(todo)}] LỖI  {r["SKU"]}  {reason}')
            if i%10==0 or mode=='sample':publish()
            if bad>=10:
                print('TẠM DỪNG vì 10 lỗi liên tiếp. Kiểm tra KET_QUA/loi.csv trước khi tiếp tục.')
                rc=2;break
    except KeyboardInterrupt:
        print('Đã nhận lệnh dừng. Có thể chạy tiếp sau.');rc=2
    finally:
        print('Số ảnh mới tải trong lượt này:',ok)
        final()
        if mode=='sample':
            for sku in SAMPLE:
                k=bysku.get(sku)
                if k:print(sku,'CÓ ẢNH' if k in local or k in known else state.get(k,{}).get('why') or 'CHƯA TẢI')
    return rc

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['sample','all','retry','manual','links'])
    ap.add_argument('--limit',type=int,default=0)
    ap.add_argument('--delay',type=float,default=1.5)
    a=ap.parse_args()
    with single_process(ROOT/'.dang_chay'):
        return run(ROOT,a.mode,Net(a.delay),a.limit)

if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8',errors='replace',line_buffering=True)
    try:sys.exit(main())
    except (Problem,KeyError,TypeError,OSError,ValueError) as exc:
        print('Không thể tiếp tục.',exc);sys.exit(1)
    except KeyboardInterrupt:sys.exit(2)
