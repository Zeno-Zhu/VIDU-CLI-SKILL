import fs from "node:fs";
import path from "node:path";

const TENCENT = "tencent.com";

export function jarPath(profileDir) {
  return path.join(path.dirname(profileDir), "session.json");
}

export function loadJar(profileDir, maxAgeDays = 30) {
  const p = jarPath(profileDir);
  if (!fs.existsSync(p)) return null;
  try {
    const data = JSON.parse(fs.readFileSync(p, "utf8"));
    const saved = new Date(data.saved_at || 0).getTime();
    if (!saved || Date.now() - saved > maxAgeDays * 86400000) return null;
    if (!Array.isArray(data.cookies) || !data.cookies.length) return null;
    return data;
  } catch {
    return null;
  }
}

export function saveJar(profileDir, cookies) {
  const p = jarPath(profileDir);
  fs.mkdirSync(path.dirname(p), { recursive: true });
  const payload = { saved_at: new Date().toISOString(), count: cookies.length, cookies };
  fs.writeFileSync(p, JSON.stringify(payload, null, 1), { encoding: "utf8", mode: 0o600 });
  return p;
}

export async function exportCookies(conn) {
  const r = await conn.send("Network.getAllCookies");
  const all = (r && r.cookies) || [];
  return all
    .filter((c) => String(c.domain).includes(TENCENT))
    .map((c) => ({
      name: c.name,
      value: c.value,
      domain: c.domain,
      path: c.path || "/",
      secure: Boolean(c.secure),
      httpOnly: Boolean(c.httpOnly),
      sameSite: c.sameSite || "Lax",
      expires: c.expires && c.expires > 0 ? c.expires : undefined,
    }));
}

export async function importCookies(conn, cookies) {
  if (!cookies || !cookies.length) return 0;
  const payload = cookies.map((c) => ({
    name: c.name,
    value: c.value,
    domain: c.domain,
    path: c.path,
    secure: c.secure,
    httpOnly: c.httpOnly,
    sameSite: c.sameSite,
    expires: c.expires,
  }));
  await conn.send("Network.setCookies", { cookies: payload });
  return payload.length;
}

export function hasSessionCookie(cookies) {
  const names = new Set((cookies || []).map((c) => c.name));
  return names.has("hy_user") && names.has("hy_token");
}
