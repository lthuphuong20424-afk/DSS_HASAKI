import { localTime } from './business';
import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Pencil,
  Plus,
  RefreshCw,
  ScrollText,
  Server,
  Trash2,
  Users,
} from 'lucide-react';
import { Ex01Footer } from './ui';

import { API } from '../api';

import { categories, displayName, roles, message, sources } from './business';
import { DECISION_STATUS_VI, GROUP_VI, OBJECTIVE_VI } from './ui';
const labels: Record<string, string> = {
  ...roles,
  ...sources,
  ...categories,
  rule_id: 'Mã phương án',
  DECISION_RECORDED: 'Ghi nhận quyết định',
  SHORTLIST_CREATED: 'Tạo danh sách',
  SHORTLIST_COMMENT_ADDED: 'Gửi bình luận',
  NEW_PRODUCT_EVALUATED: 'Đánh giá sản phẩm mới',
  WHAT_IF_SIMULATED: 'So sánh kịch bản',
  DATA_VERSION_ACTIVATED: 'Kích hoạt dữ liệu',
  DATA_VERSION_ROLLBACK: 'Khôi phục dữ liệu',
  SHORTLIST_DELETED: 'Xóa bản nháp',
  SHORTLIST_ITEM_ADDED: 'Bổ sung sản phẩm',
  SHORTLIST_ITEM_REMOVED: 'Gỡ sản phẩm',
  USER_CREATED: 'Tạo tài khoản',
  USER_UPDATED: 'Cập nhật tài khoản',
  ...DECISION_STATUS_VI,
  ...GROUP_VI,
  ...OBJECTIVE_VI,
  ACTIVE: 'Đang dùng',
  VALIDATED: 'Đã kiểm tra',
  FAILED: 'Lỗi',
  ARCHIVED: 'Đã lưu trữ',
  STAGING: 'Đang chuẩn bị',
  READY: 'Sẵn sàng',
  UNAVAILABLE: 'Chưa khả dụng',
  DEPRECATED: 'Ngừng sử dụng',
  DRAFT: 'Nháp',
  SHARED: 'Đã chia sẻ',
  IN_REVIEW: 'Đang rà soát',
  COMPLETED: 'Đã hoàn tất',
  run_id: 'Đợt dữ liệu',
  model_version: 'Phiên bản mô hình',
  status: 'Trạng thái',
  user_id: 'Mã tài khoản',
  role: 'Vai trò',
  entity_type: 'Đối tượng',
  from: 'Trước',
  to: 'Sau',
  note: 'Ghi chú',
  title: 'Tiêu đề',
  product_id: 'Mã sản phẩm',
  SHORTLIST_CREATE: 'Tạo danh sách',
  SHORTLIST_STATUS_CHANGE: 'Chuyển trạng thái danh sách',
  SHORTLIST_COMMENT: 'Bình luận',
  CREATE_DECISION: 'Lưu quyết định',
  DECISION_CREATE: 'Lưu quyết định',
  LOGIN: 'Đăng nhập',
  USER_CREATE: 'Tạo tài khoản',
  USER_UPDATE: 'Sửa tài khoản',
  Shortlist: 'Danh sách đề xuất',
  DecisionRecord: 'Quyết định',
  decision_status: 'Quyết định',
  option_group: 'Nhóm phương án',
  objective: 'Mục tiêu',
  category_code: 'Ngành hàng',
  shortlist_id: 'Mã danh sách',
  version: 'Phiên bản',
  item_count: 'Số sản phẩm',
  score_source: 'Nguồn điểm',
  cluster_t1: 'Phân khúc',
  cluster_t2: 'Nhóm con',
  selected_rule_id: 'Mã phương án',
  username: 'Tài khoản',
};
function points(n: number | null) {
  return n == null ? '—' : (100 * n).toLocaleString('vi-VN') + ' điểm';
}
function human(n?: string | null) {
  return n ? labels[n] || n.replaceAll('_', ' ') : '—';
}
function DetailList({ data }: { data: unknown }) {
  if (data == null) return <>—</>;
  if (typeof data === 'boolean') return <>{data ? 'Có' : 'Không'}</>;
  if (typeof data !== 'object')
    return (
      <>
        {typeof data === 'string'
          ? displayName(labels[data] || data.replace(/^R_(\d+)$/, 'Phương án $1'))
          : String(data)}
      </>
    );
  return (
    <dl>
      {Object.entries(data).map(([k, v]) => (
        <div key={k}>
          <dt>{Array.isArray(data) ? Number(k) + 1 : human(k)}</dt>
          <dd>{/password|secret|token|credential/i.test(k) ? 'Đã ẩn' : <DetailList data={v} />}</dd>
        </div>
      ))}
    </dl>
  );
}
type RunRow = {
  run_id: string;
  schema_version: string;
  region: string;
  status: string;
  started_at: string | null;
  ended_at: string | null;
  activated_at: string | null;
  manifest?: Record<string, unknown> | null;
};
type ModelRow = {
  model_version: string;
  sklearn_version: string;
  best_threshold_f1: number;
  similarity_p50: number;
  similarity_p75: number;
  status: string;
  is_ready: boolean;
  checksum_sha256: string | null;
  created_at: string | null;
  q80_table?: Record<string, number | null>;
};
type SystemStatus = {
  active_run_id: string;
  runs: RunRow[];
  models: ModelRow[];
  model_status: string;
  flow_b_ready: boolean;
  flow_b_reason: string;
  model_metrics?: Record<string, unknown> | null;
  thresholds: { p50: number | null; p75: number | null };
  security_note?: string;
  disclaimer: string;
};
type UserRow = {
  id: number;
  username: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at?: string | null;
};
type AuditRow = {
  id: number;
  action: string;
  entity_type: string;
  entity_id: string | null;
  actor: string;
  actor_name: string | null;
  detail_json: Record<string, unknown> | null;
  created_at: string | null;
};

