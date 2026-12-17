// Small fetch helpers for the Python API on the same origin.
export async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  })
  const text = await res.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch (e) { data = null }
  if (!res.ok) {
    const detail = data && data.detail
    throw new Error(typeof detail === 'string' ? detail
      : res.status >= 500 ? `Job Radar had a problem (error ${res.status}). Try again; if it keeps happening, send a photo of the Job Radar black window.`
      : `Request failed (error ${res.status})`)
  }
  if (data === null && text) throw new Error('Job Radar sent an unreadable answer. Try again.')
  return data
}

export const get = (path) => api(path)
export const post = (path, body) => api(path, { method: 'POST', body: body ?? {} })
export const patch = (path, body) => api(path, { method: 'PATCH', body: body ?? {} })
export const del = (path) => api(path, { method: 'DELETE' })
