import { withTheme } from "@/components/theme";
import { Layout } from "@/components/layout";
import { Toast } from "@/utils/toast";

import { Button, Input, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import React, { useState } from "react";

import { cs } from "laser-utils";
import {
  LIBRARY_CLASSIFICATION_OPTIONS,
  LIBRARY_FLOORS,
  LIBRARY_FLOOR_URL,
  LIBRARY_SEARCH_URL,
  lookupLibraryClassification,
} from "./constant";
import styles from "./index.module.scss";

function LibraryPage() {
  const [query, setQuery] = useState("");
  const [checked, setChecked] = useState("");

  const runSearch = (value: string) => {
    setChecked(value.trim());
  };

  const onInput = (e: any) => {
    const value = e.detail.value;
    setQuery(value);
    runSearch(value);
  };

  const onSelect = (code: string) => {
    setQuery(code);
    runSearch(code);
  };

  const onCopyLink = (url: string) => {
    Taro.setClipboardData({ data: url })
      .then(() => Toast.info("链接已复制，请在浏览器打开"))
      .catch(() => Toast.info("复制失败，请重试"));
  };

  const matched = checked ? lookupLibraryClassification(checked) : null;

  return (
    <React.Fragment>
      <Layout title="楼层分布" topSpace>
        {LIBRARY_FLOORS.map(item => (
          <View key={item.floor} className={styles.floorRow}>
            <View className={styles.floorLabel}>{item.floor}</View>
            <View className={styles.floorSides}>
              <View className={styles.sideCol}>
                <View className={styles.sideTitle}>东</View>
                {item.east.map(room => (
                  <View key={room} className={styles.room}>{room}</View>
                ))}
              </View>
              <View className={styles.sideCol}>
                <View className={styles.sideTitle}>西</View>
                {item.west.map(room => (
                  <View key={room} className={styles.room}>{room}</View>
                ))}
              </View>
            </View>
          </View>
        ))}
      </Layout>

      <Layout title="分类速查" topSpace>
        <View className={styles.searchRow}>
          <Input
            className={styles.searchInput}
            type="text"
            placeholderClass="station-placeholder"
            placeholder="输入索书号或前缀，如 I247.5、TP311、U44"
            value={query}
            onInput={onInput}
          />
          <Button className={styles.searchBtn} type="primary" onClick={() => onSelect(query)}>
            查询
          </Button>
        </View>
        {!checked ? (
          <View className={styles.hint}>
            输入索书号，或点选下方分类查看楼层、方向与区名。
          </View>
        ) : matched ? (
          <View className={styles.result}>
            <View className={styles.resultCode}>{matched.code}</View>
            <View className={styles.resultText}>
              {matched.floor} {matched.side} · {matched.area}
            </View>
          </View>
        ) : (
          <View className={cs(styles.result, styles.resultUnknown)}>
            未匹配到「{checked}」对应的楼层分区，请核对索书号前缀。
          </View>
        )}
        <View className={styles.options}>
          {LIBRARY_CLASSIFICATION_OPTIONS.map(code => (
            <View
              key={code}
              role="button"
              className={cs(styles.option, query.replace(/\s+/g, "").toUpperCase() === code && styles.optionActive)}
              onClick={() => onSelect(code)}
            >
              {code}
            </View>
          ))}
        </View>
        <View className={styles.note}>找到目标书后，请查看具体复本的馆藏地。</View>
      </Layout>

      <Layout title="图书馆查询与导视" topSpace>
        <Button className={styles.linkBtn} type="primary" onClick={() => onCopyLink(LIBRARY_SEARCH_URL)}>
          复制查书链接
        </Button>
        <Button className={styles.linkBtn} onClick={() => onCopyLink(LIBRARY_FLOOR_URL)}>
          复制楼层导视链接
        </Button>
      </Layout>
    </React.Fragment>
  );
}

LibraryPage.onShareAppMessage = () => ({
  title: "了科小站 - 图书馆找书",
  path: "/pages/func/campus/guide/pages/library/index",
});

export default withTheme(LibraryPage);
