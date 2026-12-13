import { useEffect, useState } from 'react'
import { get, prettyDate, prettyTime, STATUS_CN } from '../api'

export default function EventHome({ id, nav }: { id: string; nav: (h: string) => void }) {
  const [detail, setDetail] = useState<any>(null)
  const [summary, setSummary] = useState<any>(null)
  const [tasks, setTasks] = useState<any[]>([])
  const [drill, setDrill] = useState<any>(null)
  const [error, setError] = useState('')

  const load = async () => {
    try {
      const [d, s, t] = await Promise.all([
        get(`/api/events/${id}`),
        get(`/api/events/${id}/summary`),
        get(`/api/tasks?event_id=${id}`),
      ])
      setDetail(d)
      setSummary(s)
      setTasks(t.items)
      setError('')
    } catch (e: any) {
      setError(String(e.message ?? e))
    }
  }

  useEffect(() => {
    load()
  }, [id])

  const openBlock = async (key: string) => {
    const d = await get(`/api/events/${id}/summary/${key}`)
    setDrill(d)
  }

  if (error) return <div className="banner err">{error}</div>
  if (!detail || !summary) return <div className="empty">加载中…</div>

  const ev = detail.event
  const isTbd = ev.scheduled_date === null || ev.scheduled_date === undefined

  return (
    <>
      <h1 data-testid="home-title">
        {ev.name} <span className="sub" style={{ fontSize: 14 }}>· {ev.city} · {ev.our_role}</span>
      </h1>
      <p className="sub">
        举办日期：{isTbd ? <span className="tag warn" data-testid="date-tbd">日期待定</span> : prettyDate(ev.scheduled_date)} · 阶段：
        {STATUS_CN[ev.status] ?? ev.status} · 负责人 {ev.owner_id} · 最近更新 {prettyTime(summary.updated_at_max)}
      </p>

      <div className="row">
        <div className="col">
          <div className="panel">
            <h2>时间地点</h2>
            <div>城市：{ev.city}</div>
            <div>举办日期：{isTbd ? '日期待定（仍可建任务、看合作进展）' : prettyDate(ev.scheduled_date)}</div>
            <div>时区：{summary.timezone}</div>
            {detail.links?.length > 0 && (
              <div style={{ marginTop: 8 }}>
                外部链接：
                {detail.links.map((l: any) => (
                  <div key={l.url} className="sub">
                    {l.kind} · {l.title} · {l.url}
                  </div>
                ))}
              </div>
            )}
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
            <p className="sub" style={{ marginBottom: 0 }}>
              待兑现权益：{summary.cooperation?.filter((c: any) => c.status !== '已完成').length ?? 0} 项（状态不是「已完成」的权益项）
            </p>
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
                    <td>{t.status}</td>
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
            <div className="row" style={{ marginTop: 12 }}>
              {summary.blocks.map((b: any) => (
                <div className="stat" key={b.key} data-testid={`block-${b.key}`}>
                  <div className="k">
                    {b.name}
                    {!b.connected && <span className="tag warn" style={{ marginLeft: 6 }}>未接入</span>}
                  </div>
                  {b.connected ? (
                    <div className="v" data-testid={`block-value-${b.key}`}>
                      {b.key === 'receivable' ? (b.value / 100).toFixed(2) + ' 元' : b.value}
                    </div>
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
                        <td>{x.name}</td>
                        <td className="mono">{drill.key === 'receivable' ? (x.value / 100).toFixed(2) + ' 元' : x.value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="sub" data-testid="drill-sum">
                  分项合计 {drill.key === 'receivable' ? (drill.sum_of_breakdown / 100).toFixed(2) + ' 元' : drill.sum_of_breakdown} ·
                  总数 {drill.key === 'receivable' ? (drill.value / 100).toFixed(2) + ' 元' : drill.value} ·
                  {drill.sum_of_breakdown === drill.value ? ' 一致' : ' 不一致'}
                </p>
                <button onClick={() => setDrill(null)}>关闭明细</button>
              </div>
            )}
          </div>

          <div className="panel">
            <h2>阻塞事项（{summary.blockers.length}）</h2>
            {summary.blockers.length ? (
              <ul data-testid="blockers">
                {summary.blockers.map((b: any) => (
                  <li key={b.task_id}>
                    {b.title} · {b.status} · 到期 {prettyDate(b.due_at)} · 负责人 {b.owner_id ?? '未指派'}
                  </li>
                ))}
              </ul>
            ) : (
              <div className="sub">无未关闭事项</div>
            )}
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
