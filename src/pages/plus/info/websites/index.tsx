import { withTheme } from "@/components/theme";
import { backend } from "@/utils/backend";
import { report, useCampus } from "@/hooks/campus";
import "./index.scss";
import { Retry } from "@/components/request";

import { View, Text, Button } from "@tarojs/components";
import Taro, { useLoad } from "@tarojs/taro";
import React, { useState } from "react";

import { Layout } from "@/components/layout";
import useStore from "@/store";
import { Toast } from "@/utils/toast";

import { WEBSITES, type WebsiteItem } from "@/config/websites";


const CATEGORIES = ["全部", ...WEBSITES.map((c) => c.name)];

function WebsitesPage() {
  const { sites, byKey, offline, refresh } = useCampus();
  const [activeCategory, setActiveCategory] = useState("全部");
  const favorites = useStore((state) => state.favorites.websites);
  const toggleFavorite = useStore((state) => state.toggleFavoriteWebsite);
  const addHistory = useStore((state) => state.addHistory);

  const handleCardClick = async (item: WebsiteItem) => {
    try {
      await Taro.setClipboardData({ data: item.url });
      Toast.info("网址已复制，请在浏览器打开");
      addHistory({ type: "website", id: item.name, title: item.name, time: Date.now() });
    } catch {
      Toast.info("复制失败，请重试");
    }
  };

  const handleFavorite = (e: any, name: string) => {
    e.stopPropagation();
    toggleFavorite(name);
    const isFav = favorites.includes(name);
    Toast.info(isFav ? "已取消收藏" : "已收藏");
  };

  useLoad(() => {
    backend.callFunction({ name: "userStats", data: { action: "pageView", page: "info/websites" } }).catch(() => {});
  });

  const filteredWebsites =
    activeCategory === "全部"
      ? sites
      : sites.filter((c) => c.name === activeCategory);

  return (
    <React.Fragment>
      {offline && <Retry message="同步失败，正在显示已有资料" retry={refresh} />}
      {/* 分类筛选 */}
      <View className="website-categories">
        {CATEGORIES.map((cat) => (
          <Button
            key={cat}
            size="mini"
            type={activeCategory === cat ? "primary" : "default"}
            className="category-btn"
            onClick={() => setActiveCategory(cat)}
          >
            {cat}
          </Button>
        ))}
      </View>

      {/* 网站列表 */}
      {filteredWebsites.map((category) => (
        <Layout key={category.name} title={category.name} topSpace>
          {category.items.map((item) => {
            const isFav = favorites.includes(item.name);
            return (
              <View
                key={item.name}
                className="website-card"
                onClick={() => handleCardClick(item)}
              >
                <View className="website-header">
                  <Text className="website-name">{item.name}</Text>
                  <Text className="website-tag">{category.name}</Text>
                </View>
                <Text className="website-desc">{item.desc}</Text>
                <Text className="website-url">{item.url}</Text>
                <View className="website-actions">
                    <Text className="copy-hint">复制网址</Text>
                    <Text className="campus-report" onClick={e => { e.stopPropagation(); report("site", item.name, item.name); }}>纠错</Text>
                    <View role="button" aria-label={(isFav ? "取消收藏" : "收藏") + item.name}
                      className={`fav-icon ${isFav ? "fav-active" : ""}`}
                      onClick={(e) => handleFavorite(e, item.name)}
                    >
                      {isFav ? "♥" : "♡"}
                    </View>
                </View>
                {byKey.get("site:" + item.name)?.source && <View className="campus-source">来源 · {byKey.get("site:" + item.name)?.source}</View>}
              </View>
            );
          })}
        </Layout>
      ))}
    </React.Fragment>
  );
}

WebsitesPage.onShareAppMessage = () => ({
  title: "了科小站 - 校园网址导航",
  path: "/pages/plus/info/websites/index",
});

export default withTheme(WebsitesPage);
