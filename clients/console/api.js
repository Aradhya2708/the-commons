// Transport only. No world rules live in the browser.
// The engine's address comes from /engine.json, written by `python -m clients console`.
export const {engine} = await (await fetch('/engine.json')).json();

export async function request(path, token = '', body) {
  const response = await fetch(`${engine}/api/v1/${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: {...(token ? {Authorization: `Bearer ${token}`} : {}), 'Content-Type': 'application/json'},
    ...(body === undefined ? {} : {body: JSON.stringify(body)})
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
  return result;
}
