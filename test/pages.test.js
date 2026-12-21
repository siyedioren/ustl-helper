import React from "react";
import ReactDOM from "react-dom";
import { act } from "react-dom/test-utils";
import Taro from "@tarojs/taro";
import { backend } from "@/utils/backend";
import { AdminGate } from "@/components/request";
import { Theme } from "@/components/theme";
import App from "@/app";
import Websites from "@/pages/plus/info/websites";
import Announcements from "@/pages/plus/info/announcements";
import Detail, { parseAnnouncement } from "@/pages/plus/info/announcements/pages/detail";
import { usePhotos } from "@/pages/plus/info/gallery/photos";
import History from "@/pages/user/history";
import Gpa from "@/pages/plus/tools/gpa";
import Bus from "@/pages/func/campus/guide/pages/bus";
import { BUS_SCHEDULE } from "@/pages/func/campus/guide/constant";

jest.mock("@/app.scss", () => ({}));
jest.mock("@/styles/global.scss", () => ({}));
jest.mock("@/utils/app", () => ({}));
jest.mock("@/utils/constant", () => ({}));
jest.mock("@/components/error", () => ({ ErrorBoundary: ({ children }) => children }));
jest.mock("@/pages/plus/info/websites/index.scss", () => ({}));
jest.mock("@tarojs/components", () => ({
  View: "div",
  Text: "span",
  Button: "button",
  Input: () => null,
}));
jest.mock("@tarojs/taro", () => ({
  useLaunch: jest.fn(),
  usePageNotFound: jest.fn(),
  setTabBarStyle: jest.fn(),
  getSystemInfoSync: () => ({ theme: "light" }),
  onThemeChange: jest.fn(),
  offThemeChange: jest.fn(),
  setClipboardData: jest.fn().mockResolvedValue({}),
  useDidShow: jest.fn(),
  useLoad: jest.fn(),
  useRouter: () => ({ params: { line: "大环线" } }),
  showModal: jest.fn(),
  setNavigationBarColor: jest.fn(),
  redirectTo: jest.fn(),
}));
jest.mock("@/utils/backend", () => ({ backend: { callFunction: jest.fn() } }));
jest.mock("@/utils/toast", () => ({ Toast: { info: jest.fn() } }));
jest.mock("@/hooks/campus", () => ({
  useCampus: () => ({
    buildings: [],
    byKey: new Map(),
    offline: true,
    refresh: mockRefresh,
    sites: [{ name: "学校官网", items: [{ name: "示例站点", url: "https://example.invalid" }] }],
  }),
}));
jest.mock("@/components/layout", () => ({ Layout: ({ children }) => children }));
jest.mock("@/pages/plus/info/announcements/index.scss", () => ({}));
jest.mock("@/pages/plus/info/announcements/pages/detail/index.scss", () => ({}));
jest.mock("@/pages/user/history/index.scss", () => ({}));
jest.mock("@/pages/plus/tools/gpa/index.scss", () => ({}));
jest.mock("@/pages/func/campus/guide/pages/bus/index.module.scss", () => ({
  routeStop: "stop",
  scheduleItem: "trip",
}));
const mockRefresh = jest.fn();
const mockStore = {
  app: { theme: "auto" },
  favorites: { websites: [] },
  toggleFavoriteWebsite: jest.fn(),
  addHistory: jest.fn(),
  history: [{ type: "website", title: "历史", time: 1 }],
  clearHistory: jest.fn(),
  gpaCourses: [{ id: 1, name: "数学", credit: 2, score: 90 }],
  setGpaCourses: jest.fn(),
};
jest.mock("@/store", () => selector => selector(mockStore));

// Taro Jest uses the classic JSX transform, unlike the production build.
beforeAll(() => {
  global.React = React;
});
afterAll(() => {
  delete global.React;
});
const root = document.createElement("div");
const h = React.createElement;
const draw = node =>
  act(async () => {
    ReactDOM.render(node, root);
  });
const click = element =>
  act(async () => {
    element.click();
  });
const reply = data => ({ result: { code: 0, data } });
afterEach(() => {
  act(() => {
    ReactDOM.unmountComponentAtNode(root);
  });
  jest.clearAllMocks();
  backend.callFunction.mockReset();
});

test("公告快速切分类后旧响应不回填，业务错误可按当前分类重试", async () => {
  let finish;
  backend.callFunction
    .mockReturnValueOnce(
      new Promise(resolve => {
        finish = resolve;
      })
    )
    .mockResolvedValueOnce(reply([{ title: "最新通知" }]))
    .mockResolvedValueOnce({ result: { code: -1 } })
    .mockResolvedValueOnce(reply([]));
  await draw(h(Announcements));
  await click(root.querySelectorAll(".filter-btn")[1]);
  await act(async () => {
    finish(reply([{ title: "旧公告" }]));
  });
  expect(root.textContent).toContain("最新通知");
  expect(root.textContent).not.toContain("旧公告");
  await click(root.querySelectorAll(".filter-btn")[2]);
  expect(root.textContent).toContain("公告加载失败");
  expect(root.textContent).not.toMatch(/最新通知|暂无公告/);
  await click(root.querySelector("button"));
  expect(backend.callFunction.mock.calls[3][0].data.category).toBe("更新");
  expect(root.textContent).toContain("暂无公告");
});

