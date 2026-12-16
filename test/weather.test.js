import { backend } from "../src/utils/backend";
jest.mock("../src/utils/backend", () => ({ backend: {callFunction: jest.fn()} }));
import Taro from "@tarojs/taro";
import { requestWeatherData } from "../src/components/weather/model";

jest.mock("@tarojs/taro", () => ({
  getStorageSync: jest.fn(),
  setStorageSync: jest.fn(),
  cloud: { callFunction: jest.fn() },
}));

test("断网时不生成虚构天气", async () => {
  backend.callFunction.mockRejectedValueOnce(new Error("offline"));
  expect(await requestWeatherData()).toBeNull();
});
test("忽略旧版模拟天气", async () => {
  backend.callFunction.mockResolvedValueOnce({ result: { code: 0, fallback: true, data: { temp: 20, future: [] } } });
  expect(await requestWeatherData()).toBeNull();
});
test("正常天气写入短期缓存", async () => {
  const data = { temp: -3, sky: "雪", future: [] };
  backend.callFunction.mockResolvedValueOnce({ result: { code: 0, data } });
  expect(await requestWeatherData()).toEqual(data);
  expect(Taro.setStorageSync).toHaveBeenCalled();
});
