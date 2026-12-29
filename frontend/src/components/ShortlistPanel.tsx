import { ProductImage } from './ProductImage';
import { localTime } from './business';
import { sources, roles, segmentName, categories, scopeName, nameOf, displayName, message } from './business';
import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import {
  Plus,
  CheckCircle2,
  ArrowRight,
  History,
  AlertTriangle,
  Trash2,
  MessageSquare,
  X,
  Lock,
} from 'lucide-react';
import {
  DECISION_STATUS_VI,
  Ex01Footer,
  GROUP_BADGE,
  MATCH_VI,
  GROUP_VI,
  OBJECTIVE_VI,
  OptionGroups,
  ScoreBadge,
  fmtScore100,
  fmtVnd,
} from './ui';
import type { OptionsPayload } from './ui';

import { API } from '../api';

type ShortlistSummary = {
  id: number;
  title: string;
  status: string;
  status_label?: string;
  version: number;
  item_count: number;
  created_by?: string | null;
};
type ShortlistItem = {
  decision_version: number;
  has_question: boolean;
  awaiting_reply: boolean;
  product_id: string;
  sku?: string | null;
  product_name: string;
  category_code: string | null;
  stock_status: string | null;
  sale_price_num: number | null;
  market_price_num: number | null;
  similarity_score_oof: number | null;
  similarity_score_100: number | null;
  similarity_level: string | null;
  mkt_note: string | null;
  item_status: string;
};
type ShortlistComment = {
  kind: string;
  round: number;
  id: number;
  product_id: string | null;
  body: string;
  author: string;
  author_username?: string | null;
  author_role: string | null;
  created_at: string | null;
};
type ShortlistDetail = {
  can_decide: boolean;
  can_comment: boolean;
  pending_count: number;
  review_round: number;
  assignee: string | null;
  id: number;
  title: string;
  status: string;
  status_label: string;
  note: string | null;
  version: number;
  run_id: string;
  created_by: string | null;
  items: ShortlistItem[];
  comments: ShortlistComment[];
  allowed_next: { status: string; label: string }[];
  can_edit_items: boolean;
  items_locked: boolean;
};
type DecisionRow = {
  id: number;
  product_id: string | null;
  evaluation_id: number | null;
  sku?: string | null;
  product_name: string;
  category_code?: string | null;
  shortlist_id: number | null;
  run_id: string;
  model_version: string;
  score_source: string;
  option_group: string;
  decision_status: string;
  selected_rule_id: string | null;
  rationale: string | null;
  decided_by: string;
  evidence_json?: { rule?: { antecedents?: string }; antecedents?: string };
  decided_at: string | null;
};
type EvalPayload = OptionsPayload & {
  run_id: string;
  model_version: string;
  product_id: string;
  product_name: string;
  cluster_t1: number | null;
  cluster_t2: string | null;
  stock_status: string;
  similarity_level: string | null;
  score_source: string | null;
};

const STATUS_BADGE: Record<string, string> = {
  DRAFT: 'bg-slate-100 text-slate-700',
  SHARED: 'bg-blue-100 text-blue-800',
  IN_REVIEW: 'bg-amber-100 text-amber-800',
  NEEDS_INFO: 'bg-orange-100 text-orange-800',
  COMPLETED: 'bg-emerald-100 text-emerald-800',
  ARCHIVED: 'bg-slate-200 text-slate-600',
};
const STATUS_VI: Record<string, string> = {
  DRAFT: 'Nháp',
  SHARED: 'Đã chia sẻ',
  IN_REVIEW: 'Đang rà soát',
  NEEDS_INFO: 'Cần bổ sung',
  COMPLETED: 'Hoàn tất',
  ARCHIVED: 'Lưu trữ',
};
const ITEM_STATUS_BADGE: Record<string, string> = {
  PENDING: 'bg-slate-100 text-slate-700',
  IN_REVIEW: 'bg-amber-100 text-amber-800',
  NEEDS_INFO: 'bg-orange-100 text-orange-800',
  DECIDED: 'bg-emerald-100 text-emerald-800',
  REJECTED: 'bg-rose-100 text-rose-800',
  ON_HOLD: 'bg-sky-100 text-sky-800',
};
const ITEM_STATUS_VI: Record<string, string> = {
  PENDING: 'Chờ xử lý',
  IN_REVIEW: 'Đang rà soát',
  NEEDS_INFO: 'Cần bổ sung',
  DECIDED: 'Đã chốt',
  REJECTED: 'Từ chối',
  ON_HOLD: 'Tạm giữ',
};
const FLOW_STEPS = ['DRAFT', 'SHARED', 'IN_REVIEW', 'NEEDS_INFO', 'COMPLETED', 'ARCHIVED'];

