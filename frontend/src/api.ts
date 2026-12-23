export type Json = any

async function parse(res: Response) {
  const text = await res.text()
  let body: Json = null
  try {
    body = text ? JSON.parse(text) : null
  } catch {
    body = text
  }
  return { ok: res.ok, status: res.status, body }
}

export async function get(path: string): Promise<Json> {
  const r = await parse(await fetch(path))
  if (!r.ok) throw new Error(typeof r.body === 'string' ? r.body : JSON.stringify(r.body))
  return r.body
}

export async function send(method: string, path: string, body?: Json) {
  const res = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  return parse(res)
}

/** FastAPI 的 detail 可能是字符串，也可能是 {code,message,items}；统一取一句可显示的话。 */
export function errorText(body: Json): string {
  if (!body) return '请求失败'
  const d = body.detail ?? body
  if (typeof d === 'string') return d
  if (d?.message) return `${d.message}（${d.code ?? ''}）`
  if (d?.code) return d.code
  return JSON.stringify(d)
}

export function prettyDate(iso?: string | null): string {
  if (!iso) return '—'
  return iso.slice(0, 10)
}

export function prettyTime(iso?: string | null): string {
  if (!iso) return '—'
  return iso.replace('T', ' ').slice(0, 19)
}

export const STATUS_CN: Record<string, string> = {
  draft: '草稿',
  preparing: '筹备中',
  ongoing: '举办中',
  wrapping: '收尾中',
  archived: '已归档',
  cancelled: '已取消',
}

export const TASK_STATUS_CN: Record<string, string> = {
  todo: '待开始',
  doing: '进行中',
  blocked: '阻塞',
  done: '已完成',
  cancelled: '已取消',
}

export const TASK_STATUSES = ['todo', 'doing', 'blocked', 'done', 'cancelled']
