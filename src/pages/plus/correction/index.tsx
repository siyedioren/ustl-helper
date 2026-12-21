import { withTheme } from "@/components/theme";
import { Textarea, View, Button } from "@tarojs/components";
import Taro from "@tarojs/taro";
import { useState } from "react";
import { campusCall } from "@/hooks/campus";
import "../editor.scss";

function decode(value = "") {
  try { return decodeURIComponent(value); } catch { return value; }
}
function Correction() {
  const params = Taro.useRouter().params;
  const title = decode(params.title) || "校园信息";
  const [note, write] = useState("");
  const [status, set] = useState<"edit" | "sending" | "sent" | "failed">("edit");
  const [error, show] = useState("");
  const submit = async () => {
    if (note.trim().length < 4 || status === "sending") return;
    set("sending");
    try {
      await campusCall("report", { kind: params.kind || "other", key: decode(params.key) || "其他", title, note });
      set("sent");
    } catch (e) {
      set("failed");
      show(e instanceof Error && e.message.length < 40 ? e.message : "暂时无法提交，请重试或复制内容后通过“我的”反馈。");
    }
  };
  return <View className="editor">
    <View className="paper">
      <View className="heading">{title}</View>
      {status === "sent" ? <>
        <View>已收到，谢谢你！管理员核实后再更新。</View>
        <Button onClick={() => Taro.navigateBack()}>返回</Button>
      </> : <>
        <View className="hint">哪里有误？请写明正确信息和可核实的来源。仅管理员可查看，请勿填写学号、密码或私人联系方式。</View>
        <Textarea value={note} maxlength={400} disabled={status === "sending"} onInput={e => write(e.detail.value)} placeholderClass="station-placeholder" placeholder="例如，某办公室搬迁了，门口公告写的是…" />
        <View className="hint">{note.length} / 400　至少填写 4 个字</View>
        <Button disabled={note.trim().length < 4 || status === "sending"} loading={status === "sending"} onClick={submit}>提交纠错</Button>
        {status === "failed" && <View className="hint">{error}
          <Button onClick={() => Taro.setClipboardData({data: title + " · " + note})}>复制反馈内容</Button>
        </View>}
      </>}
    </View>
  </View>;
}

export default withTheme(Correction);
