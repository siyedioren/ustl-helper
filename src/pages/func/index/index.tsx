import { withTheme } from "@/components/theme";
import "./index.scss";

import { View } from "@tarojs/components";
import React from "react";

import { Icon } from "@/components/icon";
import { Layout } from "@/components/layout";
import { PATH } from "@/config/page";
import { Nav } from "@/utils/nav";

import styles from "./index.module.scss";

function Func() {
  const onNav = (url: string) => Nav.to(url);

  return (
    <React.Fragment>
      {/* 校园服务 */}
      <Layout title="校园服务" color="rgb(var(--arcoblue-5))" inheritColor topSpace>
        <View className={styles.funcRow}>
          <View className={styles.iconBox} onClick={() => Nav.tab(PATH.MAP)}>
            <View className="station-icon"><Icon type="map" size={23} /></View>
            <View className={styles.text}>校园地图</View>
          </View>
          <View className={styles.iconBox} onClick={() => onNav(PATH.GUIDE)}>
            <View className="station-icon"><Icon type="nav" size={23} /></View>
            <View className={styles.text}>校园导览</View>
          </View>
          <View className={styles.iconBox} onClick={() => onNav(PATH.CALENDAR)}>
            <View className="station-icon"><Icon type="calendar" size={23} /></View>
            <View className={styles.text}>校历</View>
          </View>
          <View className={styles.iconBox} onClick={() => onNav(PATH.FRESHMAN)}>
            <View className="station-icon"><Icon type="star" size={23} /></View>
            <View className={styles.text}>新生必看</View>
          </View>
        </View>
      </Layout>

      {/* 生活服务 */}
      <Layout title="生活服务" topSpace>
        <View className={styles.funcRow}>
          <View className={styles.iconBox} onClick={() => onNav("/pages/plus/info/websites/index")}>
            <View className="station-icon"><Icon type="link" size={23} /></View>
            <View className={styles.text}>网址导航</View>
          </View>
          <View className={styles.iconBox} onClick={() => Nav.to("/pages/plus/info/phonebook/index")}>
            <View className="station-icon"><Icon type="phone" size={23} /></View>
            <View className={styles.text}>电话簿</View>
          </View>
          <View className={styles.iconBox} onClick={() => Nav.to("/pages/plus/info/life/index")}>
            <View className="station-icon"><Icon type="location" size={23} /></View>
            <View className={styles.text}>周边生活</View>
          </View>
          <View className={styles.iconBox} onClick={() => Nav.to("/pages/user/favorites/index")}>
            <View className="station-icon"><Icon type="heart" size={23} /></View>
            <View className={styles.text}>我的收藏</View>
          </View>
        </View>
      </Layout>

      {/* 资讯与工具 */}
      <Layout title="资讯与工具" topSpace>
        <View className={styles.funcRow}>
          <View className={styles.iconBox} onClick={() => Nav.to("/pages/plus/info/gallery/index")}>
            <View className="station-icon"><Icon type="camera" size={23} /></View>
            <View className={styles.text}>校园风光</View>
          </View>
          <View className={styles.iconBox} onClick={() => Nav.to("/pages/plus/info/announcements/index")}>
            <View className="station-icon"><Icon type="notice" size={23} /></View>
            <View className={styles.text}>往期公告</View>
          </View>
          <View className={styles.iconBox} onClick={() => Nav.to("/pages/plus/tools/gpa/index")}>
            <View className="station-icon"><Icon type="calc" size={23} /></View>
            <View className={styles.text}>GPA计算器</View>
          </View>
          <View className={styles.iconBox} onClick={() => Nav.to("/pages/plus/tools/countdown/index")}>
            <View className="station-icon"><Icon type="timer" size={23} /></View>
            <View className={styles.text}>倒计时</View>
          </View>
        </View>
      </Layout>
    </React.Fragment>
  );
}

Func.onShareAppMessage = () => ({ title: "了科小站", path: PATH.FUNC });
Func.onShareTimeline = () => void 0;

export default withTheme(Func);
