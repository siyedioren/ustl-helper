import { backend } from "@/utils/backend";
import Taro, { useDidShow } from "@tarojs/taro";
import { useMemo, useState } from "react";
import { mergeCampus, type Kind, type Patch } from "@/config/campus";

export async function campusCall<T>(action: string, data: object = {}): Promise<T> {
  const { result } = await backend.callFunction({ name: "campus", data: { ...data, action } });
  const reply = result as { code: number; message?: string; data: T };
  if (reply.code !== 0) throw new Error(reply.message || "服务暂不可用");
  return reply.data;
}

let records: Patch[] = [];
let lastRead = 0;
let pending: Promise<Patch[]> | undefined;
export function invalidateCampus() {
  lastRead = 0;
  pending = undefined;
}

export function useCampus() {
  const [rows, setRows] = useState(records);
  const [offline, setOffline] = useState(false);
  const refresh = async () => {
    try {
      if (Date.now() - lastRead > 60000) {
        if (!pending) pending = campusCall<Patch[]>("list").finally(() => { pending = undefined; });
        records = await pending;
        lastRead = Date.now();
      }
      setRows(records);
      setOffline(false);
    } catch { setOffline(true); }
  };
  useDidShow(() => { void refresh(); });
  return { ...useMemo(() => mergeCampus(rows), [rows]), offline, refresh };
}

export function report(kind: Kind | "other", key: string, title: string) {
  Taro.navigateTo({ url: "/pages/plus/correction/index?kind=" + kind + "&key=" +
    encodeURIComponent(key) + "&title=" + encodeURIComponent(title) });
}
