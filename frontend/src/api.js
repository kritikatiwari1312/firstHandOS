const USER_KEY = "fhos-user";

export function getUser() {
  return localStorage.getItem(USER_KEY) || "ravi";
}

export function setUser(id) {
  localStorage.setItem(USER_KEY, id);
}

export async function api(path, { method = "GET", body, user } = {}) {
  const headers = {
    "X-Firsthand-User": user || getUser(),
  };
  let payload = body;
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const res = await fetch(path, { method, headers, body: payload });
  const text = await res.text();
  let data;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { message: text };
  }
  if (!res.ok) {
    const err = new Error(data.message || data.error || res.statusText);
    err.status = res.status;
    err.body = data;
    throw err;
  }
  return data;
}
