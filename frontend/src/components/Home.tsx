import { useEffect, useRef } from 'react';
import * as ec from 'echarts/core';
import { BarChart } from 'echarts/charts';
import { LegendComponent, GridComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import {
  ShoppingBag,
  PackageCheck,
  Star,
  ScanSearch,
  Target,
  Tags,
  ArrowUpRight,
  CircleCheck,
  CircleAlert,
} from 'lucide-react';
import { Ex01Footer, fmtVnd } from './ui';
ec.use([BarChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

export type Summary = {
  started_at?: string;
  ended_at?: string;
  model_version: string | null;
  model_status: string;
  total_skus: number;
  in_stock: number;
  out_of_stock: number;
  best_sellers_q80: number;
  total_high_similarity: number;
  priority_potential_skus: number;
  main_stable_rules: number;
  apriori_rules: number;
  disclaimer: string;
};
export type ClusterRow = {
  cluster_t1: number;
  total: number;
  avg_price: number;
  in_stock: number;
  best_sellers: number;
};
const fmt = (n: number) => n.toLocaleString('vi-VN');
function Clusters({ data }: { data: ClusterRow[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current || !data.length) return;
    const chart = ec.init(ref.current);
    const groups = [
      ['Sản phẩm', 'total', '#68ddba'],
      ['Còn hàng', 'in_stock', '#91b1f5'],
      ['Bán chạy', 'best_sellers', '#f8be75'],
    ] as const;
    chart.setOption({
      color: groups.map((i) => i[2]),
      textStyle: { fontFamily: 'Inter, sans-serif', color: '#9aafba' },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#1a3038',
        borderColor: '#35515c',
        textStyle: { color: '#effaf8' },
        confine: true,
        formatter: (rows: { dataIndex: number }[]) => {
          const r = data[rows[0].dataIndex];
          return [
            'Nhóm ' + r.cluster_t1,
            ...groups.map(([n, k]) => n + ': ' + fmt(r[k])),
            'Giá trung bình: ' + fmtVnd(r.avg_price),
          ].join('<br/>');
        },
      },
      legend: {
        bottom: 1,
        textStyle: { color: '#bbccd2' },
        icon: 'circle',
        itemGap: 18,
        itemWidth: 9,
        itemHeight: 9,
      },
      grid: { top: 15, right: 6, left: 44, bottom: 65 },
      yAxis: {
        type: 'value',
        splitLine: { lineStyle: { color: '#2a3d46', type: 'dashed' } },
        axisLabel: { color: '#9eb3bc', formatter: fmt },
      },
      xAxis: {
        type: 'category',
        data: data.map((x) => 'Nhóm ' + x.cluster_t1),
        axisLine: { lineStyle: { color: '#2d434c' } },
        axisTick: { show: false },
        axisLabel: { color: '#afc1c9', interval: 0, fontSize: 11 },
      },
      series: groups.map(([name, k]) => ({
        name,
        type: 'bar',
        barMaxWidth: 24,
        data: data.map((r) => r[k]),
        itemStyle: { borderRadius: [5, 5, 0, 0] },
      })),
    });
    const obs = new ResizeObserver(() => chart.resize());
    obs.observe(ref.current);
    return () => {
      obs.disconnect();
      chart.dispose();
    };
  }, [data]);
  return data.length ? (
    <div aria-label="Phân bổ sản phẩm theo phân khúc" className="cluster-chart" ref={ref} />
  ) : (
    <p className="hint">Chưa tải được phân bổ sản phẩm.</p>
  );
}
export default function Home({
  summary: s,
  data,
  go,
  cat,
  admin,
}: {
  summary: Summary;
  data: ClusterRow[];
  go: () => void;
  cat: boolean;
  admin: boolean;
}) {
  const metrics = [
    ['Sản phẩm', fmt(s.total_skus), fmt(s.out_of_stock) + ' hết hàng', ShoppingBag],
    [
      'Còn hàng',
      fmt(s.in_stock),
      s.total_skus
        ? (s.in_stock / s.total_skus).toLocaleString('vi-VN', {
            style: 'percent',
            maximumFractionDigits: 1,
          }) + ' danh mục'
        : '—',
      PackageCheck,
    ],
    ['Bán chạy', fmt(s.best_sellers_q80), 'Theo ngưỡng từng ngành', Star],
    ['Tương đồng cao', fmt(s.total_high_similarity), 'Từ 36,17 điểm', ScanSearch],
    ['Tiềm năng ưu tiên', fmt(s.priority_potential_skus), 'Còn hàng, chưa bán chạy', Target],
    ['Mẫu ưu đãi ổn định', s.main_stable_rules + ' / ' + s.apriori_rules, 'Qua bước kiểm tra', Tags],
  ] as const;
  const ready = s.model_status === 'READY';
  const sections = [
    ['Còn hàng', s.in_stock, 'var(--mint)'],
    ['Hết hàng', s.out_of_stock, 'var(--gold)'],
  ] as const;
  return (
    <div className="screen">
      <div className="pagehead">
        <h1>Tổng quan danh mục</h1>
        <button className="action" onClick={go}>
          {admin ? 'Quản trị hệ thống' : cat ? 'Xem sản phẩm tiềm năng' : 'Đối chiếu khuyến mãi'}
          <ArrowUpRight size={17} />
        </button>
      </div>
      <div className="metrics">
        {metrics.map(([label, value, more, Icon]) => (
          <div className="panel stat" key={label}>
            <div>
              <Icon size={17} />
              {label}
            </div>
            <strong>{value}</strong>
            <p>{more}</p>
          </div>
        ))}
      </div>
      <div className="home-pair">
        <section className="panel home-chart">
          <h2>Phân bổ theo phân khúc</h2>
          <p className="hint">Số sản phẩm trong từng nhóm đặc điểm</p>
          <Clusters data={data} />
        </section>
        <section className="panel stock-chart">
          <h2>Tình trạng hàng</h2>
          <div
            className="ring stock"
            style={{
              background: s.total_skus
                ? 'conic-gradient(var(--mint) ' + (s.in_stock * 100) / s.total_skus + '%,var(--gold) 0)'
                : 'var(--line)',
            }}
          >
            <div>
              <strong>{fmt(s.total_skus)}</strong>
              <span>sản phẩm</span>
            </div>
          </div>
          {sections.map(([n, v, c]) => (
            <div key={n} className="legenditem">
              <i style={{ background: c }} />
              {n}
              <b>{fmt(v)}</b>
            </div>
          ))}
        </section>
      </div>
      <div className="row-between panel readiness">
        <div>
          {ready ? <CircleCheck size={18} /> : <CircleAlert size={18} />}{' '}
          {ready ? 'Mô hình sẵn sàng' : 'Chưa thể đánh giá trực tiếp'}{' '}
          {s.model_version && <span>· {s.model_version}</span>}
        </div>
        <p className="hint">Mẫu kiểm tra nhỏ ở nhóm nước hoa (29) và thực phẩm chức năng (13).</p>
      </div>
      <Ex01Footer text={s.disclaimer} />
    </div>
  );
}
