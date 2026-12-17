// Small fetch helpers for the Python API on the same origin.
export async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  })
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) throw new Error((data && data.detail) || `HTTP ${res.status}`)
  return data
}

export const get = (path) => api(path)
export const post = (path, body) => api(path, { method: 'POST', body: body ?? {} })
export const patch = (path, body) => api(path, { method: 'PATCH', body: body ?? {} })
export const del = (path) => api(path, { method: 'DELETE' })
