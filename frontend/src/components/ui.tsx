/* oxlint-disable react/only-export-components */
import type { ReactNode } from 'react';
import { explain, nameOf, pct, scopeName } from './business';
import { Info } from 'lucide-react';

export const EX01_TEXT =
  'Số liệu dựa trên snapshot Hasaki.vn ngày 24–25/12/2026; mô hình hỗ trợ phân tích tương đồng & đồng xuất hiện thống kê, không phải dự báo doanh số hay kết luận nhân quả.';

export const GROUP_ORDER = ['BLOCKED', 'REFERENCE_ONLY', 'NEEDS_DATA', 'PRIORITY'] as const;

export const GROUP_VI: Record<string, string> = {
  BLOCKED: 'Bị chặn',
  REFERENCE_ONLY: 'Tham khảo',
  NEEDS_DATA: 'Thiếu dữ liệu',
  PRIORITY: 'Ưu tiên xem xét',
};

export const GROUP_BADGE: Record<string, string> = {
  PRIORITY: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  NEEDS_DATA: 'bg-amber-100 text-amber-800 border-amber-200',
  REFERENCE_ONLY: 'bg-slate-100 text-slate-700 border-slate-200',
  BLOCKED: 'bg-rose-100 text-rose-800 border-rose-200',
};

export const GROUP_BAR: Record<string, string> = {
  PRIORITY: 'bg-emerald-500',
  NEEDS_DATA: 'bg-amber-500',
  REFERENCE_ONLY: 'bg-slate-400',
  BLOCKED: 'bg-rose-500',
};

export const MATCH_VI: Record<string, string> = {
  MATCHED: 'Đã khớp đủ điều kiện',
  CANDIDATE: 'Cần thay đổi ưu đãi',
  CONDITIONAL: 'Có điều kiện (thiếu dữ liệu)',
  NOT_APPLICABLE: 'Không áp dụng',
};

export const QUALITY_VI: Record<string, string> = {
  MAIN_RULE: 'Đủ mẫu phân tích',
  EXPLORATORY: 'Mẫu thăm dò',
};

export const STABILITY_VI: Record<string, string> = {
  STABLE_ON_TEST: 'Ổn định khi kiểm tra',
  DIRECTION_FLIP_ON_TEST: 'Đảo chiều khi kiểm tra',
};

export const WARNING_VI: Record<string, string> = {
  LOW_SAMPLE: 'Mẫu nhỏ',
  DATA_MISSING: 'Thiếu dữ liệu',
  NEEDS_MANAGER_CONFIRMATION: 'Cần xác nhận ngân sách',
};

export const LEVEL_VI: Record<string, string> = {
  HIGH: 'Cao',
  MEDIUM: 'Trung bình',
  LOW: 'Thấp',
  UNSCORED: 'Chưa chấm điểm',
};

export const DECISION_STATUS_VI: Record<string, string> = {
  SELECTED: 'Đã chọn',
  REJECTED: 'Từ chối',
  ON_HOLD: 'Tạm giữ',
  NEEDS_INFO: 'Cần bổ sung',
};

export const OBJECTIVE_VI: Record<string, string> = {
  PORTFOLIO_ANALYSIS: 'Phân tích danh mục',
  POTENTIAL_SKU_DISCOVERY: 'Khám phá SKU tiềm năng',
  PROMOTION_SELECTION: 'Lựa chọn khuyến mãi',
  NEW_PRODUCT_EVALUATION: 'Đánh giá sản phẩm mới',
  WHAT_IF_ANALYSIS: 'So sánh kịch bản',
};

export type EvalOption = {
  rule_id: string;
  sample_count?: number | null;
  seller_count?: number | null;
  scope?: string | null;
  category_code?: string | null;
  strategy?: string | null;
  antecedents: string;
  consequents?: string | null;
  support?: number | null;
  confidence?: number | null;
  lift: number;
  test_lift: number | null;
  rule_tier?: string | null;
  rule_quality?: string | null;
  test_stability?: string | null;
  test_validation_status?: string | null;
  test_validation?: string | null;
  match_status: string;
  feasibility?: string | null;
  option_group: string;
  option_group_label?: string | null;
  rank_in_group?: number | null;
  reason: string;
  required_change?: string | null;
  warnings?: string[];
  missing_fields?: string[];
  unmet_fields?: string[];
  matched_fields?: string[];
};

export type OptionsPayload = {
  options?: EvalOption[];
  option_groups?: Record<string, EvalOption[]>;
  groups?: Record<string, EvalOption[]>;
  counts?: Record<string, number>;
  group_order?: string[];
  group_labels?: Record<string, string>;
  empty_message?: string | null;
};

export function fmtVnd(n: number | null | undefined): string {
  if (n == null) return 'Chưa có';
  return `${Math.round(n).toLocaleString('vi-VN')}đ`;
}

export function fmtNumber(n: number | null | undefined, digits = 2): string {
  if (n == null) return '—';
  return n.toFixed(digits).replace('.', ',');
}

export function fmtScore100(score: number | null | undefined): string {
  if (score == null) return '—';
  return (score * 100).toFixed(1).replace('.', ',');
}

