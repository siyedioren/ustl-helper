import "./index.scss";

import { Input, Text, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import { useMemo, useState } from "react";

import { report, useCampus } from "@/hooks/campus";

export default function PhonebookIndex() {
  const [active, setActive] = useState(0);
  const [keyword, setKeyword] = useState("");

  const { phones, byKey } = useCampus();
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
          item.category.toLowerCase().includes(kw) ||
          (item.desc && item.desc.toLowerCase().includes(kw))
      );
    }
    return list;
  }, [active, keyword, phones, categories]);

  const handleCall = (phone: string) => {
    Taro.makePhoneCall({ phoneNumber: phone });
  };

  return (
    <View className="phonebook-page">
      {/* 搜索框 */}
      <View className="search-bar">
        <Input
          className="search-input"
          type="text"
          placeholder="搜索部门名称..."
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
              <Text className="phone-icon">📞</Text>
              <Text className="phone-num-text">{item.phone}</Text>
            </View>
            {byKey.get("phone:" + item.name)?.source && <View className="campus-source">来源 · {byKey.get("phone:" + item.name)?.source}</View>}
              <Text className="campus-report" onClick={() => report("phone", item.name, item.name)}>电话纠错</Text>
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
