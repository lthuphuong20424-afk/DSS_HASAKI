import { ProductImage } from './ProductImage';
import { useEffect, useState } from 'react';
import { Search, Layers, AlertTriangle, X, ExternalLink } from 'lucide-react';
import { Ex01Footer, OptionGroups, ScoreBadge, fmtFlag, fmtScore100, fmtVnd, scoreTooltip } from './ui';
import type { OptionsPayload } from './ui';

import { API } from '../api';
import { categories as CAT_LABELS, sources, segmentName } from './business';
const STAT_VI: Record<string, string> = {
  HIGH: 'Cao',
  MEDIUM: 'Trung bình',
  LOW: 'Thấp',
  UNSCORED: 'Chưa chấm',
};

type ProductRow = {
  product_id: string;
  sku: string;
  product_name: string;
  brand_name: string | null;
  category_code: string;
  stock_status: string;
  sale_price_num: number | null;
  market_price_num: number | null;
  discount_percent: number | null;
  monthly_sold_num: number | null;
  is_best_seller_q80: boolean | null;
  cluster_t1: number | null;
  cluster_t2: string | null;
  similarity_score_oof: number | null;
  similarity_score_100: number | null;
  similarity_level: string | null;
  score_source: string | null;
};

type ProductDetail = OptionsPayload & {
  product_id: string;
  sku: string;
  product_name: string;
  brand_name: string | null;
  category_code: string;
  category_name: string;
  q80_threshold: number | null;
  product_url: string | null;
  run_id: string;
  model_version: string | null;
  small_sample_warning: boolean;
  disclaimer: string;
  snapshot: Record<string, any> | null;
  prediction: {
    eval_source: string;
    score_source: string;
    similarity_score_oof: number;
    similarity_score_100: number;
    similarity_level: string;
    model_version: string;
  } | null;
};

