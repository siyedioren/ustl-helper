import { View } from "@tarojs/components";
import Taro, { useDidShow } from "@tarojs/taro";
import { createContext, useContext, useEffect, type FC } from "react";

export const Theme = createContext<"light" | "dark">("light");

// Taro mounts each route below a separate native page root.
export function withTheme(Page: FC, edgeToEdge = false) {
  function StationPage() {
    const dark = useContext(Theme) === "dark";
    const updateBar = () => {
      Taro.setNavigationBarColor({
        frontColor: dark ? "#ffffff" : "#000000",
        backgroundColor: dark ? "#162e2a" : "#ffffff",
      });
    };
    useDidShow(updateBar);
    useEffect(updateBar, [dark]);
    return <View className={`station-page${dark ? " station-dark" : ""}${edgeToEdge ? " station-wide" : ""}`}>
      <Page />
    </View>;
  }
  // Keep the original Taro share callbacks.
  return Object.assign(StationPage, Page);
}
