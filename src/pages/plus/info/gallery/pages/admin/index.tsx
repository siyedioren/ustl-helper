import { withTheme } from "@/components/theme";
import { backend } from "@/utils/backend";
import "./index.scss";

import { Button, Text, View } from "@tarojs/components";
import { AdminGate } from "@/components/request";
import { PhotoFooter, PhotoImage, usePhotos } from "../../photos";
import { useState } from "react";

import { Toast } from "@/utils/toast";

function GalleryAdmin() {
  const [version, setVersion] = useState(0);
  return <AdminGate><Review key={version} refresh={() => setVersion(v => v + 1)} /></AdminGate>;
}

function Review({ refresh }: { refresh: () => void }) {
  const pending = usePhotos("listPending");
  const approved = usePhotos("listApproved");

  const callAction = (action: string, data: object) => {
    backend
      .callFunction({ name: "photoManage", data: { action, ...data } })
      .then((res: any) => {
        if (res.result && res.result.code === 0) {
          Toast.info(res.result.message || "操作成功");
          refresh();
        } else {
          Toast.info(res.result?.message || "操作失败");
        }
      })
      .catch(() => Toast.info("操作失败"));
  };

  return (
    <View className="admin-page">
      <View className="admin-section">
        <View className="admin-title">待审核（已加载 {pending.photos.length}）</View>
        {pending.photos.map((photo) => (
          <View key={photo._id} className="admin-card">
            <PhotoImage className="admin-image" src={photo.image} />
            <View className="admin-info">
              <Text className="admin-caption">{photo.caption}</Text>
              <Text className="admin-author">投稿：{photo.author}</Text>
            </View>
            <View className="admin-actions">
              <Button size="mini" type="primary" onClick={() => callAction("approve", { id: photo._id })}>
                通过
              </Button>
              <Button size="mini" onClick={() => callAction("reject", { id: photo._id })}>
                拒绝
              </Button>
            </View>
          </View>
        ))}
        <PhotoFooter page={pending} empty="暂无待审核投稿" />
      </View>

      <View className="admin-section">
        <View className="admin-title">已通过（已加载 {approved.photos.length}）</View>
        {approved.photos.map((photo) => (
          <View key={photo._id} className="admin-card">
            <PhotoImage className="admin-image" src={photo.image} />
            <View className="admin-info">
              <Text className="admin-caption">{photo.caption}</Text>
              <Text className="admin-author">投稿：{photo.author}</Text>
            </View>
            <View className="admin-actions">
              <Button
                size="mini"
                type={photo.featured ? "primary" : "default"}
                onClick={() => callAction("setFeatured", { id: photo._id, featured: !photo.featured })}
              >
                {photo.featured ? "取消轮播" : "设为轮播"}
              </Button>
              <Button size="mini" type="warn" onClick={() => callAction("delete", { id: photo._id })}>
                删除
              </Button>
            </View>
          </View>
        ))}
        <PhotoFooter page={approved} empty="暂无已通过照片" />
      </View>
    </View>
  );
}

export default withTheme(GalleryAdmin);
