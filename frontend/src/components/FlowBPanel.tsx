import { ProductImage } from './ProductImage';
import { useState } from 'react';
import type { FormEvent } from 'react';
import { AlertTriangle, Info } from 'lucide-react';
import {
  Ex01Footer,
  GROUP_VI,
  LEVEL_VI,
  OptionGroups,
  fmtFlag,
  MATCH_VI,
  fmtScore100,
  fmtVnd,
  scoreTooltip,
} from './ui';

import { API } from '../api';
import { categories, message, nameOf, scopeName, segmentName } from './business';
const CATS = Object.entries(categories);
type Assessment = import('./ui').OptionsPayload & {
  cluster_t1: number;
  cluster_t2: string | null;
  similarity_score: number;
  similarity_level: string;
  deep_discount_30pct: boolean | null;
  computed_discount_percent: number | null;
  counts: Record<string, number>;
};
type Product = { run_id:string; model_version:string; product_name: string; category_code: string; small_sample_warning: boolean };
type Side = Assessment & {
  attributes: {
    sale_price_num: number;
    market_price_num: number | null;
    is_in_stock: boolean;
    has_gift: boolean;
    has_promo_text_clean: boolean;
    is_combo_pack: boolean | null;
    is_clearance_sale: boolean;
    has_deal: boolean;
    deal_progress_raw: number | null;
  };
};
type Comparison = Product & {
  scenario_id: number;
  product_id: string;
  sku: string;
  baseline: Side;
  scenario: Side;
  delta: { similarity_score_delta_100: number };
  rule_change: {
    changes: Array<{
      rule_id: string;
      scope: string;
      antecedents: string;
      baseline_group: string;
      scenario_group: string;
      baseline_match_status: string;
      scenario_match_status: string;
    }>;
  };
};
const rate = (v: number | null) => (v == null ? 'Chưa rõ' : v.toLocaleString('vi-VN') + '%');
const segment = (v: Assessment) => segmentName(v.cluster_t1, v.cluster_t2);
function SampleNote({ show }: { show: boolean }) {
  return show ? (
    <p className="alert">Ngành này có ít sản phẩm trong mẫu. Cần đối chiếu thêm trước khi quyết định.</p>
  ) : null;
}
type Tri = '' | 'true' | 'false';

function triToBool(v: Tri): boolean | null {
  if (v === '') return null;
  return v === 'true';
}

function TriSelect({
  label,
  value,
  onChange,
  yesLabel = 'Có',
  noLabel = 'Không',
  inheritLabel,
}: {
  label: string;
  value: Tri;
  onChange: (v: Tri) => void;
  yesLabel?: string;
  noLabel?: string;
  inheritLabel?: string;
}) {
  return (
    <label className="text-xs text-[#64748B] flex flex-col gap-1">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as Tri)}
        className="border border-slate-300 rounded-lg px-2 py-2 text-sm text-[#1F2937] bg-white"
      >
        {inheritLabel && <option value="">{inheritLabel}</option>}
        <option value="true">{yesLabel}</option>
        <option value="false">{noLabel}</option>
      </select>
    </label>
  );
}

