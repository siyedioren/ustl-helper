import React from "react";
import ReactDOM from "react-dom";
import { act, Simulate } from "react-dom/test-utils";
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
import Home from "@/pages/index/index";
import Guide from "@/pages/func/campus/guide";
import Library from "@/pages/func/campus/guide/pages/library";
import { BUS_LINES, BUS_SCHEDULE } from "@/pages/func/campus/guide/constant";
import {
  LIBRARY_FLOORS,
  LIBRARY_FLOOR_URL,
  LIBRARY_SEARCH_URL,
  lookupLibraryClassification,
} from "@/pages/func/campus/guide/pages/library/constant";
import { PATH } from "@/config/page";
import { Toast } from "@/utils/toast";
import fs from "fs";
import path from "path";

jest.mock("@/pages/index/index/index.scss", () => ({}));
jest.mock("@/components/weather", () => ({ Weather: () => null }));
jest.mock("@/components/icon", () => ({ Icon: ({ type }) => require("react").createElement("i", { "data-icon": type }) }));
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
  ScrollView: ({ children }) => require("react").createElement("div", null, children),
  Swiper: () => null,
  SwiperItem: "div",
  Picker: ({ children, className, range, onChange }) => {
    const create = require("react").createElement;
    return create("div", { className }, children,
      create("select", { onChange: e => onChange({ detail: { value: e.target.value } }) },
        range.map((line, index) => create("option", { key: line, value: index }, line))));
  },
  MovableArea: ({ children }) => require("react").createElement("div", null, children),
  MovableView: ({ children }) => require("react").createElement("div", null, children),
  Image: () => null,
  Input: ({ value, onInput, placeholder }) => {
    const ReactLib = require("react");
    return ReactLib.createElement("input", {
      value: value ?? "",
      placeholder,
      onChange: e => onInput && onInput({ detail: { value: e.target.value } }),
    });
  },
}));
jest.mock("@tarojs/taro", () => ({
  useLaunch: jest.fn(),
  usePageNotFound: jest.fn(),
  setTabBarStyle: jest.fn(),
  getSystemInfoSync: () => ({ theme: "light", windowWidth: 375 }),
  onThemeChange: jest.fn(),
  offThemeChange: jest.fn(),
  onWindowResize: jest.fn(),
  offWindowResize: jest.fn(),
  setClipboardData: jest.fn().mockResolvedValue({}),
  useDidShow: jest.fn(),
  useLoad: jest.fn(),
  useRouter: () => ({ params: { line: mockLine } }),
  showModal: jest.fn(),
  setNavigationBarColor: jest.fn(),
  navigateTo: jest.fn(),
  redirectTo: jest.fn(),
}));
jest.mock("@/utils/backend", () => ({ backend: { callFunction: jest.fn() } }));
jest.mock("@/utils/toast", () => ({ Toast: { info: jest.fn() } }));
jest.mock("@/hooks/campus", () => ({
  useCampus: () => ({
    terms: [],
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
jest.mock("@/pages/func/campus/guide/index.scss", () => ({}));
jest.mock("@/pages/func/campus/guide/index.module.scss", () => ({
  searchLinks: "search-links",
  libraryLink: "library-link",
  busLink: "bus-link",
}));
jest.mock("@/pages/func/campus/guide/pages/library/index.module.scss", () => ({
  options: "options",
  option: "option",
  optionActive: "option-active",
  result: "result",
  resultUnknown: "result-unknown",
  resultCode: "result-code",
  resultText: "result-text",
  floorRow: "floor-row",
  linkBtn: "link-btn",
  hint: "hint",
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

const LIBRARY_AREA = {
  scienceWest: "自然科学(T类除外)借阅I区",
  scienceEast: "自然科学(U、V、X、Z类)借阅II区",
  industryWest: "工业技术(T—TN类)借阅I区",
  industryEast: "工业技术(TP—TV类)借阅II区",
  socialWest: "社会科学(A、B、D、E、F、G类)借阅I区",
  socialEast: "社会科学(H、I、J类)借阅II区",
  socialC: "社会科学(C类)借阅IV区",
  socialK: "社会科学(K类)借阅III区",
};

test.each([
  ["N", "N", "2F", "西", LIBRARY_AREA.scienceWest],
  ["O 1", "O", "2F", "西", LIBRARY_AREA.scienceWest],
  [" p 2 ", "P", "2F", "西", LIBRARY_AREA.scienceWest],
  ["Q", "Q", "2F", "西", LIBRARY_AREA.scienceWest],
  ["R", "R", "2F", "西", LIBRARY_AREA.scienceWest],
  ["S", "S", "2F", "西", LIBRARY_AREA.scienceWest],
  ["U", "U", "2F", "东", LIBRARY_AREA.scienceEast],
  [" v 1 ", "V", "2F", "东", LIBRARY_AREA.scienceEast],
  ["X", "X", "2F", "东", LIBRARY_AREA.scienceEast],
  ["Z", "Z", "2F", "东", LIBRARY_AREA.scienceEast],
  ["T", "T", "3F", "西", LIBRARY_AREA.industryWest],
  ["T 12", "T", "3F", "西", LIBRARY_AREA.industryWest],
  ["TB", "TB", "3F", "西", LIBRARY_AREA.industryWest],
  ["tc 1", "TC", "3F", "西", LIBRARY_AREA.industryWest],
  ["TD", "TD", "3F", "西", LIBRARY_AREA.industryWest],
  ["TE", "TE", "3F", "西", LIBRARY_AREA.industryWest],
  ["TF", "TF", "3F", "西", LIBRARY_AREA.industryWest],
  ["TG", "TG", "3F", "西", LIBRARY_AREA.industryWest],
  ["TH", "TH", "3F", "西", LIBRARY_AREA.industryWest],
  ["TJ", "TJ", "3F", "西", LIBRARY_AREA.industryWest],
  ["TK", "TK", "3F", "西", LIBRARY_AREA.industryWest],
  ["TL", "TL", "3F", "西", LIBRARY_AREA.industryWest],
  ["TM", "TM", "3F", "西", LIBRARY_AREA.industryWest],
  ["TN", "TN", "3F", "西", LIBRARY_AREA.industryWest],
  ["TP", "TP", "3F", "东", LIBRARY_AREA.industryEast],
  [" tp311.5 ", "TP", "3F", "东", LIBRARY_AREA.industryEast],
  ["TQ", "TQ", "3F", "东", LIBRARY_AREA.industryEast],
  ["TR", "TR", "3F", "东", LIBRARY_AREA.industryEast],
  ["TS", "TS", "3F", "东", LIBRARY_AREA.industryEast],
  ["TT", "TT", "3F", "东", LIBRARY_AREA.industryEast],
  ["TU", "TU", "3F", "东", LIBRARY_AREA.industryEast],
  ["TV", "TV", "3F", "东", LIBRARY_AREA.industryEast],
  ["H", "H", "4F", "东", LIBRARY_AREA.socialEast],
  [" i247.5 ", "I", "4F", "东", LIBRARY_AREA.socialEast],
  ["J", "J", "4F", "东", LIBRARY_AREA.socialEast],
  ["A", "A", "4F", "西", LIBRARY_AREA.socialWest],
  ["B", "B", "4F", "西", LIBRARY_AREA.socialWest],
  [" b 1", "B", "4F", "西", LIBRARY_AREA.socialWest],
  ["D", "D", "4F", "西", LIBRARY_AREA.socialWest],
  ["E", "E", "4F", "西", LIBRARY_AREA.socialWest],
  ["F", "F", "4F", "西", LIBRARY_AREA.socialWest],
  ["G", "G", "4F", "西", LIBRARY_AREA.socialWest],
  ["C", "C", "5F", "东", LIBRARY_AREA.socialC],
  [" c 1 ", "C", "5F", "东", LIBRARY_AREA.socialC],
  ["K", "K", "5F", "西", LIBRARY_AREA.socialK],
  ["k825", "K", "5F", "西", LIBRARY_AREA.socialK],
  ["I247.5/130144/:1", "I", "4F", "东", LIBRARY_AREA.socialEast],
  ["I 247.5 / 130144 / : 1", "I", "4F", "东", LIBRARY_AREA.socialEast],
  ["TP311.5", "TP", "3F", "东", LIBRARY_AREA.industryEast],
  [" tp 311.5-62 ", "TP", "3F", "东", LIBRARY_AREA.industryEast],
  ["TP312JA", "TP", "3F", "东", LIBRARY_AREA.industryEast],
  ["O1-0", "O", "2F", "西", LIBRARY_AREA.scienceWest],
  ["H319.9(1)", "H", "4F", "东", LIBRARY_AREA.socialEast],
  ["TB 12-1", "TB", "3F", "西", LIBRARY_AREA.industryWest],
])("图书馆分类速查映射 %s -> %s %s%s", (input, code, floor, side, area) => {
  expect(lookupLibraryClassification(input)).toEqual({ code, floor, side, area });
});

test.each([
  "",
  "   ",
  "123",
  "L",
  "M",
  "W",
  "Y",
  "TA",
  "TO",
  "TW",
  "TZ",
  "T A",
  "甲",
  "Python",
  "python 3",
  "ISBN",
  "ISBN978",
  "TPabc",
  "tpAbc",
  "ABC",
  "TEACH",
  "I am",
  "C++",
  "I@#$",
  "TP311??",
  "中文",
  "I/",
  "TP-abc",
  "T-",
])("图书馆分类速查未知输入不误导：%j", input => {
  expect(lookupLibraryClassification(input)).toBeNull();
});

function checkBusPicker(container) {
  const picker = container.querySelector("select");
  expect(Array.from(picker.options, option => option.textContent)).toEqual(BUS_LINES);
  BUS_LINES.forEach((line, index) => {
    Simulate.change(picker, { target: { value: String(index) } });
    expect(Taro.navigateTo).toHaveBeenLastCalledWith(
      expect.objectContaining({ url: PATH.GUIDE_BUS + "?line=" + encodeURIComponent(line) })
    );
  });
}

test.each(["light", "dark"])("首页保留八项工具并在下方提供找书和公交入口（%s）", async theme => {
  await draw(h(Theme.Provider, { value: theme }, h(Home)));
  expect(root.querySelector(".station-page").classList.contains("station-dark")).toBe(theme === "dark");
  const grid = root.querySelector(".station-grid");
  expect(Array.from(grid.querySelectorAll(".station-tool"), tool => [
    tool.textContent, tool.querySelector(".station-icon i").dataset.icon,
  ])).toEqual([
    ["校园导览", "nav"], ["电话簿", "phone"], ["查校历", "calendar"], ["网址导航", "link"],
    ["周边生活", "location"], ["我的收藏", "heart"], ["算绩点", "calc"], ["倒计时", "timer"],
  ]);
  const shortcuts = grid.lastElementChild;
  expect(shortcuts.className).toBe("station-shortcuts");
  const library = shortcuts.querySelector('[role="button"]');
  expect(library.textContent).toContain("图书馆找书");
  await click(library);
  expect(Taro.navigateTo).toHaveBeenCalledWith(expect.objectContaining({ url: PATH.GUIDE_LIBRARY }));
  const bus = shortcuts.querySelector(".station-bus");
  expect(bus.textContent).toContain("校园公交 ▾");
  checkBusPicker(bus);
});

test("校园导览页校园公交旁有图书馆找书入口，点击跳转新页面且已注册", async () => {
  const appConfig = fs.readFileSync(path.join(__dirname, "..", "src", "app.config.ts"), "utf8");
  expect(appConfig).toContain('"pages/func/campus/guide/pages/library/index"');
  expect(PATH.GUIDE_LIBRARY).toBe("/pages/func/campus/guide/pages/library/index");
  await draw(h(Theme.Provider, { value: "light" }, h(Guide)));
  const busLink = root.querySelector(".bus-link");
  const libraryLink = root.querySelector(".library-link");
  expect(busLink.textContent).toContain("校园公交");
  expect(libraryLink.textContent).toBe("图书馆找书");
  const links = root.querySelector(".search-links");
  expect(links).toBeTruthy();
  checkBusPicker(links);
  expect(links.contains(busLink)).toBe(true);
  expect(links.contains(libraryLink)).toBe(true);
  await click(libraryLink);
  expect(Taro.navigateTo).toHaveBeenCalledWith(
    expect.objectContaining({ url: PATH.GUIDE_LIBRARY })
  );
});

test("图书馆找书页展示楼层东｜西分区、来源口径与深色主题", async () => {
  await draw(h(Theme.Provider, { value: "light" }, h(Library)));
  expect(root.querySelector(".station-dark")).toBeNull();
  const text = root.textContent;
  expect(text).toContain(
    "楼层分区整理自辽宁科技大学图书馆官网「馆藏分布」（2026-12-22 核实），仅供参考；以图书馆现场与官网为准。"
  );
  expect(text).toContain("分类号以馆藏检索结果为准，优先看具体复本馆藏地。");
  expect(text).toContain("1F 东侧「复印装订室」为补充信息，官网「馆藏分布」表未列");
  expect(text).not.toContain("合作");
  for (const floor of LIBRARY_FLOORS) {
    expect(text).toContain(floor.floor);
    for (const room of [...floor.east, ...floor.west]) expect(text).toContain(room);
  }
  for (const fact of [
    "总服务台",
    "教师阅览区",
    "智慧阅读空间",
    "新阅空间",
    "报刊阅览区",
    "特藏阅览室",
    "传统文化空间",
    "信息共享空间Ⅰ",
    "去图书馆查这本书",
    "看官方楼层导视图",
  ]) {
    expect(text).toContain(fact);
  }
  await draw(h(Theme.Provider, { value: "dark" }, h(Library)));
  expect(root.querySelector(".station-dark")).toBeTruthy();
});

test("分类速查结果紧跟输入框并位于点选列表之前，可点选与输入，未知前缀不显示楼层", async () => {
  await draw(h(Theme.Provider, { value: "light" }, h(Library)));
  const option = code =>
    Array.from(root.querySelectorAll(".option")).find(node => node.textContent === code);
  const resultText = () => root.querySelector(".result").textContent;
  expect(root.textContent).toContain("或点选下方分类查看楼层、方向与区名");
  const input = root.querySelector("input");
  await click(option("TP"));
  const resultNode = root.querySelector(".result");
  const optionsNode = root.querySelector(".options");
  expect(input.compareDocumentPosition(resultNode) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(resultNode.compareDocumentPosition(optionsNode) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(resultText()).toContain("3F 东");
  expect(resultText()).toContain(LIBRARY_AREA.industryEast);
  await click(option("T"));
  expect(resultText()).toContain("3F 西");
  expect(resultText()).toContain(LIBRARY_AREA.industryWest);
  await click(option("I"));
  expect(resultText()).toContain("4F 东");
  expect(resultText()).toContain(LIBRARY_AREA.socialEast);
  await click(option("U"));
  expect(resultText()).toContain("2F 东");
  expect(resultText()).toContain(LIBRARY_AREA.scienceEast);
  await click(option("K"));
  expect(resultText()).toContain("5F 西");
  expect(resultText()).toContain(LIBRARY_AREA.socialK);

  await act(async () => {
    Simulate.change(input, { target: { value: " tp 311.5 " } });
  });
  expect(resultText()).toContain("3F 东");
  expect(resultText()).toContain(LIBRARY_AREA.industryEast);
  await act(async () => {
    Simulate.change(input, { target: { value: "I247.5/130144/:1" } });
  });
  expect(resultText()).toContain("4F 东");
  expect(resultText()).toContain(LIBRARY_AREA.socialEast);

  for (const invalid of ["Python", "ISBN978", "TPabc", "M 123"]) {
    await act(async () => {
      Simulate.change(input, { target: { value: invalid } });
    });
    expect(root.querySelector(".result-text")).toBeNull();
    expect(root.querySelector(".result-code")).toBeNull();
    const unknown = root.querySelector(".result-unknown");
    expect(unknown).toBeTruthy();
    expect(unknown.textContent).toContain(`未匹配到「${invalid}」`);
    expect(unknown.textContent).toContain("分类号以馆藏检索结果为准");
    expect(unknown.textContent).not.toMatch(/[2345]F|借阅[IV]+区/);
  }
});

test("图书馆页面按钮复制官网链接，成功与失败均有提示", async () => {
  expect(LIBRARY_SEARCH_URL).toBe(
    "https://libw.ustl.edu.cn/sms/opac/search/showSearch.action?xc=6"
  );
  expect(LIBRARY_FLOOR_URL).toBe("https://lib.ustl.edu.cn/bggk/gzbj.htm");
  await draw(h(Theme.Provider, { value: "light" }, h(Library)));
  const button = label => Array.from(root.querySelectorAll("button")).find(b => b.textContent === label);
  await click(button("去图书馆查这本书"));
  expect(Taro.setClipboardData).toHaveBeenLastCalledWith({ data: LIBRARY_SEARCH_URL });
  await act(async () => {});
  expect(Toast.info).toHaveBeenLastCalledWith("链接已复制，请在浏览器打开");
  await click(button("看官方楼层导视图"));
  expect(Taro.setClipboardData).toHaveBeenLastCalledWith({ data: LIBRARY_FLOOR_URL });
  await act(async () => {});
  expect(Toast.info).toHaveBeenLastCalledWith("链接已复制，请在浏览器打开");
  Taro.setClipboardData.mockRejectedValueOnce(Error());
  await click(button("去图书馆查这本书"));
  await act(async () => {});
  expect(Toast.info).toHaveBeenLastCalledWith("复制失败，请重试");
});