const ROLE_VI: Record<string, string> = {
  CATEGORY_MANAGER: 'Quản lý Danh mục',
  MARKETING_MANAGER: 'Quản lý Marketing',
  ADMINISTRATOR: 'Quản trị hệ thống',
};
const RUN_BADGE: Record<string, string> = {
  ACTIVE: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  VALIDATED: 'bg-blue-100 text-blue-800 border-blue-200',
  STAGING: 'bg-amber-100 text-amber-800 border-amber-200',
  ARCHIVED: 'bg-slate-100 text-slate-700 border-slate-200',
  FAILED: 'bg-rose-100 text-rose-800 border-rose-200',
};
const MODEL_BADGE: Record<string, string> = {
  READY: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  UNAVAILABLE: 'bg-rose-100 text-rose-800 border-rose-200',
  DEPRECATED: 'bg-slate-100 text-slate-700 border-slate-200',
};

export default function AdminAndReportsPanel({
  token,
  currentUserId,
}: {
  token: string;
  currentUserId: number;
}) {
  const [tab, setTab] = useState<'data' | 'users' | 'audit'>('data');
  const [msg, setMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  // ── Tab 1: Data & Model ────────────────────────────────────────────────
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [runs, setRuns] = useState<RunRow[]>([]);
  const [models, setModels] = useState<ModelRow[]>([]);
  const [importAction, setImportAction] = useState('import');
  const [artifactsDir, setArtifactsDir] = useState('artifacts_v31');
  const [importRunId, setImportRunId] = useState('');
  const [importModelVersion, setImportModelVersion] = useState('');
  const [activateAfter, setActivateAfter] = useState(true);

  // ── Tab 2: Users ───────────────────────────────────────────────────────
  const [users, setUsers] = useState<UserRow[]>([]);
  const [uName, setUName] = useState('');
  const [fName, setFName] = useState('');
  const [uRole, setURole] = useState('CATEGORY_MANAGER');
  const [uPass, setUPass] = useState('Hasaki@123');
  const [editId, setEditId] = useState<number | null>(null);
  const [editName, setEditName] = useState('');
  const [editRole, setEditRole] = useState('CATEGORY_MANAGER');
  const [editPass, setEditPass] = useState('');

  // ── Tab 3: Audit ───────────────────────────────────────────────────────
  const [logs, setLogs] = useState<AuditRow[]>([]);
  const [auditAction, setAuditAction] = useState('');
  const [auditActor, setAuditActor] = useState('');
  const [auditLimit, setAuditLimit] = useState('100');
  const [auditLoading, setAuditLoading] = useState(false);

  const authHeaders = { Authorization: `Bearer ${token}` };
  const jsonHeaders = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };

  const parseErr = async (r: Response, fallback: string) => {
    try {
      const d = await r.json();
      return message(d.detail, fallback);
    } catch {
      return fallback;
    }
  };

  const loadData = useCallback(async () => {
    const [r1, r2] = await Promise.all([
      fetch(`${API}/api/v1/admin/system-status`, { headers: authHeaders }),
      fetch(`${API}/api/v1/admin/data-runs`, { headers: authHeaders }),
    ]);
    if (r1.ok) setStatus((await r1.json()) as SystemStatus);
    if (r2.ok) {
      const d = await r2.json();
      setRuns(Array.isArray(d.runs) ? d.runs : []);
      setModels(Array.isArray(d.models) ? d.models : []);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  const loadUsers = useCallback(async () => {
    const r = await fetch(`${API}/api/v1/admin/users`, { headers: authHeaders });
    if (r.ok) {
      const d = await r.json();
      setUsers(Array.isArray(d) ? d : []);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  const loadAudit = useCallback(
    async (action = auditAction, actor = auditActor, limit = auditLimit) => {
      const p = new URLSearchParams();
      if (action.trim()) p.set('action', action.trim());
      if (actor.trim()) p.set('actor', actor.trim());
      p.set('limit', limit || '100');
      // Async tải nhật ký kiểm toán; setState chỉ chạy sau khi fetch hoàn tất.
      // oxlint-disable-next-line react/set-state-in-effect
      setAuditLoading(true);
      try {
        const r = await fetch(`${API}/api/v1/admin/audit-logs?${p.toString()}`, { headers: authHeaders });
        if (r.ok) {
          const d = await r.json();
          setLogs(Array.isArray(d) ? d : []);
        }
      } finally {
        setAuditLoading(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [token, auditAction, auditActor, auditLimit],
  );

  useEffect(() => {
    // Async tải dữ liệu quản trị; setState chỉ chạy sau khi fetch hoàn tất.
    // oxlint-disable-next-line react/set-state-in-effect
    void loadData();
    void loadUsers();
    void loadAudit('', '', '100');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadData, loadUsers]);

  // ── Handlers: Data & Model ─────────────────────────────────────────────
  const submitImport = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    const willActivate = activateAfter && ['import', 'activate'].includes(importAction);
    if (
      willActivate &&
      !window.confirm(
        'Kích hoạt bộ dữ liệu này sẽ lưu trữ phiên bản hiện tại. Lịch sử quyết định sẽ được giữ nguyên. Bạn muốn tiếp tục?',
      )
    ) {
      return;
    }
    const payload: Record<string, unknown> = {
      action: importAction,
      artifacts_dir: artifactsDir.trim() || undefined,
      activate: activateAfter,
    };
    if (importRunId.trim()) payload.run_id = importRunId.trim();
    if (importModelVersion.trim()) payload.model_version = importModelVersion.trim();
    setBusy(true);
    try {
      const r = await fetch(`${API}/api/v1/admin/data-versions/import`, {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify(payload),
      });
      const d = await r.json();
      if (!r.ok) {
        setMsg({ type: 'err', text: d.detail || 'Không nạp được dữ liệu.' });
        await loadData();
        return;
      }
      setMsg({
        type: 'ok',
        text: 'Đã xử lý phiên bản ' + d.run_id + ' · ' + human(d.status),
      });
      await loadData();
    } finally {
      setBusy(false);
    }
  };

  const rollbackRun = async (runId: string) => {
    if (!window.confirm(`Dùng lại đợt dữ liệu ${runId}?`)) return;
    setMsg(null);
    setBusy(true);
    try {
      const r = await fetch(`${API}/api/v1/admin/data-versions/import`, {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({ action: 'rollback', run_id: runId }),
      });
      const d = await r.json();
      if (!r.ok) {
        setMsg({ type: 'err', text: d.detail || 'Không khôi phục được phiên bản.' });
        return;
      }
      setMsg({ type: 'ok', text: d.message || `Đã kích hoạt lại ${runId}.` });
      await loadData();
    } finally {
      setBusy(false);
    }
  };

  // ── Handlers: Users ────────────────────────────────────────────────────
  const createUser = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    const r = await fetch(`${API}/api/v1/admin/users`, {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({ username: uName.trim(), full_name: fName.trim(), role: uRole, password: uPass }),
    });
    if (!r.ok) {
      setMsg({ type: 'err', text: await parseErr(r, 'Lỗi tạo tài khoản.') });
      return;
    }
    const d = await r.json();
    setUName('');
    setFName('');
    setMsg({ type: 'ok', text: `Đã tạo tài khoản ${d.username} (${ROLE_VI[d.role] || d.role}).` });
    await loadUsers();
  };

  const startEditUser = (u: UserRow) => {
    setEditId(u.id);
    setEditName(u.full_name.replace(/\s*\(demo\)/gi, ''));
    setEditRole(u.role);
    setEditPass('');
    setMsg(null);
  };

  const saveEditUser = async (e: FormEvent) => {
    e.preventDefault();
    if (editId == null) return;
    setMsg(null);
    const payload: Record<string, unknown> = { full_name: editName.trim() };
    if (editId !== currentUserId) payload.role = editRole;
    if (editPass.trim()) payload.password = editPass;
    const r = await fetch(`${API}/api/v1/admin/users/${editId}`, {
      method: 'PATCH',
      headers: jsonHeaders,
      body: JSON.stringify(payload),
    });
    if (!r.ok) {
      setMsg({ type: 'err', text: await parseErr(r, 'Lỗi cập nhật tài khoản.') });
      return;
    }
    setEditId(null);
    setMsg({ type: 'ok', text: 'Đã cập nhật tài khoản.' });
    await loadUsers();
  };

  const toggleUser = async (u: UserRow) => {
    setMsg(null);
    const r = await fetch(`${API}/api/v1/admin/users/${u.id}/toggle-active`, {
      method: 'PATCH',
      headers: authHeaders,
    });
    if (!r.ok) {
      setMsg({ type: 'err', text: await parseErr(r, 'Không thể đổi trạng thái tài khoản.') });
      return;
    }
    const d = await r.json();
    setMsg({ type: 'ok', text: `Tài khoản ${u.username} đã ${d.is_active ? 'mở khóa' : 'bị khóa'}.` });
    await loadUsers();
  };

  const deleteUser = async (u: UserRow) => {
    if (
      !window.confirm(
        `Xóa tài khoản ${u.username}? Nếu tài khoản đã gắn lịch sử quyết định, hệ thống sẽ khóa thay vì xóa.`,
      )
    ) {
      return;
    }
    setMsg(null);
    const r = await fetch(`${API}/api/v1/admin/users/${u.id}`, {
      method: 'DELETE',
      headers: authHeaders,
    });
    if (!r.ok) {
      setMsg({ type: 'err', text: await parseErr(r, 'Không thể xóa tài khoản.') });
      return;
    }
    const d = await r.json();
    setMsg({
      type: 'ok',
      text: d.soft_deleted
        ? `Tài khoản ${u.username} đã gắn lịch sử nghiệp vụ → đã khóa , không xóa dữ liệu lịch sử.`
        : `Đã xóa tài khoản ${u.username}.`,
    });
    if (editId === u.id) setEditId(null);
    await loadUsers();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#1F2937]">Quản trị hệ thống</h1>
          <p className="text-sm text-[#64748B] mt-1">
            Quản lý dữ liệu, mô hình, tài khoản và nhật ký hoạt động.
          </p>
        </div>
        {status && (
          <div className="flex flex-wrap gap-2">
            <span className="text-xs px-3 py-1.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800">
              Đợt dữ liệu · <b className="font-mono">{status.active_run_id}</b>
            </span>
            <span
              className={`text-xs px-3 py-1.5 rounded-full border font-semibold ${
                status.model_status === 'READY'
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : 'bg-rose-50 border-rose-200 text-rose-800'
              }`}
            >
              Mô hình · {human(status.model_status)}
            </span>
          </div>
        )}
      </div>

      <div className="flex flex-wrap bg-white border border-slate-200 rounded-lg p-1 gap-1 w-fit">
        {[
          { id: 'data' as const, label: 'Dữ liệu và mô hình', icon: Database },
          { id: 'users' as const, label: 'Người dùng', icon: Users },
          { id: 'audit' as const, label: 'Nhật ký hoạt động', icon: ScrollText },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => {
                setTab(t.id);
                setMsg(null);
                if (t.id === 'audit') void loadAudit();
              }}
              className={`px-4 py-2 text-xs rounded-md flex items-center gap-1.5 cursor-pointer ${
                tab === t.id ? 'bg-[#306E51] text-white font-medium' : 'text-[#64748B] hover:bg-slate-50'
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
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
          <span className="break-words">{msg.text}</span>
        </div>
      )}

      {tab === 'data' && (
        <div className="space-y-4">
          {status && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="bg-white rounded-xl border border-slate-200 p-4">
                <div className="text-xs text-[#64748B]">Đánh giá trực tiếp</div>
                <div className="mt-1 flex items-center gap-2">
                  <span
                    className={`text-sm font-semibold ${
                      status.flow_b_ready ? 'text-emerald-700' : 'text-rose-700'
                    }`}
                  >
                    {status.flow_b_ready ? 'Sẵn sàng' : 'Không khả dụng'}
                  </span>
                </div>
                <div className="hint">
                  {status.flow_b_ready
                    ? 'Có thể đánh giá sản phẩm và so sánh kịch bản.'
                    : message(status.flow_b_reason, 'Kiểm tra phiên bản mô hình.')}
                </div>
              </div>
              <div className="bg-white rounded-xl border border-slate-200 p-4">
                <div className="text-xs text-[#64748B]">Ngưỡng tương đồng</div>
                <div className="mt-1 text-sm font-semibold text-[#1F2937] tabular-nums">
                  Trung bình từ {points(status.thresholds.p50)} · Cao từ {points(status.thresholds.p75)}
                </div>
                <div className="text-[11px] text-[#64748B] mt-1">Thang điểm từ 0 đến 100</div>
              </div>
              <div className="bg-white rounded-xl border border-slate-200 p-4">
                <div className="text-xs text-[#64748B]">Tệp mô hình</div>
                <div className="text-[11px] text-[#1F2937] mt-1">
                  Chỉ sử dụng tệp mô hình đã được xác minh trên máy chủ. Không tải mô hình qua trình duyệt.
                </div>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="font-semibold text-sm flex items-center gap-2 text-[#306E51]">
                  <Server className="w-4 h-4" /> Các đợt dữ liệu
                </div>
                <button
                  onClick={() => void loadData()}
                  className="text-xs px-2 py-1 rounded border border-slate-300 flex items-center gap-1 hover:bg-slate-50 cursor-pointer"
                >
                  <RefreshCw className="w-3 h-3" /> Làm mới
                </button>
              </div>
              <div className="space-y-2">
                {runs.map((r) => (
                  <div key={r.run_id} className="text-xs border border-slate-200 rounded-lg p-3 space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[#1F2937]">{r.run_id}</span>
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`px-2 py-0.5 rounded-full border font-medium ${
                            RUN_BADGE[r.status] || 'bg-slate-100 text-slate-700 border-slate-200'
                          }`}
                        >
                          {human(r.status)}
                        </span>
                        {['ARCHIVED', 'VALIDATED'].includes(r.status) && (
                          <button
                            onClick={() => void rollbackRun(r.run_id)}
                            disabled={busy}
                            className="px-2 py-0.5 rounded border border-orange-300 text-[#FF6600] hover:bg-orange-50 disabled:opacity-50 cursor-pointer"
                          >
                            Kích hoạt lại
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="text-[#64748B]">
                      Cấu trúc {r.schema_version} · Khu vực {r.region}
                      {r.activated_at ? ` • Kích hoạt: ${localTime(r.activated_at)}` : ''}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
              <div className="font-semibold text-sm flex items-center gap-2 text-[#306E51]">
                <Server className="w-4 h-4" /> Mô hình đã huấn luyện
              </div>
              <div className="space-y-2">
                {models.map((m) => (
                  <div
                    key={m.model_version}
                    className="text-xs border border-slate-200 rounded-lg p-3 space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[#1F2937]">
                        {m.model_version} • scikit-learn {m.sklearn_version}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-full border font-medium ${
                          MODEL_BADGE[m.status] || 'bg-slate-100 text-slate-700 border-slate-200'
                        }`}
                      >
                        {human(m.status)}
                      </span>
                    </div>
                    <div className="text-[#64748B]">
                      Ngưỡng F1 {m.best_threshold_f1} · P50 {points(m.similarity_p50)} · P75{' '}
                      {points(m.similarity_p75)}
                    </div>
                    <div className="text-[#64748B] break-all">
                      Checksum SHA-256: <span className="font-mono">{m.checksum_sha256 || '—'}</span>
                    </div>
                    {m.q80_table && Object.keys(m.q80_table).length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {Object.entries(m.q80_table).map(([cat, v]) => (
                          <span key={cat} className="px-1.5 py-0.5 rounded bg-slate-100 text-[#1F2937]">
                            {categories[cat] || cat} · {v ?? 'Chưa rõ'}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>

          <form onSubmit={submitImport} className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div>
              <div className="font-semibold text-sm text-[#1F2937]">Nạp và kiểm tra dữ liệu</div>
              <p className="text-xs text-[#64748B] mt-1">
                Hệ thống kiểm tra tệp dữ liệu và phiên bản mô hình trước khi kích hoạt. Nếu xảy ra lỗi, phiên
                bản đang dùng được giữ nguyên.
              </p>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
              <label className="text-xs text-[#64748B] flex flex-col gap-1">
                Hành động
                <select
                  value={importAction}
                  onChange={(e) => setImportAction(e.target.value)}
                  className="border border-slate-300 rounded-lg px-2 py-2 text-sm bg-white"
                >
                  <option value="import">Nạp và kiểm tra</option>
                  <option value="stage">Nạp để kiểm tra</option>
                  <option value="validate">Chỉ kiểm tra</option>
                </select>
              </label>
              <label className="text-xs text-[#64748B] flex flex-col gap-1">
                Thư mục dữ liệu và mô hình
                <input
                  value={artifactsDir}
                  onChange={(e) => setArtifactsDir(e.target.value)}
                  placeholder="artifacts_v31 hoặc đường dẫn tuyệt đối"
                  className="border border-slate-300 rounded-lg px-2 py-2 text-sm"
                />
              </label>
              <label className="text-xs text-[#64748B] flex flex-col gap-1">
                Mã đợt dữ liệu (tùy chọn)
                <input
                  value={importRunId}
                  onChange={(e) => setImportRunId(e.target.value)}
                  placeholder="Tự nhận từ tệp thông tin"
                  className="border border-slate-300 rounded-lg px-2 py-2 text-sm"
                />
              </label>
              <label className="text-xs text-[#64748B] flex flex-col gap-1">
                Phiên bản mô hình (tùy chọn)
                <input
                  value={importModelVersion}
                  onChange={(e) => setImportModelVersion(e.target.value)}
                  placeholder="Tự nhận từ mô hình"
                  className="border border-slate-300 rounded-lg px-2 py-2 text-sm"
                />
              </label>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="flex items-center gap-2 text-xs text-[#1F2937]">
                <input
                  type="checkbox"
                  checked={activateAfter}
                  onChange={(e) => setActivateAfter(e.target.checked)}
                />{' '}
                Kích hoạt sau khi kiểm tra và lưu trữ bản cũ
              </label>
              <button
                type="submit"
                disabled={busy}
                className="px-4 py-2 rounded-lg bg-[#306E51] hover:bg-[#255740] disabled:opacity-50 text-white text-sm font-medium cursor-pointer"
              >
                {busy ? 'Đang xử lý...' : 'Thực hiện'}
              </button>
            </div>
            {status?.model_metrics && (
              <details className="text-xs text-[#64748B]">
                <summary className="cursor-pointer text-[#306E51]">Xem chỉ số đánh giá mô hình</summary>
                <div className="audit-details">
                  <DetailList data={status.model_metrics} />
                </div>
              </details>
            )}
          </form>
        </div>
      )}

      {tab === 'users' && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
            <div className="font-semibold text-sm flex items-center gap-2 text-[#1F2937]">
              <Users className="w-4 h-4 text-[#306E51]" /> Tạo tài khoản mới
            </div>
            <form onSubmit={createUser} className="grid grid-cols-1 md:grid-cols-5 gap-2">
              <input
                value={uName}
                onChange={(e) => setUName(e.target.value)}
                placeholder="Tên tài khoản"
                className="text-sm border border-slate-300 rounded-lg px-3 py-2"
                required
              />
              <input
                value={fName}
                onChange={(e) => setFName(e.target.value)}
                placeholder="Họ tên"
                className="text-sm border border-slate-300 rounded-lg px-3 py-2"
                required
              />
              <select
                value={uRole}
                onChange={(e) => setURole(e.target.value)}
                className="text-sm border border-slate-300 rounded-lg px-2 py-2 bg-white"
              >
                <option value="CATEGORY_MANAGER">Quản lý Danh mục</option>
                <option value="MARKETING_MANAGER">Quản lý Marketing</option>
                <option value="ADMINISTRATOR">Quản trị hệ thống</option>
              </select>
              <input
                value={uPass}
                onChange={(e) => setUPass(e.target.value)}
                placeholder="Mật khẩu (≥ 6 ký tự)"
                className="text-sm border border-slate-300 rounded-lg px-3 py-2"
                required
              />
              <button
                type="submit"
                className="px-3 py-2 rounded-lg bg-[#306E51] text-white text-sm flex items-center justify-center gap-1 cursor-pointer hover:bg-[#255740]"
              >
                <Plus className="w-4 h-4" /> Tạo tài khoản
              </button>
            </form>
          </div>

          {editId != null && (
            <form
              onSubmit={saveEditUser}
              className="bg-amber-50 rounded-xl border border-amber-200 p-4 space-y-3"
            >
              <div className="font-semibold text-sm text-[#1F2937]">
                Sửa tài khoản #{editId}
                {editId === currentUserId ? ' (đang đăng nhập — không thể tự hạ quyền/tự khóa)' : ''}
              </div>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
                <input
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  placeholder="Họ tên"
                  className="text-sm border border-slate-300 rounded-lg px-3 py-2 bg-white"
                  required
                />
                <select
                  value={editRole}
                  onChange={(e) => setEditRole(e.target.value)}
                  disabled={editId === currentUserId}
                  className="text-sm border border-slate-300 rounded-lg px-2 py-2 bg-white disabled:bg-slate-100"
                >
                  <option value="CATEGORY_MANAGER">Quản lý Danh mục</option>
                  <option value="MARKETING_MANAGER">Quản lý Marketing</option>
                  <option value="ADMINISTRATOR">Quản trị hệ thống</option>
                </select>
                <input
                  type="password"
                  value={editPass}
                  onChange={(e) => setEditPass(e.target.value)}
                  placeholder="Mật khẩu mới (bỏ trống = giữ nguyên)"
                  className="text-sm border border-slate-300 rounded-lg px-3 py-2 bg-white"
                />
                <div className="flex gap-2">
                  <button
                    type="submit"
                    className="px-3 py-2 rounded-lg bg-[#306E51] text-white text-sm cursor-pointer hover:bg-[#255740]"
                  >
                    Lưu thay đổi
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditId(null)}
                    className="px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white cursor-pointer"
                  >
                    Hủy
                  </button>
                </div>
              </div>
            </form>
          )}

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-emerald-50 text-[#306E51] text-left">
                  <tr>
                    <th className="py-2.5 px-3 font-semibold">ID</th>
                    <th className="py-2.5 px-3 font-semibold">Tài khoản</th>
                    <th className="py-2.5 px-3 font-semibold">Họ tên</th>
                    <th className="py-2.5 px-3 font-semibold">Vai trò</th>
                    <th className="py-2.5 px-3 font-semibold text-center">Trạng thái</th>
                    <th className="py-2.5 px-3 font-semibold text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => {
                    const isSelf = u.id === currentUserId;
                    return (
                      <tr key={u.id} className="hover:bg-slate-50">
                        <td className="py-2 px-3 text-xs tabular-nums">{u.id}</td>
                        <td className="py-2 px-3 font-mono text-xs">
                          {u.username}
                          {isSelf && (
                            <span className="ml-2 px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 font-sans">
                              Bạn
                            </span>
                          )}
                        </td>
                        <td className="py-2 px-3 text-sm">{displayName(u.full_name)}</td>
                        <td className="py-2 px-3 text-xs">{ROLE_VI[u.role] || u.role}</td>
                        <td className="py-2 px-3 text-center">
                          <span
                            className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${
                              u.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                            }`}
                          >
                            {u.is_active ? 'Đang hoạt động' : 'Đã khóa'}
                          </span>
                        </td>
                        <td className="py-2 px-3">
                          <div className="flex justify-end gap-1.5">
                            <button
                              onClick={() => startEditUser(u)}
                              className="text-xs px-2 py-1 rounded border border-slate-300 hover:bg-slate-50 flex items-center gap-1 cursor-pointer"
                            >
                              <Pencil className="w-3 h-3" /> Sửa
                            </button>
                            <button
                              onClick={() => void toggleUser(u)}
                              disabled={isSelf}
                              title={isSelf ? 'Không thể tự khóa tài khoản đang đăng nhập' : undefined}
                              className="text-xs px-2 py-1 rounded border border-slate-300 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                            >
                              {u.is_active ? 'Khóa' : 'Mở khóa'}
                            </button>
                            <button
                              onClick={() => void deleteUser(u)}
                              disabled={isSelf}
                              title={isSelf ? 'Không thể tự xóa tài khoản đang đăng nhập' : undefined}
                              className="text-xs px-2 py-1 rounded border border-rose-200 text-rose-700 hover:bg-rose-50 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1 cursor-pointer"
                            >
                              <Trash2 className="w-3 h-3" /> Xóa
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
          <p className="text-xs text-[#64748B]">
            Hệ thống sẽ khóa tài khoản đã có lịch sử hoạt động để giữ lại các quyết định và trao đổi.
          </p>
        </div>
      )}

      {tab === 'audit' && (
        <div className="space-y-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void loadAudit(auditAction, auditActor, auditLimit);
            }}
            className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-end gap-2"
          >
            <label className="text-xs text-[#64748B] flex flex-col gap-1">
              Hành động (chứa)
              <input
                value={auditAction}
                onChange={(e) => setAuditAction(e.target.value)}
                placeholder="VD: DATA_VERSION, USER, DECISION"
                className="border border-slate-300 rounded-lg px-2 py-2 text-sm w-52"
              />
            </label>
            <label className="text-xs text-[#64748B] flex flex-col gap-1">
              Người thực hiện
              <input
                value={auditActor}
                onChange={(e) => setAuditActor(e.target.value)}
                placeholder="VD: admin"
                className="border border-slate-300 rounded-lg px-2 py-2 text-sm w-44"
              />
            </label>
            <label className="text-xs text-[#64748B] flex flex-col gap-1">
              Giới hạn
              <select
                value={auditLimit}
                onChange={(e) => setAuditLimit(e.target.value)}
                className="border border-slate-300 rounded-lg px-2 py-2 text-sm bg-white"
              >
                {['50', '100', '200', '500'].map((v) => (
                  <option key={v} value={v}>
                    {v} bản ghi
                  </option>
                ))}
              </select>
            </label>
            <button
              type="submit"
              disabled={auditLoading}
              className="px-4 py-2 rounded-lg bg-[#306E51] hover:bg-[#255740] disabled:opacity-50 text-white text-sm font-medium cursor-pointer"
            >
              {auditLoading ? 'Đang tải...' : 'Lọc nhật ký'}
            </button>
            <span className="text-xs text-[#64748B] ml-auto">{logs.length} sự kiện</span>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="overflow-x-auto max-h-[32rem]">
              <table className="w-full text-xs">
                <thead className="bg-emerald-50 text-[#306E51] text-left sticky top-0">
                  <tr>
                    <th className="py-2 px-3 font-semibold">Thời điểm</th>
                    <th className="py-2 px-3 font-semibold">Người thực hiện</th>
                    <th className="py-2 px-3 font-semibold">Hành động</th>
                    <th className="py-2 px-3 font-semibold">Đối tượng</th>
                    <th className="py-2 px-3 font-semibold">Chi tiết</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logs.length === 0 && !auditLoading ? (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-[#64748B]">
                        Không có sự kiện phù hợp bộ lọc.
                      </td>
                    </tr>
                  ) : (
                    logs.map((l) => (
                      <tr key={l.id} className="align-top hover:bg-slate-50">
                        <td className="py-2 px-3 text-[#64748B] whitespace-nowrap">
                          {l.created_at ? localTime(l.created_at) : '—'}
                        </td>
                        <td className="py-2 px-3">
                          <b className="text-[#1F2937]">{displayName(l.actor)}</b>
                          {l.actor_name ? (
                            <span className="text-[#64748B]"> • {displayName(l.actor_name)}</span>
                          ) : null}
                        </td>
                        <td className="py-2 px-3">
                          <span className="px-2 py-0.5 rounded bg-slate-100 text-[#1F2937] font-medium">
                            {human(l.action)}
                          </span>
                        </td>
                        <td className="py-2 px-3 text-[#64748B]">
                          {human(l.entity_type)}
                          {l.entity_id ? ` #${l.entity_id}` : ''}
                        </td>
                        <td className="py-2 px-3 max-w-md">
                          {l.detail_json ? (
                            <details>
                              <summary className="cursor-pointer text-[#306E51]">Xem chi tiết</summary>
                              <div className="audit-details">
                                <DetailList data={l.detail_json} />
                              </div>
                            </details>
                          ) : (
                            <span className="text-[#64748B]">—</span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      <Ex01Footer text={status?.disclaimer} compact />
    </div>
  );
}
