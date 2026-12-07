export const EXIT = {
  OK: 0,
  BAD_INPUT: 2,
  NO_BROWSER: 3,
  LOGIN_NEEDED: 4,
  RESOLVE_FAILED: 5,
  NO_DIRECT_URL: 6,
  DOWNLOAD_MISMATCH: 7,
  MEDIA_INVALID: 8,
};

const BOOLEAN_FLAGS = ["h264", "json", "keep-browser", "keep-tabs", "headless", "visible", "dry-run"];

export function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith("--")) {
      out._.push(a);
      continue;
    }
    const key = a.slice(2);
    if (BOOLEAN_FLAGS.includes(key)) out[key] = true;
    else out[key] = argv[++i];
  }
  return out;
}

// 文件名：作者_首句_短码
// 首句取文案第一个标点之前的部分，去掉话题标签与 @提及，避免在词中间截断
export function buildName(author, desc, code) {
  const clean = String(desc || "")
    .replace(/[#@][^\s#@]*/g, " ")
    .replace(/[\\/:*?"<>|\r\n\t]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const head = clean.split(/[，。！？；、,.!?;]/)[0].trim();
  const topic = (head || clean).slice(0, 20).trim();
  const base = [String(author || "").trim(), topic].filter(Boolean).join("_");
  return `${base || code}_${code}`;
}