export default function ShortlistPanel({ token, role }: { token: string; role: string }) {
  const isCat = role === 'CATEGORY_MANAGER';
  const isAdmin = role === 'ADMINISTRATOR';
  const [receivers, setReceivers] = useState<{id:number;username:string;name:string}[]>([]);
  const [receiver, setReceiver] = useState('');
  const [lists, setLists] = useState<ShortlistSummary[]>([]);
  const [selected, setSelected] = useState<ShortlistDetail | null>(null);
  const [decisions, setDecisions] = useState<DecisionRow[]>([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [addSkuId, setAddSkuId] = useState('');
  const [commentBody, setCommentBody] = useState('');
  const [commentProduct, setCommentProduct] = useState('');
  const [msg, setMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Decision modal
  const [decisionItem, setDecisionItem] = useState<ShortlistItem | null>(null);
  const [evalData, setEvalData] = useState<EvalPayload | null>(null);
  const [evalLoading, setEvalLoading] = useState(false);
  const [decBusy, setDecBusy] = useState(false);
  const [decForm, setDecForm] = useState({
    objective: 'PROMOTION_SELECTION',
    option_group: 'PRIORITY',
    decision_status: 'ON_HOLD',
    selected_rule_id: '',
    rationale: '',
    note: '',
  });

  const authHeaders = useCallback(() => ({ Authorization: `Bearer ${token}` }), [token]);
  const jsonHeaders = useCallback(
    () => ({ Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }),
    [token],
  );

  const loadAll = useCallback(async () => {
    const h = authHeaders();
    if (isCat) {
      const resp = await fetch(API + '/api/v1/marketing-assignees', {headers:h});
      if (resp.ok) {
        const people = await resp.json();
        setReceivers(people);
        if (people.length === 1) setReceiver(String(people[0].id));
      }
    }
    const [r1, r2] = await Promise.all([
      fetch(`${API}/api/v1/shortlists`, { headers: h }),
      fetch(`${API}/api/v1/decisions?limit=30`, { headers: h }),
    ]);
    const l = await r1.json();
    const d = await r2.json();
    if (Array.isArray(l)) setLists(l);
    if (Array.isArray(d)) setDecisions(d);
  }, [authHeaders, isCat]);

  const loadDetail = useCallback(
    async (id: number) => {
      const r = await fetch(`${API}/api/v1/shortlists/${id}`, { headers: authHeaders() });
      const d = await r.json();
      if (!r.ok) {
        setMsg({ type: 'err', text: message(d.detail, 'Không tải được chi tiết danh sách.') });
        return null;
      }
      setCommentProduct('');
      setCommentBody('');
      setSelected(d);
      return d as ShortlistDetail;
    },
    [authHeaders],
  );

  useEffect(() => {
    // Async tải dữ liệu từ API bên ngoài; setState chỉ chạy sau khi fetch hoàn tất.
    // oxlint-disable-next-line react/set-state-in-effect
    if (!isAdmin) void loadAll();
  }, [loadAll, isAdmin]);

  const parseErr = async (r: Response, fallback: string) => {
    try {
      const d = await r.json();
      return message(d.detail, fallback);
    } catch {
      return fallback;
    }
  };

  const createShortlist = async (e: FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setMsg(null);
    const r = await fetch(`${API}/api/v1/shortlists`, {
      method: 'POST',
      headers: jsonHeaders(),
      body: JSON.stringify({ title: newTitle.trim(), product_ids: [] }),
    });
    const d = await r.json();
    if (!r.ok) return setMsg({ type: 'err', text: message(d.detail, 'Không tạo được danh sách.') });
    setNewTitle('');
    setMsg({ type: 'ok', text: `Đã tạo danh sách "${d.title}" (trạng thái Nháp).` });
    await loadAll();
    await loadDetail(d.id);
  };

  const addSku = async () => {
    if (!selected || !addSkuId.trim()) return;
    setMsg(null);
    const r = await fetch(`${API}/api/v1/shortlists/${selected.id}/items`, {
      method: 'POST',
      headers: jsonHeaders(),
      body: JSON.stringify({ product_id: addSkuId.trim(), expected_version: selected.version }),
    });
    if (!r.ok) return setMsg({ type: 'err', text: await parseErr(r, 'Lỗi thêm SKU.') });
    setAddSkuId('');
    setMsg({ type: 'ok', text: 'Đã thêm SKU vào bản nháp.' });
    await loadDetail(selected.id);
    await loadAll();
  };

  const removeSku = async (it: ShortlistItem) => {
    if (!selected) return;
    setMsg(null);
    const r = await fetch(
      `${API}/api/v1/shortlists/${selected.id}/items/${encodeURIComponent(it.product_id)}?expected_version=${selected.version}`,
      { method: 'DELETE', headers: authHeaders() },
    );
    if (!r.ok) return setMsg({ type: 'err', text: await parseErr(r, 'Lỗi xóa SKU khỏi danh sách.') });
    setMsg({ type: 'ok', text: `Đã xóa SKU ${it.sku} khỏi danh sách.` });
    await loadDetail(selected.id);
    await loadAll();
  };

  const deleteShortlist = async () => {
    if (!selected) return;
    if (!window.confirm(`Xóa danh sách nháp "${selected.title}"?`)) return;
    setMsg(null);
    const r = await fetch(`${API}/api/v1/shortlists/${selected.id}?expected_version=${selected.version}`, {
      method: 'DELETE',
      headers: authHeaders(),
    });
    if (!r.ok) return setMsg({ type: 'err', text: await parseErr(r, 'Không thể xóa danh sách.') });
    const deletedId = selected.id;
    setSelected(null);
    setMsg({ type: 'ok', text: `Đã xóa danh sách #${deletedId}.` });
    await loadAll();
  };

  const moveStatus = async (newStatus: string) => {
    if (!selected) return;
    setMsg(null);
    const r = await fetch(`${API}/api/v1/shortlists/${selected.id}/status`, {
      method: 'PATCH',
      headers: jsonHeaders(),
      body: JSON.stringify({ new_status: newStatus, expected_version: selected.version, assignee_id: newStatus === 'SHARED' ? Number(receiver) : null }),
    });
    const d = await r.json();
    if (!r.ok) {
      setMsg({ type: 'err', text: message(d.detail, 'Không thể chuyển trạng thái.') });
      if (r.status === 409) await loadDetail(selected.id);
      return;
    }
    setMsg({ type: 'ok', text: `Đã chuyển sang trạng thái: ${d.status_label} (v${d.version}).` });
    setCommentProduct('');
    await loadDetail(selected.id);
    await loadAll();
  };

  const assignLegacy = async () => {
    if (!selected || !receiver) return;
    const res = await fetch(API + '/api/v1/shortlists/' + selected.id + '/assignee', {
      method:'PATCH', headers:jsonHeaders(),
      body:JSON.stringify({assignee_id:Number(receiver),expected_version:selected.version})
    });
    if (!res.ok) setMsg({type:'err',text:await parseErr(res,'Chưa giao được danh sách.')});
    await loadDetail(selected.id);
    await loadAll();
  };

  const sendComment = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected || !commentBody.trim()) return;
    setMsg(null);
    const kind = !commentProduct ? 'COMMENT' : isCat ? 'REPLY' : 'QUESTION';
    const payload: Record<string, unknown> = { body: commentBody.trim(), kind, expected_version:selected.version };
    if (commentProduct) payload.product_id = commentProduct;
    const r = await fetch(`${API}/api/v1/shortlists/${selected.id}/comments`, {
      method: 'POST',
      headers: jsonHeaders(),
      body: JSON.stringify(payload),
    });
    if (!r.ok) return setMsg({ type: 'err', text: await parseErr(r, 'Lỗi gửi bình luận.') });
    setCommentBody('');
    setMsg({ type: 'ok', text: kind === 'QUESTION' ? 'Đã ghi câu hỏi. Bấm Yêu cầu bổ sung khi đã hỏi đủ SKU.' :
      kind === 'REPLY' ? 'Đã ghi phản hồi. Trả lời đủ rồi bấm Gửi lại Marketing.' : 'Đã gửi bình luận.' });
    await loadDetail(selected.id);
  };

  const openDecision = async (it: ShortlistItem) => {
    setMsg(null);
    if (!selected?.can_decide) return;
    setDecisionItem(it);
    setEvalData(null);
    setEvalLoading(true);
    setDecForm({
      objective: 'PROMOTION_SELECTION',
      option_group: 'PRIORITY',
      decision_status: 'ON_HOLD',
      selected_rule_id: '',
      rationale: '',
      note: '',
    });
    try {
      const r = await fetch(`${API}/api/v1/engine/evaluate/${encodeURIComponent(it.product_id)}?view=promotion&shortlist_id=${selected.id}`, {
        headers: authHeaders(),
      });
      const d = await r.json();
      if (!r.ok) {
        setEvalData(null);
        setMsg({ type: 'err', text: message(d.detail, 'Không tải được gợi ý phương án cho SKU.') });
      } else {
        const payload = d as EvalPayload;
        setEvalData(payload);
        const counts = payload.counts || {};
        const firstGroup = ['PRIORITY', 'NEEDS_DATA', 'REFERENCE_ONLY', 'BLOCKED'].find(
          (g) => (counts[g] || 0) > 0,
        );
        if (firstGroup) setDecForm((f) => ({ ...f, option_group: firstGroup }));
      }
    } finally {
      setEvalLoading(false);
    }
  };

  const submitDecision = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected?.can_decide || !decisionItem || !evalData || evalData.product_id !== decisionItem.product_id ||
        !decForm.selected_rule_id || evalData.run_id !== selected.run_id) return;
    if (!decForm.rationale.trim()) {
      setMsg({ type: 'err', text: 'Vui lòng nhập lý do để lưu quyết định.' });
      return;
    }
    setDecBusy(true);
    setMsg(null);
    try {
      const r = await fetch(`${API}/api/v1/decisions`, {
        method: 'POST',
        headers: jsonHeaders(),
        body: JSON.stringify({
          product_id: decisionItem.product_id,
          shortlist_id: selected.id,
          objective: decForm.objective,
          option_group: decForm.option_group,
          decision_status: decForm.decision_status,
          selected_rule_id: decForm.selected_rule_id || null,
          expected_version: selected.version,
          expected_item_version: decisionItem.decision_version,
          expected_model_version: evalData.model_version,
          expected_run_id: evalData.run_id,
          rationale: decForm.rationale.trim(),
          note: decForm.note.trim() || null,
        }),
      });
      const d = await r.json();
      if (!r.ok) {
        if (r.status === 409) {
          setDecisionItem(null);
          await loadDetail(selected.id);
        }
        setMsg({ type: 'err', text: message(d.detail, 'Lỗi lưu quyết định.') });
        return;
      }
      setMsg({
        type: 'ok',
        text: `Đã lưu quyết định #${d.id} cho sản phẩm ${decisionItem.product_id} · ${DECISION_STATUS_VI[d.decision_status]}.`,
      });
      setDecisionItem(null);
      await loadDetail(selected.id);
      await loadAll();
    } finally {
      setDecBusy(false);
    }
  };

  if (isAdmin) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-5 text-sm text-[#64748B]">
        Chỉ quản lý danh mục và marketing có quyền phối hợp ra quyết định.
      </div>
    );
  }

  const filteredLists = lists.filter((s) => !statusFilter || s.status === statusFilter);
  const optionChoices = evalData?.options || [];
  const groupedChoices = (['PRIORITY', 'NEEDS_DATA', 'REFERENCE_ONLY', 'BLOCKED'] as string[]).map((g) => ({
    group: g,
    options: optionChoices.filter((o) => o.option_group === g),
  }));
  const legacy = isCat && selected && !selected.assignee && ['SHARED','IN_REVIEW','NEEDS_INFO'].includes(selected.status);
  const missingQuestion = selected?.status === 'NEEDS_INFO' && !selected.items.some(it => it.has_question);
  const currentStepIndex = FLOW_STEPS.indexOf(selected?.status || '');

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#1F2937]">Danh sách đề xuất</h1>
        <p className="text-sm text-[#64748B] mt-1">
          Thêm sản phẩm còn hàng vào bản nháp, sau đó chia sẻ để Marketing rà soát. Sau khi chia sẻ, các bên
          có thể trao đổi và lưu quyết định.
        </p>
      </div>

      {msg && (
        <div
          className={`flex items-center gap-2 text-sm px-4 py-3 rounded-xl border ${
            msg.type === 'ok'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          {msg.type === 'ok' ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <AlertTriangle className="w-4 h-4 shrink-0" />
          )}
          {msg.text}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-semibold text-[#1F2937]">Các đợt rà soát</h2>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="text-xs border border-slate-300 rounded-lg px-2 py-1 bg-white"
            >
              <option value="">Tất cả trạng thái</option>
              {FLOW_STEPS.map((s) => (
                <option key={s} value={s}>
                  {STATUS_VI[s]}
                </option>
              ))}
            </select>
          </div>
          {isCat && (
            <form onSubmit={createShortlist} className="flex gap-2">
              <input
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="Tên đợt rà soát mới..."
                className="flex-1 min-w-0 text-sm border border-slate-300 rounded-lg px-3 py-1.5"
              />
              <button
                type="submit"
                className="px-3 py-1.5 rounded-lg bg-[#306E51] text-white text-sm flex items-center gap-1 cursor-pointer shrink-0"
              >
                <Plus className="w-4 h-4" /> Tạo
              </button>
            </form>
          )}
          {!isCat && (
            <p className="text-[11px] text-[#64748B]">
              Chọn danh sách đã chia sẻ để rà soát và trao đổi với bộ phận Danh mục.
            </p>
          )}
          <div className="space-y-2">
            {filteredLists.length === 0 ? (
              <p className="text-xs text-[#64748B]">Chưa có danh sách nào.</p>
            ) : (
              filteredLists.map((s) => (
                <button
                  key={s.id}
                  onClick={() => {
                    setCommentProduct('');
                    void loadDetail(s.id);
                  }}
                  className={`w-full text-left p-3 rounded-lg border transition cursor-pointer ${
                    selected?.id === s.id
                      ? 'border-[#306E51] bg-emerald-50'
                      : 'border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-sm text-[#1F2937] line-clamp-1">{s.title}</span>
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-full shrink-0 ${STATUS_BADGE[s.status] || 'bg-slate-100'}`}
                    >
                      {s.status_label || STATUS_VI[s.status] || s.status}
                    </span>
                  </div>
                  <div className="text-xs text-[#64748B] mt-1">
                    #{s.id} • {s.item_count} SKU • Phiên bản v{s.version}
                    {s.created_by ? ` • ${displayName(s.created_by)}` : ''}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 space-y-4">
          {!selected ? (
            <p className="text-sm text-[#64748B]">
              Chọn một danh sách để xem sản phẩm, trao đổi và lưu quyết định.
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-3">
                <div>
                  <h2 className="text-lg font-bold text-[#1F2937]">{selected.title}</h2>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Trạng thái: <b>{selected.status_label}</b> • Phiên bản v{selected.version} • Chủ sở hữu:{' '}
                    {displayName(selected.created_by) || '—'}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {(selected.can_edit_items || legacy) && (
                    <label className="text-xs">Người nhận Marketing
                      <select aria-label="Người nhận Marketing" value={receiver}
                        className="ml-2 rounded-lg border px-2 py-2" onChange={e => setReceiver(e.target.value)}>
                        <option value="">{receivers.length ? 'Chọn người nhận' : 'Chưa có tài khoản hoạt động'}</option>
                        {receivers.map(r => <option key={r.id} value={r.id}>{r.name} ({r.username})</option>)}
                      </select>
                    </label>
                  )}
                  {legacy && <button className="action" disabled={!receiver} onClick={assignLegacy}>Giao người nhận</button>}
                  <button className="quiet" onClick={() => { void loadAll(); void loadDetail(selected.id); }}>Tải lại</button>
                  {selected.allowed_next.map((n) => (
                    <button
                      key={n.status}
                      disabled={n.status === 'SHARED' && !receiver}
                      onClick={() => moveStatus(n.status)}
                      className="text-xs px-3 py-1.5 rounded-lg bg-[#FF6600] text-white font-medium flex items-center gap-1 hover:bg-orange-600 cursor-pointer"
                    >
                      {{
                        SHARED: 'Chia sẻ với Marketing',
                        IN_REVIEW: selected.status === 'NEEDS_INFO' ? 'Gửi lại Marketing' : 'Bắt đầu rà soát',
                        NEEDS_INFO: 'Yêu cầu bổ sung',
                        COMPLETED: 'Hoàn tất',
                        ARCHIVED: 'Lưu trữ',
                        DRAFT: 'Trở về nháp',
                      }[n.status] || n.label}
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  ))}
                  {selected.can_edit_items && (
                    <button
                      onClick={deleteShortlist}
                      className="text-xs px-3 py-1.5 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 flex items-center gap-1 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Xóa nháp
                    </button>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {FLOW_STEPS.map((st, idx) => (
                  <span
                    key={st}
                    className={`text-[11px] px-2 py-1 rounded-full border ${
                      st === selected.status
                        ? `${STATUS_BADGE[st]} border-current font-semibold`
                        : idx < currentStepIndex && (st !== 'NEEDS_INFO' || selected.review_round > 1)
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-100'
                          : 'bg-white text-slate-400 border-slate-200'
                    }`}
                  >
                    {idx + 1}. {STATUS_VI[st]}
                  </span>
                ))}
              </div>

              <div className="text-sm rounded-lg border p-3 space-y-1" role="status">
                <p>Đợt {selected.run_id} · Vòng {selected.review_round}
                  {selected.assignee && ' · Marketing ' + selected.assignee}</p>
                {selected.status === 'DRAFT' && <p>{selected.items.length ?
                  'Kiểm tra SKU và chọn người nhận trước khi chia sẻ.' : 'Thêm ít nhất một SKU còn hàng để có thể chia sẻ.'}</p>}
                {selected.status === 'SHARED' && <p>Danh sách đã chia sẻ. Chờ người nhận bắt đầu rà soát.</p>}
                {selected.status === 'NEEDS_INFO' && <p>{missingQuestion ?
                  'Hồ sơ cũ chưa có câu hỏi theo SKU. Marketing cần ghi câu hỏi để Danh mục phản hồi.' : selected.pending_count ?
                  'Danh mục cần trả lời ' + selected.pending_count + ' SKU ở phần trao đổi.' :
                  'Đã ghi nhận phản hồi. Chủ danh sách có thể gửi lại Marketing.'}</p>}
                {selected.status === 'IN_REVIEW' && <p>{selected.pending_count ?
                  'Đã ghi câu hỏi. Marketing bấm Yêu cầu bổ sung để chuyển cho Danh mục.' :
                  'Chốt từng SKU hoặc đặt câu hỏi ở phần trao đổi. Tạm giữ cũng là kết quả cuối.'}</p>}
                {['COMPLETED','ARCHIVED'].includes(selected.status) &&
                  <p><Lock className="inline w-4 h-4" /> Đã khóa quyết định và trao đổi của danh sách này.</p>}
              </div>

              {selected.can_edit_items && (
                <div className="flex gap-2">
                  <input
                    value={addSkuId}
                    onChange={(e) => setAddSkuId(e.target.value)}
                    placeholder="Nhập SKU hoặc mã sản phẩm còn hàng"
                    className="flex-1 text-sm border border-slate-300 rounded-lg px-3 py-2"
                  />
                  <button
                    onClick={addSku}
                    className="px-4 py-2 rounded-lg bg-[#306E51] text-white text-sm cursor-pointer hover:bg-[#255740]"
                  >
                    Thêm SKU
                  </button>
                </div>
              )}

              <div className="overflow-x-auto">
                <table className="short-products w-full text-sm">
                  <thead className="bg-emerald-50 text-[#306E51] text-left">
                    <tr>
                      <th className="py-2 px-3">SKU / Sản phẩm</th>
                      <th className="py-2 px-3 text-center">Kho</th>
                      <th className="py-2 px-3 text-right">Tương đồng</th>
                      <th className="py-2 px-3 text-center">Kết quả</th>
                      <th className="py-2 px-3 text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selected.items.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="py-4 text-center text-xs text-[#64748B]">
                          Chưa có SKU nào trong danh sách.
                        </td>
                      </tr>
                    ) : (
                      selected.items.map((it) => (
                        <tr key={it.product_id}>
                          <td className="py-2.5 px-3">
<div className="sku-photo-row"><ProductImage item={it} /><div className="sku-caption">
                            <div className="font-medium text-[#1F2937] line-clamp-1">{it.product_name}</div>
                            <div className="text-xs text-[#64748B]">
                              Mã: {it.product_id}
                              {it.sku ? ` • SKU: ${it.sku}` : ''} •{' '}
                              {categories[it.category_code || ''] || '—'}
                            </div>
                            {it.mkt_note && (
                              <div className="text-[11px] text-amber-700 mt-0.5">{it.mkt_note}</div>
                            )}
                          </div></div>
</td>
                          <td className="py-2.5 px-3 text-center text-xs font-medium">
                            <span
                              className={`px-2 py-0.5 rounded-full ${
                                it.stock_status === 'IN_STOCK'
                                  ? 'bg-emerald-100 text-emerald-800'
                                  : 'bg-rose-100 text-rose-800'
                              }`}
                            >
                              {it.stock_status === 'IN_STOCK'
                                ? 'Còn hàng'
                                : it.stock_status === 'OUT_OF_STOCK'
                                  ? 'Hết hàng'
                                  : 'Chưa rõ'}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-right">
                            <ScoreBadge
                              score={it.similarity_score_oof}
                              level={it.similarity_level}
                              size="sm"
                            />
                          </td>
                          <td className="py-2.5 px-3 text-center">
                            <span
                              className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${
                                ITEM_STATUS_BADGE[it.item_status] || 'bg-slate-100 text-slate-700'
                              }`}
                            >
                              {ITEM_STATUS_VI[it.item_status] || it.item_status}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-right">
                            <div className="flex justify-end gap-1.5">
                              {selected.can_decide && !['DECIDED','REJECTED','ON_HOLD'].includes(it.item_status) && (<button
                                onClick={() => openDecision(it)}
                                className="text-xs px-2.5 py-1 rounded border border-[#306E51] text-[#306E51] hover:bg-emerald-50 cursor-pointer"
                              >
                                Chốt quyết định
                              </button>)}
                              {selected.can_edit_items && (
                                <button
                                  onClick={() => removeSku(it)}
                                  title="Xóa SKU khỏi danh sách nháp"
                                  className="p-1 rounded border border-rose-200 text-rose-600 hover:bg-rose-50 cursor-pointer"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              <div className="border-t border-slate-100 pt-4 space-y-3">
                <div className="flex items-center gap-2">
                  <MessageSquare className="w-4 h-4 text-[#306E51]" />
                  <h3 className="font-semibold text-sm text-[#1F2937]">
                    Trao đổi và yêu cầu bổ sung ({selected.comments.length})
                  </h3>
                </div>
                {selected.comments.length === 0 ? (
                  <p className="text-xs text-[#64748B]">Chưa có bình luận nào.</p>
                ) : (
                  <div className="space-y-2">
                    {selected.comments.map((c) => (
                      <div key={c.id} className="text-xs border border-slate-100 rounded-lg p-3 bg-slate-50">
                        <div className="flex flex-wrap justify-between gap-2 text-[#64748B]">
                          <span>
                            <b>{displayName(c.author)}</b> · {roles[c.author_role || '']} ·{' '}
                            {c.kind === 'QUESTION' ? 'Câu hỏi' : c.kind === 'REPLY' ? 'Phản hồi' : 'Trao đổi'}
                            {c.round > 0 && ' · Vòng ' + c.round}
                            {c.product_id && ' · SKU ' + (selected.items.find(it => it.product_id === c.product_id)?.sku || c.product_id)}
                          </span>
                          <span>{c.created_at ? localTime(c.created_at) : ''}</span>
                        </div>
                        <div className="mt-1 text-[#1F2937] whitespace-pre-wrap">{c.body}</div>
                      </div>
                    ))}
                  </div>
                )}
                {selected.can_comment && (
                  <form onSubmit={sendComment} className="space-y-2">
                    <div className="flex flex-wrap gap-2">
                      <select
                        value={commentProduct}
                        onChange={(e) => setCommentProduct(e.target.value)}
                        className="text-xs border border-slate-300 rounded-lg px-2 py-2 bg-white"
                      >
                        <option value="">Bình luận chung</option>
                        {selected.items.filter(it => isCat ?
                          selected.status === 'NEEDS_INFO' && it.awaiting_reply :
                          (selected.status === 'IN_REVIEW' || missingQuestion) && !it.has_question &&
                          !['DECIDED','REJECTED','ON_HOLD'].includes(it.item_status)).map((it) => (
                          <option key={it.product_id} value={it.product_id}>
                            {isCat ? 'Trả lời' : 'Hỏi'} SKU {it.sku} — {it.product_name.slice(0, 36)}
                          </option>
                        ))}
                      </select>
                      <input
                        value={commentBody}
                        onChange={(e) => setCommentBody(e.target.value)}
                        placeholder="Nhập nội dung trao đổi / yêu cầu bổ sung..."
                        className="flex-1 min-w-48 text-sm border border-slate-300 rounded-lg px-3 py-2"
                      />
                      <button
                        type="submit"
                        className="px-4 py-2 rounded-lg bg-[#306E51] text-white text-sm cursor-pointer hover:bg-[#255740]"
                      >
                        {commentProduct ? (isCat ? 'Gửi phản hồi' : 'Ghi câu hỏi') : 'Gửi bình luận'}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5">
        <div className="flex items-center gap-2 mb-3">
          <History className="w-4 h-4 text-[#306E51]" />
          <h2 className="font-semibold text-[#1F2937]">Quyết định gần đây</h2>
        </div>
        {decisions.length === 0 ? (
          <p className="text-xs text-[#64748B]">Chưa có quyết định nào được lưu.</p>
        ) : (
          <div className="space-y-2">
            {decisions.map((d) => (
              <div
                key={d.id}
                className="text-xs border border-slate-100 rounded-lg p-3 flex flex-wrap justify-between gap-2"
              >
                <div>
                  <span className="font-semibold text-[#1F2937]">{d.product_name}</span>{' '}
                  <span className="text-[#64748B]">
                    ({d.product_id ? 'Mã ' + d.product_id : 'Đánh giá #' + d.evaluation_id}
                    {d.sku ? ` • SKU ${d.sku}` : ''}) — {d.rationale || '—'}
                  </span>
                  <div className="text-[11px] text-[#64748B] mt-0.5">
                    {d.shortlist_id ? 'Danh sách #' + d.shortlist_id : 'Độc lập'} · {sources[d.score_source] || 'Chưa rõ nguồn điểm'} ·{' '}
                    {d.selected_rule_id
                      ? nameOf(d.evidence_json?.rule?.antecedents || d.evidence_json?.antecedents)
                      : 'Chưa chọn ưu đãi'}
                  </div>
                </div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span
                    className={`px-2 py-0.5 rounded-full border font-medium ${
                      GROUP_BADGE[d.option_group] || 'bg-slate-100 text-slate-700 border-slate-200'
                    }`}
                  >
                    {GROUP_VI[d.option_group] || d.option_group}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                    {DECISION_STATUS_VI[d.decision_status] || d.decision_status}
                  </span>
                  <span className="text-[#64748B]">{displayName(d.decided_by)}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <Ex01Footer compact />

      {decisionItem && (
        <div className="fixed inset-0 bg-black/30 flex justify-center items-start overflow-auto p-4 z-50">
          <div className="w-full max-w-3xl bg-white rounded-2xl shadow-xl border border-slate-200 my-6">
            <div className="p-4 border-b border-slate-200 flex justify-between items-start gap-3">
              <ProductImage item={decisionItem} kind="detail" />
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold text-[#306E51]">Chốt quyết định</div>
                <h2 className="font-bold text-[#1F2937] mt-0.5">{decisionItem.product_name}</h2>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Mã {decisionItem.product_id}
                  {decisionItem.sku ? ` • SKU ${decisionItem.sku}` : ''} • Giá bán{' '}
                  {fmtVnd(decisionItem.sale_price_num)} • Giá gốc {fmtVnd(decisionItem.market_price_num)} •
                  danh sách #{selected?.id} (v{selected?.version})
                </p>
              </div>
              <button
                onClick={() => setDecisionItem(null)}
                className="p-1 rounded hover:bg-slate-100 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={submitDecision} className="p-4 space-y-4 max-h-[75vh] overflow-auto">
              {msg?.type === 'err' && (
                <p className="alert" role="alert">
                  {msg.text}
                </p>
              )}
              <div className="rounded-xl border border-slate-200 p-3">
                <div className="text-xs font-semibold text-[#1F2937] mb-2">
                  Gợi ý phương án hiện tại của SKU
                </div>
                {evalLoading ? (
                  <p className="text-xs text-[#64748B]">Đang đối chiếu ưu đãi…</p>
                ) : !evalData ? (
                  <p className="text-xs text-[#64748B]">
                    Chưa tải được phương án. Đóng cửa sổ và thử lại trước khi chốt.
                  </p>
                ) : (
                  <details>
                    <summary className="cursor-pointer text-xs text-[#306E51] font-medium">
                      Xem {evalData.options?.length ?? 0} phương án — điểm{' '}
                      {fmtScore100(decisionItem.similarity_score_oof)}/100,{' '}
                      {segmentName(evalData.cluster_t1, evalData.cluster_t2)}
                    </summary>
                    <div className="mt-3">
                      <OptionGroups payload={evalData} />
                    </div>
                  </details>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <label className="text-xs text-[#64748B] flex flex-col gap-1">
                  Mục tiêu quyết định
                  <select
                    value={decForm.objective}
                    onChange={(e) => setDecForm({ ...decForm, objective: e.target.value })}
                    className="border border-slate-300 rounded-lg px-2 py-2 text-sm text-[#1F2937] bg-white"
                  >
                    {Object.entries(OBJECTIVE_VI).filter(([k]) => !['NEW_PRODUCT_EVALUATION','WHAT_IF_ANALYSIS'].includes(k)).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-xs text-[#64748B] flex flex-col gap-1">
                  Trạng thái quyết định
                  <select
                    value={decForm.decision_status}
                    onChange={(e) => setDecForm({ ...decForm, decision_status: e.target.value })}
                    className="border border-slate-300 rounded-lg px-2 py-2 text-sm text-[#1F2937] bg-white"
                  >
                    {Object.entries(DECISION_STATUS_VI).filter(([k]) => k !== 'NEEDS_INFO').map(([k, v]) => (
                      <option
                        disabled={k === 'SELECTED' && (decForm.option_group !== 'PRIORITY' || !decForm.selected_rule_id)}
                        key={k}
                        value={k}
                      >
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-xs text-[#64748B] flex flex-col gap-1">
                  Nhóm phương án
                  <select
                    value={decForm.option_group} disabled
                    className="border border-slate-300 rounded-lg px-2 py-2 text-sm text-[#1F2937] bg-white"
                  >
                    {['PRIORITY', 'NEEDS_DATA', 'REFERENCE_ONLY', 'BLOCKED'].map((g) => (
                      <option key={g} value={g}>
                        {GROUP_VI[g]}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-xs text-[#64748B] flex flex-col gap-1">
                  Hình thức khuyến mãi
                  <select
                    value={decForm.selected_rule_id}
                    onChange={(e) => {
                      const rid = e.target.value;
                      const found = optionChoices.find((o) => o.rule_id === rid);
                      setDecForm((f) => ({
                        ...f,
                        selected_rule_id: rid,
                        option_group: found ? found.option_group : f.option_group,
                        decision_status: 'ON_HOLD',
                      }));
                    }}
                    className="border border-slate-300 rounded-lg px-2 py-2 text-sm text-[#1F2937] bg-white"
                  >
                    <option value="">— Chưa chọn ưu đãi —</option>
                    {groupedChoices.map(
                      ({ group, options }) =>
                        options.length > 0 && (
                          <optgroup key={group} label={GROUP_VI[group] || group}>
                            {options.map((o) => (
                              <option key={o.rule_id} value={o.rule_id}>
                                {o.rule_id.replace('R_', 'Ưu đãi ')} · {nameOf(o.antecedents)} · {scopeName(o.scope)} · {MATCH_VI[o.match_status]}
                              </option>
                            ))}
                          </optgroup>
                        ),
                    )}
                  </select>
                </label>
              </div>
              <label className="text-xs text-[#64748B] flex flex-col gap-1">
                {decForm.selected_rule_id && decForm.option_group !== 'PRIORITY' &&
                  <span className="block mb-2">Phương án chưa đủ điều kiện chọn. Hãy tạm giữ hoặc từ chối.</span>}
                Lý do quyết định *
                <textarea
                  value={decForm.rationale}
                  onChange={(e) => setDecForm({ ...decForm, rationale: e.target.value })}
                  rows={3}
                  placeholder="Nêu rõ căn cứ chọn/từ chối/tạm giữ và điều kiện ngân sách/nguồn lực..."
                  className="border border-slate-300 rounded-lg px-3 py-2 text-sm text-[#1F2937]"
                />
              </label>
              <label className="text-xs text-[#64748B] flex flex-col gap-1">
                Ghi chú bổ sung
                <input
                  value={decForm.note}
                  onChange={(e) => setDecForm({ ...decForm, note: e.target.value })}
                  className="border border-slate-300 rounded-lg px-3 py-2 text-sm text-[#1F2937]"
                />
              </label>
              <div className="text-[11px] text-[#64748B] bg-slate-50 border border-slate-200 rounded-lg p-3">
                Quyết định được lưu kèm căn cứ tại thời điểm chốt. Phương án bị chặn chỉ có thể tạm giữ, từ
                chối hoặc yêu cầu bổ sung.
              </div>
              <Ex01Footer compact />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setDecisionItem(null)}
                  className="px-4 py-2 rounded-lg border border-slate-300 text-sm cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={decBusy || evalLoading || !evalData || !decForm.selected_rule_id || !decForm.rationale.trim()
                    || (decForm.decision_status === 'SELECTED' && decForm.option_group !== 'PRIORITY')}
                  className="px-4 py-2 rounded-lg bg-[#306E51] text-white text-sm font-medium disabled:opacity-50 cursor-pointer"
                >
                  {decBusy ? 'Đang lưu...' : 'Lưu quyết định'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
