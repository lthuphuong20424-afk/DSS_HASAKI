import { ProductImage } from './ProductImage';
import { useEffect, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import {
  ArrowLeftRight,
  ArrowUpDown,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Info,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { API } from '../api';
import {
  DECISION_STATUS_VI,
  Ex01Footer,
  fmtScore100,
  fmtVnd,
  GROUP_VI,
  OptionCard,
  QUALITY_VI,
  STABILITY_VI,
  scoreTooltip,
} from './ui';
import type { EvalOption } from './ui';
import { categories, explain, message, nameOf, nextAction, normalized, pct, scopeName } from './business';
import './promo.css';

type Product = {
  product_id: string;
  sku: string;
  category_code: string;
  product_name: string;
  brand_name?: string;
  stock_status: string;
  sale_price_num: number | null;
};
type Analysis = Product & {
  market_price_num: number | null;
  options: EvalOption[];
  small_sample_warning: boolean;
  run_id: string;
  model_version: string;
  score_source?: string;
  similarity_score_oof: number | null;
  disclaimer: string;
};
type Props = { token: string; initialId: string; onChoose: (id: string) => void };
const keys = ['PRIORITY', 'NEEDS_DATA', 'REFERENCE_ONLY', 'BLOCKED'];
const hues = ['#6ae0bb', '#f9be75', '#94b2f5', '#ed939a'];
const inStock = (s: string) =>
  s === 'IN_STOCK' ? 'Còn hàng' : s === 'OUT_OF_STOCK' ? 'Hết hàng' : 'Chưa rõ';
const size = 6;
function Preview({ data, small = false }: { data: Product; small?: boolean }) {
  return <ProductImage item={data} kind={small ? 'promoSmall' : 'promo'} />;
}

function Modal({
  children,
  close,
  label,
  wide = false,
}: {
  children: ReactNode;
  close: () => void;
  label: string;
  wide?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = dialog.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      className={'sheet panel' + (wide ? ' wide' : '')}
      ref={dialog}
      aria-label={label}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="modal-body">
        <div className="row-between">
          <h2>{label}</h2>
          <button aria-label="Đóng" className="closex" onClick={close}>
            <X size={19} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
async function read<T>(token: string, path: string, signal?: AbortSignal, body?: unknown): Promise<T> {
  const r = await fetch(API + '/api/v1/' + path, {
    signal,
    method: body ? 'POST' : 'GET',
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await r.json().catch(() => null);
  if (!r.ok || !data) throw new Error(message(data?.detail, 'Chưa tải được dữ liệu. Vui lòng thử lại.'));
  return data;
}
function Selector({ token, select }: { token: string; select: (id: string) => void }) {
  const [q, setQ] = useState(''),
    [cat, setCat] = useState(''),
    [offset, page] = useState(0);
  const [items, set] = useState<Product[]>([]),
    [err, error] = useState(''),
    [busy, loading] = useState(true);
  useEffect(() => {
    const abort = new AbortController();
    const params = new URLSearchParams({ limit: '9', offset: String(offset) });
    if (q.trim()) params.set('q', q.trim());
    if (cat) params.set('category_code', cat);
    const timer = setTimeout(() => {
      read<Product[]>(token, 'products?' + params, abort.signal)
        .then((r) => {
          if (!abort.signal.aborted) {
            set(r);
            error('');
          }
        })
        .catch((e) => {
          if (!abort.signal.aborted) error(message(e.message));
        })
        .finally(() => {
          if (!abort.signal.aborted) loading(false);
        });
    }, 180);
    return () => {
      abort.abort();
      clearTimeout(timer);
    };
  }, [q, cat, offset, token]);
  const reset = () => {
    page(0);
    loading(true);
  };
  return (
    <div className="choose-products">
      <div className="select-line">
        <label className="searchbox">
          <Search size={17} />
          <input
            autoComplete="off"
            placeholder="Tìm tên sản phẩm, mã SKU hoặc thương hiệu"
            aria-label="Tìm sản phẩm"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              reset();
            }}
          />
        </label>
        <select
          aria-label="Ngành hàng"
          value={cat}
          onChange={(e) => {
            setCat(e.target.value);
            reset();
          }}
        >
          <option value="">Tất cả ngành hàng</option>
          {Object.entries(categories).map(([k, n]) => (
            <option key={k} value={k}>
              {n}
            </option>
          ))}
        </select>
      </div>
      {busy ? (
        <p className="loading">Đang tìm sản phẩm…</p>
      ) : err ? (
        <p className="alert">{err}</p>
      ) : !items.length ? (
        <p className="loading">Không tìm thấy sản phẩm phù hợp. Thử tên ngắn hơn hoặc bỏ bộ lọc.</p>
      ) : (
        items.slice(0, 8).map((p) => (
          <button className="sku-row" key={p.product_id} onClick={() => select(p.sku || p.product_id)}>
            <Preview small data={p} />
            <span>
              <b>{p.product_name}</b>
              <small>
                SKU {p.sku} · {categories[p.category_code]} · {inStock(p.stock_status)}
              </small>
            </span>
            <strong>{fmtVnd(p.sale_price_num)}</strong>
            <ChevronRight size={16} />
          </button>
        ))
      )}
      {!busy && !err && (items.length > 8 || offset > 0) && (
        <div className="row-between pages">
          <span>Trang {offset / 8 + 1}</span>
          <div>
            <button
              disabled={!offset}
              aria-label="Trang trước"
              onClick={() => {
                page(offset - 8);
                loading(true);
              }}
            >
              <ChevronLeft />
            </button>
            <button
              disabled={items.length <= 8}
              aria-label="Trang sau"
              onClick={() => {
                page(offset + 8);
                loading(true);
              }}
            >
              <ChevronRight />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
function Sample({ row: o }: { row: EvalOption }) {
  return o.seller_count != null && o.sample_count != null ? (
    <>
      <strong>{o.seller_count}</strong> <span className="hint"> / {o.sample_count}</span>
    </>
  ) : (
    <>—</>
  );
}
function Catalog({ token }: { token: string }) {
  const [rows, update] = useState<EvalOption[] | null>(null),
    [error, setError] = useState('');
  const [cat, filter] = useState(''),
    [q, query] = useState(''),
    [tier, quality] = useState(''),
    [test, stability] = useState('');
  useEffect(() => {
    const ctrl = new AbortController();
    read<EvalOption[]>(token, 'rules', ctrl.signal)
      .then(update)
      .catch((e) => {
        if (!ctrl.signal.aborted) setError(message(e.message));
      });
    return () => ctrl.abort();
  }, [token]);
  const shown = (rows || []).filter(
    (o) =>
      (!cat || cat === o.category_code) &&
      (!test || test === o.test_stability) &&
      (!tier || tier === o.rule_tier) &&
      normalized(nameOf(o.antecedents)).includes(normalized(q.trim())),
  );
  return (
    <div className="reference">
      <p className="hint">
        Đối chiếu tỷ lệ bán chạy theo từng nhóm ưu đãi trong dữ liệu đã thu thập. Các nhóm có thể trùng sản
        phẩm.
      </p>
      <div className="filterline">
        <input
          placeholder="Tìm hình thức khuyến mãi"
          aria-label="Tìm hình thức"
          value={q}
          onChange={(e) => query(e.target.value)}
        />
        {(
          [
            [cat, filter, 'Mọi phạm vi', { ...categories, ALL: 'Toàn danh mục' }],
            [tier, quality, 'Mọi loại mẫu', QUALITY_VI],
            [test, stability, 'Mọi kết quả kiểm tra', STABILITY_VI],
          ] as const
        ).map(([v, fn, lab, list]) => (
          <select key={lab} value={v} aria-label={lab} onChange={(e) => fn(e.target.value)}>
            <option value="">{lab}</option>
            {Object.entries(list).map(([k, l]) => (
              <option key={k} value={k}>
                {l}
              </option>
            ))}
          </select>
        ))}
      </div>
      {error ? (
        <p className="alert">{error}</p>
      ) : !rows ? (
        <p>Đang tải…</p>
      ) : (
        <>
          <p className="hint">{shown.length} kết quả</p>
          <div className="scroll-table">
            <table>
              <thead>
                <tr>
                  {['Hình thức', 'Phạm vi', 'Bán chạy / Cỡ mẫu', 'Tỷ lệ bán chạy', 'Độ ổn định'].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map((o) => (
                  <tr key={o.rule_id}>
                    <td>{nameOf(o.antecedents)}</td>
                    <td>{scopeName(o.scope)}</td>
                    <td>
                      <Sample row={o} />
                    </td>
                    <td>{pct(o.confidence)}</td>
                    <td>
                      {STABILITY_VI[o.test_stability || '']}
                      <small>{QUALITY_VI[o.rule_tier || '']}</small>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
function Status({ g }: { g: string }) {
  return (
    <span className={'state ' + g.toLowerCase()}>
      <i />
      {GROUP_VI[g]}
    </span>
  );
}
function Comparison({
  token,
  data: d,
  items,
  finish,
}: {
  token: string;
  data: Analysis;
  items: EvalOption[];
  finish: (s: string) => void;
}) {
  const [chosen, choose] = useState(items[0].rule_id),
    [status, setStatus] = useState('ON_HOLD');
  const [rationale, reason] = useState(''),
    [err, error] = useState(''),
    [busy, saving] = useState(false);
  const row = items.find((x) => x.rule_id === chosen)!;
  const [left, right] = items;
  const gap =
    items.length === 2 && left.confidence != null && right.confidence != null
      ? Math.abs(Math.round(left.confidence * 10000) - Math.round(right.confidence * 10000)) / 100
      : null;
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || !row || !rationale.trim() || (row.option_group !== 'PRIORITY' && status === 'SELECTED'))
      return;
    saving(true);
    error('');
    try {
      const record = await read<{ id: number }>(token, 'decisions', undefined, {
        product_id: d.product_id,
        objective: 'PROMOTION_SELECTION',
        option_group: row.option_group,
        selected_rule_id: row.rule_id,
        decision_status: status,
        score_source: d.score_source,
        rationale: rationale.trim(),
        expected_run_id: d.run_id,
        expected_model_version: d.model_version,
        evidence_json: {
          sale_price: d.sale_price_num,
          market_price: d.market_price_num,
          similarity_score_oof: d.similarity_score_oof,
          compared: items.map((item) => item.rule_id),
          sample_count: row.sample_count,
          seller_count: row.seller_count,
        },
      });
      finish(
        'Đã lưu quyết định #' +
          record.id +
          ' · ' +
          DECISION_STATUS_VI[status] +
          '. Xem lại trong Lịch sử và báo cáo.',
      );
    } catch (e) {
      error(e instanceof Error ? message(e.message) : 'Chưa lưu được quyết định.');
    } finally {
      saving(false);
    }
  }
  return (
    <>
      <p className="hint">
        {d.product_name} · SKU {d.sku}
      </p>
      <div className="compare-grid">
        {items.map((o) => (
          <div key={o.rule_id} className={'compare-item' + (chosen === o.rule_id ? ' picked' : '')}>
            <Status g={o.option_group} />
            <h3>{nameOf(o.antecedents)}</h3>
            <small>{scopeName(o.scope)}</small>
            <b>
              {pct(o.confidence)}{' '}
              <small>
                · <Sample row={o} /> bán chạy
              </small>
            </b>
            <p>{explain(o)}</p>
            <button
              className="quiet"
              disabled={busy || chosen === o.rule_id}
              onClick={() => {
                choose(o.rule_id);
                setStatus('ON_HOLD');
                reason('');
                error('');
              }}
            >
              {chosen === o.rule_id ? (
                <>
                  <Check size={15} /> Đang xem xét
                </>
              ) : (
                'Xem xét phương án'
              )}
            </button>
          </div>
        ))}
      </div>
      {gap != null && (
        <p className="comparison-note">
          Tỷ lệ bán chạy của hai nhóm chênh nhau{' '}
          <strong>{gap.toLocaleString('vi-VN', { maximumFractionDigits: 2 })} điểm phần trăm</strong>. Một sản
          phẩm có thể thuộc cả hai nhóm. Số liệu này chưa cho biết tác động của khuyến mãi đến doanh số.
        </p>
      )}
      <form onSubmit={submit} className="save-form">
        <h3>Ghi nhận quyết định độc lập</h3>
        <p>Muốn chốt trong danh sách đề xuất, hãy mở đúng danh sách và chọn dòng SKU.</p>
        {row.option_group !== 'PRIORITY' && <p>Phương án này chưa đủ điều kiện để chọn.</p>}
        <div className="select-line">
          <select
            aria-label="Quyết định"
            value={status}
            disabled={busy}
            onChange={(e) => setStatus(e.target.value)}
          >
            {Object.entries(DECISION_STATUS_VI).map(([k, v]) => (
              <option key={k} value={k} disabled={k === 'SELECTED' && row.option_group !== 'PRIORITY'}>
                {v}
              </option>
            ))}
          </select>
          <input
            aria-label="Lý do"
            placeholder="Lý do của bạn"
            value={rationale}
            required
            disabled={busy}
            onChange={(e) => reason(e.target.value)}
          />
        </div>
        {err && (
          <p className="alert" role="alert">
            {err}
          </p>
        )}
        <div className="row-between">
          <p className="hint">Quyết định được lưu nội bộ. Giá bán trên cửa hàng không thay đổi.</p>
          <button className="action" disabled={busy || !rationale.trim()}>
            {busy ? 'Đang lưu…' : 'Lưu quyết định'}
          </button>
        </div>
      </form>
    </>
  );
}
function ProductSummary({ d }: { d: Analysis }) {
  const total = d.options.length;
  const counts = keys.map((k) => d.options.filter((o) => o.option_group === k).length);
  const offsets = counts
    .map((n, i) => {
      const from = (counts.slice(0, i).reduce((a, b) => a + b, 0) * 100) / (total || 1);
      const end = from + (n * 100) / (total || 1);
      return n > 0 ? hues[i] + ' ' + from + '% ' + end + '%' : '';
    })
    .filter(Boolean);
  const score = d.similarity_score_oof;
  return (
    <div className="productsummary">
      <section className="panel promo-sku">
        <Preview key={d.sku} data={d} />
        <div className="promo-spec">
          <div className="sku-meta">
            <b>{categories[d.category_code] || 'Chưa rõ ngành'}</b>
            <span>SKU {d.sku}</span>
          </div>
          <h2>{d.product_name}</h2>
          <div className="sku-values">
            <div>
              <span>Giá bán</span>
              <strong>{fmtVnd(d.sale_price_num)}</strong>
            </div>
            <div>
              <span>Tình trạng</span>
              <b className={d.stock_status === 'IN_STOCK' ? 'stock-yes' : 'stock-no'}>
                <i />
                {inStock(d.stock_status)}
              </b>
            </div>
            <div title={scoreTooltip(score)}>
              <span>
                Tương đồng với nhóm bán chạy <Info size={13} />
              </span>
              <div className="score-line">
                <strong>{fmtScore100(score)}</strong>
                <small>/100</small>
                {score != null && (
                  <div className="track">
                    <i style={{ width: score * 100 + '%' }} />
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>
      <section className="panel distribution">
        <div
          className="ring"
          style={{ background: total ? 'conic-gradient(' + offsets.join(',') + ')' : 'var(--line)' }}
        >
          <div>
            <strong>{total}</strong>
            <span>phương án</span>
          </div>
        </div>
        <div className="legend">
          {keys.map((k, i) => (
            <div key={k} className="legenditem">
              <i style={{ background: hues[i] }} />
              {GROUP_VI[k]}
              <b>{counts[i]}</b>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
function AnalysisView({ token, d }: { token: string; d: Analysis }) {
  const [all, setAll] = useState(!d.options.some((o) => o.category_code !== 'ALL'));
  const [filter, setFilter] = useState(false),
    [group, setGroup] = useState(''),
    [q, query] = useState('');
  const [sort, order] = useState(0),
    [p, page] = useState(0),
    [detail, open] = useState<EvalOption | null>(null);
  const [checked, check] = useState<string[]>([]),
    [compare, show] = useState(false),
    [saved, notice] = useState('');
  const selected = checked.map((id) => d.options.find((o) => o.rule_id === id)!).filter(Boolean);
  const within = d.options.filter((o) => o.category_code !== 'ALL'),
    global = d.options.filter((o) => o.category_code === 'ALL');
  const filtered = (all ? global : within).filter(
    (o) =>
      (!group || o.option_group === group) &&
      normalized(nameOf(o.antecedents)).includes(normalized(q.trim())),
  );
  filtered.sort((a, b) =>
    sort
      ? sort * ((b.confidence ?? -1) - (a.confidence ?? -1))
      : keys.indexOf(a.option_group) - keys.indexOf(b.option_group) ||
        (a.rank_in_group || 0) - (b.rank_in_group || 0),
  );
  const pages = Math.ceil(filtered.length / size);
  const rows = filtered.slice(p * size, p * size + size);
  const onPage = rows.filter((o) => checked.includes(o.rule_id)).length;
  const toggle = (id: string) => {
    notice('');
    check((prev) => (prev.includes(id) ? prev.filter((k) => k !== id) : [...prev, id]));
  };
  const reset = () => {
    setGroup('');
    query('');
    page(0);
  };
  return (
    <>
      <ProductSummary d={d} />
      {d.small_sample_warning && (
        <p className="alert">Mẫu kiểm tra của ngành này nhỏ. Cân nhắc thêm dữ liệu trước khi quyết định.</p>
      )}
      {d.stock_status === 'OUT_OF_STOCK' && (
        <p className="alert">Sản phẩm đang hết hàng. Các phương án đẩy bán hiện bị chặn.</p>
      )}
      {saved && (
        <div className="success" role="status">
          <Check size={16} />
          {saved}
          <button aria-label="Ẩn thông báo" onClick={() => notice('')}>
            <X size={16} />
          </button>
        </div>
      )}
      <section className="panel promo-table">
        <div className="promo-toolbar">
          <div className="switcher">
            {['Cùng ngành', 'Toàn danh mục'].map((l, i) => (
              <button
                key={l}
                aria-pressed={all === Boolean(i)}
                onClick={() => {
                  setAll(Boolean(i));
                  reset();
                }}
              >
                {l} <b>{[within, global][i].length}</b>
              </button>
            ))}
          </div>
          <div className="toolbar-acts">
            {checked.length > 0 && (
              <button className="clear-picks" onClick={() => check([])}>
                Bỏ chọn
              </button>
            )}
            <button
              className="quiet"
              aria-expanded={filter}
              onClick={() => {
                if (filter) reset();
                setFilter(!filter);
              }}
            >
              <SlidersHorizontal size={16} />
              Bộ lọc
            </button>
            <button className="action" disabled={!checked.length} onClick={() => show(true)}>
              <ArrowLeftRight size={16} />
              {checked.length === 1 ? 'Xem lựa chọn' : 'So sánh (' + checked.length + ')'}
            </button>
          </div>
        </div>
        {filter && (
          <div className="filterline">
            <input
              aria-label="Lọc hình thức"
              placeholder="Tìm hình thức ưu đãi"
              value={q}
              onChange={(e) => {
                query(e.target.value);
                page(0);
              }}
            />
            <select
              aria-label="Trạng thái"
              value={group}
              onChange={(e) => {
                setGroup(e.target.value);
                page(0);
              }}
            >
              <option value="">Mọi trạng thái</option>
              {keys.map((k) => (
                <option value={k} key={k}>
                  {GROUP_VI[k]}
                </option>
              ))}
            </select>
            <button className="quiet" onClick={reset}>
              Đặt lại
            </button>
          </div>
        )}
        <div className="scroll-table">
          <table>
            <thead>
              <tr>
                <th>
                  <input
                    type="checkbox"
                    aria-label="Chọn cả trang"
                    disabled={!rows.length}
                    checked={!!onPage && onPage === rows.length}
                    ref={(el) => {
                      if (el) el.indeterminate = onPage > 0 && onPage < rows.length;
                    }}
                    onChange={(e) =>
                      check(
                        e.target.checked
                          ? [...new Set([...checked, ...rows.map((o) => o.rule_id)])]
                          : checked.filter((id) => !rows.some((o) => o.rule_id === id)),
                      )
                    }
                  />
                </th>
                <th>Hình thức khuyến mãi</th>
                <th title="Số sản phẩm bán chạy trên tổng số có cùng hình thức ưu đãi trong mẫu phân tích.">
                  Bán chạy / Cỡ mẫu <Info size={13} />
                </th>
                <th aria-sort={sort === 1 ? 'descending' : sort === -1 ? 'ascending' : 'none'}>
                  <button
                    onClick={() => {
                      order(sort === 1 ? -1 : sort === -1 ? 0 : 1);
                      page(0);
                    }}
                  >
                    Tỷ lệ bán chạy <ArrowUpDown size={14} />
                  </button>
                </th>
                <th>Trạng thái</th>
                <th>Lưu ý</th>
                <th aria-label="Chi tiết" />
              </tr>
            </thead>
            <tbody>
              {rows.map((o) => (
                <tr key={o.rule_id} className={checked.includes(o.rule_id) ? 'is-picked' : ''}>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={'Chọn ' + nameOf(o.antecedents)}
                      checked={checked.includes(o.rule_id)}
                      onChange={() => toggle(o.rule_id)}
                    />
                  </td>
                  <td>
                    <button className="strategy" onClick={() => open(o)}>
                      {nameOf(o.antecedents)}
                    </button>
                  </td>
                  <td>
                    <Sample row={o} />
                  </td>
                  <td>
                    <div className="percent-line">
                      {o.confidence != null && (
                        <div className="track">
                          <i
                            style={{
                              width: o.confidence * 100 + '%',
                              backgroundColor: o.option_group === 'REFERENCE_ONLY' ? '#859bb1' : undefined,
                            }}
                          />
                        </div>
                      )}
                      <b>{pct(o.confidence)}</b>
                    </div>
                  </td>
                  <td>
                    <Status g={o.option_group} />
                  </td>
                  <td>{nextAction(o)}</td>
                  <td>
                    <button aria-label={'Chi tiết ' + nameOf(o.antecedents)} onClick={() => open(o)}>
                      <ChevronRight size={17} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && <p className="loading">Chưa có phương án phù hợp với phạm vi này.</p>}
        <div className="pages row-between">
          <span>
            {rows.length ? p * size + 1 + '–' + (p * size + rows.length) + ' trong ' : ''}
            {filtered.length} phương án {all ? 'toàn danh mục' : 'cùng ngành'}
          </span>
          {pages > 1 && (
            <div>
              <button aria-label="Trang trước" disabled={!p} onClick={() => page(p - 1)}>
                <ChevronLeft size={16} />
              </button>
              {Array.from({ length: pages }, (_, i) => (
                <button key={i} aria-current={p === i ? 'page' : undefined} onClick={() => page(i)}>
                  {i + 1}
                </button>
              ))}
              <button aria-label="Trang tiếp" disabled={p + 1 >= pages} onClick={() => page(p + 1)}>
                <ChevronRight size={16} />
              </button>
            </div>
          )}
        </div>
      </section>
      {detail && (
        <Modal label="Chi tiết phương án" close={() => open(null)}>
          <Status g={detail.option_group} />
          <OptionCard option={detail} />
          <div className="row-between">
            <button
              className="quiet"
              onClick={() => {
                toggle(detail.rule_id);
                open(null);
              }}
            >
              {checked.includes(detail.rule_id) ? 'Bỏ chọn' : 'Thêm vào so sánh'}
            </button>
            <button
              className="action"
              onClick={() => {
                check([detail.rule_id]);
                open(null);
                show(true);
              }}
            >
              Ghi nhận quyết định
            </button>
          </div>
        </Modal>
      )}
      {compare && (
        <Modal
          label={selected.length > 1 ? 'So sánh phương án' : 'Xem xét phương án'}
          close={() => show(false)}
          wide={selected.length > 1}
        >
          <Comparison
            token={token}
            data={d}
            items={selected}
            finish={(s) => {
              notice(s);
              check([]);
              show(false);
            }}
          />
        </Modal>
      )}
    </>
  );
}
export default function PromoAnalysisPanel({ token, initialId, onChoose }: Props) {
  const [catalog, setCatalog] = useState(false),
    [picker, pick] = useState(false);
  const [analysis, update] = useState<Analysis | null>(null),
    [err, error] = useState(''),
    [revision, retry] = useState(0);
  useEffect(() => {
    if (!initialId) return;
    const ctrl = new AbortController();
    read<Analysis>(token, 'engine/evaluate/' + encodeURIComponent(initialId) + '?view=promotion', ctrl.signal)
      .then((v) => {
        if (!ctrl.signal.aborted) {
          update(v);
          error('');
        }
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) error(message(e.message));
      });
    return () => ctrl.abort();
  }, [initialId, token, revision]);
  const choose = (id: string) => {
    if (id !== initialId) {
      error('');
      update(null);
      onChoose(id);
    }
    pick(false);
  };
  return (
    <div className="screen promo">
      <div className="pagehead">
        <h1>Đối chiếu khuyến mãi</h1>
        <div className="toolbar-acts">
          <button className="reference-link" onClick={() => setCatalog(true)}>
            <BookOpen size={17} />
            Tra cứu ưu đãi
          </button>
          {initialId && (
            <button className="quiet" onClick={() => pick(true)}>
              <ArrowLeftRight size={17} />
              Đổi sản phẩm
            </button>
          )}
        </div>
      </div>
      {!initialId ? (
        <section className="panel picker">
          <h2>Chọn sản phẩm để phân tích</h2>
          <Selector token={token} select={choose} />
        </section>
      ) : err ? (
        <div className="alert">
          <CircleAlert size={16} />
          {err}
          <button
            className="quiet"
            onClick={() => {
              error('');
              retry(revision + 1);
            }}
          >
            Thử lại
          </button>
        </div>
      ) : analysis ? (
        <AnalysisView key={initialId} token={token} d={analysis} />
      ) : (
        <p className="loading">Đang đối chiếu khuyến mãi…</p>
      )}
      {picker && (
        <Modal wide label="Đổi sản phẩm" close={() => pick(false)}>
          <Selector token={token} select={choose} />
        </Modal>
      )}
      {catalog && (
        <Modal wide label="Tra cứu ưu đãi theo ngành" close={() => setCatalog(false)}>
          <Catalog token={token} />
        </Modal>
      )}
      <Ex01Footer text={analysis?.disclaimer} />
    </div>
  );
}
