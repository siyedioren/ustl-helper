import "./app.scss";
import "./styles/global.scss";

import Taro, { useLaunch, usePageNotFound } from "@tarojs/taro";
import { Theme } from "./components/theme";
import { useEffect, useState } from "react";
import type { FC } from "react";

import { ErrorBoundary } from "./components/error";
import { App as AppAPI } from "./utils/app";
import { PATH } from "./utils/constant";
import { Nav } from "./utils/nav";
import useStore from "./store";

const AppLauncher: FC = ({ children }) => {
  useLaunch(() => {
    AppAPI.update();
    AppAPI.init();

  });

  const theme = useStore((state) => state.app.theme);

  const [system, setSystem] = useState(() => Taro.getSystemInfoSync().theme || "light");
  const current = theme === "auto" ? system : theme;
  useEffect(() => {
    const listener = (event: { theme: "light" | "dark" }) => setSystem(event.theme);
    Taro.onThemeChange(listener);
    return () => { Taro.offThemeChange(listener); };
  }, []);
  useEffect(() => {
    const dark = current === "dark";
    Taro.setTabBarStyle({
      color: dark ? "#b4ccc5" : "#526a64",
      selectedColor: dark ? "#86ecd0" : "#076451",
      backgroundColor: dark ? "#162e2a" : "#ffffff",
      borderStyle: dark ? "black" : "white",
    });
  }, [current]);

  usePageNotFound(() => {
    Nav.launch(PATH.HOME);
  });

  // `children`是将要会渲染的页面
  return <ErrorBoundary><Theme.Provider value={current}>{children}</Theme.Provider></ErrorBoundary>;
};

export default AppLauncher;
