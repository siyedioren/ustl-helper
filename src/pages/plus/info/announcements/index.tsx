import { withTheme } from "@/components/theme";
import { backend } from "@/utils/backend";
import { Text, View } from "@tarojs/components";
import { useLoad } from "@tarojs/taro";
import { useState } from "react";

import { Nav } from "@/utils/nav";
import { useRequest, fetchList } from "@/hooks/request";
import { Retry } from "@/components/request";

import "./index.scss";

interface Announcement {
  _id?: string;
  title: string;
  source: string;
  category: string;
  isTop?: boolean;
  date: string;
  summary: string;
  content?: string;
  url: string;
}

const CATEGORIES = ["全部", "通知", "更新", "活动", "维护", "其他"];

const CATEGORY_COLORS: Record<string, string> = {
  通知: "#116957",
  更新: "#356438",
  活动: "#954513",
  维护: "#ab273e",
  其他: "#526a64",
};

function announcements(category: string) {
  return fetchList<Announcement>("newsFetch", { type: "announcement", category, skip: 0, limit: 50 });
}

function AnnouncementsIndex() {
  const [active, setActive] = useState(0);
  const [isAdmin, setIsAdmin] = useState(false);
  const request = useRequest(() => announcements(CATEGORIES[active]));
  const list = request.data ?? [];

  useLoad(() => {
    backend.callFunction({ name: "userStats", data: { action: "pageView", page: "info/announcements" } }).catch(() => {});
    backend.callFunction({ name: "checkAdmin" })
      .then((res: any) => {
        if (res.result && res.result.isAdmin) setIsAdmin(true);
      })
      .catch(() => {});
  });

  const handleSwitchCategory = (idx: number) => {
    setActive(idx);
    void request.run(() => announcements(CATEGORIES[idx]));
  };

  const handleNavDetail = (item: Announcement) => {
    Nav.to(`/pages/plus/info/announcements/pages/detail/index?data=${encodeURIComponent(JSON.stringify(item))}`);
  };

  return (
    <View className="announcements-page">
      <View className="filter-bar">
        <View className="filter-btns">
          {CATEGORIES.map((cat, idx) => (
            <View key={idx} className={`filter-btn ${idx === active ? "filter-btn-active" : ""}`} onClick={() => handleSwitchCategory(idx)}>
              <Text>{cat}</Text>
            </View>
          ))}
        </View>
        {isAdmin && (
          <View className="admin-btn" onClick={() => Nav.to("/pages/plus/info/announcements/pages/admin/index")}>
            <Text>管理</Text>
          </View>
        )}
      </View>
      <View className="announcements-list">
        {list.map((item) => (
          <View key={item._id || item.title + item.date} className={`announcement-card ${item.isTop ? "announcement-card-top" : ""}`} onClick={() => handleNavDetail(item)}>
            <View className="announcement-header">
              <View className="announcement-title-row">
                {item.isTop && <View className="announcement-top-tag">置顶</View>}
                <Text className="announcement-title">{item.title}</Text>
              </View>
              <View className="announcement-source" style={{ background: CATEGORY_COLORS[item.category] || CATEGORY_COLORS["其他"] }}>
                {item.category}
              </View>
            </View>
            <Text className="announcement-date">{item.date}</Text>
            <Text className="announcement-summary">{item.summary}</Text>
          </View>
        ))}
        {request.status === "loading" && (
          <View className="loading-text">
            <Text>加载中...</Text>
          </View>
        )}
        {request.status === "failed" && <Retry message="公告加载失败" retry={request.retry} />}
        {request.status === "ready" && list.length === 0 && (
          <View className="loading-text">
            <Text>暂无公告</Text>
          </View>
        )}
      </View>
    </View>
  );
}

export default withTheme(AnnouncementsIndex);
