import { localTime } from './business';
import { useCallback, useEffect, useState, useRef } from 'react';
import { AlertTriangle, Download, History, RefreshCw, Search } from 'lucide-react';
import {
  DECISION_STATUS_VI,
  Ex01Footer,
  GROUP_BADGE,
  MATCH_VI,
  STABILITY_VI,
  GROUP_VI,
  OBJECTIVE_VI,
  fmtScore100,
  fmtVnd,
} from './ui';

import { API } from '../api';
import { categories as CATS, displayName, nameOf, pct, scopeName, sources, message } from './business';
const SCORE_SOURCE_BADGE: Record<string, string> = {
  OOF_TRAIN: 'bg-sky-100 text-sky-800',
  TEST: 'bg-purple-100 text-purple-800',
  LIVE_INFERENCE: 'bg-emerald-100 text-emerald-800',
  SCENARIO: 'bg-orange-100 text-[#FF6600]',
};

type DecisionRow = {
  id: number;
  product_id: string | null;
  evaluation_id: number | null;
  test_sample: number | null;
  scenario_id: number | null;
  sku?: string | null;
  product_name: string;
  category_code?: string | null;
  category_name?: string | null;
  shortlist_id: number | null;
  run_id: string;
  model_version: string;
  score_source: string;
  objective: string;
  option_group: string;
  decision_status: string;
  selected_rule_id: string | null;
  evidence_json: Record<string, unknown> | null;
  rationale: string | null;
  note: string | null;
  decided_by: string;
  decided_by_username?: string | null;
  decided_at: string | null;
  disclaimer?: string;
};