export default function CatalogAndClustersPanel({
  token,
  mode,
  onPromo,
}: {
  onPromo?: (id: string) => void;
  token: string;
  mode: 'catalog' | 'clusters';
}) {
  const headers = { Authorization: `Bearer ${token}` };
  const [items, setItems] = useState<ProductRow[]>([]);
  const [q, setQ] = useState('');
  const [cat, setCat] = useState('');
  const [stock, setStock] = useState('');
  const [level, setLevel] = useState('');
  const [cluster, setCluster] = useState('');
  const [bestSeller, setBestSeller] = useState('');
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [listError, setListError] = useState('');
  const [detail, setDetail] = useState<ProductDetail | null>(null);
  const [clusterData, setClusterData] = useState<any>(null);
  const LIMIT = 30;

  useEffect(() => {
    if (mode !== 'catalog') return;
    const p = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
    if (q.trim()) p.set('q', q.trim());
    if (cat) p.set('category_code', cat);
    if (stock) p.set('stock_status', stock);
    if (level) p.set('similarity_level', level);
    if (cluster !== '') p.set('cluster_t1', cluster);
    if (bestSeller !== '') p.set('is_best_seller', bestSeller);
    // Async fetch từ API; setState chỉ chạy sau khi request hoàn tất.
    // oxlint-disable-next-line react/set-state-in-effect
    setLoading(true);
    const ctrl = new AbortController();
    fetch(`${API}/api/v1/products?${p.toString()}`, {
      signal: ctrl.signal,
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async (r) => {
        const d = await r.json();
        if (!r.ok) throw new Error(d.detail || 'Không tải được danh sách SKU.');
        return d;
      })
      .then((d) => {
        if (ctrl.signal.aborted) return;
        setItems(Array.isArray(d) ? d : []);
        setListError('');
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setListError('Chưa tải được danh mục.');
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, [mode, q, cat, stock, level, cluster, bestSeller, offset, token]);

  useEffect(() => {
    if (mode !== 'clusters') return;
    fetch(`${API}/api/v1/clusters/detail`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => r.json())
      .then((d) => d && !d.detail && setClusterData(d));
  }, [mode, token]);

  const openDetail = async (pid: string) => {
    const r = await fetch(`${API}/api/v1/products/${pid}`, { headers });
    if (r.ok) setDetail(await r.json());
  };

  const renderDetailOption = () => {
    if (!detail) return null;
    const s = detail.snapshot;
    const p = detail.prediction;
    return (
      <div className="fixed inset-0 bg-black/30 flex justify-end z-50">
        <div className="w-full max-w-2xl bg-white h-full shadow-xl flex flex-col">
          <div className="p-5 border-b flex justify-between gap-3">
            <ProductImage item={detail} kind="detail" />
              <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-[#306E51]">Hồ sơ sản phẩm</div>
              <h2 className="font-bold mt-0.5 text-[#1F2937]">{detail.product_name}</h2>
              <p className="text-xs text-[#64748B] mt-1">
                Mã: {detail.product_id} • SKU: {detail.sku} • {CAT_LABELS[detail.category_code]}
                {detail.brand_name ? ` • ${detail.brand_name}` : ''}
              </p>
            </div>
            <button
              aria-label="Đóng hồ sơ"
              onClick={() => setDetail(null)}
              className="cursor-pointer p-1 h-fit rounded hover:bg-slate-100"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
          <div className="p-5 overflow-auto flex-1 space-y-4 text-xs">
            {onPromo && (
              <div>
                <button className="action" onClick={() => onPromo(detail.sku || detail.product_id)}>
                  Đối chiếu khuyến mãi
                </button>
              </div>
            )}
            {detail.product_url && (
              <a
                href={detail.product_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-[#306E51] hover:underline"
              >
                Hasaki.vn <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}
            <div className="flex flex-wrap items-center gap-2">
              {p ? (
                <>
                  <span title={scoreTooltip(p.similarity_score_oof)} className="cursor-help">
                    <ScoreBadge score={p.similarity_score_oof} level={p.similarity_level} size="md" />
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                    Nguồn điểm: <b>{sources[p.score_source || p.eval_source] || 'Chưa có'}</b>
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                    Mô hình: <b>{p.model_version}</b>
                  </span>
                  <span className="text-[11px] text-[#64748B]">
                    ({STAT_VI[p.similarity_level] || p.similarity_level})
                  </span>
                </>
              ) : (
                <span className="text-[#64748B]">Chưa có điểm tương đồng.</span>
              )}
              {detail.small_sample_warning && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-medium">
                  <AlertTriangle className="w-3 h-3" /> Mẫu kiểm tra nhỏ
                </span>
              )}
            </div>

            {s && (
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3 bg-[#F8FAF9] p-3 rounded-lg border border-slate-200">
                <div>
                  Tồn kho: <b>{s.stock_status === 'IN_STOCK' ? 'Còn hàng' : 'Hết hàng'}</b>
                </div>
                <div>
                  Mẫu dữ liệu:{' '}
                  <b>
                    {s.split_set === 'TRAIN' ? 'Huấn luyện' : s.split_set === 'TEST' ? 'Kiểm tra' : 'Chưa rõ'}
                  </b>
                </div>
                <div>
                  Cụm: <b>{segmentName(s.cluster_t1, s.cluster_t2)}</b>
                </div>
                <div>
                  Giá bán: <b>{fmtVnd(s.sale_price_num)}</b>
                </div>
                <div>
                  Giá gốc: <b>{s.market_price_num == null ? 'Chưa có' : fmtVnd(s.market_price_num)}</b>
                </div>
                <div>
                  Giảm giá: <b>{s.discount_percent == null ? 'Chưa rõ' : `${s.discount_percent}%`}</b>
                </div>
                <div>
                  Lượt mua ghi nhận:{' '}
                  <b>{s.monthly_sold_num == null ? '—' : s.monthly_sold_num.toLocaleString('vi-VN')}</b>
                </div>
                <div>
                  Bán chạy:{' '}
                  <b>{s.is_best_seller_q80 == null ? 'Chưa rõ' : s.is_best_seller_q80 ? 'Có' : 'Chưa'}</b>
                </div>
                <div>
                  Ngưỡng Q80 ngành: <b>{detail.q80_threshold == null ? '—' : detail.q80_threshold}</b>
                </div>
                <div>
                  Quà tặng: <b>{fmtFlag(s.has_gift)}</b>
                </div>
                <div>
                  Thông báo ưu đãi: <b>{fmtFlag(s.has_promo_text_clean)}</b>
                </div>
                <div>
                  Giảm sâu ≥30%: <b>{fmtFlag(s.deep_discount_30pct)}</b>
                </div>
                <div>
                  Bán theo bộ: <b>{fmtFlag(s.is_combo_pack)}</b>
                </div>
                <div>
                  Xả hàng: <b>{fmtFlag(s.is_clearance_sale)}</b>
                </div>
                <div>
                  Ưu đãi giới hạn: <b>{fmtFlag(s.has_deal)}</b>
                  {s.has_deal && s.deal_progress_raw != null ? ` (${s.deal_progress_raw}%)` : ''}
                </div>
              </div>
            )}

            <div>
              <h3 className="text-sm font-semibold text-[#1F2937] mb-2">Phương án khuyến mãi</h3>
              <OptionGroups payload={detail} />
            </div>
            <Ex01Footer text={detail.disclaimer} compact />
          </div>
        </div>
      </div>
    );
  };

  if (mode === 'clusters') {
    return (
      <div className="space-y-5">
        <div>
          <h1 className="text-2xl font-bold text-[#1F2937]">Phân tích phân khúc</h1>
          <p className="text-sm text-[#64748B] mt-1">
            So sánh các nhóm sản phẩm theo mức giá, tình trạng tồn kho và tỷ lệ bán chạy.
          </p>
        </div>
        {!clusterData ? (
          <p className="text-sm text-[#64748B]">Đang tải...</p>
        ) : (
          <>
            {(clusterData.small_sample_badges || []).length > 0 && (
              <div className="flex flex-wrap gap-2">
                {clusterData.small_sample_badges.map((b: string) => (
                  <span
                    key={b}
                    className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200"
                  >
                    <AlertTriangle className="w-3.5 h-3.5" />{' '}
                    {b
                      .replace('trên tập TEST', 'trong tập kiểm tra')
                      .replace(/C[0-9]+/g, (k) => CAT_LABELS[k] || k)}
                  </span>
                ))}
              </div>
            )}
            <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
              <div className="px-4 py-3 border-b font-semibold text-sm flex items-center gap-2">
                <Layers className="w-4 h-4 text-[#306E51]" /> Nhóm sản phẩm chính
              </div>
              <table className="w-full text-sm">
                <thead className="bg-emerald-50 text-[#306E51] text-left">
                  <tr>
                    <th className="py-2 px-4">Nhóm</th>
                    <th className="py-2 px-3 text-right">Tổng</th>
                    <th className="py-2 px-3 text-right">Còn hàng</th>
                    <th className="py-2 px-3 text-right">Bán chạy</th>
                    <th className="py-2 px-3 text-right">Tỷ lệ bán chạy</th>
                    <th className="py-2 px-4 text-right">Giá TB</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {clusterData.tier1.map((r: any) => (
                    <tr key={r.cluster_t1}>
                      <td className="py-2 px-4">
                        <div className="font-semibold">Nhóm {r.cluster_t1}</div>
                        {r.note && (
                          <div className="text-[11px] text-amber-700">Vẫn xem xét sản phẩm còn hàng.</div>
                        )}
                      </td>
                      <td className="py-2 px-3 text-right tabular-nums">{r.total.toLocaleString('vi-VN')}</td>
                      <td className="py-2 px-3 text-right tabular-nums">
                        {r.in_stock.toLocaleString('vi-VN')}
                      </td>
                      <td className="py-2 px-3 text-right tabular-nums">
                        {r.best_sellers.toLocaleString('vi-VN')}
                      </td>
                      <td className="py-2 px-3 text-right text-[#306E51] tabular-nums">
                        {r.bs_rate_pct.toLocaleString('vi-VN')}%
                      </td>
                      <td className="py-2 px-4 text-right tabular-nums">{fmtVnd(r.avg_price)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="px-4 py-3 border-b font-semibold text-sm">
                  Ngưỡng bán chạy và cỡ mẫu kiểm tra
                </div>
                <table className="w-full text-sm">
                  <tbody className="divide-y divide-slate-100">
                    {clusterData.categories.map((c: any) => (
                      <tr key={c.category_code}>
                        <td className="py-2 px-4">{CAT_LABELS[c.category_code]}</td>
                        <td className="py-2 px-2 text-right tabular-nums">Q80={c.q80_threshold ?? '—'}</td>
                        <td className="py-2 px-2 text-right tabular-nums">n={c.test_count}</td>
                        <td className="py-2 px-4 text-center">
                          {c.small_sample_warning ? (
                            <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                              <AlertTriangle className="w-3 h-3" /> Mẫu nhỏ
                            </span>
                          ) : (
                            <span className="text-[11px] text-emerald-700">Đủ mẫu</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="px-4 py-3 border-b font-semibold text-sm">
                  Nhóm chi tiết ({clusterData.tier2_count} cụm)
                </div>
                <div className="max-h-80 overflow-auto">
                  <table className="w-full text-sm">
                    <tbody className="divide-y divide-slate-100">
                      {clusterData.tier2.map((t: any, i: number) => (
                        <tr key={i}>
                          <td className="py-2 px-4 font-mono text-xs">
                            {segmentName(t.cluster_t1, t.cluster_t2)}
                          </td>
                          <td className="py-2 px-3 text-right tabular-nums">{t.total}</td>
                          <td className="py-2 px-3 text-right tabular-nums text-[#64748B]">
                            {t.best_sellers} bán chạy
                          </td>
                          <td className="py-2 px-4 text-right tabular-nums">{t.in_stock} còn</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </>
        )}
        <Ex01Footer compact />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-[#1F2937]">Danh mục sản phẩm</h1>
        <p className="text-sm text-[#64748B] mt-1">
          Tìm sản phẩm theo tên hoặc mã SKU. Mở hồ sơ để xem giá, tình trạng hàng và các ưu đãi có thể cân
          nhắc.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            value={q}
            onChange={(e) => {
              setOffset(0);
              setQ(e.target.value);
            }}
            placeholder="Tìm tên, mã sản phẩm hoặc SKU..."
            className="pl-9 pr-3 py-2 text-sm bg-white border border-slate-300 rounded-lg w-64"
          />
        </div>
        <select
          value={cat}
          onChange={(e) => {
            setOffset(0);
            setCat(e.target.value);
          }}
          className="px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg"
        >
          <option value="">Tất cả ngành hàng</option>
          {Object.entries(CAT_LABELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select
          value={stock}
          onChange={(e) => {
            setOffset(0);
            setStock(e.target.value);
          }}
          className="px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg"
        >
          <option value="">Mọi trạng thái kho</option>
          <option value="IN_STOCK">Còn hàng</option>
          <option value="OUT_OF_STOCK">Hết hàng</option>
        </select>
        <select
          value={cluster}
          onChange={(e) => {
            setOffset(0);
            setCluster(e.target.value);
          }}
          className="px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg"
        >
          <option value="">Mọi phân khúc</option>
          {[0, 1, 2, 3, 4].map((c) => (
            <option key={c} value={c}>
              Nhóm {c}
            </option>
          ))}
        </select>
        <select
          value={level}
          onChange={(e) => {
            setOffset(0);
            setLevel(e.target.value);
          }}
          className="px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg"
        >
          <option value="">Mọi mức tương đồng</option>
          <option value="HIGH">Cao (≥ 36,17/100)</option>
          <option value="MEDIUM">Trung bình (19,35 – 36,17)</option>
          <option value="LOW">Thấp (&lt; 19,35)</option>
        </select>
        <select
          value={bestSeller}
          onChange={(e) => {
            setOffset(0);
            setBestSeller(e.target.value);
          }}
          className="px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg"
        >
          <option value="">Bán chạy: tất cả</option>
          <option value="true">Thuộc nhóm bán chạy</option>
          <option value="false">Chưa thuộc nhóm bán chạy</option>
        </select>
      </div>

      {listError && (
        <div className="text-sm px-4 py-3 rounded-xl border bg-rose-50 border-rose-200 text-rose-800">
          {listError}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-emerald-50 text-[#306E51] text-left">
            <tr>
              <th className="py-2.5 px-4">Sản phẩm</th>
              <th className="py-2.5 px-3">Ngành</th>
              <th className="py-2.5 px-3 text-center">Kho</th>
              <th className="py-2.5 px-3">Cụm</th>
              <th className="py-2.5 px-3 text-right">Giá bán</th>
              <th className="py-2.5 px-3 text-right">Giảm</th>
              <th
                className="py-2.5 px-3 text-center"
                title="Điểm lưu 0–1, hiển thị 0–100. P50=19,35, P75=36,17"
              >
                Tương đồng
              </th>
              <th className="py-2.5 px-3 text-center">Bán chạy</th>
              <th className="py-2.5 px-4 text-right">Chi tiết</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.length === 0 && !loading ? (
              <tr>
                <td colSpan={9} className="py-6 text-center text-[#64748B]">
                  Không tìm thấy SKU phù hợp bộ lọc.
                </td>
              </tr>
            ) : (
              items.map((p) => (
                <tr key={p.product_id} className="hover:bg-slate-50">
                  <td className="py-2 px-4">
<div className="sku-photo-row"><ProductImage item={p} /><div className="sku-caption">
                    <div className="font-medium text-[#1F2937] line-clamp-1">{p.product_name}</div>
                    <div className="text-xs text-[#64748B]">
                      Mã: {p.product_id} • SKU: {p.sku}
                      {p.brand_name ? ` • ${p.brand_name}` : ''}
                    </div>
                  </div></div>
</td>
                  <td className="py-2 px-3 text-xs">{CAT_LABELS[p.category_code] || p.category_code}</td>
                  <td className="py-2 px-3 text-center">
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-full ${
                        p.stock_status === 'IN_STOCK'
                          ? 'bg-emerald-100 text-emerald-800'
                          : 'bg-rose-100 text-rose-800'
                      }`}
                    >
                      {p.stock_status === 'IN_STOCK' ? 'Còn' : 'Hết'}
                    </span>
                  </td>
                  <td className="py-2 px-3 text-xs text-[#64748B]">
                    {segmentName(p.cluster_t1, p.cluster_t2)}
                  </td>
                  <td className="py-2 px-3 text-right tabular-nums">{fmtVnd(p.sale_price_num)}</td>
                  <td className="py-2 px-3 text-right text-[#64748B] tabular-nums">
                    {p.discount_percent == null ? '—' : `${p.discount_percent.toFixed(1)}%`}
                  </td>
                  <td className="py-2 px-3 text-center">
                    <span
                      title={scoreTooltip(p.similarity_score_oof)}
                      className="cursor-help tabular-nums text-xs"
                    >
                      <b>
                        {p.similarity_score_100 == null
                          ? fmtScore100(p.similarity_score_oof)
                          : p.similarity_score_100}
                      </b>
                      /100{' '}
                      <span className="text-[#64748B]">
                        ({STAT_VI[p.similarity_level || ''] || p.similarity_level || '—'})
                      </span>
                    </span>
                  </td>
                  <td className="py-2 px-3 text-center text-xs">
                    {p.is_best_seller_q80 == null ? '—' : p.is_best_seller_q80 ? 'Có' : 'Chưa'}
                  </td>
                  <td className="py-2 px-4 text-right">
                    <button
                      onClick={() => openDetail(p.product_id)}
                      className="text-xs px-2.5 py-1 rounded border border-[#306E51] text-[#306E51] cursor-pointer hover:bg-emerald-50"
                    >
                      Hồ sơ
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
        <div className="p-3 border-t flex justify-between text-xs text-[#64748B]">
          <span>
            {items.length === 0 ? '0 dòng' : `Dòng ${offset + 1} – ${offset + items.length}`}
            {loading ? ' • Đang tải...' : ''}
          </span>
          <div className="flex gap-2">
            <button
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - LIMIT))}
              className="px-3 py-1 rounded border disabled:opacity-40 cursor-pointer"
            >
              Trước
            </button>
            <button
              disabled={items.length < LIMIT}
              onClick={() => setOffset(offset + LIMIT)}
              className="px-3 py-1 rounded border disabled:opacity-40 cursor-pointer"
            >
              Sau
            </button>
          </div>
        </div>
      </div>
      <Ex01Footer compact />
      {detail && renderDetailOption()}
    </div>
  );
}
