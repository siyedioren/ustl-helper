import { withTheme } from "@/components/theme";
import { useCampus } from "@/hooks/campus";
import "./index.scss";
import { Retry } from "@/components/request";

import { Text, View } from "@tarojs/components";
import { useState } from "react";

import Taro from "@tarojs/taro";


import useStore from "@/store";
import { Toast } from "@/utils/toast";

const TABS = [
  { key: "websites", label: "网址导航" },
  { key: "life", label: "周边生活" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

function FavoritesIndex() {
  const { sites: WEBSITES, life: LIFE_DATA, offline, refresh } = useCampus();
  const [active, setActive] = useState<TabKey>("websites");
  const favorites = useStore((state) => state.favorites);
  const toggleWebsite = useStore((state) => state.toggleFavoriteWebsite);
  const toggleLife = useStore((state) => state.toggleFavoriteLife);


  const list = favorites[active];

  const openFavorite = async (name: string) => {
    try {
      if (active === "websites") {
        for (const group of WEBSITES) {
          const site = group.items.find(item => item.name === name);
          if (site) {
            await Taro.setClipboardData({ data: site.url });
            Toast.info("网址已复制，请在浏览器打开");
            return;
          }
        }
      } else {
        const place = LIFE_DATA.find(item => item.name === name);
        if (place) {
          const { latitude, longitude, address } = place;
          await Taro.openLocation({ name, latitude, longitude, address });
          return;
        }
      }
      Toast.info("该条目已更新或下架，请重新收藏");
    } catch {
      Toast.info(active === "life" ? "无法打开地图，请重试" : "复制失败，请重试");
    }
  };

  const handleRemove = (name: string) => {
    if (active === "websites") toggleWebsite(name);
    if (active === "life") toggleLife(name);

    Toast.info("已取消收藏");
  };

  return (
    <View className="fav-page">
      {offline && <Retry message="同步失败，正在显示已有资料" retry={refresh} />}
      {/* Tab 切换 */}
      <View className="fav-tabs">
        {TABS.map((tab) => (
          <View
            key={tab.key}
            className={`fav-tab ${active === tab.key ? "fav-tab-active" : ""}`}
            onClick={() => setActive(tab.key)}
          >
            <Text>{tab.label}</Text>
          </View>
        ))}
      </View>

      {/* 列表 */}
      <View className="fav-list">
        {list.length === 0 ? (
          <View className="fav-empty">
            <Text>暂无收藏</Text>
          </View>
        ) : (
          list.map((name, idx) => (
            <View key={idx} className="fav-item">
              <View className="fav-name" onClick={() => openFavorite(name)}>
                <Text>{name}</Text>
                <Text className="fav-action">{active === "life" ? "查看地图" : "复制网址"}</Text>
              </View>
              <Text
                className="fav-remove"
                onClick={(e) => {
                  e.stopPropagation();
                  handleRemove(name);
                }}
              >
                取消收藏
              </Text>
            </View>
          ))
        )}
      </View>
    </View>
  );
}

export default withTheme(FavoritesIndex);
