import { withTheme } from "@/components/theme";
import { Button, Text, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import { Nav } from "@/utils/nav";

import { Toast } from "@/utils/toast";

import "./index.scss";

interface AnnouncementDetail {
  title: string;
  source: string;
  date: string;
  summary: string;
  content?: string;
  url: string;
}

const SOURCE_COLORS: Record<string, string> = {
  教务处: "#116957",
  学生处: "#356438",
  后勤: "#954513",
};

export function parseAnnouncement(raw?: string): AnnouncementDetail | null {
  if (!raw) return null;
  try {
    const item = JSON.parse(raw.startsWith("{") ? raw : decodeURIComponent(raw));
    if (typeof item?.title !== "string" || !item.title.trim()) return null;
    if (["source", "date", "summary", "content", "url"].some(key =>
      item[key] != null && typeof item[key] !== "string")) return null;
    return item;
  } catch {
    return null;
  }
}

function AnnouncementDetail() {
  const data = parseAnnouncement(Taro.useRouter().params.data);
  if (!data) {
    return <View className="station-status">
      公告信息无效或已过期
      <Button className="station-retry" onClick={() => Nav.redirect("/pages/plus/info/announcements/index")}>返回公告列表</Button>
    </View>;
  }

  return (
    <View className="detail-page">
      <View className="detail-card">
        <View className="detail-title">{data.title}</View>
        <View className="detail-meta">
          <View
            className="detail-source"
            style={{ background: SOURCE_COLORS[data.source] || "#116957" }}
          >
            <Text>{data.source}</Text>
          </View>
          <Text className="detail-date">{data.date}</Text>
        </View>
        <View className="detail-divider" />
        <View className="detail-content">{data.summary}</View>
      </View>
      {data.content && (
        <View className="detail-card">
          <View className="detail-section-title">公告正文</View>
          <View className="detail-full-content">{data.content}</View>
        </View>
      )}

      {data.url && (
        <View className="detail-card">
          <View className="detail-link-btn" onClick={() => {
            if (data.url.startsWith("http")) {
              Taro.setClipboardData({ data: data.url, success: () => Toast.info("链接已复制"), fail: () => Toast.info("复制失败，请重试") });
            } else {
              Taro.navigateTo({ url: data.url }).catch(() => Toast.info("无法打开该链接"));
            }
          }}>
            {data.url.startsWith("http") ? "复制链接" : "查看详情"}
          </View>
        </View>
      )}

    </View>
  );
}

export default withTheme(AnnouncementDetail);
