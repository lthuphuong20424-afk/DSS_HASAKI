/* Run against a local V1.2 API configured to use hasaki_dss_test only.
 * This test creates decisions, scenarios and a shared shortlist in that database.
 * See TEST_STATUS.md for prerequisites. Never use a production endpoint. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const env = process.env;
const outputs = env.SCREENSHOT_DIR;
const site = env.TEST_SITE || 'http://127.0.0.1:5173';
const sku = '422217969';
const stamp = Date.now();
const reason = 'Xác minh ngân sách trước khi tặng quà ' + stamp;
const title = 'Rà soát sản phẩm ' + stamp;
const errors = [];
const ok = (name) => console.log('PASS', name);
async function run() {
  assert.equal(env.ENVIRONMENT, 'test');
  assert.match(env.DATABASE_URL || '', /\/hasaki_dss_test(?:\?|$)/);
  assert.match(site, /^http:\/\/(?:127\.0\.0\.1|localhost):\d+$/);
  for (const k of ['CAT', 'MKT', 'ADMIN'])
    assert.ok(env['SEED_' + k + '_PASSWORD'], 'Missing test seed for ' + k);
  const browser = await chromium.launch({
    executablePath: env.CHROME_PATH || undefined,
    args: ['--disable-dev-shm-usage', '--disable-gpu'],
  });
  const p = await browser.newPage({
    viewport: { width: 1440, height: 930 },
    acceptDownloads: true,
    locale: 'vi-VN',
    timezoneId: 'Asia/Ho_Chi_Minh',
  });
  p.setDefaultTimeout(9000);
  p.on('pageerror', (e) => errors.push(e.message));
  p.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.status() + ' ' + r.url());
  });
  let allowed = '';
  // Do not submit any API data until that exact server confirms isolated test mode.
  await p.route('**/api/v1/**', async (route) => {
    const server = new URL(route.request().url()).origin;
    if (!/^http:\/\/(?:127\.0\.0\.1|localhost):\d+$/.test(server)) return route.abort();
    if (allowed !== server) {
      const check = await p.request.get(server + '/health');
      if (!(await check.json()).isolated_tests) return route.abort();
      allowed = server;
    }
    return route.continue();
  });
  const l = (selector) => p.locator(selector);
  const btn = (name) => p.getByRole('button', { name, exact: true });
  const nav = async (id) => {
    await l('[data-nav=' + id + ']').click();
  };
  const visible = async (text) => p.getByText(text, { exact: false }).first().waitFor();
  const snap = async (name, fullPage = false) => {
    if (!outputs) return;
    await p.evaluate(() => document.fonts.ready);
    await p.waitForTimeout(180);
    await p.screenshot({ path: path.join(outputs, name + '.png'), fullPage });
  };
  const checkWidth = async () =>
    assert.equal(
      await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      true,
      'Document overflow',
    );
  const clean = async () => {
    const shown = await l('body').innerText();
    assert.doesNotMatch(
      shown,
      /\b(demo|JSON|Has_Gift|Is_Combo_Pack|Is_Best_Seller_Q80|Score_Source|LIVE_INFERENCE|OOF_TRAIN|CP-\d\d|R_\d{3})\b|mô phỏng/i,
    );
    assert.match(shown, /không phải dự báo doanh số/);
    await checkWidth();
  };
  const login = async (name, key) => {
    await l('input[name=username]').fill(name);
    await l('input[name=password]').fill(env['SEED_' + key + '_PASSWORD']);
    await l('button[type=submit]').click();
    await l('.home-pair').waitFor();
    await l('.cluster-chart canvas').first().waitFor();
    assert.match(await l('.metrics').innerText(), /6\.953/);
    await clean();
    ok('Dashboard ' + key);
  };
  const logout = async () => {
    await btn('Đăng xuất').click();
    await l('input[name=username]').waitFor();
  };
  try {
    await p.route('https://**/*', route => route.abort());
    await p.goto(site);
    await l('.auth-title img').waitFor();
    const logo = await p.request.get(site + '/hasaki.webp');
    assert.equal(
      createHash('sha256')
        .update(await logo.body())
        .digest('hex'),
      'aa4bca110793694dffeb49d7b46b6ee51ba9d1fc106526c13e9d93aab59681f1',
    );
    assert.equal(await l('input[name=username]').inputValue(), '');
    await clean();
    ok('Original logo & login');
    await login('mkt_manager', 'MKT');
    assert.equal(await l('[data-nav=potential]').count(), 0);
    await nav('catalog');
    await p.getByPlaceholder('Tìm tên, mã sản phẩm hoặc SKU...').fill(sku);
    await l('tbody tr').filter({ hasText: sku }).first().locator('button').first().click();
    await btn('Đối chiếu khuyến mãi').waitFor();
    await clean();
    await snap('catalog');
    await btn('Đối chiếu khuyến mãi').click();
    await l('.promo-table').waitFor();
    assert.match(await l('.promo-sku').innerText(), /240\.000đ/);
    assert.match(await l('.promo-sku').innerText(), /61,1/);
    // The compatibility API still exposes the CP-20 eligibility counts (test_design_c).
    // The decision screen must show only rules above baseline as priorities.
    assert.deepEqual(await l('.distribution .legenditem b').allInnerTexts(), ['5', '8', '10', '0']);
    await clean();
    ok('Catalog to 23 options');
    await btn('Tra cứu ưu đãi').click();
    await visible('55 kết quả');
    assert.equal(await l('.reference tbody tr').count(), 55);
    await clean();
    await p.keyboard.press('Escape');
    await btn('Trang tiếp').click();
    await visible('7–11 trong 11');
    await l('.switcher button').nth(1).click();
    await visible('12 phương án toàn danh mục');
    await l('.switcher button').first().click();
    await btn('Bộ lọc').click();
    await l('.filterline select').selectOption('NEEDS_DATA');
    assert.equal(await l('.promo-table .state:not(.needs_data)').count(), 0);
    assert.ok((await l('.promo-table .needs_data').count()) > 0);
    await btn('Bộ lọc').click();
    await l('.strategy').first().click();
    await visible('Căn cứ thống kê');
    await clean();
    await p.keyboard.press('Escape');
    ok('Reference, pages, scope, filter, details');
    await btn('Tỷ lệ bán chạy').click();
    const values = await l('.percent-line b').allInnerTexts();
    assert.ok(parseFloat(values[0]) >= parseFloat(values[1]));
    await btn('Tỷ lệ bán chạy').click();
    await btn('Tỷ lệ bán chạy').click();
    await p.getByRole('checkbox', { name: 'Chọn Tặng quà', exact: true }).check();
    await p.getByRole('checkbox', { name: 'Chọn Tặng quà và thông báo ưu đãi', exact: true }).check();
    await snap('promo-live', true);
    await l('.promo-table .action').click();
    assert.equal(await l('.compare-item').count(), 2);
    assert.match(await l('.compare-grid').innerText(), /26,67%/);
    assert.match(await l('.comparison-note').innerText(), /0,55 điểm phần trăm/);
    await btn('Xem xét phương án').click();
    await l('.save-form input').fill(reason);
    await l('.save-form .action').click();
    await l('.success').waitFor();
    await nav('reports');
    const record = l('tr').filter({ hasText: reason });
    await record.locator('summary').click();
    assert.match(await record.innerText(), /12\s*\/\s*45/);
    await record.locator('summary').click();
    await clean();
    await snap('reports');
    const download = p.waitForEvent('download');
    await btn('Xuất báo cáo CSV').click();
    const csv = fs.readFileSync(await (await download).path(), 'utf-8');
    assert.ok(csv.includes(reason) && csv.includes('26,67%') && csv.includes('EX-01'));
    assert.ok(!csv.includes('Evidence_JSON') && !csv.includes('Has_Gift'));
    ok('Compare, save, reload evidence, Vietnamese CSV');
    await nav('flowb');
    await l('input[placeholder="Nhập SKU hoặc mã sản phẩm"]').waitFor();
    assert.equal(await l('input[placeholder="Nhập SKU hoặc mã sản phẩm"]').inputValue(), sku);
    await l('label').filter({ hasText: 'Tặng quà' }).locator('select').selectOption('true');
    await l('main button[type=submit]').click();
    await l('[data-result=scenario]').waitFor();
    assert.match(await l('[data-result=scenario]').innerText(), /422217969/);
    await clean();
    await snap('scenario');
    ok('Scenario for last selected product');
    await nav('promo');
    await btn('Đổi sản phẩm').click();
    await l('.searchbox input').fill('422447916');
    await l('.sku-row').filter({ hasText: '422447916' }).first().click();
    await visible('Sản phẩm đang hết hàng');
    await l('.promo-table tbody input').first().check();
    await l('.promo-table .action').click();
    assert.ok(await l('.save-form option[value="SELECTED"]').isDisabled());
    await p.keyboard.press('Escape');
    await p.setViewportSize({ width: 393, height: 852 });
    await clean();
    assert.ok(await l('.promo-table .scroll-table').evaluate((el) => el.scrollWidth <= el.clientWidth));
    assert.ok(
      await l('.promo-table tbody tr').evaluateAll((rows) =>
        rows.every((row) => {
          const checkbox = row.querySelector('input').getBoundingClientRect();
          const text = row.querySelector('.strategy').getBoundingClientRect();
          return checkbox.right < text.left && text.width > 130;
        }),
      ),
    );
    await snap('mobile-oos', true);
    await btn('Mở thanh bên').click();
    await nav('clusters');
    await visible('Ngưỡng bán chạy');
    await clean();
    await p.setViewportSize({ width: 1440, height: 930 });
    await snap('clusters');
    ok('Out-of-stock guard, mobile, clusters');
    await logout();
    await login('cat_manager', 'CAT');
    assert.equal(await l('[data-nav=promo]').count(), 0);
    await nav('flowb');
    await l('input[aria-label="Tên sản phẩm"]').fill('Kiểm tra tính tương đồng ' + stamp);
    await l('input[aria-label="Giá bán"]').fill('170000');
    await l('input[aria-label="Giá gốc"]').fill('160000');
    await btn('Đánh giá sản phẩm').click();
    await visible('Giá bán không được cao hơn giá gốc.');
    await l('input[aria-label="Giá gốc"]').fill('');
    await btn('Đánh giá sản phẩm').click();
    await l('[data-result=new]').waitFor();
    assert.match(await l('[data-result=new] > .facts').innerText(), /Chưa rõ/);
    await clean();
    await snap('newproduct');
    ok('New product without original price');
    await nav('potential');
    await l('tbody input[type=checkbox]').first().check();
    await p.getByPlaceholder('VD: Đợt rà soát SKU chăm sóc da mặt').fill(title);
    await btn('Tạo danh sách (1)').click();
    await visible('Đã tạo danh sách');
    await nav('shortlist');
    await l('button').filter({ hasText: title }).first().click();
    await btn('Chia sẻ với Marketing').click();
    await visible('Danh sách đã chia sẻ.');
    await clean();
    await snap('list');
    ok('Create and share shortlist');
    await logout();
    await login('mkt_manager', 'MKT');
    await nav('shortlist');
    await l('button').filter({ hasText: title }).first().click();
    await btn('Bắt đầu rà soát').click();
    await visible('Đã chuyển sang trạng thái');
    await btn('Chốt quyết định').click();
    await l('select')
      .filter({ has: l('optgroup') })
      .locator('option')
      .nth(1)
      .waitFor({ state: 'attached' });
    await l('select')
      .filter({ has: l('optgroup') })
      .selectOption({ index: 1 });
    await l('textarea[placeholder^="Nêu rõ"]').fill('Đối chiếu danh sách ' + stamp);
    await btn('Lưu quyết định').click();
    await visible('Đã lưu quyết định #');
    await nav('reports');
    await visible('Đối chiếu danh sách ' + stamp);
    ok('Marketing review with linked decision');
    await logout();
    await login('admin', 'ADMIN');
    assert.equal(await l('[data-nav=promo],[data-nav=flowb],[data-nav=shortlist]').count(), 0);
    await nav('admin');
    await visible('Xem chỉ số đánh giá mô hình');
    await l('main details summary').first().click();
    await l('.audit-details').first().waitFor();
    await clean();
    await snap('admin');
    await btn('Người dùng').click();
    await visible('mkt_manager');
    await clean();
    await btn('Nhật ký hoạt động').click();
    await l('main details summary').first().click();
    await l('.audit-details').first().waitFor();
    await clean();
    await nav('reports');
    await visible('Bạn có quyền xem lịch sử');
    assert.equal(await btn('Xuất báo cáo CSV').count(), 0);
    ok('Admin indicators, accounts, audit, read-only history');
    assert.deepEqual(errors, []);
    ok('No page exceptions or HTTP errors');
  } catch (e) {
    console.error('FAILED', String(e).slice(0, 1000), errors.slice(0, 3));
    console.error((await l('body').innerText()).slice(0, 750));
    await snap('e2e-error');
    throw e;
  } finally {
    await browser.close();
  }
}
run().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
