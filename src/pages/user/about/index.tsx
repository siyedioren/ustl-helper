import { withTheme } from "@/components/theme";
import "./index.scss";

import { Text, View } from "@tarojs/components";
import Taro from "@tarojs/taro";

import { Icon } from "@/components/icon";
import { Toast } from "@/utils/toast";

const REPO_URL = "https://github.com/siyedioren/ustl-helper";

const handleCopy = (data: string, label: string) => {
  Taro.setClipboardData({
    data,
    success: () => Toast.info(`${label}已复制`),
    fail: () => Toast.info("复制失败，请重试"),
  });
};

function AboutIndex() {
  return (
    <View className="about-page">
      <View className="about-header">
        <Text className="about-app-name">了科小站</Text>
        <Text className="about-version">v1.0</Text>
      </View>

      <View className="about-card">
        <View
          className="about-row"
          onClick={() => handleCopy(REPO_URL, "项目地址")}
        >
          <View className="about-row-left">
            <Icon type="link" size={18} color="rgb(var(--arcoblue-6))" />
            <Text className="about-row-label">项目地址</Text>
          </View>
          <View className="about-row-right">
            <Text className="about-row-value">{REPO_URL}</Text>
            <Text style={{ flexShrink: 0, color: "var(--station-link)" }}>复制</Text>
          </View>
        </View>

        <View
          className="about-row"
          onClick={() => handleCopy("1048039233", "QQ群号")}
        >
          <View className="about-row-left">
            <Icon type="feedback" size={18} color="rgb(var(--green-6))" />
            <Text className="about-row-label">反馈 QQ 群</Text>
          </View>
          <View className="about-row-right">
            <Text className="about-row-value">1048039233</Text>
            <Text style={{ flexShrink: 0, color: "var(--station-link)" }}>复制</Text>
          </View>
        </View>
      </View>

      <View className="about-footer">
        <Text className="about-footer-text">由辽宁科技大学学生维护</Text>
      </View>
    </View>
  );
}

AboutIndex.onShareAppMessage = () => ({ title: "关于我们 - 了科小站" });
AboutIndex.onShareTimeline = () => void 0;

export default withTheme(AboutIndex);
