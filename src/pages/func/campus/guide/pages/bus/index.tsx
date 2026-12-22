import { withTheme } from "@/components/theme";
import { useCampus } from "@/hooks/campus";
import { Button, Text, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import React, { useMemo, useState } from "react";

import { Layout } from "@/components/layout";

import { BUILDINGS, BUS_SCHEDULE } from "../../constant";
import styles from "./index.module.scss";

function decodeLine(value = "") {
  try { return decodeURIComponent(value); } catch { return ""; }
}

function GuideBusDetail() {
  const { buildings } = useCampus();
  const { line } = Taro.useRouter().params;
  const [trip, setTrip] = useState(0);
  const lineName = decodeLine(line);

  const schedules = useMemo(
    () => BUS_SCHEDULE.filter(item => item.line === lineName),
    [lineName]
  );

  // 根据线路首站/末站名称匹配建筑坐标，用于地图导航
  const findBuildingByStop = (stopName: string) =>
    BUILDINGS.find(b => b.busStops && b.busStops.includes(stopName));

  const onOpenMap = () => {
    if (schedules.length === 0) return;
    const firstStop = schedules[trip].route[0];
    const stop = findBuildingByStop(firstStop);
    const building = buildings.find(b => b.id === stop?.id);
    if (building) {
      Taro.openLocation({
        latitude: building.latitude,
        longitude: building.longitude,
        name: building.name,
        address: building.description,
      }).catch(() => Taro.showToast({ title: "无法打开地图，请重试", icon: "none" }));
    } else {
      Taro.showToast({ title: "未找到站点位置", icon: "none" });
    }
  };

  if (!lineName || schedules.length === 0) {
    return (
      <Layout title="公交详情" topSpace>
        <View className={styles.empty}>未找到该线路信息</View>
      </Layout>
    );
  }

  const routeStops = schedules[trip].route;

  return (
    <React.Fragment>
      <Layout title="线路信息" topSpace>
        <View className={styles.lineTitle}>{lineName}</View>
        <View className={styles.lineTag}>校园公交</View>
      </Layout>

      <Layout title="运营时刻" topSpace>
        <View className={styles.notice}>
          <View className={styles.noticeTitle}>时段说明</View>
          <View className={styles.noticeText}>各线路所列时段仅覆盖部分运营时间。</View>
        </View>
        <View>选择时段查看对应站次。</View>
        <View className={styles.scheduleList}>
          {schedules.map((item, idx) => (
            <View key={idx} className={styles.scheduleItem} role="button" aria-pressed={trip === idx} onClick={() => setTrip(idx)}>
              <View className={styles.scheduleHeader}>
                <Text className={styles.schedulePeriod}>{trip === idx ? "已选 · " : ""}{item.period}</Text>
                <Text className={styles.scheduleTime}>
                  {item.startTime} - {item.endTime}
                </Text>
              </View>
            </View>
          ))}
        </View>
      </Layout>

      <Layout title={schedules[trip].startTime + " 途经站点"} topSpace>
        <View className={styles.routeFlow}>
          {routeStops.map((stop, idx) => (
            <React.Fragment key={idx}>
              <View
                className={`${styles.routeStop} ${
                  findBuildingByStop(stop) ? styles.routeStopActive : ""
                }`}
              >
                {stop}
              </View>
              {idx < routeStops.length - 1 && (
                <Text className={styles.routeArrow}>→</Text>
              )}
            </React.Fragment>
          ))}
        </View>
      </Layout>

      <Layout title="地图导航" topSpace>
        <View className={styles.routeTitle}>
          点击按钮可在地图中查看线路始发站位置
        </View>
        <Button className={styles.navBtn} type="primary" onClick={onOpenMap}>
          在地图中打开
        </Button>
      </Layout>
    </React.Fragment>
  );
}

GuideBusDetail.onShareAppMessage = () => {
  const line = decodeLine(Taro.getCurrentInstance().router?.params.line);
  return { title: "校园公交 · " + line, path: "/pages/func/campus/guide/pages/bus/index?line=" + encodeURIComponent(line) };
};

export default withTheme(GuideBusDetail);
