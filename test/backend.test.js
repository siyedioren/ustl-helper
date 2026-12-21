const mockRequest = jest.fn();
const mockLogin = jest.fn();
const mockUploadFile = jest.fn();
const mockDownloadFile = jest.fn();

jest.mock("@tarojs/taro", () => ({
  request: (...args) => mockRequest(...args),
  login: (...args) => mockLogin(...args),
  uploadFile: (...args) => mockUploadFile(...args),
  downloadFile: (...args) => mockDownloadFile(...args),
}));

function loadBackend({ NODE_ENV, TARO_APP_API_BASE }) {
  const prevNodeEnv = process.env.NODE_ENV;
  const prevApiBase = process.env.TARO_APP_API_BASE;
  if (NODE_ENV === undefined) delete process.env.NODE_ENV;
  else process.env.NODE_ENV = NODE_ENV;
  if (TARO_APP_API_BASE === undefined) delete process.env.TARO_APP_API_BASE;
  else process.env.TARO_APP_API_BASE = TARO_APP_API_BASE;
  jest.resetModules();
  try {
    return require("../src/utils/backend");
  } finally {
    if (prevNodeEnv === undefined) delete process.env.NODE_ENV;
    else process.env.NODE_ENV = prevNodeEnv;
    if (prevApiBase === undefined) delete process.env.TARO_APP_API_BASE;
    else process.env.TARO_APP_API_BASE = prevApiBase;
  }
}

beforeEach(() => {
  mockRequest.mockReset();
  mockLogin.mockReset();
  mockUploadFile.mockReset();
  mockDownloadFile.mockReset();
});

test("API_BASE 去除空白和末尾斜杠，开发默认回退本机地址，生产缺失为空", () => {
  const { resolveApiBase } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "" });
  expect(resolveApiBase(" https://api.example.com/ ", "production")).toBe("https://api.example.com");
  expect(resolveApiBase("", "development")).toBe("http://127.0.0.1:18081");
  expect(resolveApiBase(undefined, "production")).toBe("");
});

test("构建时注入的 TARO_APP_API_BASE 被读取并规范化", () => {
  const production = loadBackend({ NODE_ENV: "production", TARO_APP_API_BASE: "https://api.example.com/" });
  expect(production.API_BASE).toBe("https://api.example.com");

  const development = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: undefined });
  expect(development.API_BASE).toBe("http://127.0.0.1:18081");
});

test("生产环境缺少 API_BASE 时给出可读错误且不提前发送微信登录码", async () => {
  const { backend } = loadBackend({ NODE_ENV: "production", TARO_APP_API_BASE: "" });
  await expect(backend.callFunction({ name: "checkAdmin" })).rejects.toThrow(/API_BASE 未配置/);
  expect(mockLogin).not.toHaveBeenCalled();
  expect(mockRequest).not.toHaveBeenCalled();
});

test("生产环境 API_BASE 非 HTTPS 时拒绝请求", async () => {
  const { backend } = loadBackend({ NODE_ENV: "production", TARO_APP_API_BASE: "http://api.example.com" });
  await expect(backend.callFunction({ name: "weather" })).rejects.toThrow(/HTTPS/);
  expect(mockRequest).not.toHaveBeenCalled();
});

test("开发环境默认使用本机后端地址", async () => {
  mockRequest.mockResolvedValue({ statusCode: 200, data: { code: 0, data: [] } });
  const { backend } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: undefined });
  const res = await backend.callFunction({ name: "newsFetch", data: {} });
  expect(res.result.code).toBe(0);
  expect(mockRequest).toHaveBeenCalledWith(
    expect.objectContaining({
      url: "http://127.0.0.1:18081/api/newsFetch",
      method: "POST",
      timeout: 9000,
    })
  );
});

test.each([
  [{ detail: "请检查填写内容" }, "请检查填写内容"],
  [{ message: "服务繁忙" }, "服务繁忙"],
])("后端错误 detail/message 透传到 Error：%o", async (body, expected) => {
  mockRequest.mockResolvedValue({ statusCode: 400, data: body });
  const { backend } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "https://api.example.com" });
  await expect(backend.callFunction({ name: "weather" })).rejects.toThrow(expected);
});

