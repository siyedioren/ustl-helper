import Taro from "@tarojs/taro";

// DNS 和 HTTPS 验证完成后，将此值改为 https://ustl.fwyl.asia
export const API_BASE: string = "";
let token = "";
let pending: Promise<string> | undefined;
type Payload = Record<string, any>;

function endpoint(path: string) {
  if (!API_BASE) throw new Error("校园服务尚未接通，请稍后再试");
  return API_BASE + path;
}

async function send(name: string, data: object, auth = "") {
  const response = await Taro.request<Payload>({
    url: endpoint("/api/" + name), method: "POST", data, timeout: 9000,
    header: auth ? { Authorization: "Bearer " + auth } : {},
  });
  if (response.statusCode === 401) token = "";
  if (response.statusCode !== 200 || response.data?.code !== 0) {
    throw new Error(response.data?.detail || "校园服务暂不可用");
  }
  return response.data;
}

async function login(code: string) {
  const result = await send("login", { code });
  if (!result.token || !result.openid) throw new Error("微信登录失败");
  token = result.token;
  return result;
}

async function session() {
  if (token) return token;
  endpoint("");
  if (!pending) pending = Taro.login().then(r => login(r.code)).then(() => token)
    .finally(() => { pending = undefined; });
  return pending;
}

export const backend = {
  logout() { token = ""; },
  async callFunction({name, data = {}}: {name:string; data?: Payload}): Promise<{result:any}> {
    if (name === "login") return {result: await login(data.code)};
    const guest = ["newsFetch","homeAggregate","getExams","weather","resolveFiles"].includes(name) ||
      (name === "campus" && data.action === "list") ||
      (name === "photoManage" && data.action === "listApproved");
    const auth = guest ? "" : await session();
    const result = await send(name, data, auth);
    if (name === "photoManage" && data.action === "listPending") {
      await Promise.all(result.data.map(async (p: Payload) => {
        if (!p.image.startsWith(API_BASE + "/media/")) return;
        const file = await Taro.downloadFile({url:p.image,header:{Authorization:"Bearer "+auth}});
        if (file.statusCode === 200) p.image = file.tempFilePath;
      }));
    }
    return {result};
  },
  async uploadFile({cloudPath,filePath}: {cloudPath:string; filePath:string}) {
    const auth = await session();
    const response = await Taro.uploadFile({url:endpoint("/api/upload?avatar="+cloudPath.startsWith("avatars/")),
      name:"file",filePath,header:{Authorization:"Bearer "+auth}});
    if (response.statusCode === 401) token = "";
    if (response.statusCode !== 200) throw new Error("图片上传失败");
    return JSON.parse(response.data);
  },
};
