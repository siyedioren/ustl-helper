import { withTheme } from "@/components/theme";
import { backend } from "@/utils/backend";
import "./index.scss";
import { Image, Picker, Swiper, SwiperItem, Text, View } from "@tarojs/components";
import { useDidShow, useLoad } from "@tarojs/taro";
import { useState } from "react";
import { Icon } from "@/components/icon";
import { Weather } from "@/components/weather";
import { PATH } from "@/config/page";
import { Nav } from "@/utils/nav";
import { type BannerItem } from "@/utils/cloud";
import { report, useCampus } from "@/hooks/campus";
import { BUS_LINES } from "../../func/campus/guide/constant";
import { currentTerm, termWeek } from "../../func/campus/calendar/dates";

const tools = [
  ["校园导览", "nav", PATH.GUIDE],
  ["电话簿", "phone", "/pages/plus/info/phonebook/index"],
  ["查校历", "calendar", PATH.CALENDAR],
  ["网址导航", "link", "/pages/plus/info/websites/index"],
  ["周边生活", "location", "/pages/plus/info/life/index"],
  ["我的收藏", "heart", "/pages/user/favorites/index"],
  ["算绩点", "calc", "/pages/plus/tools/gpa/index"],
  ["倒计时", "timer", "/pages/plus/tools/countdown/index"],
];
type Notice = { _id: string; title: string; url?: string };
type Home = { code: number; data?: { swiper?: BannerItem[]; post?: Notice; sentence?: {content?: string} } };

function Index() {
  const [today, setToday] = useState(new Date());
  const [photos, setPhotos] = useState<BannerItem[]>([{ image: "/static/campus_map.jpg" }]);
  const [broken, markBroken] = useState<string[]>([]);
  const [quote, setQuote] = useState("");
  const [post, setPost] = useState<Notice>();
  const { terms } = useCampus();
  const term = terms[currentTerm(today, terms)];
  useDidShow(() => setToday(new Date()));
  useLoad(() => {
    backend.callFunction({ name: "userStats", data: { action: "track" } }).catch(() => {});
    backend.callFunction({ name: "homeAggregate", data: { skipWeather: true } }).then(({ result }) => {
      const home = result as Home;
      if (home?.code !== 0) return;
      if (home.data?.swiper?.length) setPhotos(home.data.swiper);
      if (home.data?.sentence?.content) setQuote(home.data.sentence.content);
      if (home.data?.post?.title) setPost(home.data.post);
    }).catch(() => {});
  });

  return (
    <View className="station">
      <View className="station-date">
        <Text>{today.getMonth()+1}月{today.getDate()}日　星期{"日一二三四五六"[today.getDay()]}</Text>
        <Text onClick={() => Nav.to(PATH.CALENDAR)}>{term ? "第 " + termWeek(today, term) + " 周" : "查看校历"}　›</Text>
      </View>
      <View className="station-hero" onClick={() => Nav.to("/pages/plus/info/gallery/index")}>
        <Swiper className="station-slides" circular autoplay={photos.length > 1} interval={6500}>
          {photos.map((item, i) => (
            <SwiperItem key={i}>
              <Image className="station-photo" src={broken.includes(item.image) ? "/static/campus_map.jpg" : item.image}
                onError={() => markBroken(old => old.includes(item.image) ? old : [...old, item.image])} mode="aspectFill" lazyLoad={i > 0} />
              {item.author && <Text className="station-credit">摄影 · {item.author}</Text>}
            </SwiperItem>
          ))}
        </Swiper>
        <View className="station-caption">
          <View>辽宁科技大学</View>
          <View className="station-title">了科小站</View>
        </View>
      </View>
      <View className="station-find" onClick={() => Nav.tab(PATH.MAP)}>
        <Icon type="search" size={18} />
        <Text>找教室、食堂、宿舍…</Text><Text className="station-go">校园地图　›</Text>
      </View>
      <View className="station-intro" onClick={() => Nav.to(PATH.FRESHMAN)}>
        <View><View className="station-bold">第一次来辽科大？</View>来校路线、报到缴费与军训须知</View>
        <Text>新生指南　›</Text>
      </View>
      <View className="station-grid">
        {tools.map(([label, icon, url]) => (
          <View key={url} className="station-tool" onClick={() => Nav.to(url)}>
            <View className="station-icon"><Icon type={icon} size={23} /></View>
            <Text>{label}</Text>
          </View>
        ))}
        <View className="station-shortcuts">
          <View className="station-shortcut station-library" role="button" onClick={() => Nav.to(PATH.GUIDE_LIBRARY)}>
            图书馆找书 ›
          </View>
          <Picker
            className="station-bus"
            range={BUS_LINES}
            onChange={e => Nav.to(PATH.GUIDE_BUS + "?line=" + encodeURIComponent(BUS_LINES[Number(e.detail.value)]))}
          >
            <View className="station-shortcut">校园公交 ▾</View>
          </Picker>
        </View>
      </View>
      <View className="station-news" onClick={() => Nav.to(post?.url?.startsWith("/pages/") ? post.url : post
        ? "/pages/plus/info/announcements/pages/detail/index?data=" + encodeURIComponent(JSON.stringify(post))
        : "/pages/plus/info/announcements/index")}>
        <Text>公告</Text><View>{post?.title || "查看往期公告"}</View>›
      </View>
      <View className="station-weather"><View className="station-bold">鞍山天气</View><Weather /></View>
      {quote && <View className="station-quote">{quote}</View>}
      <View className="station-foot" onClick={() => report("other","首页","校园信息")}>发现信息有误？提交纠错　›</View>
    </View>
  );
}
Index.onShareAppMessage = () => ({ title: "了科小站 · 辽科大校园助手", path: PATH.HOME });
Index.onShareTimeline = () => void 0;

export default withTheme(Index);
