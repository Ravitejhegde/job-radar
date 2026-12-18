// Runs only on the Job Radar page on this PC (127.0.0.1:8000). Lets the Today page open
// several jobs in tabs at once and see that the extension is installed. Nothing else.
window.addEventListener('message', (ev) => {
  if (ev.source !== window || ev.data?.source !== 'jobradar') return
  if (ev.data.type === 'open-tabs') chrome.runtime.sendMessage({ type: 'jr-open-tabs', urls: ev.data.urls || [] })
  if (ev.data.type === 'ping') window.postMessage({ source: 'jobradar-ext', type: 'pong', version: chrome.runtime.getManifest().version }, '*')
})
window.postMessage({ source: 'jobradar-ext', type: 'pong', version: chrome.runtime.getManifest().version }, '*')