test("请求超时转换为可读中文提示", async () => {
  mockRequest.mockRejectedValue({ errMsg: "request:fail timeout" });
  const { backend } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "https://api.example.com" });
  await expect(backend.callFunction({ name: "weather" })).rejects.toThrow("请求超时，请稍后重试");
});

test("401 时清空 token，重新登录后自动重试一次", async () => {
  mockLogin.mockResolvedValue({ code: "wx-code" });
  mockRequest
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "t1", openid: "u1" } })
    .mockResolvedValueOnce({ statusCode: 401, data: { detail: "请先登录" } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "t2", openid: "u1" } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, isAdmin: false } });
  const { backend } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "https://api.example.com" });
  const res = await backend.callFunction({ name: "checkAdmin" });
  expect(res.result.isAdmin).toBe(false);
  expect(mockLogin).toHaveBeenCalledTimes(2);
  expect(mockRequest).toHaveBeenCalledTimes(4);
  expect(mockRequest.mock.calls[0][0].url).toBe("https://api.example.com/api/login");
  expect(mockRequest.mock.calls[1][0].header).toEqual({ Authorization: "Bearer t1" });
  expect(mockRequest.mock.calls[2][0].url).toBe("https://api.example.com/api/login");
  expect(mockRequest.mock.calls[3][0].header).toEqual({ Authorization: "Bearer t2" });
});

test("logout 清空 token，下次请求重新登录", async () => {
  mockLogin.mockResolvedValue({ code: "wx-code" });
  mockRequest
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "t1", openid: "u1" } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, isAdmin: false } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "t2", openid: "u1" } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, isAdmin: false } });
  const { backend } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "https://api.example.com" });
  await backend.callFunction({ name: "checkAdmin" });
  backend.logout();
  await backend.callFunction({ name: "checkAdmin" });
  expect(mockLogin).toHaveBeenCalledTimes(2);
  expect(mockRequest.mock.calls[3][0].header).toEqual({ Authorization: "Bearer t2" });
});

test("uploadFile 沿用返回结构并携带登录态，透传后端错误信息", async () => {
  mockLogin.mockResolvedValue({ code: "wx-code" });
  mockRequest.mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "t1", openid: "u1" } });
  mockUploadFile.mockResolvedValueOnce({
    statusCode: 200,
    data: JSON.stringify({ code: 0, data: null, fileID: "https://api.example.com/media/1" }),
  });
  const { backend } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "https://api.example.com" });
  const res = await backend.uploadFile({ cloudPath: "photos/1.jpg", filePath: "wxfile://tmp" });
  expect(res.fileID).toBe("https://api.example.com/media/1");
  expect(mockUploadFile.mock.calls[0][0]).toEqual(
    expect.objectContaining({
      url: "https://api.example.com/api/upload?avatar=false",
      name: "file",
      filePath: "wxfile://tmp",
      header: { Authorization: "Bearer t1" },
    })
  );

  mockUploadFile.mockResolvedValueOnce({
    statusCode: 413,
    data: JSON.stringify({ detail: "图片不能超过5MB" }),
  });
  await expect(
    backend.uploadFile({ cloudPath: "photos/2.jpg", filePath: "wxfile://tmp2" })
  ).rejects.toThrow("图片不能超过5MB");
});

test("checkAdmin 返回匿名身份时刷新过期会话，普通用户不会重复登录", async () => {
  mockLogin.mockResolvedValue({ code: "wx-code" });
  mockRequest
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "old", openid: "u1" } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, isAdmin: false, openid: "" } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "new", openid: "u1" } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, isAdmin: false, openid: "u1" } });
  const { backend } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "https://api.example.com" });
  const { result } = await backend.callFunction({ name: "checkAdmin" });
  expect(result.openid).toBe("u1");
  expect(mockLogin).toHaveBeenCalledTimes(2);
  expect(mockRequest.mock.calls[3][0].header.Authorization).toBe("Bearer new");
});

test("listPending 重试后使用新会话下载待审核图片", async () => {
  const image = "https://api.example.com/media/1";
  mockLogin.mockResolvedValue({ code: "wx-code" });
  mockRequest
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "old", openid: "u1" } })
    .mockResolvedValueOnce({ statusCode: 401, data: {} })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "new", openid: "u1" } })
    .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, data: [{ image }] } });
  mockDownloadFile.mockResolvedValue({ statusCode: 200, tempFilePath: "wxfile://pending" });
  const { backend } = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "https://api.example.com" });
  const { result } = await backend.callFunction({ name: "photoManage", data: { action: "listPending" } });
  expect(mockDownloadFile).toHaveBeenCalledWith({ url: image, header: { Authorization: "Bearer new" } });
  expect(result.data[0].image).toBe("wxfile://pending");
});

