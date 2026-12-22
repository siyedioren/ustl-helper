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

/** 楼层与分区整理来源说明 */
export const LIBRARY_SOURCE_NOTICE =
  "楼层分区整理自辽宁科技大学图书馆官网「馆藏分布」（2026-12-22 核实），仅供参考；以图书馆现场与官网为准。";

/** 分类号口径提示 */
export const LIBRARY_CLASS_NOTICE =
  "分类号以馆藏检索结果为准，优先看具体复本馆藏地。";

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
      <Layout title="图书馆找书" topSpace>
        <View className={styles.notice}>{LIBRARY_SOURCE_NOTICE}</View>
        <View className={styles.note}>{LIBRARY_CLASS_NOTICE}</View>
        <View className={styles.note}>
          仅整理公开楼层分区并提供图书馆官网链接，不代表图书馆官方。
        </View>
      </Layout>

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
        <View className={styles.footnote}>
          注：1F 东侧「复印装订室」为补充信息，官网「馆藏分布」表未列。
        </View>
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
            输入索书号或前缀（如 I247.5、TP311、U44），或点选下方分类查看楼层、方向与区名。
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
            未匹配到「{checked}」对应的楼层分区，请核对索书号前缀；{LIBRARY_CLASS_NOTICE}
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
        <View className={styles.note}>{LIBRARY_CLASS_NOTICE}</View>
      </Layout>

      <Layout title="图书馆查询与导视" topSpace>
        <View className={styles.linkHint}>
          小程序内不直接跳转外部网页，点击按钮复制链接后在浏览器打开。
        </View>
        <Button className={styles.linkBtn} type="primary" onClick={() => onCopyLink(LIBRARY_SEARCH_URL)}>
          去图书馆查这本书
        </Button>
        <Button className={styles.linkBtn} onClick={() => onCopyLink(LIBRARY_FLOOR_URL)}>
          看官方楼层导视图
        </Button>
        <View className={styles.linkUrl}>{LIBRARY_SEARCH_URL}</View>
        <View className={styles.linkUrl}>{LIBRARY_FLOOR_URL}</View>
      </Layout>
    </React.Fragment>
  );
}

LibraryPage.onShareAppMessage = () => ({
  title: "了科小站 - 图书馆找书",
  path: "/pages/func/campus/guide/pages/library/index",
});

export default withTheme(LibraryPage);
