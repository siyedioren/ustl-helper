import { Button, Image, View } from "@tarojs/components";
import { useEffect, useRef, useState } from "react";
import { fetchList } from "@/hooks/request";
import { Retry } from "@/components/request";

export interface Photo {
  _id: string;
  image: string;
  caption?: string;
  author?: string;
  featured?: boolean;
}

const limit = 12;

export function usePhotos(action: "listPending" | "listApproved") {
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [status, setStatus] = useState<"loading" | "failed" | "more" | "end">("loading");
  const busy = useRef(false);
  const mounted = useRef(true);
  const next = async () => {
    if (busy.current || status === "end") return;
    busy.current = true;
    setStatus("loading");
    try {
      const batch = await fetchList<Photo>("photoManage", { action, skip: photos.length, limit });
      if (!mounted.current) return;
      setPhotos(previous => previous.concat(batch));
      setStatus(batch.length === limit ? "more" : "end");
    } catch {
      if (mounted.current) setStatus("failed");
    } finally {
      busy.current = false;
    }
  };
  useEffect(() => {
    mounted.current = true;
    void next();
    return () => { mounted.current = false; };
  }, []);
  return { photos, status, next };
}

export function PhotoFooter({ page, empty }: { page: ReturnType<typeof usePhotos>; empty: string }) {
  if (page.status === "loading") return <View className="station-status">加载中…</View>;
  if (page.status === "failed") return <Retry message="照片加载失败" retry={page.next} />;
  if (page.status === "more") return <Button className="station-retry" onClick={page.next}>加载更多</Button>;
  return page.photos.length ? null : <View className="station-status">{empty}</View>;
}

export function PhotoImage({ src, className, full = false }: {
  src: string; className: string; full?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  if (failed) {
    return <Button className="station-retry" onClick={e => {
      e.stopPropagation();
      setFailed(false);
    }}>图片加载失败，点击重试</Button>;
  }
  return <Image className={className} src={src} mode={full ? "widthFix" : "aspectFill"}
    lazyLoad={!full} onError={() => setFailed(true)} />;
}
