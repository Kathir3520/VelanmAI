export const API = '/api'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

export async function api<T = any>(path: string, opts: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = opts
  const res = await fetch(API + path, {
    ...rest,
    headers: json !== undefined ? { 'Content-Type': 'application/json', ...(rest.headers || {}) } : rest.headers,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  })
  if (!res.ok) {
    let msg = res.statusText
    try { const d = await res.json(); msg = d.detail?.message || d.detail || msg } catch {}
    throw new ApiError(res.status, typeof msg === 'string' ? msg : JSON.stringify(msg))
  }
  const ct = res.headers.get('content-type') || ''
  return (ct.includes('json') ? res.json() : res.text()) as Promise<T>
}

export function audioUrl(path?: string | null) {
  if (!path) return null
  return path.startsWith('http') || path.startsWith('/api') ? path : `${API}/audio/${path.replace(/^.*audio\//, '')}`
}

/** POST and read a Server-Sent-Events stream. Calls onEvent(type, data) for each event. */
export async function postSSE(path: string, body: unknown, onEvent: (type: string, data: any) => void, signal?: AbortSignal) {
  const res = await fetch(API + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal })
  if (!res.ok || !res.body) throw new ApiError(res.status, 'stream failed')
  const reader = res.body.getReader()
  const dec = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    let i
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const chunk = buf.slice(0, i); buf = buf.slice(i + 2)
      let type = 'message'; const data: string[] = []
      for (const line of chunk.split('\n')) {
        if (line.startsWith('event:')) type = line.slice(6).trim()
        else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
      }
      if (data.length) { try { onEvent(type, JSON.parse(data.join('\n'))) } catch { onEvent(type, data.join('\n')) } }
    }
  }
}
