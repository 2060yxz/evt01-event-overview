import { useEffect, useState } from 'react'
import { errorText, get, prettyDate, prettyTime, send, STATUS_CN, TASK_STATUS_CN } from '../api'

export default function EventHome({ id, nav }: { id: string; nav: (h: string) => void }) {
  const [detail, setDetail] = useState<any>(null)
  const [summary, setSummary] = useState<any>(null)
  const [tasks, setTasks] = useState<any[]>([])
  const [scopes, setScopes] = useState<any>(null)
  const [drill, setDrill] = useState<any>(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [dateDraft, setDateDraft] = useState('')
  const [org, setOrg] = useState({ name: '', org_role: '协办方', contact: '', note: '' })
  const [link, setLink] = useState({ kind: '策划案', title: '', url: '' })

  const load = async () => {
    try {
      const [d, s, t, b] = await Promise.all([
        get(`/api/events/${id}`),
        get(`/api/events/${id}/summary`),
        get(`/api/tasks?event_id=${id}`),
        get(`/api/events/${id}/blockers`),
      ])
      setDetail(d)
      setSummary(s)
      setTasks(t.items)
      setScopes(b)
      setDateDraft(d.event.scheduled_date ?? '')
      setError('')
    } catch (e: any) {
      setError(String(e.message ?? e))
    }
  }

  useEffect(() => {
    // 切场（或首次进入）先清掉上一场留下的提示与下钻面板
    setMsg('')
    setError('')
    setDrill(null)
    load()
  }, [id])

  const openBlock = async (key: string) => {
    const d = await get(`/api/events/${id}/summary/${key}`)
    setDrill(d)
  }

  const saveDate = async () => {
    setErr('')
    const r = await send('PATCH', `/api/events/${id}`, {
      scheduled_date: dateDraft ? dateDraft : null,
      operator: 'home-ui',
    })
    if (!r.ok) {
      setErr(errorText(r.body))
      return
    }
    await load()
    const rs = r.body.rescheduled
    setNote(rs?.changed
      ? `已改活动举办日期：${rs.old_scheduled_date ?? '待定'} → ${rs.scheduled_date ?? '待定'}（对外发 event.rescheduled，订阅方 EVT-02/EVT-07/EVT-09）`
      : '日期未变，没有发事件')
  }

  const addOrg = async () => {
    setErr('')
    const body: any = { name: org.name, org_role: org.org_role }
    if (org.contact) body.contact = org.contact
    if (org.note) body.note = org.note
    const r = await send('POST', `/api/events/${id}/orgs`, body)
    if (!r.ok) {
      setErr(errorText(r.body))
      return
    }
    setOrg({ name: '', org_role: '协办方', contact: '', note: '' })
    await load()
    setNote('已登记参与组织（与该场活动共用同一个活动编号）')
  }

  const addLink = async () => {
    setErr('')
    const r = await send('POST', `/api/events/${id}/links`, link)
    if (!r.ok) {
      setErr(errorText(r.body))
      return
    }
    setLink({ kind: '策划案', title: '', url: '' })
    await load()
    setNote('已保存外部链接')
  }

  const toggleFlag = async (field: 'competition_page' | 'promo_calendar', value: boolean) => {
    setErr('')
    const r = await send('PATCH', `/api/events/${id}/module-flags`, { [field]: value })
    if (!r.ok) {
      setErr(errorText(r.body))
      return
    }
    await load()
    setNote(`已${value ? '打开' : '关闭'}${field === 'competition_page' ? '赛事页（EVT-08 读取）' : '宣发日历（EVT-07 读取）'}`)
  }

  const setErr = (s: string) => {
    setError(s)
    if (s) setMsg('')
  }
  const setNote = (s: string) => {
    setMsg(s)
    setError('')
  }

  if (error && !detail) return <div className="banner err">{error}</div>
  if (!detail || !summary) return <div className="empty">加载中…</div>

  const ev = detail.event
  const isTbd = ev.scheduled_date === null || ev.scheduled_date === undefined
  const fmt = (key: string, v: any) => (key === 'receivable' ? (v / 100).toFixed(2) + ' 元' : v)

  return (
    <>
      <h1 data-testid="home-title">
        {ev.name} <span className="sub" style={{ fontSize: 14 }}>· {ev.city} · {ev.our_role}</span>
      </h1>
      <p className="sub">
        举办日期：{isTbd ? <span className="tag warn" data-testid="date-tbd">日期待定</span> : prettyDate(ev.scheduled_date)} · 阶段：
        {STATUS_CN[ev.status] ?? ev.status} · 负责人 {ev.owner_id} · 最近更新 {prettyTime(summary.updated_at_max)}
      </p>
      {error && <div className="banner err">{error}</div>}
      {msg && <div className="banner" data-testid="banner">{msg}</div>}

      <div className="row">
        <div className="col">
          <div className="panel">
            <h2>时间地点</h2>
            <div>城市：{ev.city}</div>
            <div>举办日期：{isTbd ? '日期待定（仍可建任务、看合作进展）' : prettyDate(ev.scheduled_date)}</div>
            <div>时区：{summary.timezone}</div>
            <div className="filters" style={{ marginTop: 10 }}>
              <label>
                改活动举办日期
                <input
                  data-testid="event-date-input"
                  type="date"
                  value={dateDraft}
                  onChange={(e) => setDateDraft(e.target.value)}
                />
              </label>
              <button data-testid="event-date-save" onClick={saveDate}>保存日期</button>
              <span className="sub">留空＝改回「日期待定」；只有真的变了才发 event.rescheduled</span>
            </div>
          </div>

          <div className="panel">
            <h2>参与组织（{detail.orgs?.length ?? 0}）</h2>
            {(detail.orgs?.length ?? 0) > 0 ? (
              <table className="grid" data-testid="org-list">
                <thead>
                  <tr>
                    <th>组织</th>
                    <th>角色</th>
                    <th>联系人</th>
                    <th>备注</th>
                  </tr>
                </thead>
                <tbody>
                  {detail.orgs.map((o: any) => (
                    <tr key={o.id}>
                      <td>{o.name}</td>
                      <td>{o.org_role}</td>
                      <td>{o.contact ?? '—'}</td>
                      <td className="sub">{o.note ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="empty">尚未登记参与组织</div>
            )}
            <div className="filters" style={{ marginTop: 10 }}>
              <label>
                组织名称
                <input data-testid="org-name" value={org.name} onChange={(e) => setOrg({ ...org, name: e.target.value })} />
              </label>
              <label>
                角色
                <select data-testid="org-role" value={org.org_role} onChange={(e) => setOrg({ ...org, org_role: e.target.value })}>
                  {['主办方', '协办方', '承办方', '支持单位', '其他'].map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </label>
              <label>
                联系人
                <input data-testid="org-contact" value={org.contact} onChange={(e) => setOrg({ ...org, contact: e.target.value })} />
              </label>
              <button data-testid="org-submit" onClick={addOrg}>登记组织</button>
            </div>
            <p className="sub" style={{ marginBottom: 0 }}>同一场活动的总表、任务表、甘特图都指向这一个活动编号。</p>
          </div>

          <div className="panel">
            <h2>外部链接与模块开关</h2>
            {(detail.links?.length ?? 0) > 0 ? (
              <table className="grid" data-testid="link-list">
                <tbody>
                  {detail.links.map((l: any) => (
                    <tr key={l.id}>
                      <td>{l.kind}</td>
                      <td>{l.title}</td>
                      <td className="mono sub" style={{ wordBreak: 'break-all' }}>{l.url}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="empty">还没有外部链接（原飞书表格、策划案等）</div>
            )}
            <div className="filters" style={{ marginTop: 10 }}>
              <label>
                类型
                <select data-testid="link-kind" value={link.kind} onChange={(e) => setLink({ ...link, kind: e.target.value })}>
                  {['原飞书表格', '策划案', '其他'].map((k) => (
                    <option key={k} value={k}>{k}</option>
                  ))}
                </select>
              </label>
              <label>
                标题
                <input data-testid="link-title" value={link.title} onChange={(e) => setLink({ ...link, title: e.target.value })} />
              </label>
              <label>
                地址
                <input data-testid="link-url" value={link.url} onChange={(e) => setLink({ ...link, url: e.target.value })} />
              </label>
              <button data-testid="link-submit" onClick={addLink}>保存链接</button>
            </div>
            <div className="filters" style={{ marginTop: 10 }}>
              <label>
                <input
                  type="checkbox"
                  data-testid="flag-competition"
                  checked={!!detail.module_flags?.competition_page}
                  onChange={(e) => toggleFlag('competition_page', e.target.checked)}
                />
                赛事页（EVT-08 读取）
              </label>
              <label>
                <input
                  type="checkbox"
                  data-testid="flag-promo"
                  checked={!!detail.module_flags?.promo_calendar}
                  onChange={(e) => toggleFlag('promo_calendar', e.target.checked)}
                />
                宣发日历（EVT-07 读取）
              </label>
            </div>
          </div>

          <div className="panel">
            <h2>
              合作进展 <span className="tag">桩数据 · EVT-02 未接入</span>
            </h2>
            {summary.cooperation?.length ? (
              <table className="grid" data-testid="coop-list">
                <thead>
                  <tr>
                    <th>合作方</th>
                    <th>权益 / 事项</th>
                    <th>状态</th>
                    <th>备注</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.cooperation.map((c: any, i: number) => (
                    <tr key={i}>
                      <td>{c.counterparty}</td>
                      <td>{c.item}</td>
                      <td>{c.status}</td>
                      <td className="sub">{c.note ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="empty">暂无合作数据</div>
            )}
          </div>

          <div className="panel">
            <h2>任务（{tasks.length}）</h2>
            <table className="grid" data-testid="home-task-list">
              <thead>
                <tr>
                  <th>任务</th>
                  <th>状态</th>
                  <th>起</th>
                  <th>止</th>
                </tr>
              </thead>
              <tbody>
                {tasks.slice(0, 6).map((t: any) => (
                  <tr key={t.id}>
                    <td>{t.title}</td>
                    <td>{t.status_label ?? TASK_STATUS_CN[t.status] ?? t.status}</td>
                    <td className="mono">{prettyDate(t.start_at)}</td>
                    <td className="mono">{prettyDate(t.due_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p style={{ marginBottom: 0 }}>
              <a href={`#/events/${id}/tasks`}>打开任务表</a> · <a href={`#/events/${id}/gantt`}>打开甘特图</a> ·{' '}
              <a href={`#/events/${id}/lifecycle`}>阶段与归档</a>
            </p>
          </div>
        </div>

        <div className="col">
          <div className="panel">
            <h2>
              {ev.our_role === '协办' ? '协办视图：优先看外部主办方与已谈资源' : '主办视图：优先看报名、排期、到岗与待交付'}
            </h2>
            <div className="sub" data-testid="block-order">
              区块顺序：{summary.blocks.map((b: any) => b.name).join(' → ')}
            </div>
            <div className="sub">角色只决定先后顺序：两种视图都含「我方待收」「我方待交付」，每个数字都能点开看组成明细。</div>
            <div className="row" style={{ marginTop: 12 }}>
              {summary.blocks.map((b: any) => (
                <div className="stat" key={b.key} data-testid={`block-${b.key}`}>
                  <div className="k">
                    {b.name}
                    {!b.connected && <span className="tag warn" style={{ marginLeft: 6 }}>未接入</span>}
                  </div>
                  {b.connected ? (
                    <div className="v" data-testid={`block-value-${b.key}`}>{fmt(b.key, b.value)}</div>
                  ) : (
                    <div className="v na">模块未接入·桩数据</div>
                  )}
                  <button data-testid={`drill-${b.key}`} disabled={!b.connected} onClick={() => openBlock(b.key)}>
                    查看组成明细
                  </button>
                </div>
              ))}
            </div>

            {drill && (
              <div className="panel" style={{ marginTop: 12 }} data-testid="drill-panel">
                <h3>
                  {drill.name} · 明细（{drill.key}）
                </h3>
                <table className="grid">
                  <tbody>
                    {drill.breakdown.map((x: any, i: number) => (
                      <tr key={i}>
                        <td>{x.label ?? x.name}</td>
                        <td className="mono">{fmt(drill.key, x.value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {drill.items?.length > drill.breakdown.length && (
                  <ul className="sub">
                    {drill.items.map((x: any, i: number) => (
                      <li key={i}>
                        {x.label ?? x.name} · {x.due_at ? '到期 ' + prettyDate(x.due_at) : x.module ?? ''} · {fmt(drill.key, x.value)}
                      </li>
                    ))}
                  </ul>
                )}
                <p className="sub" data-testid="drill-sum">
                  分项合计 {fmt(drill.key, drill.sum_of_breakdown)} · 总数 {fmt(drill.key, drill.value)} ·
                  {drill.sum_of_breakdown === drill.value ? ' 一致' : ' 不一致'}
                </p>
                <button onClick={() => setDrill(null)}>关闭明细</button>
              </div>
            )}
          </div>

          <div className="panel">
            <h2>阻塞事项（{summary.blockers.length}）</h2>
            <p className="sub" style={{ marginTop: 0 }}>口径：状态为「阻塞」的任务 + 各模块上报的阻塞项。</p>
            {summary.blockers.length ? (
              <ul data-testid="blockers">
                {summary.blockers.map((b: any, i: number) => (
                  <li key={b.task_id ?? b.blocker_id ?? i}>
                    {b.source === 'module' ? (
                      <>
                        <span className="tag">{b.module}</span> {b.title} · 编号 {b.ref_id ?? '—'} · 上报 {prettyTime(b.reported_at)}
                      </>
                    ) : (
                      <>
                        {b.title} · {TASK_STATUS_CN[b.status] ?? b.status} · 到期 {prettyDate(b.due_at)} · 负责人 {b.owner_id ?? '未指派'}
                      </>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <div className="sub">无阻塞事项</div>
            )}
            <p className="sub" style={{ marginBottom: 0 }}>
              归档闸门另用「遗留项」口径：{scopes?.archive_leftovers?.count ?? 0} 条未完成任务（含待开始、进行中）。
            </p>
          </div>

          <div className="panel">
            <h2>下一步</h2>
            {ev.next_step ? (
              <div data-testid="next-step">{ev.next_step}</div>
            ) : (
              <div className="tag warn" data-testid="next-step-hint">
                下一步为空，请负责人补充下一步
              </div>
            )}
          </div>

          <div className="panel">
            <h2>模块接入情况</h2>
            <table className="grid">
              <thead>
                <tr>
                  <th>模块</th>
                  <th>逾期上报</th>
                  <th>接入</th>
                </tr>
              </thead>
              <tbody>
                {summary.overdue.breakdown.map((m: any) => (
                  <tr key={m.module}>
                    <td>{m.name}</td>
                    <td className="mono">{m.connected ? m.overdue : '未接入'}</td>
                    <td>{m.connected ? '已接入（桩）' : '未接入'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="sub" style={{ marginBottom: 0 }}>
              逾期合计 {summary.overdue.total} = 任务 {summary.overdue.task_overdue} + 模块 {summary.overdue.module_overdue}
            </p>
          </div>
        </div>
      </div>
    </>
  )
}
