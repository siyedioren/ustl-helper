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
import { Toast } from "@/utils/toast";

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
  useRouter: () => ({ params: { line: mockLine } }),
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
  notice: "notice",
  sourceItem: "source",
}));
let mockLine = "大环线";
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

test("公交页表前注明整理来源与晚间时段，公开信息和可复制来源齐全", async () => {
  const schedules = BUS_SCHEDULE.filter(row => row.line === "大环线");
  const urls = [
    "https://www.ustl.edu.cn/news/info/1003/11450.htm",
    "https://www.ustl.edu.cn/newxx/list.jsp?totalpage=64&PAGENUM=5&wbtreeid=1147",
    "https://www.ustl.edu.cn/newxx/list.jsp?totalpage=57&PAGENUM=1&urltype=tree.TreeTempUrl&wbtreeid=1147",
  ];
  await draw(h(Theme.Provider, { value: "light" }, h(Bus)));
  const notice = root.querySelector(".notice");
  const firstTrip = root.querySelector(".trip");
  expect(notice).toBeTruthy();
  expect(notice.compareDocumentPosition(firstTrip) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(notice.textContent).toContain("整理自校园站牌及公开信息，仅供参考");
  expect(notice.textContent).toContain("以学校通知与站牌为准");
  expect(notice.textContent).toContain("各线路所列时段仅覆盖部分运营时间，晚间安排见下方学校公开信息");
  expect(notice.textContent).not.toContain("17:20");
  expect(root.querySelectorAll(".trip")).toHaveLength(schedules.length);
  const text = root.textContent;
  expect(text).toContain("选择时段查看对应站次。");
  expect(text.match(/以学校通知与站牌为准/g)).toHaveLength(1);
  expect(text).not.toContain("官方发布");
  for (const fact of [
    "以下为学校新闻网报道和后勤与基建管理处公开回复摘要。",
    "2025年10月10日",
    "开通试运行",
    "高峰期投入 5 台",
    "保证 2 辆车不间断运转",
    "返回场站进行电量补给",
    "站牌上已标注高峰、平峰时段",
    "绿茵餐厅站是东区的最后一站",
    "大坡、急弯",
    "暂时不途经停靠",
    "可至绿茵餐厅站乘车",
    "计划增设土木结构大厅站点",
    "冬季夜间投入 2 台摆渡车",
    "21:30-21:40",
    "需按回复日期和主题翻页查找",
  ]) {
    expect(text).toContain(fact);
  }
  for (const removed of ["招聘", "验收", "预计下学期"]) {
    expect(text).not.toContain(removed);
  }
  const sources = root.querySelectorAll(".source");
  expect(sources).toHaveLength(3);
  urls.forEach((url, index) => expect(sources[index].textContent).toContain(url));
  expect(sources[1].textContent).toContain("2026-10-08");
  expect(sources[1].textContent).toContain("关于摆渡车通勤模式的事宜");
  expect(sources[2].textContent).toContain("2026-11-25");
  expect(sources[2].textContent).toContain("关于校园摆渡车不停靠创新楼的事宜");
  expect(text).toContain("不直达具体信件");
  await click(sources[0]);
  expect(Taro.setClipboardData).toHaveBeenLastCalledWith({ data: urls[0] });
  await click(sources[2]);
  expect(Taro.setClipboardData).toHaveBeenLastCalledWith({ data: urls[2] });
  await act(async () => {});
  expect(Toast.info).toHaveBeenCalledWith("链接已复制，请在浏览器打开");
  Taro.setClipboardData.mockRejectedValueOnce(Error());
  await click(sources[1]);
  await act(async () => {});
  expect(Toast.info).toHaveBeenLastCalledWith("复制失败，请重试");
});

test("公交页时段提示按线路通用，最晚时间不同的线路都不写死 17:20", async () => {
  for (const [line, lastEnd] of [
    ["东环线", "13:40"],
    ["大环线", "16:35"],
    ["西环线", "17:20"],
  ]) {
    mockLine = line;
    await draw(h(Theme.Provider, { value: "light" }, h(Bus)));
    const notice = root.querySelector(".notice");
    const rows = BUS_SCHEDULE.filter(row => row.line === line);
    expect(notice.textContent).toContain("各线路所列时段仅覆盖部分运营时间");
    expect(notice.textContent).not.toContain("17:20");
    expect(root.querySelectorAll(".trip")).toHaveLength(rows.length);
    expect(root.textContent).toContain(lastEnd);
    if (line !== "西环线") expect(root.textContent).not.toContain("17:20");
    expect(root.textContent.match(/以学校通知与站牌为准/g)).toHaveLength(1);
  }
  mockLine = "大环线";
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