function SaveAssessment({token, source, side}: {
  token:string; source: Comparison | (Product & {evaluation_id:number}); side: Assessment
}) {
  const scenario = 'scenario_id' in source;
  const [rule, setRule] = useState('');
  const [decision, setDecision] = useState('ON_HOLD');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState<number | null>(null);
  const options = side.options || [];
  const chosen = options.find(o => o.rule_id === rule);
  const ready = Boolean(reason.trim() && chosen && (decision !== 'SELECTED' || chosen.option_group === 'PRIORITY'));
  if (saved) return <p role="status">Đã lưu quyết định #{saved}. Mở Lịch sử và báo cáo để xem căn cứ.</p>;
  async function save(e:FormEvent) {
    e.preventDefault();
    if (!ready || !chosen || busy) return;
    setBusy(true);
    setError('');
    try {
      const resp = await fetch(API + '/api/v1/decisions', {method:'POST',
        headers:{Authorization:'Bearer ' + token, 'Content-Type':'application/json'},
        body:JSON.stringify({
          ...(scenario ? {scenario_id:source.scenario_id, product_id:source.product_id, objective:'WHAT_IF_ANALYSIS'}
                       : {evaluation_id:source.evaluation_id, objective:'NEW_PRODUCT_EVALUATION'}),
          expected_model_version:source.model_version, expected_run_id:source.run_id,
          option_group:chosen.option_group, selected_rule_id:rule, decision_status:decision,
          rationale:reason.trim()
        })});
      const result = await resp.json();
      if (!resp.ok) setError(message(result.detail,'Chưa lưu được kết quả.'));
      else setSaved(result.id);
    } catch { setError('Không kết nối được máy chủ. Hãy kiểm tra lịch sử trước khi thử lại.'); }
    finally { setBusy(false); }
  }
  return <form onSubmit={save} className="space-y-3 rounded-xl border p-4">
    <h3>{scenario ? 'Quyết định cho kịch bản #' + source.scenario_id : 'Quyết định cho lần đánh giá #' + source.evaluation_id}</h3>
    <p className="hint">Lưu căn cứ phân tích. Giá bán và tồn kho thực tế giữ nguyên.</p>
    <label className="block">Phương án
      <select required className="w-full rounded-lg border p-2" value={rule}
        onChange={e => {setRule(e.target.value); setDecision('ON_HOLD');}}>
        <option value="">Chọn hình thức khuyến mãi</option>
        {['PRIORITY','NEEDS_DATA','REFERENCE_ONLY','BLOCKED'].map(g =>
          options.some(o => o.option_group === g) && <optgroup label={GROUP_VI[g]} key={g}>
          {options.filter(o => o.option_group === g).map(o => <option key={o.rule_id} value={o.rule_id}>
            {o.rule_id.replace('R_', 'Ưu đãi ')} · {nameOf(o.antecedents)} · {scopeName(o.scope)}
          </option>)}</optgroup>)}
      </select>
    </label>
    {chosen && <p className="hint">{GROUP_VI[chosen.option_group]} · {MATCH_VI[chosen.match_status]}</p>}
    <label className="block">Quyết định
      <select className="w-full rounded-lg border p-2" value={decision} onChange={e => setDecision(e.target.value)}>
        <option value="ON_HOLD">Tạm giữ</option><option value="REJECTED">Từ chối</option>
        <option value="SELECTED" disabled={chosen?.option_group !== 'PRIORITY'}>Đã chọn</option>
      </select>
    </label>
    <label className="block">Lý do quyết định
      <textarea required className="w-full rounded-lg border p-2" value={reason} onChange={e => setReason(e.target.value)}/>
    </label>
    {error && <p role="alert">{error}</p>}
    <button type="submit" disabled={!ready || busy} className="action disabled:opacity-50">{busy ? 'Đang lưu…' : 'Lưu quyết định'}</button>
  </form>;
}

