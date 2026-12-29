import { ProductImage } from './components/ProductImage';
import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import ShortlistPanel from './components/ShortlistPanel';
import FlowBPanel from './components/FlowBPanel';
import CatalogAndClustersPanel from './components/CatalogAndClustersPanel';
import AdminAndReportsPanel from './components/AdminAndReportsPanel';
import PromoAnalysisPanel from './components/PromoAnalysisPanel';
import ReportsPanel from './components/ReportsPanel';
import Home from './components/Home';
import type { Summary, ClusterRow } from './components/Home';
import {
  categories as CAT_LABELS,
  roles,
  sources,
  displayName,
  message,
  segmentName,
} from './components/business';
import {
  LayoutDashboard,
  LogOut,
  Search,
  Info,
  X,
  History as FileClock,
  Settings,
  CheckCircle2,
  AlertTriangle,
  Plus,
  Eye,
  EyeOff,
  ArrowRight,
  Target,
  Tags,
  ShoppingBag,
  ChartPie,
  PackagePlus,
  ArrowLeftRight,
  Bookmark,
  CircleHelp,
  PanelLeft,
  ChevronRight,
  ChevronDown,
  CalendarDays,
  UserRound,
} from 'lucide-react';
import { Ex01Footer, OptionGroups, ScoreBadge, fmtVnd, scoreTooltip } from './components/ui';
import type { OptionsPayload } from './components/ui';

import { API } from './api';

type User = { id: number; username: string; full_name: string; role: string };
type TabId =
  'dashboard' | 'catalog' | 'clusters' | 'potential' | 'promo' | 'shortlist' | 'flowb' | 'reports' | 'admin';

