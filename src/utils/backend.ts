import Taro from "@tarojs/taro";

// 本地开发默认连接本机 FastAPI；预览/生产构建必须通过 TARO_APP_API_BASE 显式配置
// 生产构建在编译期消除本机开发默认地址，避免产物中出现 127.0.0.1
const DEV_DEFAULT_API_BASE = process.env.NODE_ENV === "production" ? "" : "http://127.0.0.1:18081";
const REQUEST_TIMEOUT = 9000;

let token = "";
let pending: Promise<string> | undefined;
type Payload = Record<string, any>;

function normalizeApiBase(value: unknown): string {
  return typeof value === "string" ? value.trim().replace(/\/+$/, "") : "";
}

/** 解析当前构建使用的 API_BASE（显式环境变量优先，开发模式缺省回退本机地址） */
export function resolveApiBase(raw: string | undefined, nodeEnv: string | undefined): string {
  const configured = normalizeApiBase(raw);
  if (configured) return configured;
  return nodeEnv === "development" ? DEV_DEFAULT_API_BASE : "";
}

const envApiBase = process.env.TARO_APP_API_BASE;
const nodeEnv = process.env.NODE_ENV;
export const API_BASE: string = resolveApiBase(envApiBase, nodeEnv);

function parseApiBase(base: string): { protocol: string; hostname: string } | null {
  const match = /^(https?):\/\/([^/?#\s]+)(?:[/?#]|$)/i.exec(base);
  if (!match || match[2].includes("@")) return null;
  const authority = match[2];
  let hostname = authority;
  if (hostname.startsWith("[")) {
    const end = hostname.indexOf("]");
    if (end < 0) return null;
    hostname = hostname.slice(1, end);
  } else {
    hostname = hostname.split(":")[0];
  }
  if (!hostname) return null;
  return { protocol: match[1].toLowerCase(), hostname: hostname.toLowerCase() };
}

function validateApiBase(base: string, env: string | undefined) {
  if (!base) {
    if (env !== "development") {
      throw new Error(
        "后端地址 API_BASE 未配置：请在构建时设置 TARO_APP_API_BASE，或写入 .env.production.local / .env.preview.local"
      );
    }
    throw new Error("校园服务尚未接通，请稍后再试");
  }
  const parsed = parseApiBase(base);
  if (!parsed) throw new Error("后端地址 API_BASE 格式无效：" + base);
  if (parsed.protocol === "http" && env !== "development") {
    throw new Error("生产/预览环境 API_BASE 必须使用 HTTPS：" + base);
  }
  // 生产构建在编译期消除该本地主机校验分支，产物中不保留 localhost/127.0.0.1
  if (parsed.protocol === "http" && process.env.NODE_ENV !== "production") {
    const local = parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1" || parsed.hostname === "::1";
    if (!local) console.warn("当前 API_BASE 使用非 HTTPS 地址，仅限本地开发：" + base);
  }
}

let apiBaseChecked = false;
function ensureApiBase() {
  if (apiBaseChecked) return;
  validateApiBase(API_BASE, nodeEnv);
  apiBaseChecked = true;
}

function endpoint(path: string) {
  ensureApiBase();
  return API_BASE + path;
}

function extractErrorMessage(data: any): string {
  if (!data) return "";
  if (typeof data === "string") return data.trim();
  const raw = data.detail ?? data.message ?? data.msg;
  if (typeof raw === "string") return raw.trim();
  if (Array.isArray(raw)) {
    const first = raw[0];
    if (typeof first === "string") return first;
    if (first && typeof first.msg === "string") return first.msg;
  }
  return "";
}

function normalizeRequestError(error: any): Error {
  const errMsg = String(error?.errMsg || error?.message || error || "");
  if (/timeout/i.test(errMsg)) return new Error("请求超时，请稍后重试");
  if (/abort/i.test(errMsg)) return new Error("请求已取消");
  if (/request:fail|network|offline|disconnected|unreachable|net::/i.test(errMsg)) {
    return new Error("网络连接失败，请检查网络后重试");
  }
  if (error instanceof Error) return error;
  return new Error(errMsg || "校园服务暂不可用");
}

async function requestOnce(name: string, data: object, auth: string) {
  try {
    return await Taro.request<Payload>({
      url: endpoint("/api/" + name),
      method: "POST",
      data,
      timeout: REQUEST_TIMEOUT,
      header: auth ? { Authorization: "Bearer " + auth } : {},
    });
  } catch (error) {
    throw normalizeRequestError(error);
  }
}

function isAnonymous(response: { statusCode: number; data: Payload }) {
  return response.statusCode === 200 && response.data?.code === 0 &&
    response.data.isAdmin === false && response.data.openid === "";
}

async function send(name: string, data: Payload, auth = "", allowRetry = true): Promise<{ result: Payload; auth: string }> {
  const response = await requestOnce(name, data, auth);
  let anonymous = name === "checkAdmin" && isAnonymous(response);
  // 待审列表对过期会话和非管理员均返回 403。只用原令牌查询身份，查询失败保留原错误。
  if (auth && allowRetry && response.statusCode === 403 &&
      name === "photoManage" && data.action === "listPending") {
    anonymous = await requestOnce("checkAdmin", {}, auth).then(isAnonymous, () => false);
  }
  if (response.statusCode === 401 || anonymous) {
    if (!auth || token === auth) token = "";
    if (auth && allowRetry && name !== "login") {
      const fresh = await session();
      return send(name, data, fresh, false);
    }
  }
  if (response.statusCode !== 200 || response.data?.code !== 0) {
    const message = extractErrorMessage(response.data);
    if (response.statusCode === 401 && !message) throw new Error("登录状态已失效，请重新登录");
    throw new Error(message || "校园服务暂不可用");
  }
  return { result: response.data, auth };
}

async function login(code: string) {
  const { result } = await send("login", { code }, "", false);
  if (!result.token || !result.openid) throw new Error("微信登录失败");
  token = result.token;
  return result;
}

async function session() {
  if (token) return token;
  endpoint("");
  if (!pending) {
    pending = Promise.resolve()
      .then(() => Taro.login())
      .then((r) => {
        if (!r || !r.code) throw new Error("微信登录失败");
        return login(r.code);
      })
      .then(() => token)
      .catch((error) => {
        throw normalizeRequestError(error);
      })
      .finally(() => {
        pending = undefined;
      });
  }
  return pending;
}

async function upload(auth: string, url: string, filePath: string) {
  try {
    return await Taro.uploadFile({
      url,
      name: "file",
      filePath,
      header: { Authorization: "Bearer " + auth },
    });
  } catch (error) {
    throw normalizeRequestError(error);
  }
}

export const backend = {
  logout() { token = ""; },
  async callFunction({name, data = {}}: {name:string; data?: Payload}): Promise<{result:any}> {
    if (name === "login") return {result: await login(data.code)};
    const guest = ["newsFetch","homeAggregate","getExams","weather","resolveFiles"].includes(name) ||
      (name === "campus" && data.action === "list") ||
      (name === "photoManage" && data.action === "listApproved");
    const { result, auth } = await send(name, data, guest ? "" : await session());
    if (name === "photoManage" && data.action === "listPending") {
      await Promise.all((result.data || []).map(async (p: Payload) => {
        if (typeof p.image !== "string" || !p.image.startsWith(API_BASE + "/media/")) return;
        const file = await Taro.downloadFile({url:p.image,header:{Authorization:"Bearer "+auth}});
        if (file.statusCode === 200) p.image = file.tempFilePath;
      }));
    }
    return {result};
  },
  async uploadFile({cloudPath,filePath}: {cloudPath:string; filePath:string}) {
    const url = endpoint("/api/upload?avatar="+cloudPath.startsWith("avatars/"));
    let auth = await session();
    let response = await upload(auth, url, filePath);
    if (response.statusCode === 401) {
      if (token === auth) token = "";
      auth = await session();
      response = await upload(auth, url, filePath);
      if (response.statusCode === 401 && token === auth) token = "";
    }
    let data: Payload | undefined;
    try {
      data = typeof response.data === "string" ? JSON.parse(response.data) : response.data;
    } catch {
      data = undefined;
    }
    if (response.statusCode !== 200 || !data || (data.code !== undefined && data.code !== 0)) {
      const message = extractErrorMessage(data);
      if (response.statusCode === 401 && !message) throw new Error("登录状态已失效，请重新登录");
      throw new Error(message || "图片上传失败");
    }
    return data;
  },
};
