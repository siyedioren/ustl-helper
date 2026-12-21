import { withTheme } from "@/components/theme";
import { backend } from "@/utils/backend";
import { Text, View } from "@tarojs/components";
import { useRequest, fetchList } from "@/hooks/request";
import { AdminGate, Retry } from "@/components/request";

import styles from "./index.module.scss";

interface StatsData {
  totalUsers: number;
  dau: number;
  wau: number;
  mau: number;
  date: string;
}

interface PageStat {
  page: string;
  pv: number;
  uv: number;
}

function StatsPage() {
  return <AdminGate><Statistics /></AdminGate>;
}

function Statistics() {
  const overview = useRequest<StatsData>(async () => {
    const { result } = await backend.callFunction({ name: "userStats", data: { action: "stats" } });
    if (result?.code !== 0 || !result.data) throw new Error("统计加载失败");
    return result.data;
  });
  const pages = useRequest(() => fetchList<PageStat>("userStats", { action: "pageStats" }));
  const stats = overview.data;
  const pageStats = pages.data?.slice(0, 5) ?? [];

  return (
    <View className={styles.statsPage}>
      <View className={styles.card}>
        <View className={styles.cardTitle}>用户概览</View>
        {overview.status === "failed" ? <Retry message="概览加载失败" retry={overview.retry} /> : stats ? (
          <View className={styles.grid}>
            <View className={styles.gridItem}>
              <Text className={styles.gridValue}>{stats.totalUsers}</Text>
              <Text className={styles.gridLabel}>总用户</Text>
            </View>
            <View className={styles.gridItem}>
              <Text className={styles.gridValue}>{stats.dau}</Text>
              <Text className={styles.gridLabel}>今日日活</Text>
            </View>
            <View className={styles.gridItem}>
              <Text className={styles.gridValue}>{stats.wau}</Text>
              <Text className={styles.gridLabel}>近7天活跃</Text>
            </View>
            <View className={styles.gridItem}>
              <Text className={styles.gridValue}>{stats.mau}</Text>
              <Text className={styles.gridLabel}>近30天活跃</Text>
            </View>
          </View>
        ) : (
          <View className={styles.loading}>加载中…</View>
        )}
      </View>

      <View className={styles.card}>
        <View className={styles.cardTitle}>今日页面 TOP5</View>
        {pages.status === "loading" ? <View>加载中…</View>
          : pages.status === "failed" ? <Retry message="访问排行加载失败" retry={pages.retry} />
          : pageStats.length === 0 ? (
          <View className={styles.loading}>暂无数据</View>
        ) : (
          pageStats.map((item) => (
            <View key={item.page} className={styles.pageItem}>
              <Text className={styles.pageName}>{item.page}</Text>
              <Text className={styles.pageNums}>PV {item.pv} · UV {item.uv}</Text>
            </View>
          ))
        )}
      </View>
    </View>
  );
}

export default withTheme(StatsPage);
