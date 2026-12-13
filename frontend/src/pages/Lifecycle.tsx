import { useEffect, useState } from 'react'
import { errorText, get, prettyDate, prettyTime, send, STATUS_CN } from '../api'

const FLOW = ['draft', 'preparing', 'ongoing', 'wrapping', 'archived']
const NEXT: Record<string, string> = { draft: 'preparing', preparing: 'ongoing', ongoing: 'wrapping', wrapping: 'archived' }

export default function Lifecycle({ id, nav }: { id: string; nav: (h: string) => void }) {
  const [detail, setDetail] = useState<any>(null)
  const [blockers, setBlockers] = useState<any[]>([])
  const [events, setEvents] = useState<any[]>([])
  const [receipts, setReceipts] = useState<any[]>([])
  const [log, setLog] = useState<any[]>([])
  const [reason, setReason] = useState('')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [gate, setGate] = useState<any[]>([])
  const [fu, setFu] = useState<Record<string, { owner: string; due: string }>>({})

  const load = async () => {
    const [d, b, e, r, l] = await Promise.all([
      get(`/api/events/${id}`),
      get(`/api/events/${id}/blockers`),
      get(`/api/events/${id}/events`),
      get(`/api/events/${id}/receipts`),
      get(`/api/events/${id}/transition-log`),
    ])
    setDetail(d)
    setBlockers(b.items)
    setEvents(e.items)
    setReceipts(r.items)
    setLog(l.items)
  }

  useEffect(() => {
    load().catch((e) => setErr(String(e.message ?? e)))
  }, [id])

  const go = async (to: string) => {
    setErr('')
    setMsg('')
    const r = await send('POST', `/api/events/${id}/status`, { to_status: to })
    if (!r.ok) {
      const b = r.body?.detail ?? {}
      if (b.code === 'archive_blocked') setGate(b.items ?? [])
      setErr(errorText(r.body))
      return
    }
    setGate([])
    setMsg(`已流转到「${STATUS_CN[to]}」`)
    await load()
  }

  const cancel = async () => {
    setErr('')
    setMsg('')
    const r = await send('POST', `/api/events/${id}/cancel`, { reason })
    if (!r.ok) {
      setErr(`取消失败：${errorText(r.body)}`)
      return
    }
    setMsg(`已取消，原因：${r.body.cancel_reason}（event.cancelled 已发出）`)
    await load()
  }

  const closeTask = async (taskId: string) => {
    const r = await send('PATCH', `/api/tasks/${taskId}`, { status: 'done' })
    if (!r.ok) return setErr(errorText(r.body))
    setMsg('已关闭该遗留任务')
    setGate((prev) => prev.filter((x) => x.task_id !== taskId))
    await load()
  }

  const toFollowUp = async (b: any) => {
    const f = fu[b.task_id] ?? { owner: 'u-wang', due: '2027-01-05' }
    // 转跟进 = 同一条任务标记为跟进任务并补负责人与期限（不是新建一条再关旧的）
    const r = await send('PATCH', `/api/tasks/${b.task_id}`, {
      is_follow_up: true,
      owner_id: f.owner,
      due_at: `${f.due}T09:00:00+00:00`,
    })
    if (!r.ok) return setErr(errorText(r.body))
    setMsg(`已转为跟进任务：${b.title}（负责人 ${f.owner}，期限 ${f.due}）；带负责人与期限后不再计入归档闸门`)
    setGate((prev) => prev.filter((x) => x.task_id !== b.task_id))
    await load()
  }

  const ev = detail?.event
  const current = ev?.status
  const currentIdx = FLOW.indexOf(current)

  return (
    <>
      <h1>
        阶段与归档 <span className="sub" style={{ fontSize: 14 }}>· {ev?.name}</span>
      </h1>

      {msg && <div className="banner" data-testid="lifecycle-banner">{msg}</div>}
      {err && (
        <div className="banner err" data-testid="lifecycle-error">
          {err}
        </div>
      )}

      <div className="panel">
        <h2>
          阶段流转（当前：<span data-testid="status-current">{STATUS_CN[current] ?? current}</span>）
        </h2>
        <div className="stepper" data-testid="stepper">
          {FLOW.map((s, i) => (
            <span key={s} className={`step ${s === current ? 'current' : i < currentIdx ? 'passed' : ''}`}>
              {STATUS_CN[s]}
            </span>
          ))}
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {NEXT[current] && NEXT[current] !== 'archived' && (
            <button className="primary" data-testid={`btn-next-${NEXT[current]}`} onClick={() => go(NEXT[current])}>
              流转到「{STATUS_CN[NEXT[current]]}」
            </button>
          )}
          <button
            className="danger"
            data-testid="archive-btn"
            onClick={() => go('archived')}
            disabled={current === 'archived'}
          >
            归档
          </button>
        </div>
        <p className="sub" style={{ marginBottom: 0 }}>
          状态机白名单唯一在 domain 层定义（草稿→筹备中→举办中→收尾中→已归档），数据库 CHECK 兜底；已归档不可回退。
        </p>
      </div>

      {gate.length > 0 && (
        <div className="panel" data-testid="gate-panel">
          <h2>归档被闸门拦下（409）：{gate.length} 条未处理遗留事项</h2>
          <table className="grid" data-testid="blocker-list">
            <thead>
              <tr>
                <th>任务</th>
                <th>状态</th>
                <th>类型</th>
                <th>到期</th>
                <th>处理</th>
              </tr>
            </thead>
            <tbody>
              {gate.map((b: any) => (
                <tr key={b.task_id} data-testid="blocker-row">
                  <td>{b.title}</td>
                  <td>{b.status}</td>
                  <td>{b.kind}</td>
                  <td className="mono">{prettyDate(b.due_at)}</td>
                  <td>
                    <button onClick={() => closeTask(b.task_id)} data-testid={`close-${b.task_id}`}>
                      直接关闭
                    </button>
                    <span style={{ margin: '0 8px' }}>或</span>
                    <input
                      style={{ width: 90 }}
                      defaultValue={fu[b.task_id]?.owner ?? 'u-wang'}
                      onChange={(e) => setFu({ ...fu, [b.task_id]: { owner: e.target.value, due: fu[b.task_id]?.due ?? '2027-01-05' } })}
                      placeholder="负责人"
                    />
                    <input
                      type="date"
                      style={{ width: 150, marginLeft: 6 }}
                      defaultValue={fu[b.task_id]?.due ?? '2027-01-05'}
                      onChange={(e) => setFu({ ...fu, [b.task_id]: { owner: fu[b.task_id]?.owner ?? 'u-wang', due: e.target.value } })}
                    />
                    <button style={{ marginLeft: 6 }} data-testid={`followup-${b.task_id}`} onClick={() => toFollowUp(b)}>
                      转为跟进任务
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sub" style={{ marginBottom: 0 }}>
            转为跟进任务必须带负责人与期限（缺一即 422）；全部处理完再点归档。
          </p>
        </div>
      )}

      <div className="row">
        <div className="col panel">
          <h2>取消活动</h2>
          <div style={{ display: 'flex', gap: 8 }}>
            <input
              style={{ flex: 1 }}
              data-testid="cancel-reason"
              placeholder="取消原因（必填）"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
            <button className="danger" data-testid="cancel-btn" onClick={cancel}>
              取消活动
            </button>
          </div>
          <p className="sub">原因必填：不填会 422 并给出「取消活动必须填写原因」；取消后活动只读，并发出 event.cancelled。</p>
          {ev?.cancel_reason && <div className="tag danger">已取消：{ev.cancel_reason}</div>}
        </div>

        <div className="col panel">
          <h2>未关闭事项（{blockers.length}）</h2>
          {blockers.length ? (
            <ul data-testid="open-blockers">
              {blockers.map((b: any) => (
                <li key={b.task_id}>
                  {b.title} · {b.status} · 到期 {prettyDate(b.due_at)}
                </li>
              ))}
            </ul>
          ) : (
            <div className="sub">无</div>
          )}
        </div>
      </div>

      <div className="row">
        <div className="col panel">
          <h2>事件（{events.length}）</h2>
          <ul data-testid="event-list">
            {events.map((e: any) => (
              <li key={e.id} className="mono">
                {e.type} · {prettyTime(e.created_at)}
              </li>
            ))}
            {events.length === 0 && <li className="sub">暂无事件</li>}
          </ul>
        </div>
        <div className="col panel">
          <h2>订阅回执（{receipts.length}）</h2>
          <ul data-testid="receipt-list">
            {receipts.slice(-6).map((r: any, i: number) => (
              <li key={i} className="mono">
                {r.subscriber} ← {r.event_type}
              </li>
            ))}
            {receipts.length === 0 && <li className="sub">暂无回执</li>}
          </ul>
        </div>
        <div className="col panel">
          <h2>流转日志（{log.length}）</h2>
          <ul data-testid="log-list">
            {log.map((l: any, i: number) => (
              <li key={i} className="mono">
                {l.from} → {l.to} · {l.operator} · {prettyTime(l.created_at)}
              </li>
            ))}
          </ul>
        </div>
      </div>

      <p>
        <a href={`#/events/${id}`}>返回单场首页</a>
      </p>
    </>
  )
}
