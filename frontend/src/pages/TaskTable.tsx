import { useEffect, useState } from 'react'
import { errorText, get, prettyDate, prettyTime, send, TASK_STATUSES, TASK_STATUS_CN } from '../api'

export default function TaskTable({ id, nav }: { id: string; nav: (h: string) => void }) {
  const [tasks, setTasks] = useState<any[]>([])
  const [event, setEvent] = useState<any>(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [form, setForm] = useState({ title: '', start: '', due: '', owner: '', cooperation_ref: '', stage_ref: '', material_ref: '' })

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

  const patchTask = async (t: any, patch: any, note: string) => {
    setErr('')
    const r = await send('PATCH', `/api/tasks/${t.id}`, patch)
    if (!r.ok) {
      setErr(errorText(r.body))
      setMsg('')
      return
    }
    await load()
    setMsg(`${note}：${t.title}`)
  }

  const createTask = async () => {
    setErr('')
    const body: any = { title: form.title }
    if (form.start) body.start_at = `${form.start}T09:00:00+00:00`
    if (form.due) body.due_at = `${form.due}T09:00:00+00:00`
    if (form.owner.trim()) body.owner_id = form.owner.trim()
    if (form.cooperation_ref.trim()) body.cooperation_ref = form.cooperation_ref.trim()
    if (form.stage_ref.trim()) body.stage_ref = form.stage_ref.trim()
    if (form.material_ref.trim()) body.material_ref = form.material_ref.trim()
    const r = await send('POST', `/api/events/${id}/tasks`, body)
    if (!r.ok) {
      setErr(errorText(r.body))
      return
    }
    setForm({ title: '', start: '', due: '', owner: '', cooperation_ref: '', stage_ref: '', material_ref: '' })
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
              <th>开始（可改）</th>
              <th>到期（可改）</th>
              <th>负责人（可改）</th>
              <th>关联 合作 / 环节 / 物料</th>
              <th>updated_at</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {tasks.map((t: any) => (
              <tr key={t.id} data-testid="task-row">
                <td>{t.title}</td>
                <td>
                  <select
                    data-testid={`status-${t.title.split(' ')[0]}`}
                    value={t.status}
                    onChange={(e) => patchTask(t, { status: e.target.value }, '已改状态')}
                  >
                    {TASK_STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {TASK_STATUS_CN[st]}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <input
                    type="date"
                    data-testid={`start-input-${t.title.split(' ')[0]}`}
                    defaultValue={(t.start_at ?? '').slice(0, 10)}
                    onChange={(e) =>
                      e.target.value && patchTask(t, { start_at: `${e.target.value}T09:00:00+00:00` }, '已改开始时间')
                    }
                  />
                </td>
                <td>
                  <input
                    type="date"
                    data-testid={`due-input-${t.title.split(' ')[0]}`}
                    value={drafts[t.id] ?? ''}
                    onChange={(e) => setDrafts({ ...drafts, [t.id]: e.target.value })}
                  />
                </td>
                <td>
                  <input
                    data-testid={`owner-${t.title.split(' ')[0]}`}
                    defaultValue={t.owner_id ?? ''}
                    placeholder="未指派"
                    onBlur={(e) => {
                      const v = e.target.value.trim()
                      if (v && v !== (t.owner_id ?? '')) patchTask(t, { owner_id: v }, '已改负责人')
                    }}
                  />
                </td>
                <td className="mono sub">
                  {t.cooperation_ref ?? '—'} / {t.stage_ref ?? '—'} / {t.material_ref ?? '—'}
                </td>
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
          <label>
            负责人
            <input data-testid="new-owner" value={form.owner} onChange={(e) => setForm({ ...form, owner: e.target.value })} placeholder="如 u-wang" />
          </label>
          <label>
            关联合作
            <input data-testid="new-coop-ref" value={form.cooperation_ref}
                   onChange={(e) => setForm({ ...form, cooperation_ref: e.target.value })} placeholder="对方编号" />
          </label>
          <label>
            关联环节
            <input data-testid="new-stage-ref" value={form.stage_ref}
                   onChange={(e) => setForm({ ...form, stage_ref: e.target.value })} placeholder="对方编号" />
          </label>
          <label>
            关联物料
            <input data-testid="new-material-ref" value={form.material_ref}
                   onChange={(e) => setForm({ ...form, material_ref: e.target.value })} placeholder="对方编号" />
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
