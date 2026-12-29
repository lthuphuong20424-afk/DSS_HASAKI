import { useEffect, useState } from 'react';
import { Package } from 'lucide-react';

type Item = { sku?: string | null; product_id: string; product_name: string; brand_name?: string | null };
type Assets = Record<string, string>;
type Pictures = { local: Assets; original: Assets };

function validSrc(src: unknown, key: string): src is string {
  if (typeof src !== 'string') return false;
  if (src === '/products/422217969.jpg') return key === '422217969|116985';
  if (/^data:image\/(?:jpeg|png|gif|webp);base64,[a-zA-Z0-9+/]+=*$/i.test(src)) return true;
  try {
    const url = new URL(src);
    return url.protocol === 'https:' && !url.username && !url.password && !url.port &&
      /(^|\.)(hcdn\.vn|hasaki\.vn)$/i.test(url.hostname) &&
      /\.(gif|webp|png|jpe?g)$/i.test(url.pathname);
  } catch {
    return false;
  }
}

const bundled: Pictures = { original: { '422217969|116985': '/products/422217969.jpg' }, local: {} };
let cache: Promise<Pictures> | undefined;
async function getMap(file: string, local: boolean): Promise<Assets> {
  const clean: Assets = local ? {} : { ...bundled.original };
  try {
    const r = await fetch('/products/' + file, { cache: 'no-store' });
    if (!r.ok) return clean;
    for (const [key, src] of Object.entries(await r.json())) {
      if (!/^[A-Za-z0-9_-]{1,100}\|\d+$/.test(key)) continue;
      if (local) {
        const prefix = '/products/offline/' + key.replace('|', '--') + '.';
        if (typeof src === 'string' && src.startsWith(prefix) && /^(jpg|png|webp|gif)$/.test(src.slice(prefix.length))) clean[key] = src;
      } else if (src === '') delete clean[key];
      else if (validSrc(src, key)) clean[key] = src;
    }
  } catch { /* A missing secondary map must not hide the built-in picture. */ }
  return clean;
}
function load() {
  cache ??= Promise.all([getMap('local-index.json', true), getMap('product-images.json', false)])
    .then(([local, original]) => ({local, original}));
  return cache;
}
function Photo({ item, kind }: { item: Item; kind: 'thumb' | 'detail' | 'promo' | 'promoSmall' }) {
  const key = (item.sku ?? '').trim() + '|' + String(item.product_id).trim();
  const [images, setImages] = useState<Pictures>(bundled);
  const [failed, setFailed] = useState<string[]>([]);
  useEffect(() => {
    let alive = true;
    void load().then(index => { if (alive) setImages(index); });
    return () => { alive = false; };
  }, []);
  const src = [images.local[key], images.original[key]].find(s => s && !failed.includes(s));
  const isPromo = kind === 'promo' || kind === 'promoSmall';
  const hint = failed.length ? 'Không tải được ảnh' : 'Chưa có ảnh cho mã này';
  const classes = isPromo ? 'product-art' + (kind === 'promoSmall' ? ' thumb' : '') : 'sku-photo ' + kind;
  return (
    <div className={classes + (src ? ' has-photo' : '')} data-image-key={key}>
      {src ? (
        <img loading="lazy" decoding="async" referrerPolicy="no-referrer" src={src}
          title={src.startsWith('https:') ? 'Ảnh trực tuyến' : 'Ảnh trên máy'}
          alt={item.product_name} onError={() => setFailed(old => [...old, src])} />
      ) : (
        <div className="sku-photo-fallback" title={hint} role="img" aria-label={hint}>
          <Package size={kind === 'promo' ? 36 : 19} strokeWidth={1.5} />
          {kind === 'promo' && <b>{item.brand_name || hint}</b>}
        </div>
      )}
    </div>
  );
}
export function ProductImage({ item, kind = 'thumb' }: { item: Item; kind?: 'thumb' | 'detail' | 'promo' | 'promoSmall' }) {
  return <Photo key={String(item.sku) + '|' + item.product_id} item={item} kind={kind} />;
}
