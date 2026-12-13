import { useEffect, useRef, useState } from 'react'
import { errorText, get, prettyDate, send } from '../api'

const DAY = 86400000
const PX = 56
const LABEL_W = 200
const ROW_H = 36

function dayIndex(base: number, iso: string) {
  const d = new Date(iso)
  const t = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())
  return Math.round((t - base) / DAY)
}

function isoDay(base: number, idx: number) {
  return new Date(base + idx * DAY).toISOString().slice(0, 10)
}

function dayLabel(base: number, idx: number) {
  const s = isoDay(base, idx)
  return s.slice(5)
}

export default function Gantt({ id, nav }: { id: string; nav: (h: string) => void }) {
  const [data, setData] = useState<any>(null)
  const [event, setEvent] = useState<any>(null)
  const [banner, setBanner] = useState('')
  const [err, setErr] = useState('')

  const [drag, setDrag] = useState<{ taskId: string; dx: number } | null>(null)
  const [preview, setPreview] = useState<any>(null)
  const startX = useRef(0)
  const currentTask = useRef<any>(null)

  const load = async () => {
    const [g, d] = await Promise.all([get(`/api/events/${id}/gantt`), get(`/api/events/${id}`)])
    setData(g)
    setEvent(d.event)
  }

  useEffect(() => {
    load().catch((e) => setErr(String(e.message ?? e)))
  }, [id])

  useEffect(() => {
    if (!drag) return
    const move = (e: PointerEvent) => setDrag((d) => (d ? { ...d, dx: e.clientX - startX.current } : d))
    const up = async () => {
      const d = drag
      setDrag(null)
      const days = Math.round(d.dx / PX)
      if (!days || !currentTask.current) return
      const base = Date.UTC(
        new Date(currentTask.current.start_at).getUTCFullYear(),
        new Date(currentTask.current.start_at).getUTCMonth(),
        new Date(currentTask.current.start_at).getUTCDate(),
      )
      const newStart = new Date(base + days * DAY).toISOString().replace('.000Z', '+00:00')
      const r = await send('POST', `/api/tasks/${d.taskId}/reschedule-preview`, { new_start: newStart })
      if (!r.ok) {
        setErr(errorText(r.body))
        return
      }
      setPreview({ ...r.body, newStart, task: currentTask.current, days })
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    return () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
  }, [drag])

  if (err) return <div className="banner err">{err}</div>
  if (!data) return <div className="empty">加载中…</div>

  const tasks = [...data.tasks].sort((a: any, b: any) => (a.start_at ?? '').localeCompare(b.start_at ?? ''))
  const isoOf = (t: any, k: 'start_at' | 'due_at', fallbackIdx: number) => {
    const v = t[k] ?? t[k === 'start_at' ? 'due_at' : 'start_at']
    return v ?? isoDay(Date.UTC(2026, 11, 1), fallbackIdx)
  }

  const all = tasks.flatMap((t: any) => [isoOf(t, 'start_at', 0), isoOf(t, 'due_at', 1)])
  const minISO = all.slice().sort()[0]
  const maxISO = all.slice().sort().at(-1)
  const minD = new Date(minISO)
  const base = Date.UTC(minD.getUTCFullYear(), minD.getUTCMonth(), minD.getUTCDate()) - 2 * DAY
  const totalDays = dayIndex(base, maxISO) + 3
  const width = totalDays * PX
  const height = tasks.length * ROW_H

  const apply = async (mode: 'cascade' | 'only_current') => {
    const r = await send('POST', `/api/tasks/${preview.task.id}/reschedule`, { new_start: preview.newStart, mode })
    if (!r.ok) {
      setErr(errorText(r.body))
      setPreview(null)
      return
    }
    const moved = r.body.moved?.length ?? 0
    const blocked = r.body.blocked ?? []
    setBanner(
      mode === 'cascade'
        ? `已选「一并调整」：当前任务与 ${moved} 个后续节点一并顺延（event.rescheduled 已发出）`
        : `已选「只改当前任务」：后续节点不动${blocked.length ? `；${blocked.length} 个后续节点被标记 blocked：${blocked.map((b: any) => b.title).join('、')}` : ''}`,
    )
    setPreview(null)
    await load()
  }

  const giveUp = async () => {
    setPreview(null)
    setBanner('已选「放弃」：前端回滚，未发出任何写请求')
    await load()
  }

  return (
    <>
      <h1>
        甘特图 <span className="sub" style={{ fontSize: 14 }}>· {event?.name}</span>
      </h1>
      <p className="sub">
        拖动蓝条改期：先调 <span className="mono">POST /api/tasks/&#123;id&#125;/reschedule-preview</span>（不落库）列出受影响的后续节点，再按选择落库；
        预览与落库共用同一个依赖闭包函数。箭头为前置 → 后置依赖。
      </p>

      {banner && (
        <div className="banner" data-testid="gantt-banner">
          {banner}
        </div>
      )}

      <div className="gantt-wrap">
        <div className="gantt-inner" style={{ width: LABEL_W + width }}>
          <div className="gantt-head">
            <div className="gantt-taskcol">任务</div>
            <div className="gantt-scale" style={{ width }}>
              {Array.from({ length: totalDays }).map((_, i) => (
                <div key={i} className="gantt-day" style={{ left: i * PX, width: PX }}>
                  {dayLabel(base, i)}
                </div>
              ))}
            </div>
          </div>
          <div className="gantt-body" style={{ position: 'relative' }}>
            {tasks.map((t: any) => {
              const s = dayIndex(base, isoOf(t, 'start_at', 0))
              const e = dayIndex(base, isoOf(t, 'due_at', 1))
              const w = Math.max(PX, (e - s + 1) * PX - 6)
              const dragging = drag?.taskId === t.id
              const cls = ['gantt-bar', t.status === 'blocked' ? 'blocked' : '', t.status === 'done' ? 'done' : '', dragging ? 'dragging' : '']
                .filter(Boolean)
                .join(' ')
              return (
                <div className="gantt-row" key={t.id}>
                  <div className="gantt-label" title={t.title}>
                    {t.title}
                  </div>
                  <div className="gantt-track" style={{ width }}>
                    <div
                      className={cls}
                      data-testid={`gantt-bar-${t.title.split(' ')[0]}`}
                      title={`${t.title}：${prettyDate(t.start_at)} → ${prettyDate(t.due_at)}`}
                      style={{ left: s * PX + 3 + (dragging ? drag!.dx : 0), width: w }}
                      onPointerDown={(ev) => {
                        ev.preventDefault()
                        startX.current = ev.clientX
                        currentTask.current = t
                        setDrag({ taskId: t.id, dx: 0 })
                      }}
                    >
                      {t.status === 'blocked' ? '⚠ ' : ''}
                      {t.title}
                    </div>
                    <div
                      className="gantt-dates"
                      data-testid={`gantt-dates-${t.title.split(' ')[0]}`}
                      style={{ left: s * PX + 3 + w + 6 }}
                    >
                      {prettyDate(t.start_at)} → {prettyDate(t.due_at)}
                    </div>
                  </div>
                </div>
              )
            })}

            <svg className="gantt-svg" width={width} height={height} style={{ top: 0, left: LABEL_W }}>
              <defs>
                <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 0 L 10 5 L 0 10 z" fill="#b45309" />
                </marker>
              </defs>
              {data.dependencies.map((dep: any, i: number) => {
                const pi = tasks.findIndex((t: any) => t.id === dep.predecessor_id)
                const si = tasks.findIndex((t: any) => t.id === dep.successor_id)
                if (pi < 0 || si < 0) return null
                const p = tasks[pi]
                const sx = (dayIndex(base, isoOf(p, 'due_at', 1)) + 1) * PX
                const sy = pi * ROW_H + ROW_H / 2
                const tx = dayIndex(base, isoOf(tasks[si], 'start_at', 0)) * PX
                const ty = si * ROW_H + ROW_H / 2
                const mid = sx + 12
                return (
                  <g key={i} data-testid="gantt-dep">
                    <path
                      d={`M ${sx} ${sy} L ${mid} ${sy} L ${mid} ${ty} L ${tx - 2} ${ty}`}
                      stroke="#b45309"
                      strokeWidth="1.5"
                      fill="none"
                      markerEnd="url(#arrow)"
                    />
                  </g>
                )
              })}
            </svg>
          </div>
        </div>
      </div>

      {preview && (
        <div className="modal-backdrop">
          <div className="modal" data-testid="reschedule-dialog">
            <h2>拖动结果：受影响的后续节点（{preview.affected_count}）</h2>
            <p className="sub">
              当前任务：{preview.task.title} · 起点后移 {preview.days} 天 → {prettyDate(preview.newStart)}
            </p>
            <ul data-testid="affected-list">
              {preview.affected.map((a: any) => (
                <li key={a.task_id}>
                  {a.title}（第 {a.depth} 级）：{prettyDate(a.old_start)} → {prettyDate(a.new_start)}
                </li>
              ))}
              {preview.affected.length === 0 && <li className="sub">没有后续节点，只有当前任务受影响</li>}
            </ul>
            <div className="actions">
              <button data-testid="btn-cancel" onClick={giveUp}>
                放弃（恢复原日期）
              </button>
              <button data-testid="btn-only-current" onClick={() => apply('only_current')}>
                只改当前任务
              </button>
              <button className="primary" data-testid="btn-cascade" onClick={() => apply('cascade')}>
                一并调整
              </button>
            </div>
          </div>
        </div>
      )}

      <p style={{ marginTop: 16 }}>
        <a href={`#/events/${id}/tasks`}>打开任务表</a> · <a href={`#/events/${id}`}>返回单场首页</a>
      </p>
    </>
  )
}
