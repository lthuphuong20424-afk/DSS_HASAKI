import type { EvalOption } from './ui';

export const categories: Record<string, string> = {
  C4: 'Chăm sóc da mặt',
  C23: 'Trang điểm',
  C96: 'Chăm sóc tóc và da đầu',
  C12: 'Chăm sóc cơ thể',
  C103: 'Nước hoa',
  C2049: 'Chăm sóc cá nhân',
  C156: 'Thực phẩm chức năng',
};
export const roles: Record<string, string> = {
  CATEGORY_MANAGER: 'Quản lý Danh mục',
  MARKETING_MANAGER: 'Quản lý Marketing',
  ADMINISTRATOR: 'Quản trị hệ thống',
};
export const sources: Record<string, string> = {
  TEST: 'Mẫu kiểm tra',
  OOF_TRAIN: 'Đánh giá chéo',
  SCENARIO: 'Theo kịch bản',
  LIVE_INFERENCE: 'Đánh giá trực tiếp',
};
const fields: Record<string, string> = {
  Has_Gift: 'tặng quà',
  Has_Promo_Text_Clean: 'thông báo ưu đãi',
  Deep_Discount_30pct: 'giảm giá từ 30%',
  Is_Combo_Pack: 'bán theo bộ',
  Is_Clearance_Sale: 'xả hàng',
};
export const scopeName = (s?: string | null) =>
  s === 'ALL_TRAIN' || s === 'ALL'
    ? 'Toàn danh mục'
    : categories[(s || '').replace(/^CAT_/, '')] || 'Cùng ngành';
export function nameOf(raw?: string | null) {
  const xs =
    (raw || '').match(/Has_Gift|Has_Promo_Text_Clean|Deep_Discount_30pct|Is_Combo_Pack|Is_Clearance_Sale/g) ||
    [];
  const words = [...new Set(xs)].map((k) => fields[k]);
  if (!words.length) return 'Chưa có tên phương án';
  if (words[0] === 'thông báo ưu đãi') words[0] = 'hiển thị thông báo ưu đãi';
  let title = words.join(' và ');
  if (words.length > 2) title = words.slice(0, -1).join(', ') + ' và ' + words[words.length - 1];
  return title[0].toUpperCase() + title.slice(1);
}
export function nextAction(o: EvalOption) {
  if (o.warnings?.includes('BELOW_BASELINE'))
    return 'Tỷ lệ bán chạy chưa vượt mức nền trên cả hai tập dữ liệu';
  if (o.option_group === 'BLOCKED') return 'Tạm dừng đẩy bán';
  if (o.option_group === 'REFERENCE_ONLY')
    return (o.test_stability || o.test_validation_status) === 'DIRECTION_FLIP_ON_TEST'
      ? 'Kết quả kiểm tra đảo chiều'
      : 'Mẫu kiểm tra nhỏ';
  if (o.option_group === 'NEEDS_DATA') {
    const needs = (o.missing_fields || []).map((k) =>
      k.includes('Market_Price')
        ? 'giá gốc'
        : k.includes('Combo')
          ? 'thông tin bán theo bộ'
          : fields[k] || 'thông tin ưu đãi',
    );
    return 'Bổ sung ' + (needs.join(', ') || 'dữ liệu');
  }
  if (o.confidence === 0) return 'Chưa có SKU bán chạy';
  if (o.lift != null && o.lift < 1) return 'Dưới mức chung';
  return 'Xác nhận ngân sách';
}
export function explain(o: EvalOption) {
  if (o.option_group === 'BLOCKED')
    return 'Sản phẩm đã hết hàng. Hãy kiểm tra lại tồn kho trước khi triển khai.';
  if (o.option_group === 'REFERENCE_ONLY') return nextAction(o) + '. Chỉ sử dụng để tham khảo.';
  if (o.option_group === 'NEEDS_DATA') return nextAction(o) + ' để kiểm tra điều kiện áp dụng.';
  const changes = (o.unmet_fields || []).map((k) => fields[k] || 'bổ sung ưu đãi');
  const caution =
    o.confidence === 0
      ? 'Mẫu này chưa ghi nhận sản phẩm bán chạy. '
      : o.lift != null && o.lift < 1
        ? 'Tỷ lệ bán chạy thấp hơn mức chung trong mẫu. '
        : '';
  return (
    caution +
    (changes.length
      ? 'Cần ' + changes.join(', ') + ' và xác nhận ngân sách trước khi triển khai.'
      : 'Ưu đãi đã đủ điều kiện. Cần xác nhận ngân sách trước khi triển khai.')
  );
}
export const pct = (n?: number | null) =>
  n == null
    ? '—'
    : (n * 100).toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + '%';
