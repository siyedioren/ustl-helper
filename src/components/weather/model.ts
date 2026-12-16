import { backend } from "../../utils/backend";
import Taro from "@tarojs/taro";
export type FutureWeather = {
  date: string;
  sky: string;
  max: number;
  min: number;
};

export type WeatherType = {
  sky: string;
  temp: number;
  min: number;
  max: number;
  feelsLike: number;
  humidity: number;
  windDir: string;
  windScale: string;
  isDay: boolean;
  precipitation: number;
  rainProb: number;
  future: FutureWeather[];
};

/** 天气状况 → emoji（区分昼夜） */
export const skyEmoji = (sky: string, isDay: boolean) => {
  const dayMap: Record<string, string> = {
    晴: "☀️",
    多云: "⛅",
    阴: "☁️",
    阵雨: "🌦️",
    雷阵雨: "⛈️",
    毛毛雨: "🌧️",
    小雨: "🌧️",
    中雨: "🌧️",
    大雨: "🌧️",
    暴雨: "🌧️",
    雨夹雪: "🌨️",
    小雪: "❄️",
    中雪: "❄️",
    大雪: "❄️",
    暴雪: "❄️",
    雾: "🌫️",
    冻雨: "🌨️",
    阵雪: "🌨️",
  };
  const nightMap: Record<string, string> = {
    晴: "🌙",
    多云: "☁️",
    阴: "☁️",
    阵雨: "🌧️",
    雷阵雨: "⛈️",
    毛毛雨: "🌧️",
    小雨: "🌧️",
    中雨: "🌧️",
    大雨: "🌧️",
    暴雨: "🌧️",
    雨夹雪: "🌨️",
    小雪: "❄️",
    中雪: "❄️",
    大雪: "❄️",
    暴雪: "❄️",
    雾: "🌫️",
    冻雨: "🌨️",
    阵雪: "🌨️",
  };
  return isDay ? dayMap[sky] || "🌤️" : nightMap[sky] || "🌑";
};

/** 本地缓存 Key */
const WEATHER_CACHE_KEY = "WEATHER_CACHE_V4";
const CACHE_MS = 60 * 1000; // 本地缓存 1 分钟

/** 读取本地缓存 */
const readCache = (): WeatherType | null => {
  try {
    const raw = Taro.getStorageSync(WEATHER_CACHE_KEY);
    if (!raw) return null;
    const data = JSON.parse(raw);
    if (Date.now() - data.ts < CACHE_MS) return data.payload;
  } catch { /* ignore */ }
  return null;
};

/** 写入本地缓存 */
const writeCache = (payload: WeatherType) => {
  try {
    Taro.setStorageSync(WEATHER_CACHE_KEY, JSON.stringify({ ts: Date.now(), payload }));
  } catch { /* ignore */ }
};

export async function requestWeatherData(): Promise<WeatherType | null> {
  const cached = readCache();
  if (cached) return cached;
  try {
    const { result } = await backend.callFunction({ name: "weather" });
    const response = result as { code: number; data?: WeatherType; fallback?: boolean };
    if (response?.code === 0 && !response.fallback && response.data && Array.isArray(response.data.future)) {
      writeCache(response.data);
      return response.data;
    }
  } catch {
    // 无可用数据时由页面提示重试
  }
  return null;
}
