import { withTheme } from "@/components/theme";
import { report, useCampus } from "@/hooks/campus";
import "./index.scss";

import { Button, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import React from "react";

import { Layout } from "@/components/layout";

import { BUILDINGS, categoryColor, categoryLabel } from "../../constant";

import styles from "./index.module.scss";

function GuideDetail() {
  const { id } = Taro.useRouter().params;
  const { buildings } = useCampus();
  const mapBuilding = buildings.find(b => String(b.id) === id);
  const info = BUILDINGS.find(b => String(b.id) === id);
  const building = info && mapBuilding && { ...info, name: mapBuilding.name };

  if (!building) {
    return (
      <Layout title="建筑详情" topSpace>
        <View className={styles.empty}>{info ? "暂无该建筑的导航坐标" : "未找到该建筑"}</View>
      </Layout>
    );
  }

  const onNavigate = () => {
    // 导览坐标是为了贴合卫星图校准过的，跳转到真实地图应使用地图页的 GPS 坐标
    if (!mapBuilding) return;
    Taro.openLocation({
      latitude: mapBuilding.latitude,
      longitude: mapBuilding.longitude,
      name: building.name,
      address: building.description,
    }).catch(async () => {
      const answer = await Taro.showModal({ title: "无法打开地图", content: building.name, confirmText: "复制名称" });
      if (answer.confirm) await Taro.setClipboardData({ data: building.name });
    }).catch(() => Taro.showToast({ title: "操作失败，请重试", icon: "none" }));
  };

  return (
    <React.Fragment>
      <Layout title="基本信息" topSpace>
        <View className={styles.infoRow}>
          <View className={styles.infoLabel}>名称</View>
          <View className={styles.infoValue}>{building.name}</View>
        </View>
        <View className={styles.infoRow}>
          <View className={styles.infoLabel}>分类</View>
          <View
            className={styles.tag}
            style={{ backgroundColor: categoryColor[building.category] }}
          >
            {categoryLabel[building.category]}
          </View>
        </View>
        <View className={styles.infoRow}>
          <View className={styles.infoLabel}>简介</View>
          <View className={styles.infoValue}>{building.description}</View>
        </View>
      </Layout>

      <Layout title="位置导航" topSpace>
        <View className="campus-report" onClick={() => report("map", String(building.id), building.name)}>位置纠错</View>
        <Button className={styles.navBtn} type="primary" onClick={onNavigate}>
          在地图中打开
        </Button>
      </Layout>

    </React.Fragment>
  );
}

GuideDetail.onShareAppMessage = () => ({
  title: "了科校园导览",
  path: `/pages/func/campus/guide/pages/detail/index?id=${Taro.getCurrentInstance().router?.params.id}`,
});

export default withTheme(GuideDetail);
