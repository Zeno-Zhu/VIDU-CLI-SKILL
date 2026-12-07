import { execFileSync } from "node:child_process";

/** 读取媒体元数据；读不出时长视为失败。 */
export function probeMedia(filePath) {
  const out = execFileSync(
    process.env.FFPROBE_BIN || "ffprobe",
    [
      "-v", "error",
      "-show_entries", "format=duration,size,bit_rate",
      "-show_entries", "stream=codec_name,width,height",
      "-of", "json",
      filePath,
    ],
    { encoding: "utf8" },
  );
  const probe = JSON.parse(out);
  if (!probe.format || !probe.format.duration) throw new Error("ffprobe 未返回时长");
  return probe;
}

/** 转 H.264 兼容版；失败抛出，由调用方决定是否影响交付。 */
export function transcodeH264(srcPath, outPath) {
  execFileSync(
    "ffmpeg",
    [
      "-v", "error", "-y",
      "-i", srcPath,
      "-c:v", "libx264", "-preset", "medium", "-crf", "23",
      "-c:a", "aac", "-b:a", "128k",
      "-movflags", "+faststart",
      outPath,
    ],
    { stdio: "ignore" },
  );
  return outPath;
}
