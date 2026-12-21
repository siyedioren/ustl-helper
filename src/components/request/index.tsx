import { Button, Text, View } from "@tarojs/components";
import type { ReactNode } from "react";
import { useRequest } from "@/hooks/request";
import { backend } from "@/utils/backend";

export function Retry({ message, retry }: { message: string; retry: () => void }) {
  return <View className="station-status">
    <Text>{message}</Text>
    <Button className="station-retry" onClick={retry}>重试</Button>
  </View>;
}

export function AdminGate({ children, showId = false }: { children: ReactNode; showId?: boolean }) {
  const auth = useRequest(async () => {
    const { result } = await backend.callFunction({ name: "checkAdmin" });
    if (typeof result?.isAdmin !== "boolean" || (result.code != null && result.code !== 0)) {
      throw new Error("权限校验失败");
    }
    return result;
  });
  if (auth.status === "loading") return <View className="station-status">正在确认管理权限…</View>;
  if (auth.status === "failed") return <Retry message="权限校验失败" retry={auth.retry} />;
  if (!auth.data.isAdmin) {
    return <View className="station-status">
      <View>暂无权限访问该页面</View>
      {showId && auth.data.openid && <Text selectable>如需申请权限，请将 openid 提供给开发者。你的 openid 为 {auth.data.openid}</Text>}
    </View>;
  }
  return <>{children}</>;
}
