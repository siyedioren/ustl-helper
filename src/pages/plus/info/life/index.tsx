import { withTheme } from "@/components/theme";
import { backend } from "@/utils/backend";
import { report, useCampus } from "@/hooks/campus";
import "./index.scss";
import { Retry } from "@/components/request";

import { Text, View } from "@tarojs/components";
import Taro, { useLoad } from "@tarojs/taro";
import { useState } from "react";

import useStore from "@/store";

import { Toast } from "@/utils/toast";

import { type LifeItem } from "@/config/life";

const CATEGORIES = ["全部", "美食餐饮", "医疗健康", "购物休闲", "运动健身", "洗浴"];


function LifeIndex() {
  const [active, setActive] = useState(0);
  const [expanded, setExpanded] = useState<number | null>(null);
  const { life: lifeData, byKey, offline, refresh } = useCampus();
  const favorites = useStore(state => state.favorites.life);
  const toggleFavorite = useStore(state => state.toggleFavoriteLife);
  const addHistory = useStore(state => state.addHistory);

  useLoad(() => {
    backend.callFunction({ name: "userStats", data: { action: "pageView", page: "info/life" } }).catch(() => {});
  });

  const filtered = active === 0 ? lifeData : lifeData.filter(item => item.category.includes(CATEGORIES[active]));

  const handleToggle = (idx: number) => {
    setExpanded(expanded === idx ? null : idx);
  };

  const handleOpenLocation = (e: any, item: LifeItem) => {
    e.stopPropagation();
    Taro.openLocation({
      latitude: item.latitude,
      longitude: item.longitude,
      name: item.name,
      address: item.address,
    }).catch(() => Toast.info("无法打开地图，请复制地址后搜索"));
  };

  const handleFavorite = (e: any, name: string) => {
    e.stopPropagation();
    toggleFavorite(name);
    const isFav = favorites.includes(name);
    Toast.info(isFav ? "已取消收藏" : "已收藏");
  };

  const handleCardClick = (idx: number, item: LifeItem) => {
    handleToggle(idx);
    addHistory({
      type: "life",
      id: item.name,
      title: item.name,
      time: Date.now(),
    });
  };

  return (
    <View className="life-page">
      {offline && <Retry message="同步失败，正在显示已有资料" retry={refresh} />}
      {/* 分类筛选 */}
      <View className="filter-bar">
        {CATEGORIES.map((cat, idx) => (
          <View
            key={idx}
            className={`filter-btn ${idx === active ? "filter-btn-active" : ""}`}
            onClick={() => {
              setActive(idx);
              setExpanded(null);
            }}
          >
            <Text>{cat}</Text>
          </View>
        ))}
      </View>

      {/* 列表 */}
      <View className="life-list">
        {!filtered.length && <View className="station-status">这个分类暂无地点</View>}
        {filtered.map((item, idx) => {
          const isFav = favorites.includes(item.name);
          const isExpanded = expanded === idx;
          return (
            <View key={item.name} className="life-card" aria-expanded={isExpanded} onClick={() => handleCardClick(idx, item)}>
              <View className="card-header">
                <View className="card-title-wrap">
                  <Text className="card-name">{item.name}</Text>
                  <View className="card-tags">
                    {item.tags.map((tag, tidx) => (
                      <Text key={tidx} className="card-tag">
                        {tag}
                      </Text>
                    ))}
                  </View>
                </View>
                <View className="card-actions">
                  <View role="button" aria-label={(isFav ? "取消收藏" : "收藏") + item.name}
                    className={`fav-icon ${isFav ? "fav-active" : ""}`}
                    onClick={e => handleFavorite(e, item.name)}
                  >
                    {isFav ? "♥" : "♡"}
                  </View>
                  <Text className="card-arrow">{isExpanded ? "▲" : "▼"}</Text>
                </View>
              </View>

              <View className="card-brief">
                <Text className="card-brief-text">{item.address}</Text>
              </View>

              {isExpanded && (
                <View className="card-detail">
                  {byKey.get("life:" + item.name)?.source && <View className="campus-source">来源 · {byKey.get("life:" + item.name)?.source}</View>}
                  <Text className="campus-report" onClick={e => { e.stopPropagation(); report("life", item.name, item.name); }}>地址纠错</Text>
                  {item.desc && (
                    <View className="detail-row">
                      <Text className="detail-label">简介：</Text>
                      <Text className="detail-value">{item.desc}</Text>
                    </View>
                  )}
                  <View className="detail-row">
                    <Text className="detail-label">地址：</Text>
                    <Text className="detail-value">{item.address}</Text>
                  </View>
                  <Text className="campus-report" onClick={e => {
                    e.stopPropagation();
                    Taro.setClipboardData({ data: item.address }).catch(() => Toast.info("复制失败，请重试"));
                  }}>复制地址</Text>
                  {item.phone && (
                    <View className="detail-row" onClick={e => { e.stopPropagation(); if (item.phone) Taro.setClipboardData({ data: item.phone }).then(() => Toast.info("电话已复制")).catch(() => Toast.info("复制失败，请重试")); }}>
                      <Text className="detail-label">电话：</Text>
                      <Text className="detail-phone">{item.phone}（点击复制）</Text>
                    </View>
                  )}
                  {item.wechat && (
                    <View className="detail-row" onClick={e => { e.stopPropagation(); if (item.wechat) Taro.setClipboardData({ data: item.wechat }).then(() => Toast.info("微信已复制")).catch(() => Toast.info("复制失败，请重试")); }}>
                      <Text className="detail-label">微信：</Text>
                      <Text className="detail-phone">{item.wechat}（点击复制）</Text>
                    </View>
                  )}
                  <View className="detail-row" onClick={e => handleOpenLocation(e, item)}>
                    <Text className="detail-label">导航：</Text>
                    <Text className="detail-phone">在地图中打开</Text>
                  </View>
                </View>
              )}
            </View>
          );
        })}
      </View>
    </View>
  );
}

export default withTheme(LifeIndex);