export default function FlowBPanel({
  token,
  role,
  initialId = '',
}: {
  token: string;
  role: string;
  initialId?: string;
}) {
  const canWhatIf = role === 'MARKETING_MANAGER';
  const canRunS09 = role === 'CATEGORY_MANAGER';
  const [err09, setErr09] = useState('');
  const [err10, setErr10] = useState('');
  const [busy09, setBusy09] = useState(false);
  const [busy10, setBusy10] = useState(false);

  // ── S09 state ─────────────────────────────────────────────────────────────
  const [name, setName] = useState('');
  const [cat, setCat] = useState('C4');
  const [sale, setSale] = useState('');
  const [market, setMarket] = useState('');
  const [s09InStock, setS09InStock] = useState(true);
  const [s09Gift, setS09Gift] = useState(false);
  const [s09Promo, setS09Promo] = useState(false);
  const [s09Combo, setS09Combo] = useState<Tri>('');
  const [s09Clearance, setS09Clearance] = useState(false);
  const [s09Deal, setS09Deal] = useState(false);
  const [s09DealProgress, setS09DealProgress] = useState('');
  const [res09, setRes09] = useState<(Assessment & Product & {evaluation_id:number}) | null>(null);

  // ── S10 state ─────────────────────────────────────────────────────────────
  const [skuId, setSkuId] = useState(initialId);
  const [wSaleMode, setWSaleMode] = useState<'inherit' | 'set'>('inherit');
  const [wSale, setWSale] = useState('');
  const [wMarketMode, setWMarketMode] = useState<'inherit' | 'set' | 'clear'>('inherit');
  const [wMarket, setWMarket] = useState('');
  const [wInStock, setWInStock] = useState<Tri>('');
  const [wGift, setWGift] = useState<Tri>('');
  const [wPromo, setWPromo] = useState<Tri>('');
  const [wCombo, setWCombo] = useState<Tri>('');
  const [wClearance, setWClearance] = useState<Tri>('');
  const [wDeal, setWDeal] = useState<Tri>('');
  const [wDealProgress, setWDealProgress] = useState('');
  const [res10, setRes10] = useState<Comparison | null>(null);

  const headers = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };

  const runS09 = async (e: FormEvent) => {
    e.preventDefault();
    setErr09('');
    setRes09(null);
    if (!canRunS09) {
      setErr09('Chỉ quản lý danh mục được đánh giá sản phẩm.');
      return;
    }
    if (!name.trim()) return setErr09('Vui lòng nhập tên sản phẩm.');
    if (sale.trim() === '' || !Number.isFinite(Number(sale)) || Number(sale) <= 0) {
      return setErr09('Vui lòng nhập giá bán hợp lệ.');
    }
    if (market.trim() !== '' && (!Number.isFinite(Number(market)) || Number(market) <= 0)) {
      return setErr09('Giá gốc không hợp lệ.');
    }
    if (market.trim() && Number(sale) > Number(market)) {
      return setErr09('Giá bán không được cao hơn giá gốc.');
    }
    if (
      s09Deal &&
      s09DealProgress.trim() !== '' &&
      !(Number(s09DealProgress) >= 0 && Number(s09DealProgress) <= 100)
    ) {
      return setErr09('Tiến độ ưu đãi cần nằm trong khoảng từ 0 đến 100%.');
    }
    const payload: Record<string, unknown> = {
      product_name: name,
      category_code: cat,
      sale_price_num: Number(sale),
      market_price_num: market.trim() === '' ? null : Number(market),
      is_in_stock: s09InStock,
      has_gift: s09Gift,
      has_promo_text_clean: s09Promo,
      is_combo_pack: triToBool(s09Combo),
      is_clearance_sale: s09Clearance,
      has_deal: s09Deal,
    };
    if (s09Deal && s09DealProgress.trim() !== '') payload.deal_progress_raw = Number(s09DealProgress);
    setBusy09(true);
    try {
      const r = await fetch(`${API}/api/v1/inference/new-product`, {
        method: 'POST',
        headers,
        body: JSON.stringify(payload),
      });
      const d = await r.json();
      if (!r.ok) return setErr09(message(d.detail, 'Vui lòng kiểm tra lại thông tin sản phẩm.'));
      setRes09(d);
    } catch {
      setErr09('Chưa thể kết nối để đánh giá. Hãy thử lại.');
    } finally {
      setBusy09(false);
    }
  };

  const runS10 = async (e: FormEvent) => {
    e.preventDefault();
    setErr10('');
    setRes10(null);
    if (!skuId.trim()) return setErr10('Vui lòng nhập SKU hoặc mã sản phẩm.');
    const payload: Record<string, unknown> = { product_id: skuId.trim() };
    if (wSaleMode === 'set') {
      if (wSale.trim() === '' || !Number.isFinite(Number(wSale)) || Number(wSale) <= 0) {
        return setErr10('Giá bán kịch bản không hợp lệ.');
      }
      payload.sale_price_num = Number(wSale);
    }
    if (wMarketMode === 'clear') {
      payload.market_price_num = null;
    } else if (wMarketMode === 'set') {
      if (wMarket.trim() === '' || !Number.isFinite(Number(wMarket)) || Number(wMarket) <= 0) {
        return setErr10('Giá gốc kịch bản không hợp lệ.');
      }
      payload.market_price_num = Number(wMarket);
    }
    if (wMarketMode === 'set' && wSaleMode === 'set' && Number(wSale) > Number(wMarket)) {
      return setErr10('Giá bán không được cao hơn giá gốc.');
    }
    const triFields: Array<[string, Tri]> = [
      ['is_in_stock', wInStock],
      ['has_gift', wGift],
      ['has_promo_text_clean', wPromo],
      ['is_combo_pack', wCombo],
      ['is_clearance_sale', wClearance],
      ['has_deal', wDeal],
    ];
    for (const [key, val] of triFields) {
      if (val !== '') payload[key] = val === 'true';
    }
    if (wDeal !== 'false' && wDealProgress.trim() !== '') {
      if (!(Number(wDealProgress) >= 0 && Number(wDealProgress) <= 100)) {
        return setErr10('Tiến độ ưu đãi cần nằm trong khoảng từ 0 đến 100%.');
      }
      payload.deal_progress_raw = Number(wDealProgress);
    }
    if (Object.keys(payload).length === 1) return setErr10('Vui lòng thay đổi ít nhất một thuộc tính.');
    setBusy10(true);
    try {
      const r = await fetch(`${API}/api/v1/inference/what-if`, {
        method: 'POST',
        headers,
        body: JSON.stringify(payload),
      });
      const d = await r.json();
      if (!r.ok)
        return setErr10(message(d.detail, 'Vui lòng kiểm tra lại giá, tồn kho và điều kiện ưu đãi.'));
      setRes10(d);
    } catch {
      setErr10('Chưa thể kết nối để so sánh. Hãy thử lại.');
    } finally {
      setBusy10(false);
    }
  };

  const renderS09Result = () => {
    if (!res09) return null;
    const r = res09;
    return (
      <section className="space-y-4" data-result="new">
        <div className="hint">{categories[r.category_code]}</div>
        <h2>{r.product_name}</h2>
        <SampleNote show={r.small_sample_warning} />
        <div className="score-tile" title={scoreTooltip(r.similarity_score)}>
          <p>Tương đồng với nhóm bán chạy</p>
          <b>
            {fmtScore100(r.similarity_score)} <small>/ 100</small>
          </b>
          <span>{LEVEL_VI[r.similarity_level]}</span>
        </div>
        <dl className="facts">
          <dt>Phân khúc</dt>
          <dd>{segment(r)}</dd>
          <dt>Mức giảm giá</dt>
          <dd>{rate(r.computed_discount_percent)}</dd>
          <dt>Giảm từ 30%</dt>
          <dd>{fmtFlag(r.deep_discount_30pct)}</dd>
        </dl>
        <p className="hint">
          Điểm phản ánh mức độ giống các sản phẩm bán chạy trong dữ liệu hiện có. Sản phẩm mới chưa có kết quả
          bán hàng.
        </p>
        <h3>Phương án khuyến mãi</h3>
        <OptionGroups payload={r} />
        <SaveAssessment token={token} source={r} side={r} key={r.evaluation_id} />
      </section>
    );
  };
  const renderS10Result = () => {
    if (!res10) return null;
    const { baseline: b, scenario: s, delta, rule_change } = res10;
    const change = delta.similarity_score_delta_100;
    const changed = rule_change.changes;
    const rows: [string, (v: Side) => string][] = [
      ['Điểm tương đồng', (v) => fmtScore100(v.similarity_score) + ' / 100'],
      ['Mức tương đồng', (v) => LEVEL_VI[v.similarity_level]],
      ['Phân khúc', segment],
      ['Giá bán', (v) => fmtVnd(v.attributes.sale_price_num)],
      ['Giá gốc', (v) => fmtVnd(v.attributes.market_price_num)],
      ['Mức giảm', (v) => rate(v.computed_discount_percent)],
      ['Giảm từ 30%', (v) => fmtFlag(v.deep_discount_30pct)],
      ['Tồn kho', (v) => (v.attributes.is_in_stock ? 'Còn hàng' : 'Hết hàng')],
      ['Tặng quà', (v) => fmtFlag(v.attributes.has_gift)],
      ['Thông báo ưu đãi', (v) => fmtFlag(v.attributes.has_promo_text_clean)],
      ['Bán theo bộ', (v) => fmtFlag(v.attributes.is_combo_pack)],
      ['Xả hàng', (v) => fmtFlag(v.attributes.is_clearance_sale)],
      ['Ưu đãi giới hạn', (v) => fmtFlag(v.attributes.has_deal)],
      ['Tiến độ ưu đãi', (v) => (v.attributes.has_deal ? rate(v.attributes.deal_progress_raw) : '—')],
    ];
    for (const g of ['PRIORITY', 'NEEDS_DATA', 'REFERENCE_ONLY', 'BLOCKED'])
      rows.push([GROUP_VI[g], (v) => v.counts[g] + ' phương án']);
    return (
      <section className="space-y-4" data-result="scenario">
        <div className="hint">
          SKU {res10.sku} · {categories[res10.category_code]}
        </div>
        <div className="sku-photo-row"><ProductImage item={res10} /><h2>{res10.product_name}</h2></div>
        <SampleNote show={res10.small_sample_warning} />
        <div className="score-tile">
          <p>Thay đổi điểm tương đồng</p>
          <b>
            {change > 0 ? '+' : ''}
            {change.toLocaleString('vi-VN')} <small>điểm</small>
          </b>
          <span>{changed.length} phương án thay đổi</span>
        </div>
        <p className="hint">
          Hai cột được chấm lại bằng cùng mô hình. Điểm hiện tại có thể khác điểm đánh giá chéo trong danh
          mục.
        </p>
        <div className="scroll-table">
          <table className="diff-table">
            <thead>
              <tr>
                <th>Chỉ tiêu</th>
                <th>Hiện tại</th>
                <th>Kịch bản mới</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([title, format]) => (
                <tr key={title}>
                  <td>{title}</td>
                  <td>{format(b)}</td>
                  <td className={format(b) !== format(s) ? 'changed' : ''}>{format(s)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!!changed.length && (
          <details open>
            <summary>Phương án thay đổi ({changed.length})</summary>
            {changed.map((c) => (
              <article className="evidence-card" key={c.rule_id}>
                <b>
                  {nameOf(c.antecedents)} · {scopeName(c.scope)}
                </b>
                {c.baseline_group !== c.scenario_group && (
                  <p>
                    {GROUP_VI[c.baseline_group] || '—'} → {GROUP_VI[c.scenario_group] || '—'}
                  </p>
                )}
                {c.baseline_match_status !== c.scenario_match_status && (
                  <p>
                    {MATCH_VI[c.baseline_match_status] || '—'} → {MATCH_VI[c.scenario_match_status] || '—'}
                  </p>
                )}
              </article>
            ))}
          </details>
        )}
        <details>
          <summary>Phương án hiện tại</summary>
          <OptionGroups payload={b} />
        </details>
        <details>
          <summary>Phương án theo kịch bản mới</summary>
          <OptionGroups payload={s} />
        </details>
        <SaveAssessment token={token} source={res10} side={s} key={res10.scenario_id} />
      </section>
    );
  };
  return (
    <div className="screen assessment">
      <h1>{canWhatIf ? 'So sánh kịch bản' : 'Đánh giá sản phẩm mới'}</h1>
      {canRunS09 && (
        <div className="space-y-5">
          {err09 && (
            <div className="flex items-center gap-2 text-sm px-4 py-3 rounded-xl border bg-rose-50 border-rose-200 text-rose-800">
              <AlertTriangle className="w-4 h-4 shrink-0" /> {err09}
            </div>
          )}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <form
              onChange={() => {
                setRes09(null);
                setErr09('');
              }}
              onSubmit={runS09}
              className="bg-white rounded-xl border border-slate-200 p-5"
            >
              <h2 className="font-semibold text-[#1F2937] mb-4">Thông tin sản phẩm mới</h2>
              <fieldset disabled={!canRunS09 || busy09} className="space-y-4">
                <div>
                  <label className="text-xs text-[#64748B]">Tên sản phẩm</label>
                  <input
                    aria-label="Tên sản phẩm"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  <div>
                    <label className="text-xs text-[#64748B]">Ngành hàng</label>
                    <select
                      value={cat}
                      onChange={(e) => setCat(e.target.value)}
                      className="mt-1 w-full border border-slate-300 rounded-lg px-2 py-2 text-sm bg-white"
                    >
                      {CATS.map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-[#64748B]">Giá bán (đ) *</label>
                    <input
                      type="number"
                      aria-label="Giá bán"
                      value={sale}
                      onChange={(e) => setSale(e.target.value)}
                      className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-[#64748B]">Giá gốc (đ)</label>
                    <input
                      type="number"
                      aria-label="Giá gốc"
                      value={market}
                      onChange={(e) => setMarket(e.target.value)}
                      className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <TriSelect
                    label="Bán theo bộ"
                    value={s09Combo}
                    onChange={setS09Combo}
                    inheritLabel="Chưa rõ"
                  />
                  <div>
                    <label className="text-xs text-[#64748B]">Tiến độ ưu đãi (%)</label>
                    <input
                      type="number"
                      value={s09DealProgress}
                      disabled={!s09Deal}
                      onChange={(e) => setS09DealProgress(e.target.value)}
                      placeholder="Chỉ nhập khi có ưu đãi giới hạn"
                      className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={s09InStock}
                      onChange={(e) => setS09InStock(e.target.checked)}
                    />{' '}
                    Còn hàng
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" checked={s09Gift} onChange={(e) => setS09Gift(e.target.checked)} />{' '}
                    Có quà tặng
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={s09Promo}
                      onChange={(e) => setS09Promo(e.target.checked)}
                    />{' '}
                    Có thông báo ưu đãi
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={s09Clearance}
                      onChange={(e) => setS09Clearance(e.target.checked)}
                    />{' '}
                    Xả hàng
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" checked={s09Deal} onChange={(e) => {setS09Deal(e.target.checked); if (!e.target.checked) setS09DealProgress('');}} />{' '}
                    Ưu đãi giới hạn
                  </label>
                </div>
                <button
                  type="submit"
                  disabled={busy09 || !canRunS09}
                  className="w-full py-2.5 rounded-lg bg-[#306E51] hover:bg-[#255740] disabled:opacity-50 text-white text-sm font-medium cursor-pointer"
                >
                  {busy09 ? 'Đang đánh giá…' : 'Đánh giá sản phẩm'}
                </button>
                <p className="text-[11px] text-[#64748B]">
                  Có thể bỏ trống giá gốc khi chưa xác minh. Khi đó hệ thống sẽ để trống mức giảm giá.
                </p>
              </fieldset>
            </form>

            <div className="bg-white rounded-xl border border-slate-200 p-5">
              {!res09 ? (
                <div className="h-full flex flex-col items-center justify-center text-center gap-2 text-sm text-[#64748B] py-8">
                  <Info className="w-5 h-5 text-[#306E51]" />
                  Nhập thông tin sản phẩm và chọn <b>Đánh giá sản phẩm</b> để xem phân khúc, điểm tương đồng
                  và các phương án khuyến mãi.
                </div>
              ) : (
                renderS09Result()
              )}
            </div>
          </div>
        </div>
      )}

      {canWhatIf && (
        <div className="space-y-5">
          {err10 && (
            <div className="flex items-center gap-2 text-sm px-4 py-3 rounded-xl border bg-rose-50 border-rose-200 text-rose-800">
              <AlertTriangle className="w-4 h-4 shrink-0" /> {err10}
            </div>
          )}
          <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
            <form
              onChange={() => {
                setRes10(null);
                setErr10('');
              }}
              onSubmit={runS10}
              className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 space-y-4"
            >
              <fieldset disabled={busy10} className="space-y-4">
                <h2 className="font-semibold text-[#1F2937]">Điều chỉnh thông tin sản phẩm</h2>
                <div>
                  <label className="text-xs text-[#64748B]">SKU hoặc mã sản phẩm *</label>
                  <input
                    value={skuId}
                    onChange={(e) => setSkuId(e.target.value)}
                    placeholder="Nhập SKU hoặc mã sản phẩm"
                    className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>

                <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 space-y-3">
                  <div className="text-xs font-semibold text-[#64748B]">
                    Các mục chưa thay đổi sẽ giữ giá trị hiện tại.
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="text-xs text-[#64748B]">Giá bán kịch bản</label>
                      <div className="flex flex-col gap-1.5 mt-1">
                        <select
                          value={wSaleMode}
                          onChange={(e) => setWSaleMode(e.target.value as 'inherit' | 'set')}
                          className="border border-slate-300 rounded-lg px-2 py-2 text-xs bg-white"
                        >
                          <option value="inherit">Giữ nguyên</option>
                          <option value="set">Đổi thành</option>
                        </select>
                        {wSaleMode === 'set' && (
                          <input
                            type="number"
                            value={wSale}
                            onChange={(e) => setWSale(e.target.value)}
                            className="w-full min-w-0 border border-slate-300 rounded-lg px-2 py-2 text-sm"
                          />
                        )}
                      </div>
                    </div>
                    <div>
                      <label className="text-xs text-[#64748B]">Giá gốc kịch bản</label>
                      <div className="flex flex-col gap-1.5 mt-1">
                        <select
                          value={wMarketMode}
                          onChange={(e) => setWMarketMode(e.target.value as 'inherit' | 'set' | 'clear')}
                          className="border border-slate-300 rounded-lg px-2 py-2 text-xs bg-white"
                        >
                          <option value="inherit">Giữ nguyên</option>
                          <option value="set">Đổi thành</option>
                          <option value="clear">Chưa rõ</option>
                        </select>
                        {wMarketMode === 'set' && (
                          <input
                            type="number"
                            value={wMarket}
                            onChange={(e) => setWMarket(e.target.value)}
                            className="w-full min-w-0 border border-slate-300 rounded-lg px-2 py-2 text-sm"
                          />
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <TriSelect
                      label="Tồn kho"
                      value={wInStock}
                      onChange={setWInStock}
                      inheritLabel="Giữ nguyên"
                      yesLabel="Còn hàng"
                      noLabel="Hết hàng"
                    />
                    <TriSelect label="Tặng quà" value={wGift} onChange={setWGift} inheritLabel="Giữ nguyên" />
                    <TriSelect
                      label="Thông báo ưu đãi"
                      value={wPromo}
                      onChange={setWPromo}
                      inheritLabel="Giữ nguyên"
                    />
                    <TriSelect
                      label="Bán theo bộ"
                      value={wCombo}
                      onChange={setWCombo}
                      inheritLabel="Giữ nguyên"
                    />
                    <TriSelect
                      label="Xả hàng"
                      value={wClearance}
                      onChange={setWClearance}
                      inheritLabel="Giữ nguyên"
                    />
                    <TriSelect
                      label="Ưu đãi giới hạn"
                      value={wDeal}
                      onChange={(v) => {setWDeal(v); if(v === 'false') setWDealProgress('');}}
                      inheritLabel="Giữ nguyên"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-[#64748B]">Tiến độ ưu đãi (%) — tùy chọn</label>
                    <input
                      type="number"
                      value={wDealProgress}
                      disabled={wDeal === 'false'}
                      onChange={(e) => setWDealProgress(e.target.value)}
                      placeholder={wDeal === 'false' ? 'Đã bỏ tiến độ' : 'Bỏ trống để giữ nguyên'}
                      className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={busy10}
                  className="w-full py-2.5 rounded-lg bg-[#306E51] disabled:opacity-50 text-white text-sm font-medium cursor-pointer"
                >
                  {busy10 ? 'Đang so sánh…' : 'So sánh với hiện tại'}
                </button>
                <p className="text-[11px] text-[#64748B]">
                  Hệ thống chỉ tính lại điểm và so sánh các phương án. Giá bán cùng thông tin trong danh mục
                  vẫn được giữ nguyên.
                </p>
              </fieldset>
            </form>

            <div className="lg:col-span-3 bg-white rounded-xl border border-slate-200 p-5">
              {!res10 ? (
                <div className="h-full flex flex-col items-center justify-center text-center gap-2 text-sm text-[#64748B] py-8">
                  <Info className="w-5 h-5 text-[#306E51]" />
                  Nhập mã sản phẩm và chọn ít nhất một thay đổi để so sánh giá, điểm tương đồng và các phương
                  án trước và sau điều chỉnh.
                </div>
              ) : (
                renderS10Result()
              )}
            </div>
          </div>
        </div>
      )}

      <Ex01Footer compact />
    </div>
  );
}
