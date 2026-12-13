import { useEffect, useState } from 'react'
import { errorText, get, prettyDate, prettyTime, send } from '../api'

export default function TaskTable({ id, nav }: { id: string; nav: (h: string) => void }) {
  const [tasks, setTasks] = useState<any[]>([])
  const [event, setEvent] = useState<any>(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [form, setForm] = useState({ title: '', start: '', due: '' })

  const load = async () => {
    const [t, d] = await Promise.all([get(`/api/tasks?event_id=${id}`), get(`/api/events/${id}`)])
    setTasks(t.items)
    setEvent(d.event)
    setDrafts(Object.fromEntries(t.items.map((x: any) => [x.id, prettyDate(x.due_at)])))
  }

  useEffect(() => {
    load().catch((e) => setErr(String(e.message ?? e)))
  }, [id])

  const saveDue = async (t: any) => {
    const day = drafts[t.id]
    setErr('')
    const r = await send('PATCH', `/api/tasks/${t.id}`, { due_at: `${day}T09:00:00+00:00` })
    if (!r.ok) {
      setErr(errorText(r.body))
      setMsg('')
      return
    }
    await load()
    setMsg(`已改期：${t.title} 到期 ${day}（同一条任务记录；总表「下一待办」与甘特图读同一数据源，刷新即同步）`)
  }

  const createTask = async () => {
    setErr('')
    const body: any = { title: form.title }
    if (form.start) body.start_at = `${form.start}T09:00:00+00:00`
    if (form.due) body.due_at = `${form.due}T09:00:00+00:00`
    const r = await send('POST', `/api/events/${id}/tasks`, body)
    if (!r.ok) {
      setErr(errorText(r.body))
      return
    }
    setForm({ title: '', start: '', due: '' })
    await load()
    setMsg('已新建任务：日期待定的活动同样可以建任务与排期')
  }

  return (
    <>
      <h1>
        任务表 <span className="sub" style={{ fontSize: 14 }}>· {event?.name}</span>
      </h1>
      <p className="sub">
        表格与甘特图共用 <span className="mono">GET /api/tasks?event_id=</span>，返回同一条记录（同 id、同 updated_at）。
      </p>

      {msg && (
        <div className="banner" data-testid="banner">
          {msg}
        </div>
      )}
      {err && <div className="banner err">{err}</div>}

      <div className="panel" style={{ padding: 0 }}>
        <table className="grid" data-testid="task-table">
          <thead>
            <tr>
              <th>任务</th>
              <th>状态</th>
              <th>开始</th>
              <th>到期（可改）</th>
              <th>负责人</th>
              <th>updated_at</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {tasks.map((t: any) => (
              <tr key={t.id} data-testid="task-row">
                <td>{t.title}</td>
                <td>{t.status}</td>
                <td className="mono">{prettyDate(t.start_at)}</td>
                <td>
                  <input
                    type="date"
                    data-testid={`due-input-${t.title.split(' ')[0]}`}
                    value={drafts[t.id] ?? ''}
                    onChange={(e) => setDrafts({ ...drafts, [t.id]: e.target.value })}
                  />
                </td>
                <td>{t.owner_id ?? '—'}</td>
                <td className="mono sub">{prettyTime(t.updated_at)}</td>
                <td>
                  <button
                    className="primary"
                    data-testid={`save-due-${t.title.split(' ')[0]}`}
                    onClick={() => saveDue(t)}
                    disabled={!drafts[t.id]}
                  >
                    保存新日期
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="panel">
        <h2>新建任务</h2>
        <div className="filters">
          <label>
            任务名
            <input data-testid="new-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </label>
          <label>
            开始
            <input data-testid="new-start" type="date" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} />
          </label>
          <label>
            到期
            <input data-testid="new-due" type="date" value={form.due} onChange={(e) => setForm({ ...form, due: e.target.value })} />
          </label>
          <button className="primary" data-testid="new-submit" onClick={createTask} disabled={!form.title}>
            新建任务
          </button>
        </div>
        <p className="sub" style={{ marginBottom: 0 }}>
          日期待定（<span className="mono">scheduled_date = null</span>）的活动照样能建任务：任务只以外键依赖 event_id，不与活动日期耦合。
        </p>
      </div>

      <p>
        <a href={`#/events/${id}/gantt`}>打开甘特图</a> · <a href={`#/events/${id}`}>返回单场首页</a>
      </p>
    </>
  )
}
