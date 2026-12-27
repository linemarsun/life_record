/* 统一 API 封装：自动携带 Cookie、请求超时、401 时跳登录页 */
import { store, goto } from "./store.js";

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// 普通请求超时（毫秒）。移动网络/休眠唤醒时请求可能永久悬挂，
// 必须转成可重试的错误，否则界面会卡死且无法自愈。
const DEFAULT_TIMEOUT = 15000;
const UPLOAD_TIMEOUT = 600000; // 大文件上传放宽到10分钟

async function request(path, { method = "GET", body, form, timeout, raw } = {}) {
  const opts = { method, credentials: "same-origin", headers: {} };
  if (raw) {
    opts.body = body;  // 二进制（分片上传）
  } else if (form) {
    opts.body = form;
  } else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }

  const controller = new AbortController();
  opts.signal = controller.signal;
  const timer = setTimeout(
    () => controller.abort(),
    timeout || (form ? UPLOAD_TIMEOUT : DEFAULT_TIMEOUT)
  );

  let res;
  try {
    res = await fetch("/api" + path, opts);
  } catch (e) {
    if (e.name === "AbortError") {
      throw new ApiError("请求超时，请检查网络后重试", 0);
    }
    throw new ApiError("网络连接失败", 0);
  } finally {
    clearTimeout(timer);
  }

  if (res.status === 401 && !path.startsWith("/auth/")) {
    store.user = null;
    goto("login");
    throw new ApiError("请先登录", 401);
  }

  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    /* 响应不是 JSON 时忽略 */
  }
  if (!res.ok) {
    throw new ApiError((data && data.detail) || `请求失败(${res.status})`, res.status);
  }
  return data;
}

/* 连接类失败（status 0：服务没启动/网络断开/请求超时）的统一提示。
   用对话框而非 toast——toast 2 秒即消失，用户会误以为"点了没反应"。 */
function showConnProblem(error, onRetry) {
  vant.showConfirmDialog({
    title: "无法连接到服务",
    message:
      (error && error.message ? error.message + "\n\n" : "") +
      "请检查两点：\n" +
      "1. 电脑上 start.bat 的黑色窗口是否还开着\n" +
      "2. 手机和电脑是否连接同一个WiFi\n\n" +
      "确认后点「重试」",
    confirmButtonText: "重试",
    cancelButtonText: "知道了",
  })
    .then(() => {
      if (onRetry) onRetry();
    })
    .catch(() => {});
}

/* 大文件分片上传（5MB/片，断点续传，单片最多重试3次）。
   返回 results[0]（added/duplicate/error），进度回调 onProgress(0~100)。 */
async function chunkedUpload(file, onProgress) {
  const init = await request("/media/upload/init", {
    method: "POST",
    body: { filename: file.name, size: file.size },
  });
  const uploadId = init.uploadId;
  const chunkSize = init.chunkSize || 5 * 1024 * 1024;

  // 断点续传：先问服务端已收到哪些分片
  const st = await request(`/media/upload/status/${uploadId}`);
  const received = new Set(st.received || []);

  const total = Math.max(Math.ceil(file.size / chunkSize), 1);
  for (let i = 0; i < total; i++) {
    if (received.has(i)) continue;
    const start = i * chunkSize;
    const blob = file.slice(start, Math.min(start + chunkSize, file.size));
    let lastErr = null;
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        await request(`/media/upload/chunk/${uploadId}/${i}`, {
          method: "POST", body: blob, raw: true, timeout: 120000,
        });
        lastErr = null;
        break;
      } catch (e) {
        lastErr = e;
        await new Promise(r => setTimeout(r, 1500)); // 稍等再重试同一片
      }
    }
    if (lastErr) throw lastErr;
    if (onProgress) onProgress(Math.round(((i + 1) / total) * 100));
  }

  const done = await request(`/media/upload/complete/${uploadId}`, {
    method: "POST",
    body: { filename: file.name },
    timeout: 600000, // 合并+入库（视频可能要抽帧封面）放宽
  });
  return done.results[0];
}

export { request as api, ApiError, showConnProblem, chunkedUpload };
