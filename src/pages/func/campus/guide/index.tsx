import { withTheme } from "@/components/theme";
import { useCampus } from "@/hooks/campus";
import "./index.scss";

import { Image, Input, Picker, MovableArea, MovableView, ScrollView, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import { useEffect, useMemo, useState } from "react";

import { cs } from "laser-utils";
import { Nav } from "@/utils/nav";
import { PATH } from "@/config/page";

import {
  BUS_LINES,
  categoryColor,
  categoryLabel,
  GUIDE_CONFIG,
  latLonToPercent,
} from "./constant";
import styles from "./index.module.scss";

/** 图片原始比例 */
const IMG_RATIO = 733 / 1600;

function GuideIndex() {
  const [activeTab, setActiveTab] = useState(0);
  const [selectIndex, setSelectIndex] = useState(-1);
  const [passiveIndex, setPassiveIndex] = useState(-1);
  const [searchKeyword, setSearchKeyword] = useState("");
  const [mapStatus, setMapStatus] = useState<"loading" | "ready" | "failed">("loading");
  const [width, setWidth] = useState(() => Taro.getSystemInfoSync().windowWidth);
  const viewSize = { w: width, h: width * IMG_RATIO };
  useEffect(() => {
    const resize = () => setWidth(Taro.getSystemInfoSync().windowWidth);
    Taro.onWindowResize(resize);
    return () => Taro.offWindowResize(resize);
  }, []);

  const { buildings, offline, refresh } = useCampus();
  const filteredData = useMemo(() => {
    const data = GUIDE_CONFIG[activeTab].data.map(item => ({
      ...item, name: buildings.find(b => b.id === item.id)?.name || item.name,
    }));
    const keyword = searchKeyword.trim().toLowerCase();
    return keyword
      ? data.filter(
          b =>
            b.name.toLowerCase().includes(keyword) ||
            b.description.toLowerCase().includes(keyword)
        )
      : data;
  }, [activeTab, searchKeyword, buildings]);

  const onSwitchTab = (index: number) => {
    setActiveTab(index);
    setSelectIndex(-1);
    setSearchKeyword("");
    Promise.resolve(passiveIndex === 0 ? -1 : 0).then(setPassiveIndex);
  };

  const onMarkerClick = (index: number) => {
    const item = filteredData[index];
    if (item) Nav.to(`${PATH.GUIDE_DETAIL}?id=${item.id}`);
  };

  const onListItemClick = (index: number) => {
    const item = filteredData[index];
    if (item) Nav.to(`${PATH.GUIDE_DETAIL}?id=${item.id}`);
  };

  const onSearchInput = (e: any) => {
    setSearchKeyword(e.detail.value);
    setSelectIndex(-1);
  };

  return (
    <View className={styles.guide}>
      {/* 搜索框 */}
      <View className={styles.searchBox}>
        <Input
          className={styles.searchInput}
          type="text"
          placeholderClass="station-placeholder" placeholder="搜索建筑名称"
          value={searchKeyword}
          onInput={onSearchInput}
        />
        {searchKeyword && (
          <View className={styles.clearBtn} onClick={() => setSearchKeyword("")}>
            ×
          </View>
        )}
        <View className={styles.searchLinks}>
          <Picker range={BUS_LINES} onChange={e => Nav.to(PATH.GUIDE_BUS + "?line=" + encodeURIComponent(BUS_LINES[Number(e.detail.value)]))}>
            <View className={styles.busLink}>校园公交 ▾</View>
          </Picker>
          <View
            className={styles.libraryLink}
            role="button"
            onClick={() => Nav.to(PATH.GUIDE_LIBRARY)}
          >
            图书馆找书
          </View>
        </View>
      </View>

      {/* 分类 Tab */}
      <ScrollView scrollX enableFlex className={styles.tabBar}>
        <View className={styles.tabInner}>
          {GUIDE_CONFIG.map((item, index) => (
            <View
              key={index}
              className={cs(styles.tabItem, index === activeTab && styles.tabActive)}
              onClick={() => onSwitchTab(index)}
            >
              {item.name}
            </View>
          ))}
        </View>
      </ScrollView>

      {/* 可拖动缩放的静态地图 */}
      <View className={styles.mapArea} style={{ height: `${viewSize.h}px` }}>
        {mapStatus === "loading" && <View className={styles.mapLoading}>地图加载中…</View>}
        {mapStatus === "failed" ? (
          <View className={styles.mapError} role="button" onClick={() => setMapStatus("loading")}>
            地图加载失败，点击重试。也可从下方选择建筑
          </View>
        ) : (
          <MovableArea className={styles.movableArea}>
            <MovableView
              className={styles.movableView}
              direction="all"
              scale
              scaleMin={0.5}
              scaleMax={4}
              style={{ width: `${viewSize.w}px`, height: `${viewSize.h}px` }}
            >
              <Image
                className={styles.mapImage}
                src="/static/campus_map.jpg"
                style={{ width: "100%", height: "100%" }}
                onLoad={() => setMapStatus("ready")}
                onError={() => setMapStatus("failed")}
              />
              {mapStatus === "ready" && filteredData.map((item, index) => {
                const pos = latLonToPercent(item.latitude, item.longitude);
                const isActive = selectIndex === index;
                return (
                  <View
                    key={item.id}
                    className={cs(styles.marker, isActive && styles.markerActive)}
                    style={{ left: `${pos.x}%`, top: `${pos.y}%` }}
                    onClick={() => onMarkerClick(index)}
                  >
                    <View
                      className={styles.markerDot}
                      style={{ backgroundColor: categoryColor[item.category] }}
                    />
                    {isActive && (
                      <View className={styles.markerLabel}>{item.name}</View>
                    )}
                  </View>
                );
              })}
            </MovableView>
          </MovableArea>
        )}
      </View>

      {offline && <View role="button" className={styles.sync} onClick={refresh}>地点同步失败，正在显示已有资料。点击重试</View>}
      {/* 建筑列表 */}
      <ScrollView
        scrollY
        className={styles.list}
        scrollTop={passiveIndex >= 0 ? passiveIndex * 50 : 0}
      >
        {filteredData.length === 0 ? (
          <View className={styles.empty}>未找到相关建筑</View>
        ) : (
          filteredData.map((item, index) => (
            <View
              key={item.id}
              className={cs(styles.listItem, selectIndex === index && styles.listActive)}
              onClick={() => onListItemClick(index)}
            >
              <View className={styles.row}>
                <View className={styles.name}>{item.name}</View>
                <View
                  className={styles.tag}
                  style={{ backgroundColor: categoryColor[item.category] }}
                >
                  {categoryLabel[item.category]}
                </View>
              </View>
              <View className={styles.desc}>{item.description}</View>
            </View>
          ))
        )}
      </ScrollView>
    </View>
  );
}

GuideIndex.onShareAppMessage = () => ({
  title: "了科校园导览",
  path: "/pages/func/campus/guide/index",
});

export default withTheme(GuideIndex, true);
