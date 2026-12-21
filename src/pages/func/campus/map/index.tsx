import { withTheme } from "@/components/theme";
import { backend } from "@/utils/backend";
import "./index.scss";
import { Retry } from "@/components/request";
import { Input, Map, Text, View } from "@tarojs/components";
import Taro, { useLoad } from "@tarojs/taro";
import { useMemo, useState } from "react";
import { PATH } from "@/config/page";
import { matchesPlace } from "@/config/campus";
import { report, useCampus } from "@/hooks/campus";
import { DEFAULT_LATITUDE, DEFAULT_LONGITUDE, type Building } from "./constant";

const center = { latitude: DEFAULT_LATITUDE, longitude: DEFAULT_LONGITUDE };
const categories = ["全部", "教学楼", "宿舍", "食堂", "体育", "其他"];

function Index() {
  const { buildings, offline, refresh, byKey } = useCampus();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("全部");
  const [selected, select] = useState<number>();
  const [position, move] = useState(center);
  const [located, show] = useState(false);
  const [error, warn] = useState("");
  const results = useMemo(() => buildings.filter(b =>
    (category === "全部" || b.category === category) && matchesPlace(b, query)
  ), [buildings, query, category]);
  const active = results.find(b => b.id === selected);
  const focus = (b: Building) => {
    move({ latitude: b.latitude, longitude: b.longitude });
    select(b.id);
    Taro.pageScrollTo({ scrollTop: 0, duration: 180 });
  };
  const locate = async () => {
    try {
      const { latitude, longitude } = await Taro.getLocation({ type: "gcj02" });
      show(true);
      move({ latitude, longitude });
      select(undefined);
      warn("");
    } catch { warn("暂时无法定位，可检查位置权限。搜索和导航仍可使用。"); }
  };
  const navigate = (b: Building) => Taro.openLocation({
    name: b.name, address: b.description, latitude: b.latitude, longitude: b.longitude,
  }).catch(() => warn("无法打开导航，请稍后再试"));
  useLoad(() => {
    backend.callFunction({ name: "userStats", data: { action: "pageView", page: "campus/map" } }).catch(() => {});
  });
  return (
    <View className="campus-map">
      <View className="map-query">
        <Input value={query} placeholderClass="station-placeholder" placeholder="搜索楼名、楼号或学院" onInput={e => { setQuery(e.detail.value); select(undefined); move(center); }} onConfirm={() => results[0] && focus(results[0])} />
        {query && <Text onClick={() => { setQuery(""); select(undefined); }}>清空</Text>}
      </View>
      <View className="map-tabs">{categories.map(c =>
        <Text key={c} className={c === category ? "chosen" : ""} onClick={() => { setCategory(c); select(undefined); move(center); }}>{c}</Text>
      )}</View>
      <Map className="map-stage" latitude={position.latitude} longitude={position.longitude}
        scale={active ? 17 : 15} showLocation={located} onError={() => warn("地图加载失败，可从下方列表选择地点")}
        markers={results.map(b => ({
          id: b.id, latitude: b.latitude, longitude: b.longitude, title: b.name,
          iconPath: "/static/marker.png", width: b.id === selected ? 32 : 18, height: b.id === selected ? 32 : 18,
        }))}
        onMarkerTap={e => { const target = results.find(b => b.id === Number(e.detail.markerId)); if (target) focus(target); }} />
      <View className="map-links"><Text onClick={locate}>定位到我</Text>
        <Text onClick={() => { move(center); select(undefined); }}>回到校园</Text>
        <Text onClick={() => Taro.navigateTo({url: PATH.GUIDE})}>图文导览 ›</Text></View>
      {error && <View className="map-note">{error}</View>}
      {offline && <Retry message="同步失败，正在使用已有地点数据" retry={refresh} />}
      {active && <View className="map-focus">
        <View>{active.name}</View>
              {byKey.get("map:" + active.id)?.source && <View className="campus-source">来源 · {byKey.get("map:" + active.id)?.source}</View>}
        <View className="map-links">
          <Text onClick={() => navigate(active)}>去这里</Text>
          <Text onClick={() => Taro.navigateTo({ url: PATH.GUIDE_DETAIL + "?id=" + active.id })}>建筑详情</Text>
          <Text onClick={() => report("map", String(active.id), active.name)}>位置纠错</Text>
        </View>
      </View>}
      <View className="map-note">{results.length ? "共 " + results.length + " 个地点" : "没有匹配地点，试试其他关键词或分类"}</View>
      {results.map(b => <View key={b.id} className="map-row" onClick={() => focus(b)}>
        <View>{b.name}<View className="map-type">{b.category}</View></View>
        <Text onClick={e => { e.stopPropagation(); navigate(b); }}>导航</Text>
      </View>)}
    </View>
  );
}
Index.onShareAppMessage = () => ({ title: "了科小站 · 校园地图", path: PATH.MAP });
Index.onShareTimeline = () => void 0;

export default withTheme(Index);