test("缺参详情可返回，兼容已解码和带百分号的标题", async () => {
  for (const invalid of ["%", "{}", "null", '{"title":"x","url":{}}']) {
    expect(parseAnnouncement(invalid)).toBeNull();
  }
  const raw = JSON.stringify({ title: "100%" });
  expect(parseAnnouncement(raw)).toEqual(parseAnnouncement(encodeURIComponent(raw)));
  await draw(h(Detail));
  await click(root.querySelector("button"));
  expect(Taro.redirectTo).toHaveBeenCalledWith(
    expect.objectContaining({ url: "/pages/plus/info/announcements/index" })
  );
});

test("鉴权等待、异常、明确拒绝分开，未授权不展示内容", async () => {
  let reject;
  backend.callFunction
    .mockReturnValueOnce(
      new Promise((_, fail) => {
        reject = fail;
      })
    )
    .mockResolvedValueOnce({ result: { code: 0, isAdmin: false } });
  await draw(h(AdminGate, null, "受限内容"));
  expect(root.textContent).toContain("正在确认");
  await act(async () => {
    reject(Error());
  });
  expect(root.textContent).toContain("校验失败");
  await click(root.querySelector("button"));
  expect(root.textContent).toContain("暂无权限");
  expect(root.textContent).not.toContain("受限内容");
});

test("照片下一页失败保留已有数据，重试不跳页", async () => {
  let page;
  function Probe() {
    page = usePhotos("listApproved");
    return null;
  }
  backend.callFunction
    .mockResolvedValueOnce(reply(Array(12).fill({})))
    .mockRejectedValueOnce(Error())
    .mockResolvedValueOnce(reply([{}]));
  await draw(h(Probe));
  await act(async () => {
    await page.next();
  });
  expect(page.status).toBe("failed");
  expect(page.photos).toHaveLength(12);
  await act(async () => {
    await page.next();
  });
  expect(page.photos).toHaveLength(13);
  expect(backend.callFunction.mock.calls.map(([args]) => args.data.skip)).toEqual([0, 12, 12]);
});

test.each([
  [Gpa, ".btn-clear", mockStore.setGpaCourses],
  [History, ".hist-clear", mockStore.clearHistory],
])("取消清空不写入，确认只执行一次 %s", async (Page, selector, save) => {
  await draw(h(Page));
  save.mockClear();
  Taro.showModal.mockResolvedValueOnce({ confirm: false }).mockResolvedValueOnce({ confirm: true });
  await click(root.querySelector(selector));
  expect(save).not.toHaveBeenCalled();
  await click(root.querySelector(selector));
  expect(save).toHaveBeenCalledTimes(1);
});

test("切换深色和公交时段后保留完整站序", async () => {
  const schedules = BUS_SCHEDULE.filter(row => row.line === "大环线");
  const stops = () => Array.from(root.querySelectorAll(".stop"), node => node.textContent);
  await draw(h(Theme.Provider, { value: "light" }, h(Bus)));
  expect(stops()).toEqual(schedules[0].route);
  await click(root.querySelectorAll(".trip")[schedules.length - 1]);
  await draw(h(Theme.Provider, { value: "dark" }, h(Bus)));
  expect(root.querySelector(".station-dark")).toBeTruthy();
  expect(stops()).toEqual(schedules[schedules.length - 1].route);
});

test("收藏和同步重试不触发外层复制，只有成功复制后才记录历史", async () => {
  await draw(h(Websites));
  await click(root.querySelector(".station-retry"));
  expect(mockRefresh).toHaveBeenCalledTimes(1);
  await click(root.querySelector(".fav-icon"));
  expect(mockStore.toggleFavoriteWebsite).toHaveBeenCalledWith("示例站点");
  expect(Taro.setClipboardData).not.toHaveBeenCalled();
  Taro.setClipboardData.mockRejectedValueOnce(Error());
  await click(root.querySelector(".copy-hint"));
  expect(mockStore.addHistory).not.toHaveBeenCalled();
  await click(root.querySelector(".copy-hint"));
  expect(mockStore.addHistory).toHaveBeenCalledTimes(1);
});

test("自动主题响应系统事件，手动模式优先，恢复自动后读取最新系统值", async () => {
  const render = () => draw(h(App, null, h(Detail)));
  const dark = () => root.querySelector(".station-dark");
  await render();
  expect(dark()).toBeNull();
  const listener = Taro.onThemeChange.mock.calls[0][0];
  act(() => {
    listener({ theme: "dark" });
  });
  expect(dark()).toBeTruthy();
  mockStore.app.theme = "light";
  await render();
  expect(dark()).toBeNull();
  mockStore.app.theme = "dark";
  await render();
  act(() => {
    listener({ theme: "light" });
  });
  expect(dark()).toBeTruthy();
  mockStore.app.theme = "auto";
  await render();
  expect(dark()).toBeNull();
});