export function fmtFlag(v: boolean | null | undefined): string {
  if (v == null) return 'Chưa rõ';
  return v ? 'Có' : 'Không';
}

export function scoreTooltip(score: number | null | undefined): string {
  if (score == null) return 'Chưa có điểm tương đồng.';
  return 'Mức tương đồng với nhóm bán chạy. Trung bình từ 19,35 điểm, cao từ 36,17 điểm. Thang điểm từ 0 đến 100.';
}

export function Ex01Footer({ text, compact = false }: { text?: string | null; compact?: boolean }) {
  return (
    <footer className={'disclaimer' + (compact ? ' compact' : '')}>
      <Info size={15} />
      <span>{text || EX01_TEXT}</span>
    </footer>
  );
}

export function ScoreBadge({
  score,
  level,
  size = 'md',
}: {
  score: number | null | undefined;
  level?: string | null;
  size?: 'sm' | 'md' | 'lg';
}) {
  const title = scoreTooltip(score);
  const color =
    level === 'HIGH'
      ? 'bg-orange-100 text-[#FF6600] border-orange-200'
      : level === 'MEDIUM'
        ? 'bg-amber-50 text-amber-700 border-amber-200'
        : 'bg-slate-100 text-slate-700 border-slate-200';
  const font = size === 'lg' ? 'text-3xl' : size === 'sm' ? 'text-[11px]' : 'text-xs';
  const pad = size === 'sm' ? 'px-2 py-0.5' : 'px-2.5 py-1';
  return (
    <span
      title={title}
      className={`inline-flex items-baseline gap-1 rounded-full border font-semibold tabular-nums cursor-help ${color} ${pad} ${font}`}
    >
      {fmtScore100(score)}
      <span className="text-[10px] font-normal opacity-80">/100</span>
      {level && <span className="text-[10px] font-normal opacity-80">• {LEVEL_VI[level] || level}</span>}
    </span>
  );
}

export function MatchBadge({ status }: { status: string }) {
  const cls =
    status === 'MATCHED'
      ? 'bg-emerald-100 text-emerald-800'
      : status === 'CANDIDATE'
        ? 'bg-sky-100 text-sky-800'
        : status === 'CONDITIONAL'
          ? 'bg-amber-100 text-amber-800'
          : 'bg-slate-100 text-slate-600';
  return (
    <span className={`inline-block px-2 py-0.5 rounded-full text-[11px] font-medium ${cls}`}>
      {MATCH_VI[status] || status}
    </span>
  );
}

export function OptionCard({ option: o }: { option: EvalOption }) {
  const quality = o.rule_quality || o.rule_tier || '';
  const stable = o.test_validation || o.test_validation_status || o.test_stability || '';
  return (
    <article className="evidence-card">
      <div className="row-between">
        <strong>{nameOf(o.antecedents)}</strong>
        <MatchBadge status={o.match_status} />
      </div>
      <p>
        {scopeName(o.scope)} · {QUALITY_VI[quality]} · {STABILITY_VI[stable]}
      </p>
      <p>{explain(o)}</p>
      <details>
        <summary>Căn cứ thống kê</summary>
        <dl className="facts">
          <dt>Tỷ lệ bán chạy trong mẫu</dt>
          <dd>{pct(o.confidence)}</dd>
          {o.sample_count != null && (
            <>
              <dt>Số bán chạy / Cỡ mẫu</dt>
              <dd>
                {o.seller_count} / {o.sample_count}
              </dd>
            </>
          )}
          <dt>Tỷ lệ vừa có ưu đãi vừa bán chạy</dt>
          <dd>{pct(o.support)}</dd>
          <dt>So với mức chung</dt>
          <dd>{fmtNumber(o.lift)} lần</dd>
          <dt>So với mức chung khi kiểm tra</dt>
          <dd>{o.test_lift == null ? '—' : fmtNumber(o.test_lift) + ' lần'}</dd>
        </dl>
      </details>
    </article>
  );
}
export function OptionGroups({ payload }: { payload: OptionsPayload }) {
  const groups = payload.option_groups || payload.groups;
  const options = payload.options || [];
  const ordered = [...GROUP_ORDER].reverse();
  if (!options.length && !Object.values(groups || {}).some((g) => g.length))
    return <p className="hint">Chưa có phương án phù hợp với sản phẩm.</p>;
  return (
    <div className="group-stack">
      {ordered.map((g) => {
        const items = groups?.[g] || options.filter((o) => o.option_group === g);
        return (
          <details
            key={g}
            className={'group-block ' + g.toLowerCase()}
            open={g === 'PRIORITY' && items.length > 0}
          >
            <summary>
              {GROUP_VI[g]} <b>{items.length}</b>
            </summary>
            {items.length === 0 ? (
              <p className="hint">Không có phương án trong nhóm này.</p>
            ) : (
              items.map((o) => <OptionCard key={o.rule_id} option={o} />)
            )}
          </details>
        );
      })}
    </div>
  );
}

export function InfoRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[11px] text-[#64748B]">{label}</span>
      <span className="text-xs font-medium text-[#1F2937] break-words">{children}</span>
    </div>
  );
}