type Product = {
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
type EvalPayload = OptionsPayload & {
  product_id: string;
  product_name: string;
  sku: string;
  category_code: string;
  stock_status: string;
  cluster_t1: number | null;
  cluster_t2: string | null;
  similarity_score_oof: number | null;
  similarity_score_100: number | null;
  similarity_level: string | null;
  score_source: string | null;
  small_sample_warning: boolean;
  disclaimer: string;
};

const SMALL_SAMPLE_CATS: Record<string, number> = { C156: 13, C103: 29 };

function SmallSampleBadge({ cat }: { cat: string }) {
  const n = SMALL_SAMPLE_CATS[cat];
  if (!n) return null;
  return (
    <span
      title={`Cảnh báo mẫu nhỏ trên mẫu kiểm tra (${cat}: n=${n})`}
      className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-800 font-medium align-middle"
    >
      <AlertTriangle className="w-3 h-3" /> Mẫu nhỏ n={n}
    </span>
  );
}

export default function App() {
  const [token, setToken] = useState<string | null>(localStorage.getItem('hasaki_token'));
  const [user, setUser] = useState<User | null>(() => {
    const raw = localStorage.getItem('hasaki_user');
    try {
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [username, setUsername] = useState('');
  const [visible, setVisible] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [menu, setMenu] = useState(false);
  const [account, setAccount] = useState(false);
  const [help, setHelp] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [dashboardError, setDashboardError] = useState('');
  const [promoId, setPromoId] = useState('');
  const [password, setPassword] = useState('');
  const [loginErr, setLoginErr] = useState('');

  const [tab, setTab] = useState<TabId>('dashboard');
  const [summary, setSummary] = useState<Summary | null>(null);
  const [clusters, setClusters] = useState<ClusterRow[]>([]);

  // S05: Khám phá SKU tiềm năng
  const [potentialPage, setPotentialPage] = useState(0);
  const [hasNext, setHasNext] = useState(false);
  const [products, setProducts] = useState<Product[]>([]);
  const [searchQ, setSearchQ] = useState('');
  const [catFilter, setCatFilter] = useState('');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [slTitle, setSlTitle] = useState('');
  const [slBusy, setSlBusy] = useState(false);
  const [slMsg, setSlMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [potentialLoading, setPotentialLoading] = useState(false);

  // S05 → drawer gợi ý khuyến mãi
  const [selectedSku, setSelectedSku] = useState<Product | null>(null);
  const [evalPayload, setEvalPayload] = useState<EvalPayload | null>(null);
  const [evalErr, setEvalErr] = useState('');
  const [loadingEval, setLoadingEval] = useState(false);

  const authHeaders = useCallback(() => ({ Authorization: `Bearer ${token}` }), [token]);

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    if (authBusy) return;
    setAuthBusy(true);
    setLoginErr('');
    try {
      const res = await fetch(`${API}/api/v1/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: username.trim(), password }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setLoginErr(
          res.status === 401
            ? 'Tài khoản hoặc mật khẩu chưa đúng.'
            : message(data.detail, 'Không đăng nhập được.'),
        );
        return;
      }
      localStorage.setItem('hasaki_token', data.access_token);
      localStorage.setItem('hasaki_user', JSON.stringify(data.user));
      setToken(data.access_token);
      setUser(data.user);
      setTab('dashboard');
      setPassword('');
      setVisible(false);
    } catch {
      setLoginErr('Chưa kết nối được máy chủ. Kiểm tra dịch vụ và thử lại.');
    } finally {
      setAuthBusy(false);
    }
  };

  const logout = useCallback(() => {
    localStorage.removeItem('hasaki_token');
    localStorage.removeItem('hasaki_user');
    setToken(null);
    setUser(null);
    setSelectedIds([]);
    setSlTitle('');
    setProducts([]);
    setPotentialPage(0);
    setSelectedSku(null);
    setEvalPayload(null);
    setCatFilter('');
    setSearchQ('');
    setSlMsg(null);
    setAccount(false);
    setMenu(false);
    setHelp(false);
    setSummary(null);
    setClusters([]);
    setPromoId('');
    setDashboardError('');
    setTab('dashboard');
  }, []);

  useEffect(() => {
    if (!token) return;
    const ctrl = new AbortController();
    const load = async () => {
      try {
        const opt = { headers: authHeaders(), signal: ctrl.signal };
        const r = await fetch(API + '/api/v1/dashboard/summary', opt);
        if (r.status === 401) {
          logout();
          return;
        }
        if (!r.ok) throw new Error();
        const summary = await r.json();
        if (!ctrl.signal.aborted) {
          setSummary(summary);
          setDashboardError('');
        }
        const c = await fetch(API + '/api/v1/clusters', opt);
        const rows = await c.json();
        if (!ctrl.signal.aborted) setClusters(Array.isArray(rows) ? rows : []);
      } catch {
        if (!ctrl.signal.aborted) setDashboardError('Chưa tải được dữ liệu tổng quan.');
      }
    };
    void load();
    return () => ctrl.abort();
  }, [token, authHeaders, logout, refresh, tab]);
  useEffect(() => {
    const dismiss = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setHelp(false);
        setMenu(false);
        setAccount(false);
        setSelectedSku(null);
      }
    };
    window.addEventListener('keydown', dismiss);
    return () => window.removeEventListener('keydown', dismiss);
  }, []);

  useEffect(() => {
    if (!token || tab !== 'potential' || user?.role !== 'CATEGORY_MANAGER') return;
    const params = new URLSearchParams({ only_priority_potential: 'true', limit: '51', offset: String(potentialPage*50) });
    if (searchQ.trim()) params.set('q', searchQ.trim());
    if (catFilter) params.set('category_code', catFilter);
    // Async fetch danh sách SKU tiềm năng; setState chỉ chạy sau khi request hoàn tất.
    // oxlint-disable-next-line react/set-state-in-effect
    setPotentialLoading(true);
    const ctrl = new AbortController();
    fetch(`${API}/api/v1/products?${params.toString()}`, { headers: authHeaders(), signal: ctrl.signal })
      .then((r) => r.json())
      .then((d) => {
        if (ctrl.signal.aborted) return;
        setHasNext(Array.isArray(d) && d.length > 50);
        setProducts(Array.isArray(d) ? d.slice(0,50) : []);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setProducts([]);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setPotentialLoading(false);
      });
    return () => ctrl.abort();
  }, [token, tab, searchQ, catFilter, potentialPage, user?.role, authHeaders]);

  const openEvaluate = async (p: Product) => {
    setSelectedSku(p);
    setLoadingEval(true);
    setEvalPayload(null);
    setEvalErr('');
    try {
      const res = await fetch(`${API}/api/v1/engine/evaluate/${encodeURIComponent(p.product_id)}?view=promotion`, {
        headers: authHeaders(),
      });
      const data = await res.json();
      if (!res.ok) {
        setEvalErr(message(data.detail, 'Không tải được gợi ý phương án cho SKU.'));
        return;
      }
      setEvalPayload(data as EvalPayload);
    } catch {
      setEvalErr('Lỗi kết nối khi tải gợi ý phương án.');
    } finally {
      setLoadingEval(false);
    }
  };

  const toggleSelect = (pid: string) => {
    setSelectedIds((prev) => (prev.includes(pid) ? prev.filter((x) => x !== pid) : [...prev, pid]));
  };

  const createShortlistFromS05 = async (e: FormEvent) => {
    e.preventDefault();
    setSlMsg(null);
    if (!slTitle.trim()) {
      setSlMsg({ type: 'err', text: 'Vui lòng nhập tên đợt rà soát .' });
      return;
    }
    if (selectedIds.length === 0) {
      setSlMsg({ type: 'err', text: 'Hãy chọn ít nhất 1 SKU tiềm năng để tạo danh sách.' });
      return;
    }
    setSlBusy(true);
    try {
      const res = await fetch(`${API}/api/v1/shortlists`, {
        method: 'POST',
        headers: { ...authHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: slTitle.trim(), product_ids: selectedIds }),
      });
      const d = await res.json();
      if (!res.ok) {
        setSlMsg({ type: 'err', text: message(d.detail, 'Không tạo được danh sách.') });
        return;
      }
      setSlMsg({
        type: 'ok',
        text: `Đã tạo danh sách "${d.title}" (#${d.id}, ${d.item_count} SKU, trạng thái nháp). Mở mục Danh sách đề xuất để chia sẻ với Marketing.`,
      });
      setSlTitle('');
      setSelectedIds([]);
    } catch {
      setSlMsg({ type: 'err', text: 'Không thể kết nối để lưu danh sách.' });
    } finally {
      setSlBusy(false);
    }
  };

  if (!user || !token)
    return (
      <div className="signin">
        <div className="panel auth-card">
          <div className="auth-title">
            <img width="54" height="54" src="/hasaki.webp" alt="Hasaki" />
            <span>
              Hasaki <small>DSS</small>
            </span>
          </div>
          <h1>Đăng nhập</h1>
          <p className="hint">Hệ thống hỗ trợ quyết định ngành hàng và khuyến mãi</p>
          <form onSubmit={handleLogin}>
            <label>
              Tài khoản
              <input
                required
                name="username"
                autoComplete="username"
                placeholder="Nhập tên đăng nhập"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
            </label>
            <label>
              Mật khẩu
              <div className="pass-slot">
                <input
                  required
                  name="password"
                  autoComplete="current-password"
                  type={visible ? 'text' : 'password'}
                  placeholder="Nhập mật khẩu"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <button
                  type="button"
                  aria-label={visible ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                  onClick={() => setVisible(!visible)}
                >
                  {visible ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </label>
            {loginErr && (
              <p className="alert" role="alert">
                {loginErr}
              </p>
            )}
            <button className="action" type="submit" disabled={authBusy}>
              {authBusy ? 'Đang đăng nhập…' : 'Đăng nhập'} <ArrowRight size={18} />
            </button>
          </form>
        </div>
        <Ex01Footer />
      </div>
    );

  const isCat = user.role === 'CATEGORY_MANAGER';
  const isMkt = user.role === 'MARKETING_MANAGER';
  const isAdmin = user.role === 'ADMINISTRATOR';
  const navItems: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
    { id: 'dashboard', label: 'Tổng quan', icon: LayoutDashboard },
    { id: 'catalog', label: 'Sản phẩm', icon: ShoppingBag },
    { id: 'clusters', label: 'Phân khúc', icon: ChartPie },
    ...(isCat ? [{ id: 'potential' as TabId, label: 'Sản phẩm tiềm năng', icon: Target }] : []),
    ...(!isAdmin ? [{ id: 'shortlist' as TabId, label: 'Danh sách đề xuất', icon: Bookmark }] : []),
    ...(isMkt ? [{ id: 'promo' as TabId, label: 'Khuyến mãi', icon: Tags }] : []),
    ...(!isAdmin
      ? [
          {
            id: 'flowb' as TabId,
            label: isMkt ? 'So sánh kịch bản' : 'Đánh giá sản phẩm mới',
            icon: isMkt ? ArrowLeftRight : PackagePlus,
          },
        ]
      : []),
    { id: 'reports', label: 'Lịch sử và báo cáo', icon: FileClock },
    ...(isAdmin ? [{ id: 'admin' as TabId, label: 'Quản trị hệ thống', icon: Settings }] : []),
  ];
  const role = roles[user.role] || 'Thành viên';
  const active = navItems.find((n) => n.id === tab);
  const navTo = (id: TabId) => {
    setTab(id);
    setMenu(false);
    setAccount(false);
    setSelectedSku(null);
    window.scrollTo(0, 0);
  };
  const stamp = (d?: string) =>
    d
      ? new Date(d).toLocaleDateString('vi-VN', {
          day: '2-digit',
          month: '2-digit',
          year: 'numeric',
          timeZone: 'Asia/Ho_Chi_Minh',
        })
      : '';
  const from = stamp(summary?.started_at),
    to = stamp(summary?.ended_at);
  const dateRange =
    from && to && from !== to
      ? (from.slice(2) === to.slice(2) ? from.slice(0, 2) : from) + '–' + to
      : from || to;
  return (
    <div className={'workspace' + (menu ? ' expanded' : '')}>
      <button className="screen-cover" aria-label="Đóng danh mục" onClick={() => setMenu(false)} />
      <aside className="rail">
        <button type="button" className="brand" onClick={() => navTo('dashboard')} aria-label="Về tổng quan">
          <img src="/hasaki.webp" width="43" height="43" alt="Hasaki" />
          <span>Hasaki DSS</span>
        </button>
        <nav aria-label="Điều hướng">
          {navItems.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              data-nav={id}
              aria-label={label}
              aria-current={tab === id ? 'page' : undefined}
              onClick={() => navTo(id)}
            >
              <Icon size={21} strokeWidth={1.75} />
              <span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="rail-end">
          <button aria-label="Hướng dẫn" onClick={() => setHelp(true)}>
            <CircleHelp size={21} />
            <span>Hướng dẫn</span>
          </button>
          <button aria-label="Đăng xuất" onClick={logout}>
            <LogOut size={21} />
            <span>Đăng xuất</span>
          </button>
          <div className="rail-user">
            <b>{isCat ? 'DM' : isMkt ? 'MK' : 'QT'}</b>
            <span>{user.username}</span>
          </div>
        </div>
      </aside>
      <div className="workarea">
        <header className="top">
          <button
            type="button"
            aria-expanded={menu}
            aria-label={menu ? 'Thu gọn thanh bên' : 'Mở thanh bên'}
            onClick={() => setMenu(!menu)}
          >
            <PanelLeft size={19} />
          </button>
          <div className="wordmark">
            Hasaki <small>DSS</small>
          </div>
          <div className="crumb">
            {isMkt ? 'Marketing' : isCat ? 'Danh mục' : 'Quản trị'}
            <ChevronRight size={14} />
            <b>{active?.label}</b>
          </div>
          <div className="grow" />
          {dateRange && (
            <div className="dates">
              <CalendarDays size={16} />
              {dateRange}
            </div>
          )}
          <button
            aria-label="Tài khoản"
            className="account"
            aria-expanded={account}
            onClick={() => setAccount(!account)}
          >
            <UserRound size={17} />
            <span>{role}</span>
            <ChevronDown size={16} />
          </button>
          {account && (
            <div className="accountbox panel">
              <b>{displayName(user.full_name)}</b>
              <p>{user.username}</p>
              <button onClick={logout}>
                <LogOut size={17} /> Đăng xuất
              </button>
            </div>
          )}
        </header>
        <main onClick={() => setAccount(false)}>
          {tab === 'dashboard' &&
            (summary ? (
              <Home
                summary={summary}
                cat={isCat}
                admin={isAdmin}
                data={clusters}
                go={() => navTo(isCat ? 'potential' : isMkt ? 'promo' : 'admin')}
              />
            ) : (
              <div className="panel loading" role="status">
                {dashboardError || 'Đang tải tổng quan…'}
                {dashboardError && (
                  <button className="quiet" onClick={() => setRefresh((n) => n + 1)}>
                    Thử lại
                  </button>
                )}
                <Ex01Footer />
              </div>
            ))}

          {tab === 'potential' && user.role === 'CATEGORY_MANAGER' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h1 className="text-2xl font-bold text-[#1F2937]">Sản phẩm tiềm năng</h1>
                  <p className="text-sm text-[#64748B] mt-1">
                    Mặc định chỉ hiển thị SKU <b>còn hàng</b>, <b>chưa là bán chạy</b> nhưng có mức tương đồng{' '}
                    <b>cao</b> (tổng {summary?.priority_potential_skus?.toLocaleString('vi-VN') ?? '—'} SKU).
                    Chọn SKU để tạo danh sách nháp gửi Marketing, hoặc bấm <b>Xem ưu đãi</b>.
                  </p>
                </div>
                <div className="flex gap-2">
                  <div className="relative">
                    <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      placeholder="Tìm tên, mã SKU..."
                      value={searchQ}
                      onChange={(e) => { setPotentialPage(0); setSearchQ(e.target.value); }}
                      className="pl-9 pr-3 py-2 text-sm bg-white border border-slate-300 rounded-lg w-60"
                    />
                  </div>
                  <select
                    value={catFilter}
                    onChange={(e) => { setPotentialPage(0); setCatFilter(e.target.value); }}
                    className="px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg"
                  >
                    <option value="">Tất cả ngành hàng</option>
                    {Object.entries(CAT_LABELS)
                      .filter(([k]) => k !== 'ALL')
                      .map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                  </select>
                </div>
              </div>

              <form
                onSubmit={createShortlistFromS05}
                className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-end gap-3"
              >
                <div className="flex-1 min-w-64">
                  <label className="text-xs text-[#64748B]">
                    Tạo danh sách nháp từ các SKU đã chọn ({selectedIds.length})
                  </label>
                  <input
                    value={slTitle}
                    onChange={(e) => setSlTitle(e.target.value)}
                    placeholder="VD: Đợt rà soát SKU chăm sóc da mặt"
                    className="mt-1 w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  disabled={slBusy || selectedIds.length === 0}
                  className="px-4 py-2 rounded-lg bg-[#306E51] hover:bg-[#255740] disabled:opacity-40 text-white text-sm font-medium flex items-center gap-1.5 cursor-pointer"
                >
                  <Plus className="w-4 h-4" />{' '}
                  {slBusy ? 'Đang tạo...' : `Tạo danh sách (${selectedIds.length})`}
                </button>
                {selectedIds.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setSelectedIds([])}
                    className="px-3 py-2 rounded-lg border border-slate-300 text-sm cursor-pointer"
                  >
                    Bỏ chọn tất cả
                  </button>
                )}
              </form>

              {slMsg && (
                <div
                  className={`flex items-start gap-2 text-sm px-4 py-3 rounded-xl border ${
                    slMsg.type === 'ok'
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                      : 'bg-rose-50 border-rose-200 text-rose-800'
                  }`}
                >
                  {slMsg.type === 'ok' ? (
                    <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  )}
                  <span>
                    {slMsg.text}
                    {slMsg.type === 'ok' && (
                      <button
                        type="button"
                        onClick={() => setTab('shortlist')}
                        className="ml-2 underline font-medium cursor-pointer"
                      >
                        Mở danh sách đề xuất
                      </button>
                    )}
                  </span>
                </div>
              )}

              <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-emerald-50 text-[#306E51] text-left">
                      <tr>
                        <th className="py-3 px-3 font-semibold w-8">
                          <input
                            type="checkbox"
                            checked={
                              products.length > 0 && products.every((p) => selectedIds.includes(p.product_id))
                            }
                            onChange={(e) =>
                              setSelectedIds(
                                e.target.checked
                                  ? [...new Set([...selectedIds, ...products.map((p) => p.product_id)])]
                                  : selectedIds.filter((id) => !products.some((p) => p.product_id === id)),
                              )
                            }
                          />
                        </th>
                        <th className="py-3 px-3 font-semibold">Sản phẩm</th>
                        <th className="py-3 px-3 font-semibold">Ngành hàng</th>
                        <th className="py-3 px-3 font-semibold text-right">Giá bán</th>
                        <th className="py-3 px-3 font-semibold text-right">Giảm giá</th>
                        <th className="py-3 px-3 font-semibold text-center">Tương đồng (0–100)</th>
                        <th className="py-3 px-3 font-semibold">Cụm</th>
                        <th className="py-3 px-4 font-semibold text-right">Hành động</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {products.length === 0 ? (
                        <tr>
                          <td colSpan={8} className="py-6 text-center text-xs text-[#64748B]">
                            {potentialLoading
                              ? 'Đang tải danh sách SKU tiềm năng...'
                              : 'Không có SKU phù hợp bộ lọc.'}
                          </td>
                        </tr>
                      ) : (
                        products.map((p) => (
                          <tr key={p.product_id} className="hover:bg-slate-50">
                            <td className="py-3 px-3">
                              <input
                                type="checkbox"
                                checked={selectedIds.includes(p.product_id)}
                                onChange={() => toggleSelect(p.product_id)}
                              />
                            </td>
                            <td className="py-3 px-3">
<div className="sku-photo-row"><ProductImage item={p} /><div className="sku-caption">
                              <div className="font-medium text-[#1F2937] line-clamp-1">{p.product_name}</div>
                              <div className="text-xs text-[#64748B]">
                                Mã: {p.product_id} • SKU: {p.sku} • {p.brand_name || 'Chưa rõ hãng'}
                              </div>
                            </div></div>
</td>
                            <td className="py-3 px-3 text-xs">
                              <div className="text-[#64748B]">
                                {CAT_LABELS[p.category_code] || p.category_code}
                              </div>
                              <SmallSampleBadge cat={p.category_code} />
                            </td>
                            <td className="py-3 px-3 text-right tabular-nums">{fmtVnd(p.sale_price_num)}</td>
                            <td className="py-3 px-3 text-right text-[#64748B] tabular-nums">
                              {p.discount_percent == null ? '—' : `${p.discount_percent.toFixed(1)}%`}
                            </td>
                            <td className="py-3 px-3 text-center">
                              <span title={scoreTooltip(p.similarity_score_oof)} className="cursor-help">
                                <ScoreBadge
                                  score={p.similarity_score_oof}
                                  level={p.similarity_level}
                                  size="sm"
                                />
                              </span>
                            </td>
                            <td className="py-3 px-3 text-xs text-[#64748B]">
                              {segmentName(p.cluster_t1, p.cluster_t2)}
                            </td>
                            <td className="py-3 px-4 text-right">
                              <button
                                onClick={() => void openEvaluate(p)}
                                className="text-xs px-3 py-1.5 rounded-lg bg-[#306E51] text-white hover:bg-[#255740] cursor-pointer whitespace-nowrap"
                              >
                                Xem ưu đãi
                              </button>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
                <div className="px-4 py-2 border-t text-[11px] text-[#64748B]">
                  <button className="quiet" disabled={!potentialPage || potentialLoading}
                    onClick={() => setPotentialPage(p => p-1)}>Trang trước</button>
                  <span className="mx-3">Trang {potentialPage+1} · {potentialLoading ? 'Đang tải…' : products.length + ' SKU'}</span>
                  <button className="quiet" disabled={!hasNext || potentialLoading}
                    onClick={() => setPotentialPage(p => p+1)}>Trang sau</button>
                </div>
              </div>
              <Ex01Footer compact />
            </div>
          )}

          {tab === 'catalog' && (
            <CatalogAndClustersPanel
              token={token}
              mode="catalog"
              onPromo={
                isMkt
                  ? (id) => {
                      setPromoId(id);
                      navTo('promo');
                    }
                  : undefined
              }
            />
          )}
          {tab === 'clusters' && <CatalogAndClustersPanel token={token} mode="clusters" />}
          {tab === 'promo' && isMkt && (
            <PromoAnalysisPanel token={token} initialId={promoId} onChoose={setPromoId} />
          )}
          {tab === 'flowb' && (isCat || isMkt) && (
            <FlowBPanel token={token} initialId={isMkt ? promoId : ''} role={user.role} />
          )}
          {tab === 'admin' && isAdmin && <AdminAndReportsPanel token={token} currentUserId={user.id} />}
          {tab === 'shortlist' && (isCat || isMkt) && <ShortlistPanel token={token} role={user.role} />}
          {tab === 'reports' && <ReportsPanel token={token} role={user.role} />}
        </main>
      </div>
      {help && (
        <div className="veil" onClick={() => setHelp(false)}>
          <section
            role="dialog"
            aria-modal="true"
            className="panel sheet"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="row-between">
              <h2>Hướng dẫn nhanh</h2>
              <button aria-label="Đóng" onClick={() => setHelp(false)}>
                <X size={19} />
              </button>
            </div>
            <p>Nhấn biểu tượng cạnh tên Hasaki để mở rộng thanh bên. Tìm sản phẩm bằng tên hoặc mã SKU.</p>
            <h3>Điểm tương đồng</h3>
            <p>
              Điểm càng cao, sản phẩm càng giống nhóm bán chạy trong dữ liệu đã thu thập. Đây là thang điểm từ
              0 đến 100.
            </p>
            {isMkt && (
              <>
                <h3>So sánh ưu đãi</h3>
                <p>
                  Trong Khuyến mãi, chọn sản phẩm và đánh dấu các phương án muốn so sánh. Mở từng dòng để xem
                  điều kiện trước khi ghi nhận quyết định.
                </p>
              </>
            )}
            {isCat && (
              <p>Chọn sản phẩm tiềm năng, tạo danh sách đề xuất và chia sẻ với Marketing để phối hợp.</p>
            )}
            <Ex01Footer compact />
          </section>
        </div>
      )}

      {selectedSku && (
        <div className="fixed inset-0 bg-black/30 flex justify-end z-50">
          <div className="w-full max-w-2xl bg-white h-full shadow-xl flex flex-col">
            <div className="p-5 border-b border-slate-200 flex items-start justify-between gap-4">
              <ProductImage item={selectedSku} kind="detail" />
              <div className="min-w-0 flex-1">
                <div className="text-xs font-medium text-[#306E51]">Gợi ý phương án khuyến mãi</div>
                <h2 className="text-base font-bold text-[#1F2937] mt-0.5">{selectedSku.product_name}</h2>
                <p className="text-xs text-[#64748B] mt-1">
                  Mã {selectedSku.product_id} • SKU {selectedSku.sku} • Giá bán{' '}
                  {fmtVnd(selectedSku.sale_price_num)} • Giá gốc {fmtVnd(selectedSku.market_price_num)} • Bán
                  chạy:{' '}
                  {selectedSku.is_best_seller_q80 == null
                    ? 'Chưa xác định'
                    : selectedSku.is_best_seller_q80
                      ? 'Có'
                      : 'Chưa'}
                </p>
              </div>
              <button
                onClick={() => setSelectedSku(null)}
                className="cursor-pointer p-1 rounded-lg hover:bg-slate-100"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 overflow-auto flex-1 space-y-4">
              {loadingEval ? (
                <p className="text-sm text-[#64748B]">Đang đối chiếu với các phương án khuyến mãi...</p>
              ) : evalErr ? (
                <div className="flex items-center gap-2 text-sm px-4 py-3 rounded-xl border bg-rose-50 border-rose-200 text-rose-800">
                  <AlertTriangle className="w-4 h-4 shrink-0" /> {evalErr}
                </div>
              ) : evalPayload ? (
                <>
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span title={scoreTooltip(evalPayload.similarity_score_oof)} className="cursor-help">
                      <ScoreBadge
                        score={evalPayload.similarity_score_oof}
                        level={evalPayload.similarity_level}
                        size="md"
                      />
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                      Nguồn điểm: <b>{sources[evalPayload.score_source ?? ''] || '—'}</b>
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                      {segmentName(evalPayload.cluster_t1, evalPayload.cluster_t2)}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full border font-medium ${
                        evalPayload.stock_status === 'IN_STOCK'
                          ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                          : 'bg-rose-50 text-rose-800 border-rose-200'
                      }`}
                    >
                      {evalPayload.stock_status === 'IN_STOCK' ? 'Còn hàng' : 'Hết hàng'}
                    </span>
                    {evalPayload.small_sample_warning && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-medium">
                        <AlertTriangle className="w-3 h-3" /> Mẫu kiểm tra nhỏ (
                        {CAT_LABELS[evalPayload.category_code]})
                      </span>
                    )}
                  </div>
                  <OptionGroups payload={evalPayload} />
                  <Ex01Footer text={evalPayload.disclaimer} compact />
                </>
              ) : (
                <div className="text-sm text-[#64748B] flex items-center gap-2">
                  <Info className="w-4 h-4" /> Chưa có gợi ý phương án.
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
