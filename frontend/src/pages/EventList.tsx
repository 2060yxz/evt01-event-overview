import { useEffect, useMemo, useState } from 'react'
import { get, prettyDate, STATUS_CN } from '../api'

type Item = {
  id: string
  name: string
  city: string
  our_role: string
  owner_id: string
  scheduled_date: string | null
  date_tbd: boolean
  status: string
  cancelled: boolean
  next_to_do: { task_id: string; title: string; due_at: string | null } | null
  overdue: { task_overdue: number; module_overdue: number; total: number }
  next_step: string | null
}

export default function EventList({ nav }: { nav: (h: string) => void }) {
  const [items, setItems] = useState<Item[]>([])
  const [cities, setCities] = useState<string[]>([])
  const [equity, setEquity] = useState<Record<string, number>>({})
  const [error, setError] = useState('')

  const [city, setCity] = useState('')
  const [role, setRole] = useState('')
  const [owner, setOwner] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')

  const query = useMemo(() => {
    const p = new URLSearchParams()
    if (city) p.set('city', city)
    if (role) p.set('our_role', role)
    if (owner.trim()) p.set('owner_id', owner.trim())
    if (from) p.set('date_from', from)
    if (to) p.set('date_to', to)
    // 按时间区间筛选时排除日期待定场（AC2 的有意行为）；不限时间时包含
    if ((from || to) && p.get('include_undated') === null) p.set('include_undated', 'false')
    return p.toString()
  }, [city, role, owner, from, to])

  useEffect(() => {
    get('/api/events').then((d) => setCities(Array.from(new Set<string>(d.items.map((i: Item) => i.city)))))
  }, [])

  useEffect(() => {
    let alive = true
    get(`/api/events${query ? `?${query}` : ''}`)
      .then(async (d) => {
        if (!alive) return
        setItems(d.items)
        setError('')
        const pairs = await Promise.all(
          d.items.map(async (i: Item) => {
            const s = await get(`/api/events/${i.id}/summary`)
            // 待兑现权益：合作桩里状态不是「已完成」的权益项数
            const n = (s.cooperation || []).filter((c: any) => c.status !== '已完成').length
            return [i.id, n] as [string, number]
          }),
        )
        if (alive) setEquity(Object.fromEntries(pairs))
      })
      .catch((e) => alive && setError(String(e.message ?? e)))
    return () => {
      alive = false
    }
  }, [query])

  return (
    <>
      <h1>活动总表</h1>
      <p className="sub">
        下一待办与逾期都是现算（不落冗余列）；改一处，总表与甘特图读同一条任务记录。逾期末尾括号里是「逾期任务数 + 各模块上报逾期数」。
      </p>

      <div className="panel">
        <div className="filters" data-testid="filters">
          <label>
            城市
            <select data-testid="filter-city" value={city} onChange={(e) => setCity(e.target.value)}>
              <option value="">全部</option>
              {cities.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <label>
            我方角色
            <select data-testid="filter-role" value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="">全部</option>
              <option value="主办">主办</option>
              <option value="协办">协办</option>
            </select>
          </label>
          <label>
            负责人
            <input data-testid="filter-owner" value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="如 u-wang" />
          </label>
          <label>
            举办日期起
            <input data-testid="filter-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          </label>
          <label>
            举办日期止
            <input data-testid="filter-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          </label>
          <button
            data-testid="filter-reset"
            onClick={() => {
              setCity('')
              setRole('')
              setOwner('')
              setFrom('')
              setTo('')
            }}
          >
            重置
          </button>
          <span className="sub" data-testid="filter-note">
            {from || to ? '按时间区间：日期待定场不入选' : '不限时间：包含日期待定场'}
          </span>
        </div>
      </div>

      {error && <div className="banner err">{error}</div>}

      <div className="panel" style={{ padding: 0 }}>
        <table className="grid" data-testid="event-table">
          <thead>
            <tr>
              <th>活动</th>
              <th>城市</th>
              <th>我方角色</th>
              <th>负责人</th>
              <th>举办日期</th>
              <th>阶段</th>
              <th>下一待办</th>
              <th>逾期</th>
              <th>待兑现权益</th>
              <th>下一步</th>
            </tr>
          </thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id} data-testid={`row-${i.city}`}>
                <td>
                  <a href={`#/events/${i.id}`}>{i.name}</a>
                  {i.cancelled && <span className="tag danger" style={{ marginLeft: 6 }}>已取消</span>}
                </td>
                <td>{i.city}</td>
                <td>{i.our_role}</td>
                <td>{i.owner_id}</td>
                <td data-testid={`date-${i.city}`}>
                  {i.date_tbd ? <span className="tag warn">日期待定</span> : prettyDate(i.scheduled_date)}
                </td>
                <td>{STATUS_CN[i.status] ?? i.status}</td>
                <td data-testid={`next-${i.city}`}>
                  {i.next_to_do ? (
                    <>
                      <div>{i.next_to_do.title}</div>
                      <div className="mono sub" data-testid={`next-due-${i.city}`}>
                        到期 {prettyDate(i.next_to_do.due_at)}
                      </div>
                    </>
                  ) : (
                    <span className="sub">无未完成任务</span>
                  )}
                </td>
                <td data-testid={`overdue-${i.city}`}>
                  <b>{i.overdue.total}</b>
                  <div className="mono sub">
                    任务 {i.overdue.task_overdue} + 模块 {i.overdue.module_overdue}
                  </div>
                </td>
                <td data-testid={`equity-${i.city}`}>
                  <span
                    className="clickable"
                    onClick={() => nav(`#/events/${i.id}`)}
                    title="合作桩中未完成的权益项（EVT-02 未接入）"
                  >
                    {equity[i.id] === undefined ? '…' : `${equity[i.id]} 项`}
                  </span>
                </td>
                <td className="sub" style={{ maxWidth: 200 }}>
                  {i.next_step ? i.next_step : <span className="tag warn">待补充</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {items.length === 0 && <div className="empty">没有符合条件的活动</div>}
      </div>
      <p className="sub">
        共 {items.length} 场。点击活动名进入单场首页；待兑现权益取自合作桩（EVT-02 交付后替换为真实数据）。
      </p>
    </>
  )
}
