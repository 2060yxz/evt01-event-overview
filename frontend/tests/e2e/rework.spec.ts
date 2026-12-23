import { test, expect } from 'playwright/test'

const BACKEND = 'http://127.0.0.1:8099'
const SHOTS = '../docs/shots'

test('返工 9 条验收：建活动 / 参与组织 / 外链与开关 / 改期事件 / 下钻 / 任务字段', async ({ page, request }) => {
  test.setTimeout(300000)
  const reset = await request.post(`${BACKEND}/api/_seed/reset`)
  expect(reset.ok()).toBeTruthy()
  const list = await (await request.get(`${BACKEND}/api/events`)).json()
  const id: Record<string, string> = Object.fromEntries(list.items.map((i: any) => [i.city, i.id]))

  // ---------- 1 新建活动：日期留空＝按「日期待定」建草稿 ----------
  await page.goto('/#/')
  await page.getByTestId('new-event-name').fill('年度答谢会')
  await page.getByTestId('new-event-role').selectOption('主办')
  await page.getByTestId('new-event-owner').fill('u-wang')
  await page.getByTestId('new-event-submit').click()
  // 建完直接进单场首页（首页自己显示「日期待定」标签）
  await expect(page.getByTestId('home-title')).toContainText('年度答谢会')
  await expect(page.getByTestId('date-tbd')).toContainText('日期待定')
  await page.screenshot({ path: `${SHOTS}/rew01-新建待定活动.png`, fullPage: true })

  // ---------- 2 参与组织：同一活动编号下登记多个 ----------
  for (const [name, role, contact] of [
    ['市体育局', '主办方', '王科长'],
    ['赛事运营公司', '承办方', '李经理'],
    ['裁判组', '支持单位', ''],
  ] as [string, string, string][]) {
    await page.getByTestId('org-name').fill(name)
    await page.getByTestId('org-role').selectOption(role)
    if (contact) await page.getByTestId('org-contact').fill(contact)
    await page.getByTestId('org-submit').click()
    await expect(page.getByTestId('org-list')).toContainText(name)
  }
  await expect(page.getByTestId('org-list')).toContainText('赛事运营公司')
  await expect(page.getByTestId('org-list')).toContainText('裁判组')

  // ---------- 3 外部链接 + 两个开关 ----------
  const evId = (await (await request.get(`${BACKEND}/api/events`)).json()).items.find(
    (i: any) => i.name === '年度答谢会',
  ).id
  await page.getByTestId('link-kind').selectOption('原飞书表格')
  await page.getByTestId('link-title').fill('答谢会进度表')
  await page.getByTestId('link-url').fill('https://example.com/sheet/thanks')
  await page.getByTestId('link-submit').click()
  await expect(page.getByTestId('link-list')).toContainText('答谢会进度表')
  await page.getByTestId('flag-competition').click()
  await expect(page.getByTestId('banner')).toContainText('已打开赛事页')
  await page.getByTestId('flag-promo').click()
  await expect(page.getByTestId('banner')).toContainText('已打开宣发日历')
  for (const [field, want] of [['competition_page', true], ['promo_calendar', true]] as [string, boolean][]) {
    const f = await (await request.get(`${BACKEND}/api/events/${evId}/module-flags`)).json()
    expect(f[field]).toBe(want)
  }
  await expect(page.getByTestId('flag-competition')).toBeChecked()
  await expect(page.getByTestId('flag-promo')).toBeChecked()
  await page.screenshot({ path: `${SHOTS}/rew02-参与组织与链接与开关.png`, fullPage: true })

  // ---------- 4 活动改期：发 event.rescheduled ----------
  await page.getByTestId('event-date-input').fill('2027-02-02')
  await page.getByTestId('event-date-save').click()
  await expect(page.getByTestId('banner')).toContainText('event.rescheduled')
  const evs = await (await request.get(`${BACKEND}/api/events/${evId}/events`)).json()
  const rs = evs.items.filter((e: any) => e.type === 'event.rescheduled')
  expect(rs.length).toBeGreaterThanOrEqual(1)
  expect(rs[rs.length - 1].payload.scheduled_date).toBe('2027-02-02')
  // 清空＝改回待定
  await page.getByTestId('event-date-input').fill('')
  await page.getByTestId('event-date-save').click()
  await expect(page.getByTestId('date-tbd')).toContainText('日期待定')
  await page.screenshot({ path: `${SHOTS}/rew03-改期与改回待定.png`, fullPage: true })

  // ---------- 5 两个角色都含待收/待交，逐个能点开 ----------
  for (const [city, role] of [['北京', '主办'], ['上海', '协办']] as [string, string][]) {
    await page.goto(`/#/events/${id[city]}`)
    await expect(page.getByTestId('home-title')).toContainText(role)
    for (const key of ['receivable', 'deliverable', 'equity_pending', 'overdue_total']) {
      await expect(page.getByTestId(`block-${key}`)).toBeVisible()
      await page.getByTestId(`drill-${key}`).click()
      await expect(page.getByTestId('drill-panel')).toBeVisible()
      await expect(page.getByTestId('drill-sum')).toContainText('一致')
      await page.getByRole('button', { name: '关闭明细' }).click()
    }
  }
  await page.getByTestId('drill-receivable').click()
  await expect(page.getByTestId('drill-panel')).toContainText('赞助款')
  await page.screenshot({ path: `${SHOTS}/rew04-待收明细下钻.png`, fullPage: true })

  // ---------- 6 阻塞事项与应用两口径 ----------
  const blockers = await (await request.get(`${BACKEND}/api/events/${id['北京']}/blockers`)).json()
  expect(blockers.scope).toBe('blocked_tasks_and_module_blockers')
  expect(blockers.items.length).toBeGreaterThanOrEqual(1)

  // ---------- 7/8 任务：关联编号、负责人、开始、状态中文 ----------
  await page.goto(`/#/events/${id['北京']}/tasks`)
  await expect(page.getByTestId('status-T1')).toHaveValue('done')
  await expect(page.getByTestId('status-T1')).toContainText('已完成')
  await page.getByTestId('owner-T2').fill('u-qian')
  await page.getByTestId('owner-T2').blur()
  await expect(page.getByTestId('banner')).toContainText('已改负责人')
  await page.getByTestId('status-T2').selectOption('blocked')
  await expect(page.getByTestId('banner')).toContainText('已改状态')
  const tasks = await (await request.get(`${BACKEND}/api/tasks?event_id=${id['北京']}`)).json()
  const t2 = tasks.items.find((t: any) => t.title.startsWith('T2'))
  expect(t2.owner_id).toBe('u-qian')
  expect(t2.status).toBe('blocked')
  expect(t2.status_label).toBe('阻塞')
  await page.screenshot({ path: `${SHOTS}/rew05-任务表字段.png`, fullPage: true })
})
