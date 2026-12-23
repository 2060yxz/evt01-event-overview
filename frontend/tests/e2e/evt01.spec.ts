import { test, expect } from 'playwright/test'
import fs from 'node:fs'

const BACKEND = 'http://127.0.0.1:8099'
const SHOTS = '../docs/shots'

test('EVT-01 全流程：AC1 改期联动 / AC2 待定场 / AC3 拖动三选 / AC4 两视图 / AC5 归档闸门 / AC6 筛选', async ({ page, request }) => {
  test.setTimeout(300000)

  // 每次跑都从同一份演示数据开始，保证断言可复现
  const reset = await request.post(`${BACKEND}/api/_seed/reset`)
  expect(reset.ok()).toBeTruthy()
  const list = await (await request.get(`${BACKEND}/api/events`)).json()
  const id: Record<string, string> = Object.fromEntries(list.items.map((i: any) => [i.city, i.id]))

  // ---------- AC1：改期前 ----------
  await page.goto('/#/')
  await expect(page.getByTestId('event-table')).toBeVisible()
  await expect(page.getByTestId('row-北京')).toContainText('城市马拉松')
  await expect(page.getByTestId('date-深圳')).toContainText('日期待定')
  // 逾期数是现算的（随当天日期变），只锁格式，不锁具体条数
  await expect(page.getByTestId('overdue-北京')).toContainText(/任务 \d+ \+ 模块 \d+/)
  await expect(page.getByTestId('equity-深圳')).toContainText('2 项')

  // 待兑现权益是逐场补拉 summary 算出来的，等它落地再快照，否则会比到「…」
  for (const city of ['北京', '上海', '广州', '深圳']) {
    await expect(page.getByTestId(`equity-${city}`)).not.toContainText('…')
  }
  const before: Record<string, string> = {}
  for (const city of ['北京', '上海', '广州', '深圳']) before[city] = await page.getByTestId(`row-${city}`).innerText()
  await page.waitForTimeout(2500)
  await page.screenshot({ path: `${SHOTS}/ac01-总表改期前.png`, fullPage: true })

  // 第三场（广州）改 T3 待办日期 +2 天
  await page.goto(`/#/events/${id['广州']}/tasks`)
  await expect(page.getByTestId('due-input-T3')).toBeVisible()
  await page.getByTestId('due-input-T3').fill('2026-12-18')
  await page.getByTestId('save-due-T3').click()
  await expect(page.getByTestId('banner')).toContainText('2026-12-18')
  await page.waitForTimeout(2500)

  // ---------- AC1：改期后，总表同步、其余三场逐字段不变 ----------
  await page.goto('/#/')
  await expect(page.getByTestId('next-due-广州')).toContainText('2026-12-18')
  for (const city of ['北京', '上海', '广州', '深圳']) {
    await expect(page.getByTestId(`equity-${city}`)).not.toContainText('…')
  }
  for (const city of ['北京', '上海', '深圳']) {
    expect(await page.getByTestId(`row-${city}`).innerText()).toBe(before[city])
  }
  await page.waitForTimeout(2500)
  await page.screenshot({ path: `${SHOTS}/ac01-总表改期后.png`, fullPage: true })

  // 甘特图读到同一条记录的新日期
  await page.goto(`/#/events/${id['广州']}/gantt`)
  await expect(page.getByTestId('gantt-dates-T3')).toContainText('2026-12-18')
  await page.waitForTimeout(2500)
  await page.screenshot({ path: `${SHOTS}/ac01-甘特同步.png`, fullPage: true })

  // ---------- AC4：协办视图（外部主办方 → 我方待收 → 已谈资源） ----------
  await page.goto(`/#/events/${id['上海']}`)
  await expect(page.getByTestId('home-title')).toContainText('上海')
  await expect(page.getByTestId('home-title')).toContainText('协办')
  expect(await page.getByTestId('block-order').innerText()).toContain('外部主办方 → 我方待收 → 已谈资源')
  await page.getByTestId('drill-receivable').click()
  await expect(page.getByTestId('drill-sum')).toContainText('一致')
  await expect(page.getByTestId('drill-panel')).toContainText('赞助款')
  await page.waitForTimeout(2500)
  await page.screenshot({ path: `${SHOTS}/ac04-协办首页与数字下钻.png`, fullPage: true })

  // ---------- AC4：主办视图（报名人数 → 当日排期 → 到岗缺口 → 我方待交付） ----------
  await page.goto(`/#/events/${id['北京']}`)
  await expect(page.getByTestId('home-title')).toContainText('北京')
  expect(await page.getByTestId('block-order').innerText()).toContain('报名人数 → 当日排期 → 到岗缺口 → 我方待交付')
  await page.getByTestId('drill-registered_count').click()
  await expect(page.getByTestId('drill-sum')).toContainText('一致')
  await expect(page.getByTestId('next-step')).toContainText('确认物料到货时间')
  await page.waitForTimeout(2500)
  await page.screenshot({ path: `${SHOTS}/ac04-主办首页与数字下钻.png`, fullPage: true })

  // 协办场：取消必须填原因（422），不改变数据
  await page.goto(`/#/events/${id['上海']}/lifecycle`)
  await page.getByTestId('cancel-btn').click()
  await expect(page.getByTestId('lifecycle-error')).toContainText('取消活动必须填写原因')
  await expect(page.getByTestId('status-current')).toContainText('举办中')

  // ---------- AC2：日期待定场仍能建任务、首页仍见合作进展 ----------
  await page.goto(`/#/events/${id['深圳']}`)
  await expect(page.getByTestId('home-title')).toContainText('深圳')
  await expect(page.getByTestId('date-tbd')).toBeVisible()
  await expect(page.getByTestId('coop-list')).toContainText('深大团委')
  await page.goto(`/#/events/${id['深圳']}/tasks`)
  await page.getByTestId('new-title').fill('T3 场地复勘（新增）')
  await page.getByTestId('new-start').fill('2026-12-19')
  await page.getByTestId('new-due').fill('2026-12-21')
  await page.getByTestId('new-submit').click()
  await expect(page.getByTestId('banner')).toContainText('日期待定')
  await page.goto(`/#/events/${id['深圳']}`)
  await expect(page.getByTestId('home-title')).toContainText('深圳')
  await expect(page.getByTestId('home-task-list')).toContainText('T3 场地复勘（新增）')
  await page.waitForTimeout(2500)
  await page.screenshot({ path: `${SHOTS}/ac02-待定场任务与合作进展.png`, fullPage: true })

  // ---------- AC3：甘特拖动有依赖的任务，三选 ----------
  await page.goto(`/#/events/${id['北京']}/gantt`)
  const bar = page.getByTestId('gantt-bar-T2')
  const box = (await bar.boundingBox())!
  await page.mouse.move(box.x + 40, box.y + box.height / 2)
  await page.mouse.down()
  await page.mouse.move(box.x + 40 + 2 * 56, box.y + box.height / 2, { steps: 12 })
  await page.mouse.up()
  await expect(page.getByTestId('reschedule-dialog')).toBeVisible()
  await expect(page.getByTestId('affected-list')).toContainText('T3 物料到货验收')
  await expect(page.getByTestId('affected-list')).toContainText('T4 供应商比价')
  await page.waitForTimeout(2500)
  await page.screenshot({ path: `${SHOTS}/ac03-拖动三选对话框.png`, fullPage: true })

  const t3Before = (await (await request.get(`${BACKEND}/api/tasks?event_id=${id['北京']}`)).json()).items.find(
    (t: any) => t.title.startsWith('T3'),
  )
  await page.getByTestId('btn-cascade').click()
  await expect(page.getByTestId('gantt-banner')).toContainText('一并调整')
  await page.waitForTimeout(2500)
  const t3After = (await (await request.get(`${BACKEND}/api/tasks?event_id=${id['北京']}`)).json()).items.find(
    (t: any) => t.title.startsWith('T3'),
  )
  expect(t3After.start_at > t3Before.start_at).toBeTruthy()
  expect(t3After.id).toBe(t3Before.id) // 表格与甘特同一条记录

  // ---------- AC5：阶段流转 → 归档闸门 409 → 逐条处理 → 归档成功 ----------
  await page.goto(`/#/events/${id['北京']}/lifecycle`)
  await page.getByTestId('btn-next-ongoing').click()
  await expect(page.getByTestId('status-current')).toContainText('举办中')
  await page.getByTestId('btn-next-wrapping').click()
  await expect(page.getByTestId('status-current')).toContainText('收尾中')
  await page.waitForTimeout(2500)
  await page.getByTestId('archive-btn').click()
  await expect(page.getByTestId('gate-panel')).toBeVisible()
  await expect(page.getByTestId('blocker-list')).toBeVisible()
  await page.waitForTimeout(2500)
  await page.screenshot({ path: `${SHOTS}/ac05-归档闸门409与逐条处理.png`, fullPage: true })

  await page.getByText('直接关闭').first().click()
  await page.waitForTimeout(600)
  await page.getByText('直接关闭').first().click()
  await page.waitForTimeout(600)
  await page.getByText('转为跟进任务').first().click()
  await expect(page.getByTestId('lifecycle-banner')).toContainText('跟进任务')

  await page.getByTestId('archive-btn').click()
  await expect(page.getByTestId('status-current')).toContainText('已归档')
  await expect(page.getByTestId('event-list')).toContainText('event.archived')
  await expect(page.getByTestId('receipt-list')).toContainText('EVT-02')

  // ---------- AC6：总表筛选（后端 SQL 生效） ----------
  await page.goto('/#/')
  await expect(page.getByTestId('row-北京')).toBeVisible()
  await page.waitForTimeout(2000)
  await page.getByTestId('filter-city').selectOption('北京')
  await expect(page.getByTestId('row-北京')).toBeVisible()
  await expect(page.getByTestId('row-上海')).toHaveCount(0)
  await expect(page.getByTestId('row-广州')).toHaveCount(0)
  await page.getByTestId('filter-reset').click()
  await page.getByTestId('filter-role').selectOption('协办')
  await expect(page.getByTestId('row-上海')).toBeVisible()
  await expect(page.getByTestId('row-北京')).toHaveCount(0)
  await page.getByTestId('filter-reset').click()
  await page.getByTestId('filter-owner').fill('u-wang')
  await expect(page.getByTestId('row-北京')).toBeVisible()
  await expect(page.getByTestId('row-广州')).toBeVisible()
  await expect(page.getByTestId('row-上海')).toHaveCount(0)
  await page.getByTestId('filter-reset').click()
  await page.getByTestId('filter-from').fill('2027-01-01')
  await page.getByTestId('filter-to').fill('2027-02-01')
  await expect(page.getByTestId('row-北京')).toBeVisible()
  await expect(page.getByTestId('row-深圳')).toHaveCount(0) // 日期待定场不入选
  await expect(page.getByTestId('filter-note')).toContainText('日期待定场不入选')
  await page.waitForTimeout(3000)
  // AC6 证据：时间区间筛选后仅剩北京场，日期待定场被排除并在旁注说明
  await page.screenshot({ path: `${SHOTS}/ac06-筛选与逾期口径.png`, fullPage: true })

  // 录屏落到 docs/shots
  const video = page.video()
  await page.context().close()
  const src = await video!.path()
  fs.copyFileSync(src, `${SHOTS}/demo.webm`)
})