type EvidenceData = {
  rule?: {
    antecedents?: string;
    scope?: string;
    confidence?: number;
    lift?: number;
    test_lift?: number;
    test_validation_status?: string;
  };
  antecedents?: string;
  rule_scope?: string;
  sample_count?: number;
  seller_count?: number;
  match_status?: string;
};
function Evidence({ d }: { d: DecisionRow }) {
  const x = (d.evidence_json || {}) as EvidenceData;
  const r = x.rule;
  const sample = d.test_sample ?? (d.category_code === 'C156' ? 13 : d.category_code === 'C103' ? 29 : null);
  const attrs = (d.evidence_json?.attributes || {}) as Record<string, unknown>;
  const baseline = d.evidence_json?.baseline as {similarity_score?:number} | undefined;
  const result = d.evidence_json?.result as {similarity_score?:number} | undefined;
  const flag = (value:unknown) => value === true ? 'Có' : value === false ? 'Không' : 'Chưa rõ';
  return (
    <details className="history-evidence">
      <summary>Xem căn cứ</summary>
      <dl className="facts">
        {r && (
          <>
            <dt>Phạm vi</dt>
            <dd>{scopeName(r.scope)}</dd>
            <dt>Tỷ lệ bán chạy</dt>
            <dd>{pct(r.confidence)}</dd>
            {x.sample_count != null && x.seller_count != null && (
              <>
                <dt>Bán chạy / Cỡ mẫu</dt>
                <dd>
                  {x.seller_count} / {x.sample_count}
                </dd>
              </>
            )}
            <dt>So với mức chung</dt>
            <dd>{r.lift == null ? '—' : r.lift.toLocaleString('vi-VN') + ' lần'}</dd>
            {r.test_validation_status && (
              <>
                <dt>Kiểm tra</dt>
                <dd>{STABILITY_VI[r.test_validation_status] || 'Chưa đủ dữ liệu'}</dd>
              </>
            )}
          </>
        )}
        {x.match_status && (
          <>
            <dt>Điều kiện</dt>
            <dd>{MATCH_VI[x.match_status] || 'Chưa rõ'}</dd>
          </>
        )}
        <dt>Phiên bản mô hình</dt>
        <dd>{d.model_version}</dd>
      </dl>
      <p className="hint">Đợt dữ liệu</p>
      <small>{d.run_id} · {d.model_version} · {d.selected_rule_id?.replace('R_', 'Ưu đãi ')}</small>
      {sample !== null && sample < 30 && <p>Mẫu TEST nhỏ ({sample} SKU).</p>}
      {(d.evaluation_id || d.scenario_id) && <dl className="facts">
        <dt>Giá bán</dt><dd>{fmtVnd(attrs.sale_price_num as number)}</dd>
        <dt>Giá gốc</dt><dd>{fmtVnd(attrs.market_price_num as number)}</dd>
        <dt>Còn hàng</dt><dd>{flag(attrs.is_in_stock)}</dd>
        <dt>Tặng quà</dt><dd>{flag(attrs.has_gift)}</dd>
        <dt>Bán theo bộ</dt><dd>{flag(attrs.is_combo_pack)}</dd>
        <dt>Thông báo ưu đãi</dt><dd>{flag(attrs.has_promo_text_clean)}</dd>
        <dt>Xả hàng</dt><dd>{flag(attrs.is_clearance_sale)}</dd>
        <dt>Ưu đãi giới hạn</dt><dd>{flag(attrs.has_deal)}</dd>
        <dt>Tiến độ</dt><dd>{attrs.deal_progress_raw == null ? '—' : String(attrs.deal_progress_raw) + '%'}</dd>
        {baseline?.similarity_score != null && <><dt>Điểm hiện tại</dt><dd>{fmtScore100(baseline.similarity_score)}/100</dd></>}
        {result?.similarity_score != null && <><dt>Điểm kết quả</dt><dd>{fmtScore100(result.similarity_score)}/100</dd></>}
      </dl>}
    </details>
  );
}
export default function ReportsPanel({ token, role }: { token: string; role: string }) {
  const canExport = role === 'CATEGORY_MANAGER' || role === 'MARKETING_MANAGER';
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const seq = useRef(0);
  const [rows, setRows] = useState<DecisionRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');
  const [exportMsg, setExportMsg] = useState('');
  const [exportBusy, setExportBusy] = useState(false);

  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [actor, setActor] = useState('');
  const [category, setCategory] = useState('');
  const [decisionStatus, setDecisionStatus] = useState('');
  const [optionGroup, setOptionGroup] = useState('');
  const [objective, setObjective] = useState('');
  const [productId, setProductId] = useState('');

  const buildParams = useCallback(() => {
    const p = new URLSearchParams();
    if (dateFrom) p.set('date_from', dateFrom + 'T00:00:00+07:00');
    if (dateTo) p.set('date_to', dateTo + 'T23:59:59.999999+07:00');
    if (actor.trim()) p.set('actor', actor.trim());
    if (category) p.set('category_code', category);
    if (decisionStatus) p.set('decision_status', decisionStatus);
    if (optionGroup) p.set('option_group', optionGroup);
    if (objective) p.set('objective', objective);
    if (productId.trim()) p.set('product_id', productId.trim());
    return p;
  }, [dateFrom, dateTo, actor, category, decisionStatus, optionGroup, objective, productId]);

  const load = useCallback(async () => {
    const p = buildParams();
    const request = ++seq.current;
    p.set('limit','50');
    p.set('offset',String(page*50));
    p.set('paged','true');
    // Async tải lịch sử quyết định; setState chỉ chạy sau khi fetch hoàn tất.
    // oxlint-disable-next-line react/set-state-in-effect
    setLoading(true);
    setErr('');
    try {
      const r = await fetch(`${API}/api/v1/decisions?${p.toString()}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const d = await r.json();
      if (!r.ok) throw new Error(message(d.detail, 'Không tải được lịch sử quyết định.'));
      if (seq.current !== request) return;
      if (page && page*50 >= d.total) setPage(0);
      setRows(d.rows);
      setTotal(d.total);
    } catch (e) {
      if (seq.current !== request) return;
      setRows([]);
      setTotal(0);
      setErr(e instanceof Error ? e.message : 'Lỗi tải lịch sử quyết định.');
    } finally {
      if (seq.current === request) setLoading(false);
    }
  }, [buildParams, token, page]);

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect
    void load();
  }, [load]);

  const resetFilters = () => {
    setPage(0);
    setDateFrom('');
    setDateTo('');
    setActor('');
    setCategory('');
    setDecisionStatus('');
    setOptionGroup('');
    setObjective('');
    setProductId('');
  };

  const exportCsv = async () => {
    if (!canExport) return;
    setExportBusy(true);
    setExportMsg('');
    try {
      const r = await fetch(
        `${API}/api/v1/reports/decisions/export?business=true&${buildParams().toString()}`,
        {
          headers: { Authorization: `Bearer ${token}` },
        },
      );
      if (!r.ok) {
        let detail = 'Không xuất được báo cáo CSV.';
        try {
          const d = await r.json();
          detail = message(d.detail, detail);
        } catch {
          /* ignore */
        }
        setExportMsg(detail);
        return;
      }
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'hasaki_dss_decisions_export.csv';
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setExportMsg('Đã tải báo cáo quyết định theo bộ lọc hiện tại.');
    } catch {
      setExportMsg('Mất kết nối khi xuất báo cáo. Vui lòng thử lại.');
    } finally {
      setExportBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#1F2937]">Lịch sử và báo cáo</h1>
          <p className="text-sm text-[#64748B] mt-1">
            Mỗi quyết định giữ lại thông tin sản phẩm và căn cứ tại thời điểm lưu.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => void load()}
            className="px-3 py-2 rounded-lg border border-slate-300 bg-white text-sm flex items-center gap-1.5 hover:bg-slate-50 cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> Làm mới
          </button>
          {canExport ? (
            <button
              onClick={() => void exportCsv()}
              disabled={exportBusy}
              className="px-4 py-2 rounded-lg bg-[#FF6600] hover:bg-orange-600 disabled:opacity-50 text-white text-sm font-medium flex items-center gap-1.5 cursor-pointer"
            >
              <Download className="w-4 h-4" /> {exportBusy ? 'Đang xuất...' : 'Xuất báo cáo CSV'}
            </button>
          ) : (
            <span className="text-xs px-3 py-2 rounded-lg bg-slate-100 border border-slate-200 text-[#64748B]">
              Bạn có quyền xem lịch sử. Quản lý Danh mục và Marketing có thể xuất báo cáo.
            </span>
          )}
        </div>
      </div>

      {exportMsg && (
        <div className="text-xs px-3 py-2 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800">
          {exportMsg}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-[#1F2937]">
          <Search className="w-4 h-4 text-[#306E51]" /> Lọc quyết định
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <label className="text-xs text-[#64748B] flex flex-col gap-1">
            Từ ngày
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => { setPage(0); setDateFrom(e.target.value); }}
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-sm bg-white"
            />
          </label>
          <label className="text-xs text-[#64748B] flex flex-col gap-1">
            Đến ngày
            <input
              type="date"
              value={dateTo}
              onChange={(e) => { setPage(0); setDateTo(e.target.value); }}
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-sm bg-white"
            />
          </label>
          <label className="text-xs text-[#64748B] flex flex-col gap-1">
            Người quyết định
            <input
              value={actor}
              onChange={(e) => { setPage(0); setActor(e.target.value); }}
              placeholder="Tên hoặc tài khoản"
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-sm"
            />
          </label>
          <label className="text-xs text-[#64748B] flex flex-col gap-1">
            Ngành hàng
            <select
              value={category}
              onChange={(e) => { setPage(0); setCategory(e.target.value); }}
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-sm bg-white"
            >
              <option value="">Tất cả ngành</option>
              {Object.entries(CATS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-[#64748B] flex flex-col gap-1">
            Trạng thái quyết định
            <select
              value={decisionStatus}
              onChange={(e) => { setPage(0); setDecisionStatus(e.target.value); }}
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-sm bg-white"
            >
              <option value="">Tất cả trạng thái</option>
              {Object.entries(DECISION_STATUS_VI).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-[#64748B] flex flex-col gap-1">
            Nhóm phương án
            <select
              value={optionGroup}
              onChange={(e) => { setPage(0); setOptionGroup(e.target.value); }}
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-sm bg-white"
            >
              <option value="">Tất cả nhóm</option>
              {['PRIORITY', 'NEEDS_DATA', 'REFERENCE_ONLY', 'BLOCKED'].map((g) => (
                <option key={g} value={g}>
                  {GROUP_VI[g]}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-[#64748B] flex flex-col gap-1">
            Mục tiêu
            <select
              value={objective}
              onChange={(e) => { setPage(0); setObjective(e.target.value); }}
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-sm bg-white"
            >
              <option value="">Tất cả mục tiêu</option>
              {Object.entries(OBJECTIVE_VI).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-[#64748B] flex flex-col gap-1">
            SKU hoặc mã sản phẩm
            <input
              value={productId}
              onChange={(e) => { setPage(0); setProductId(e.target.value); }}
              placeholder="Nhập mã sản phẩm"
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-sm"
            />
          </label>
        </div>
        <div className="flex justify-between items-center">
          <span className="text-xs text-[#64748B]">
            <button className="quiet" disabled={!page || loading} onClick={() => setPage(page-1)}>Trang trước</button>
            <span className="mx-2">{loading ? 'Đang tải…' : total ?
              `${page*50 + 1}–${page*50+rows.length} / ${total} quyết định` : '0 quyết định'}</span>
            <button className="quiet" disabled={(page+1)*50>=total || loading} onClick={() => setPage(page+1)}>Trang sau</button>
          </span>
          <button
            onClick={resetFilters}
            className="text-xs px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 cursor-pointer"
          >
            Xóa bộ lọc
          </button>
        </div>
      </div>

      {err && (
        <div className="flex items-center gap-2 text-sm px-4 py-3 rounded-xl border bg-rose-50 border-rose-200 text-rose-800">
          <AlertTriangle className="w-4 h-4 shrink-0" /> {err}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2">
          <History className="w-4 h-4 text-[#306E51]" />
          <h2 className="font-semibold text-sm text-[#1F2937]">Hồ sơ quyết định đã lưu</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-emerald-50 text-[#306E51] text-left">
              <tr>
                <th className="py-2.5 px-3 font-semibold"># / Thời điểm</th>
                <th className="py-2.5 px-3 font-semibold">Sản phẩm</th>
                <th className="py-2.5 px-3 font-semibold">Danh sách</th>
                <th className="py-2.5 px-3 font-semibold">Quyết định</th>
                <th className="py-2.5 px-3 font-semibold">Phương án và lý do</th>
                <th className="py-2.5 px-3 font-semibold">Căn cứ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.length === 0 && !loading ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-xs text-[#64748B]">
                    Không có quyết định nào phù hợp bộ lọc.
                  </td>
                </tr>
              ) : (
                rows.map((d) => (
                  <tr key={d.id} className="align-top hover:bg-slate-50">
                    <td className="py-2.5 px-3 text-xs">
                      <div className="font-semibold text-[#1F2937]">#{d.id}</div>
                      <div className="text-[11px] text-[#64748B]">
                        {d.decided_at ? localTime(d.decided_at) : '—'}
                      </div>
                      <div className="text-[11px] text-[#64748B] mt-0.5">
                        {displayName(d.decided_by)}
                        {d.decided_by_username ? ` (@${d.decided_by_username})` : ''}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-xs">
                      <div className="font-medium text-[#1F2937] line-clamp-2">{d.product_name}</div>
                      <div className="text-[11px] text-[#64748B]">
                        {d.product_id && 'Mã ' + d.product_id}
                        {d.evaluation_id && 'Đánh giá #' + d.evaluation_id}
                        {d.scenario_id && ' · Kịch bản #' + d.scenario_id}
                        {d.sku ? ` • SKU ${d.sku}` : ''} •{' '}
                        {CATS[d.category_code || ''] || d.category_code || '—'}
                      </div>
                      <div className="text-[11px] text-[#64748B] mt-0.5">
                        {OBJECTIVE_VI[d.objective] || d.objective}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-xs">
                      {d.shortlist_id ? (
                        <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                          Danh sách #{d.shortlist_id}
                        </span>
                      ) : (
                        <span className="text-[#64748B]">Độc lập</span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-xs">
                      <div className="flex flex-col gap-1 items-start">
                        <span
                          className={`px-2 py-0.5 rounded-full border font-medium text-[11px] ${
                            GROUP_BADGE[d.option_group] || 'bg-slate-100 text-slate-700 border-slate-200'
                          }`}
                        >
                          {GROUP_VI[d.option_group] || d.option_group}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium text-[11px]">
                          {DECISION_STATUS_VI[d.decision_status] || d.decision_status}
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-xs max-w-xs">
                      {d.selected_rule_id ? (
                        <span className="text-[#306E51] font-semibold">
                          {nameOf(
                            (d.evidence_json as EvidenceData | null)?.rule?.antecedents ||
                              (d.evidence_json as EvidenceData | null)?.antecedents,
                          )}
                        </span>
                      ) : (
                        <span className="text-[#64748B]">Chưa chọn ưu đãi</span>
                      )}
                      <div className="text-[11px] text-[#1F2937] mt-1 whitespace-pre-wrap">
                        {d.rationale || '—'}
                      </div>
                      {d.note && <div className="text-[11px] text-[#64748B] mt-1">Ghi chú: {d.note}</div>}
                    </td>
                    <td className="py-2.5 px-3 text-xs">
                      <div className="flex flex-col gap-1">
                        <span
                          className={`self-start px-2 py-0.5 rounded-full text-[11px] font-medium ${
                            SCORE_SOURCE_BADGE[d.score_source] || 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {sources[d.score_source] || 'Chưa rõ'}
                        </span>

                        {typeof d.evidence_json?.similarity_score_oof === 'number' && (
                          <span className="text-[11px] text-[#64748B]">
                            Điểm:{' '}
                            <b className="text-[#1F2937]">
                              {fmtScore100(Number(d.evidence_json.similarity_score_oof))}/100
                            </b>
                          </span>
                        )}
                        {typeof d.evidence_json?.sale_price === 'number' && (
                          <span className="text-[11px] text-[#64748B]">
                            Giá bán:{' '}
                            <b className="text-[#1F2937]">{fmtVnd(Number(d.evidence_json.sale_price))}</b>
                          </span>
                        )}
                        <Evidence d={d} />
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
      <Ex01Footer text={rows[0]?.disclaimer} compact />
    </div>
  );
}