describe("待审图片 403", () => {
  const pending = { name: "photoManage", data: { action: "listPending", limit: 50 } };
  const forbidden = { statusCode: 403, data: { detail: "仅限管理员" } };
  const anonymous = { statusCode: 200, data: { code: 0, isAdmin: false, openid: "" } };
  const fresh = { statusCode: 200, data: { code: 0, token: "new", openid: "u1" } };
  let backend;

  beforeEach(async () => {
    backend = loadBackend({ NODE_ENV: "development", TARO_APP_API_BASE: "https://api.example.com" }).backend;
    mockLogin.mockResolvedValue({ code: "wx-code" });
    mockRequest.mockResolvedValueOnce({ statusCode: 200, data: { code: 0, token: "old", openid: "u1" } });
    await backend.callFunction({ name: "login", data: { code: "initial" } });
    mockRequest.mockClear();
    mockRequest.mockResolvedValueOnce(forbidden);
  });

  test("原令牌确认匿名后仅重登一次，查询和下载均使用新令牌", async () => {
    const image = "https://api.example.com/media/1";
    mockRequest.mockResolvedValueOnce(anonymous).mockResolvedValueOnce(fresh)
      .mockResolvedValueOnce({ statusCode: 200, data: { code: 0, data: [{ image }] } });
    mockDownloadFile.mockResolvedValue({ statusCode: 200, tempFilePath: "wxfile://pending" });
    const { result } = await backend.callFunction(pending);
    expect(mockLogin).toHaveBeenCalledTimes(1);
    expect(mockRequest.mock.calls.map(([r]) => [r.url.split("/").pop(), r.header.Authorization, r.data])).toEqual([
      ["photoManage", "Bearer old", pending.data],
      ["checkAdmin", "Bearer old", {}],
      ["login", undefined, { code: "wx-code" }],
      ["photoManage", "Bearer new", pending.data],
    ]);
    expect(mockDownloadFile).toHaveBeenCalledWith({ url: image, header: { Authorization: "Bearer new" } });
    expect(result.data[0].image).toBe("wxfile://pending");
  });

  test.each([
    ["有效非管理员", { statusCode: 200, data: { code: 0, isAdmin: false, openid: "u1" } }],
    ["身份查询失败", { statusCode: 503, data: {} }],
    ["身份不完整", { statusCode: 200, data: { code: 0, isAdmin: false } }],
  ])("%s 时保留原 403，不重登或重放", async (_, check) => {
    mockRequest.mockResolvedValueOnce(check);
    await expect(backend.callFunction(pending)).rejects.toThrow("仅限管理员");
    expect(mockRequest).toHaveBeenCalledTimes(2);
    expect(mockLogin).not.toHaveBeenCalled();
  });

  test("身份查询网络异常保留原 403", async () => {
    mockRequest.mockRejectedValueOnce(new Error("timeout"));
    await expect(backend.callFunction(pending)).rejects.toThrow("仅限管理员");
    expect(mockRequest).toHaveBeenCalledTimes(2);
    expect(mockLogin).not.toHaveBeenCalled();
  });

  test("重试仍为 403 时终止，不重复查询身份", async () => {
    mockRequest.mockResolvedValueOnce(anonymous).mockResolvedValueOnce(fresh).mockResolvedValueOnce(forbidden);
    await expect(backend.callFunction(pending)).rejects.toThrow("仅限管理员");
    expect(mockLogin).toHaveBeenCalledTimes(1);
    expect(mockRequest).toHaveBeenCalledTimes(4);
    expect(mockDownloadFile).not.toHaveBeenCalled();
  });

  test("审核写请求遇到 403 不查询身份或重放", async () => {
    await expect(backend.callFunction({ name: "photoManage", data: { action: "approve", id: "1" } }))
      .rejects.toThrow("仅限管理员");
    expect(mockRequest).toHaveBeenCalledTimes(1);
    expect(mockLogin).not.toHaveBeenCalled();
  });
});
