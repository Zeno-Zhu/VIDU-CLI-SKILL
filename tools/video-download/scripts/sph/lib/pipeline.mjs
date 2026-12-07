import fs from "node:fs";

const YUANBAO_HOME = "https://yuanbao.tencent.com/chat/";

export function normalizeShareUrl(input) {
  const text = String(input || "").trim();
  const short = text.match(/https?:\/\/weixin\.qq\.com\/sph\/([A-Za-z0-9_-]+)/);
  if (short) return { url: `https://weixin.qq.com/sph/${short[1]}`, code: short[1] };
  const preview = text.match(/channels\.weixin\.qq\.com\/finder-preview\/pages\/sph\?id=([A-Za-z0-9_-]+)/);
  if (preview) return { url: `https://weixin.qq.com/sph/${preview[1]}`, code: preview[1] };
  const bare = text.match(/^([A-Za-z0-9]{8,})$/);
  if (bare) return { url: `https://weixin.qq.com/sph/${bare[1]}`, code: bare[1] };
  return null;
}

export async function findYuanbaoTab(port) {
  const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  return (list || []).find((t) => t.type === "page" && String(t.url).includes("yuanbao.tencent.com"));
}

export async function hasLoginCookie(conn) {
  const r = await conn.send("Network.getAllCookies");
  const cookies = (r && r.cookies) || [];
  const yb = cookies.filter((c) => String(c.domain).includes("tencent.com"));
  const names = new Set(yb.map((c) => c.name));
  return { loggedIn: names.has("hy_user") && names.has("hy_token"), names: [...names] };
}

export async function resolveShare(conn, shareUrl) {
  const expr = `(async () => {
    const r = await fetch('/api/weixin/get_parse_result', {
      method: 'POST',
      headers: {'content-type': 'application/json', 'accept': 'application/json, text/plain, */*'},
      credentials: 'include',
      body: JSON.stringify({type: 'video_channel_url', url: ${JSON.stringify(shareUrl)}, scene: 1})
    });
    const text = await r.text();
    return JSON.stringify({status: r.status, text});
  })()`;
  const raw = await conn.send("Runtime.evaluate", {
    expression: expr,
    awaitPromise: true,
    returnByValue: true,
  });
  const value = raw.result && raw.result.value;
  if (!value) throw new Error("元宝接口无返回");
  const wrapped = JSON.parse(value);
  let body;
  try {
    body = JSON.parse(wrapped.text);
  } catch {
    throw new Error(`元宝返回非 JSON（HTTP ${wrapped.status}）: ${String(wrapped.text).slice(0, 200)}`);
  }
  if (body.code !== 0) {
    throw new Error(`元宝解析失败 code=${body.code} msg=${body.msg || ""}`);
  }
  const data = body.data || {};
  if (!data.playable_url) throw new Error("解析结果缺少 playable_url");
  return {
    author: data.author || "",
    desc: data.desc || "",
    cover_url: data.cover_url || "",
    playable_url: data.playable_url,
    wx_export_id: data.wx_export_id || "",
  };
}

export async function waitVideoSrc(conn, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const v = await conn.send("Runtime.evaluate", {
      expression: `(() => {
        const el = document.querySelector('video');
        if (!el) return '';
        const src = el.currentSrc || el.src || '';
        return src.startsWith('http') ? JSON.stringify({src, dur: el.duration || 0, w: el.videoWidth || 0, h: el.videoHeight || 0}) : '';
      })()`,
      returnByValue: true,
    });
    const value = v.result && v.result.value;
    if (value) return JSON.parse(value);
    await new Promise((r) => setTimeout(r, 700));
  }
  throw new Error(`等待视频直链超时（${Math.round(timeoutMs / 1000)}s）`);
}

export async function fetchBlobSize(conn, videoUrl) {
  const r = await conn.send("Runtime.evaluate", {
    expression: `(async () => {
      const res = await fetch(${JSON.stringify(videoUrl)});
      if (!res.ok) return 'ERR:' + res.status;
      window.__sphBlob = await res.blob();
      return String(window.__sphBlob.size);
    })()`,
    awaitPromise: true,
    returnByValue: true,
  });
  const v = r.result && r.result.value;
  if (!v || String(v).startsWith("ERR")) throw new Error(`视频流请求失败: ${v}`);
  const size = parseInt(v, 10);
  if (!size) throw new Error("视频流为空");
  return size;
}

export async function downloadBlobToFile(conn, outPath, { chunkBytes = 1048576, onProgress } = {}) {
  const totalText = await conn.send("Runtime.evaluate", {
    expression: "String(window.__sphBlob ? window.__sphBlob.size : 0)",
    returnByValue: true,
  });
  const total = parseInt((totalText.result && totalText.result.value) || "0", 10);
  if (!total) throw new Error("blob 未就绪，先调用 fetchBlobSize");

  const fd = fs.openSync(outPath, "w");
  let offset = 0;
  try {
    while (offset < total) {
      const end = Math.min(offset + chunkBytes, total);
      const r = await conn.send("Runtime.evaluate", {
        expression: `new Promise((res, rej) => {
          const fr = new FileReader();
          fr.onload = () => res(fr.result);
          fr.onerror = () => rej(fr.error);
          fr.readAsDataURL(window.__sphBlob.slice(${offset}, ${end}));
        })`,
        awaitPromise: true,
        returnByValue: true,
      });
      const dataUrl = r.result && r.result.value;
      if (!dataUrl || typeof dataUrl !== "string") throw new Error(`读取分块失败 offset=${offset}`);
      const b64 = dataUrl.slice(dataUrl.indexOf(",") + 1);
      fs.writeSync(fd, Buffer.from(b64, "base64"));
      offset = end;
      if (onProgress) onProgress(offset, total);
    }
  } finally {
    fs.closeSync(fd);
  }
  return { total, written: fs.statSync(outPath).size };
}

export { YUANBAO_HOME };
