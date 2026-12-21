import { withTheme } from "@/components/theme";
import "./index.scss";
import { Toast } from "@/utils/toast";
import { Retry } from "@/components/request";

import { Input, Text, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import { useMemo, useState } from "react";

import { report, useCampus } from "@/hooks/campus";

function PhonebookIndex() {
  const [active, setActive] = useState(0);
  const [keyword, setKeyword] = useState("");

  const { phones, byKey, offline, refresh } = useCampus();
  const categories = useMemo(() => ["全部", ...Array.from(new Set(phones.map(p => p.category)))], [phones]);

  const filtered = useMemo(() => {
    let list = phones;
    if (active !== 0) {
      list = list.filter((item) => item.category === categories[active]);
    }
    if (keyword.trim()) {
      const kw = keyword.trim().toLowerCase();
      list = list.filter(
        (item) =>
          item.name.toLowerCase().includes(kw) ||
          item.phone.includes(kw) ||
          item.category.toLowerCase().includes(kw) ||
          (item.desc && item.desc.toLowerCase().includes(kw))
      );
    }
    return list;
  }, [active, keyword, phones, categories]);

  const handleCall = (phone: string) => {
    Taro.makePhoneCall({ phoneNumber: phone }).catch(error => {
      if (!/cancel/i.test(error?.errMsg || "")) Toast.info("无法拨号，可复制号码后拨打");
    });
  };

  return (
    <View className="phonebook-page">
      {offline && <Retry message="同步失败，正在显示已有资料" retry={refresh} />}
      {/* 搜索框 */}
      <View className="search-bar">
        <Input
          className="search-input"
          type="text"
          placeholderClass="station-placeholder" placeholder="搜索部门、分类或号码"
          value={keyword}
          onInput={(e) => setKeyword(e.detail.value)}
        />
      </View>

      {/* 分类筛选 */}
      <View className="filter-bar">
        {categories.map((cat, idx) => (
          <View
            key={idx}
            className={`filter-btn ${idx === active ? "filter-btn-active" : ""}`}
            onClick={() => setActive(idx)}
          >
            <Text>{cat}</Text>
          </View>
        ))}
      </View>

      {/* 电话列表 */}
      <View className="phone-list">
        {filtered.map((item, idx) => (
          <View key={idx} className="phone-card">
            <View className="phone-main">
              <View className="phone-info">
                <Text className="phone-name">{item.name}</Text>
                {item.desc && <Text className="phone-desc">{item.desc}</Text>}
              </View>
              <View className="phone-tag">{item.category}</View>
            </View>
            <View
              className="phone-number"
              onClick={() => handleCall(item.phone)}
            >
              <Text className="phone-icon">拨打</Text>
              <Text className="phone-num-text">{item.phone}</Text>
            </View>
            {byKey.get("phone:" + item.name)?.source && <View className="campus-source">来源 · {byKey.get("phone:" + item.name)?.source}</View>}
            <View className="phone-actions">
              <Text className="campus-report" onClick={() => Taro.setClipboardData({ data: item.phone })
                .catch(() => Toast.info("复制失败，请重试"))}>复制号码</Text>
              <Text className="campus-report" onClick={() => report("phone", item.name, item.name)}>电话纠错</Text>
            </View>
          </View>
        ))}

        {filtered.length === 0 && (
          <View className="phone-empty">
            <Text>未找到匹配的部门或电话</Text>
          </View>
        )}
      </View>
    </View>
  );
}

export default withTheme(PhonebookIndex);