export function message(detail: unknown, fallback = 'Không thể thực hiện thao tác. Vui lòng thử lại.') {
  if (typeof detail !== 'string' || !detail.trim()) return fallback;
  if (/token|expired|credentials/i.test(detail)) return 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.';
  if (/Failed to fetch|NetworkError/i.test(detail)) return 'Kết nối bị gián đoạn. Vui lòng thử lại.';
  if (/Giá bán không được lớn hơn/i.test(detail)) return 'Giá bán không được cao hơn giá gốc.';
  if (/không tìm thấy.*(sku|product)/i.test(detail))
    return 'Chưa tìm thấy sản phẩm. Hãy kiểm tra lại mã hoặc SKU.';
  if (/503|artifact|joblib|model.*READY|refit|Luồng B tạm khóa/i.test(detail))
    return 'Chưa thể chạy đánh giá. Hãy kiểm tra trạng thái mô hình.';
  if (/Traceback|Exception|SQLSTATE|\{".*"\s*:|\/app\//i.test(detail)) return fallback;
  return detail
    .replace(/\s*\((?:CP|DV|SH|DM|ME|VC|RBAC|SG)-\d+[^)]*\)/gi, '')
    .replace(/\b(?:CP|DV|SH|DM|ME|VC|RBAC|SG)-\d+\b\s*[:.]?/gi, '')
    .replace(/\bDRAFT\b/g, 'nháp')
    .replace(/\bIN_STOCK\b/g, 'còn hàng')
    .replace(/\bOP(TIMISTIC)?_LOCK\b/g, 'phiên bản thay đổi')
    .replace(/giá thị trường/gi, 'giá gốc')
    .replace(/\[(?:S\d+|[A-Z]+-\d+)\]\s*|\s*\((?:[A-Z]+-\d+|S\d+)\)/g, '')
    .replace(/Shortlist/gi, 'danh sách')
    .replace(/What-if/gi, 'kịch bản')
    .replace(/Sale_Price_Num/gi, 'giá bán')
    .replace(/Market_Price_Num/gi, 'giá gốc')
    .replace(/OUT_OF_STOCK/g, 'hết hàng')
    .replace(/Product_ID/gi, 'mã sản phẩm')
    .replace(/Deal_Progress_Raw/gi, 'tiến độ ưu đãi')
    .replace(/\bS(?:0\d|1[0-4])\b/g, '')
    .trim();
}
export function displayName(raw?: string | null) {
  return (raw || '')
    .replace(/\s*\(demo\)/gi, '')
    .replace('Category Manager', roles.CATEGORY_MANAGER)
    .replace('Marketing Manager', roles.MARKETING_MANAGER)
    .replace('System Administrator', roles.ADMINISTRATOR);
}
export function normalized(value: string) {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replaceAll('đ', 'd');
}
export function localTime(raw?: string | null) {
  if (!raw) return '—';
  const t = new Date(/(?:Z|[+-]\d\d:\d\d)$/i.test(raw) ? raw : raw + 'Z');
  return Number.isFinite(t.getTime())
    ? t.toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'medium', timeZone: 'Asia/Ho_Chi_Minh' })
    : '—';
}
export function segmentName(top: number | null | undefined, sub: string | null | undefined) {
  if (top == null) return 'Chưa phân nhóm';
  const match = /^C\d+_S(\d+)$/.exec(sub || '');
  return 'Nhóm ' + top + (match ? ' · Nhánh ' + match[1] : '');
}
