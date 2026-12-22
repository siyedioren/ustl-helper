import { withTheme } from "@/components/theme";
import { useCampus } from "@/hooks/campus";
import { Button, Text, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import React, { useMemo, useState } from "react";

import { Layout } from "@/components/layout";
import { Toast } from "@/utils/toast";

import { BUILDINGS, BUS_SCHEDULE } from "../../constant";
import styles from "./index.module.scss";

/** 时刻表为整理内容，非学校官方发布 */
export const BUS_SCHEDULE_NOTICE =
  "本表时段整理自校园站牌及公开信息，仅供参考；实际运营以学校通知与站牌为准。各线路所列时段仅覆盖部分运营时间，晚间安排见下方学校公开信息。";

/** 学校官网公开的运营口径（后勤与基建管理处、学校新闻网） */
export const BUS_PUBLIC_INFO = [
  {
    title: "开通试运行（学校新闻网，2025-10-11）",
    text: "2025年10月10日，辽宁科技大学校园摆渡车正式开通试运行。",
  },
  {
    title: "循环通勤与运力（后勤与基建管理处，2026-10-08 回复）",
    text: "校园摆渡车为循环通勤模式：高峰期投入 5 台车辆不间断运转；平峰时段出于行车安全安排司机交接班休息，保证 2 辆车不间断运转；高峰平峰切换节点，会有 3 台车辆返回场站进行电量补给。站牌上已标注高峰、平峰时段；绿茵餐厅站是东区的最后一站。",
  },
  {
    title: "创新楼站与冬季收车（后勤与基建管理处，2026-11-25 回复）",
    text: "创新楼规划站点所在路段有大坡、急弯，通行风险较高，为保障乘车安全，摆渡车暂时不途经停靠，可至绿茵餐厅站乘车；学校计划增设土木结构大厅站点，距创新楼较近。冬季夜间投入 2 台摆渡车，受电车电量约束，正常收车时间在 21:30-21:40。",
  },
];

/** 公开来源链接；两个列表页会随新信件更新，不直达具体信件 */
export const BUS_SOURCES = [
  {
    title: "辽宁科技大学新闻网：辽科大校园摆渡车开通试运行",
    url: "https://www.ustl.edu.cn/news/info/1003/11450.htm",
  },
  {
    title: "辽宁科技大学官网：公开信件列表（2026-10-08 回复，主题「关于摆渡车通勤模式的事宜」）",
    url: "https://www.ustl.edu.cn/newxx/list.jsp?totalpage=64&PAGENUM=5&wbtreeid=1147",
  },
  {
    title: "辽宁科技大学官网：公开信件列表（2026-11-25 回复，主题「关于校园摆渡车不停靠创新楼的事宜」）",
    url: "https://www.ustl.edu.cn/newxx/list.jsp?totalpage=57&PAGENUM=1&urltype=tree.TreeTempUrl&wbtreeid=1147",
  },
];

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

  const onCopySource = (url: string) => {
    Taro.setClipboardData({ data: url })
      .then(() => Toast.info("链接已复制，请在浏览器打开"))
      .catch(() => Toast.info("复制失败，请重试"));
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
          <View className={styles.noticeText}>{BUS_SCHEDULE_NOTICE}</View>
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

      <Layout title="学校公开信息" topSpace>
        <View className={styles.infoIntro}>
          以下为学校新闻网报道和后勤与基建管理处公开回复摘要。
        </View>
        {BUS_PUBLIC_INFO.map(item => (
          <View key={item.title} className={styles.infoItem}>
            <View className={styles.infoLabel}>{item.title}</View>
            <View className={styles.infoText}>{item.text}</View>
          </View>
        ))}
      </Layout>

      <Layout title="来源链接" topSpace>
        <View className={styles.sourceHint}>
          点击条目复制链接，可在浏览器查看学校官网原文。两个信件列表页会随新信件更新，不直达具体信件，需按回复日期和主题翻页查找。
        </View>
        {BUS_SOURCES.map(source => (
          <View
            key={source.url}
            className={styles.sourceItem}
            role="button"
            onClick={() => onCopySource(source.url)}
          >
            <View className={styles.sourceTitle}>{source.title}</View>
            <View className={styles.sourceUrl}>{source.url}</View>
            <View className={styles.copyHint}>复制链接</View>
          </View>
        ))}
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
