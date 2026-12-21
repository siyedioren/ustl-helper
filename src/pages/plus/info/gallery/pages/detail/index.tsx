import { withTheme } from "@/components/theme";
import "./index.scss";

import { PhotoImage } from "../../photos";
import { Button, Text, View } from "@tarojs/components";
import Taro from "@tarojs/taro";

interface Photo {
  _id?: string;
  image: string;
  caption?: string;
  author?: string;
  createTime?: any;
}

function GalleryDetail() {
  const { data } = Taro.useRouter().params;
  let photo: Photo | null = null;
  try {
    if (data) photo = JSON.parse(data.startsWith("{") ? data : decodeURIComponent(data));
  } catch (e) {
    photo = null;
  }

  if (!photo || typeof photo.image !== "string" || !photo.image.trim()
    || (photo.caption != null && typeof photo.caption !== "string")
    || (photo.author != null && typeof photo.author !== "string")) {
    return (
      <View className="detail-page">
        <Text className="detail-empty">照片信息不存在</Text>
        <Button className="station-retry" onClick={() => Taro.redirectTo({ url: "/pages/plus/info/gallery/index" })}>返回相册</Button>
      </View>
    );
  }

  const dateStr = photo.createTime
    ? new Date(photo.createTime).toLocaleDateString("zh-CN")
    : "";

  return (
    <View className="detail-page">
      <PhotoImage className="detail-image" src={photo.image} full />
      <View className="detail-info">
        {photo.caption && <Text className="detail-caption">{photo.caption}</Text>}
        <View className="detail-meta">
          {photo.author && <Text className="detail-author">投稿：{photo.author}</Text>}
          {dateStr && <Text className="detail-date">{dateStr}</Text>}
        </View>
      </View>
    </View>
  );
}

export default withTheme(GalleryDetail);
