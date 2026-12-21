import { withTheme } from "@/components/theme";
import { report, useCampus } from "@/hooks/campus";
import type { CommonEventFunction, PickerSelectorProps } from "@tarojs/components";
import { Picker, Text, View } from "@tarojs/components";
import React, { useState } from "react";

import { Dot } from "@/components/dot";
import { Retry } from "@/components/request";
import { Layout } from "@/components/layout";
import { cs } from "laser-utils";

import { WEEK_HEADER } from "./constant";
import type { CalendarData, TermData } from "./constant";

import styles from "./index.module.scss";

const pad2 = (n: number) => String(n).padStart(2, "0");

const fmt = (date: Date, pattern: string): string => {
  return pattern
    .replace("yyyy", String(date.getFullYear()))
    .replace("MM", pad2(date.getMonth() + 1))
    .replace("dd", pad2(date.getDate()));
};

import { currentTerm, diffDays, parseDate, termWeek } from "./dates";

function CalendarIndex() {
  const { terms: TERMS, byKey, offline, refresh } = useCampus();
  const TODAY = fmt(new Date(), "yyyy-MM-dd");
  const current = currentTerm(parseDate(TODAY), TERMS);
  const range = ["当前学期暂无数据", ...TERMS.map(t => t.term)];
  const [index, setIndex] = useState(current);
  const data = TERMS;
  const [loaded, setLoaded] = useState(false);
  const [curTerm, setCurTerm] = useState("");
  const [curMonth, setCurMonth] = useState("");
  const [curYear, setCurYear] = useState("");
  const [weekCount, setWeekCount] = useState(0);
  const [termStart, setTermStart] = useState("");
  const [vacationDiff, setVacationDiff] = useState(0);
  const [vacationStart, setVacationStart] = useState("");
  const [vacationStartWeek, setVacationStartWeek] = useState(0);
  const [calendar, setCalendar] = useState<CalendarData[][]>([]);

  React.useEffect(() => {
    setIndex(current);
    setLoaded(false);
    if (current >= 0) onDatePickerChange(TERMS[current]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [TERMS, TODAY]);

  const deployCalendar = (origin: Date, item: TermData) => {
    const deliver = new Date(origin.getTime());
    deliver.setDate(1);
    deliver.setHours(0, 0, 0, 0);

    let monthStartWeekDay = deliver.getDay();
    monthStartWeekDay = monthStartWeekDay === 0 ? 7 : monthStartWeekDay;

    setCurYear(String(deliver.getFullYear()));
    setCurMonth(pad2(deliver.getMonth() + 1));
    deliver.setDate(deliver.getDate() - (monthStartWeekDay - 1));
    deliver.setHours(0, 0, 0, 0);


    const originMonth = origin.getMonth();
    const result: CalendarData[][] = [];

    for (let i = 0; i < 6; ++i) {
      const inside: CalendarData[] = [];
      let week = 0;
      for (let k = 0; k < 7; ++k) {
        const dateStr = fmt(deliver, "yyyy-MM-dd");
        const day = deliver.getDate();

        if (k === 0) {
          week = termWeek(deliver, item);
          inside.push({ day: week || "–", type: -1 });
        }

        const cell: CalendarData = { day, type: 0 };
        if (dateStr === TODAY) cell.today = true;
        if (dateStr === item.startdata) cell.start = true;
        if (week === item.vacationstart && k === 0) cell.vacationStart = true;
        if (deliver.getMonth() === originMonth) cell.currentMonth = true;

        if (k === 5 || k === 6) {
          cell.type = 2;
          cell.vacation = true;
        } else if (week && week <= item.weekcount) {
          cell.type = 1;
          if (week >= item.vacationstart) {
            cell.type = 3;
            cell.vacation = true;
          }
        }

        inside.push(cell);
        deliver.setDate(deliver.getDate() + 1);
        deliver.setHours(0, 0, 0, 0);
      }
      result.push(inside);
    }

    setCalendar(result);
    setLoaded(true);
  };

  const onDatePickerChange = (item: TermData, originDate?: Date) => {
    setCurTerm(item.term);
    setWeekCount(item.weekcount);
    setTermStart(item.startdata);
    setVacationStartWeek(item.vacationstart);

    const start = parseDate(item.startdata);
    start.setDate(start.getDate() + (item.vacationstart - 1) * 7);
    start.setHours(0, 0, 0, 0);
    setVacationStart(fmt(start, "yyyy-MM-dd"));

    const now = parseDate(TODAY);
    setVacationDiff(diffDays(start, now));

    const targetDate = originDate || (termWeek(now, item) ? now : parseDate(item.startdata));
    deployCalendar(targetDate, item);
  };

  const onPickerChange: CommonEventFunction<PickerSelectorProps.ChangeEventDetail> = e => {
    const i = Number(e.detail.value) - (current < 0 ? 1 : 0);
    if (i < 0) { setIndex(-1); setLoaded(false); return; }
    setIndex(i);
    const item = data[i];
    onDatePickerChange(item);
  };

  const onSwitchMonth = (next: number) => {
    const date = parseDate(`${curYear}-${curMonth}-01`);
    date.setMonth(date.getMonth() + next);
    date.setDate(1);
    date.setHours(0, 0, 0, 0);
    deployCalendar(date, data[index]);
  };

  return (
    <React.Fragment>
      <Layout title="校历查询">
        <View className={styles.selector}>
          <View>选择学期</View>
          <Picker value={current < 0 ? index + 1 : index} range={current < 0 ? range : range.slice(1)} className="a-link" onChange={onPickerChange}>
            <View>{range[index + 1]} ▾</View>
          </Picker>
        </View>
        {current < 0 && (
          <View className={styles.missing}>
            暂无覆盖今天的校历，请以学校通知为准。可在上方选择往期学期查看。
          </View>
        )}
      </Layout>
      <Layout>
        {offline && <Retry message="同步失败，正在显示已有校历" retry={refresh} />}
        {byKey.get("term:" + curTerm) && loaded && <View>来源 · {byKey.get("term:" + curTerm)?.source}</View>}
        <View className="campus-report" onClick={() => report("term", loaded ? curTerm : "新增学期", loaded ? curTerm : "校历缺失")}>校历纠错或补充</View>
      </Layout>
      {loaded && data[index] && (
        <React.Fragment>
          <Layout>
            <View className="y-center a-flex-space-between">
              <View className={cs("y-center", styles.overview)}>
                <View role="button" className={styles.monthButton} onClick={() => onSwitchMonth(-1)}>上月</View>
                <View className={cs(styles.current)}>
                  {curYear}年 {curMonth}月
                </View>
                <View role="button" className={styles.monthButton} onClick={() => onSwitchMonth(1)}>下月</View>
              </View>
              {current >= 0 && <View className={cs("y-center", styles.opContainer)}>
                <View
                  className="y-center x-center"
                  style={{ background: "#116957" }}
                  onClick={() => { setIndex(current); onDatePickerChange(data[current]); }}
                >
                  <Text style={{ color: "#fff", fontSize: 12 }}>今天</Text>
                </View>
              </View>}
            </View>
            <View>
              <View className={styles.line}>
                {WEEK_HEADER.map((item, key) => (
                  <View key={key}>{item}</View>
                ))}
              </View>
              {calendar.map((row, rowIndex) => (
                <View key={rowIndex} className={styles.line}>
                  {row.map((item, columnIndex) => (
                    <View
                      key={columnIndex}
                      className={cs(
                        styles.day,
                        item.vacation && styles.vacation,
                        item.currentMonth && styles.currentMonth,
                        item.type === -1 && styles.order
                      )}
                    >
                      <View
                        className={cs(
                          styles.num,
                          item.today && styles.today,
                          item.start && styles.start,
                          item.vacationStart && styles.vacationStart
                        )}
                      >
                        <Text>{String(item.day)}</Text>
                      </View>
                      {item.type === 1 && (
                        <Text className={styles.type}>教学</Text>
                      )}
                      {item.type === 2 && (
                        <Text className={styles.type}>周末</Text>
                      )}
                      {item.type === 3 && (
                        <Text className={styles.type}>假期</Text>
                      )}
                    </View>
                  ))}
                </View>
              ))}
            </View>
          </Layout>
          <Layout>
            <View className={cs("y-center", styles.footerBanner)}>
              <View style={{ width: "40%" }}>
                <Dot background="#3cb371"></Dot>
                <View className="text">学期:{curTerm}</View>
              </View>
              <View style={{ width: "24%" }}>
                <Dot background="#9f8bec"></Dot>
                <View className="text">共{weekCount}周</View>
              </View>
              <View style={{ width: "36%" }}>
                <Dot background="#ff6347"></Dot>
                <View className="text">开学:{termStart}</View>
              </View>
            </View>
          </Layout>
          <Layout>
            <View className={cs("y-center", styles.footerBanner)}>
              <View style={{ width: "40%" }}>
                <Dot background="#3cb371"></Dot>
                <View className="text">假期:{vacationStart}</View>
              </View>
              <View style={{ width: "24%" }}>
                <Dot background="#9f8bec"></Dot>
                <View className="text">周次:{vacationStartWeek}</View>
              </View>
              <View style={{ width: "36%" }}>
                <Dot background="#ff6347"></Dot>
                <View className="text">{vacationDiff > 0 ? "距假期" + vacationDiff + "天" : vacationDiff === 0 ? "今日放假" : "假期已开始"}</View>
              </View>
            </View>
          </Layout>
        </React.Fragment>
      )}
    </React.Fragment>
  );
}

CalendarIndex.onShareAppMessage = () => ({
  title: "了科校历",
  path: "/pages/func/campus/calendar/index",
});
CalendarIndex.onShareTimeline = () => void 0;

export default withTheme(CalendarIndex);
