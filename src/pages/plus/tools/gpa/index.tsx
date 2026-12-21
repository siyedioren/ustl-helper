import { withTheme } from "@/components/theme";
import "./index.scss";
import Taro from "@tarojs/taro";

import { View, Text } from '@tarojs/components'
import { useState, useMemo, useEffect, useRef } from 'react'
import { Input, Button } from '@tarojs/components'

import useStore from '@/store'
import type { GpaCourse } from '@/store'
import { Toast } from '@/utils/toast'

function scoreToGpa(score: number): number {
  if (score >= 90) return 4.0
  if (score >= 85) return 3.7
  if (score >= 82) return 3.3
  if (score >= 78) return 3.0
  if (score >= 75) return 2.7
  if (score >= 72) return 2.3
  if (score >= 68) return 2.0
  if (score >= 64) return 1.5
  if (score >= 60) return 1.0
  return 0.0
}

function scoreToGrade(score: number): string {
  if (score >= 90) return 'A'
  if (score >= 85) return 'A-'
  if (score >= 82) return 'B+'
  if (score >= 78) return 'B'
  if (score >= 75) return 'B-'
  if (score >= 72) return 'C+'
  if (score >= 68) return 'C'
  if (score >= 64) return 'C-'
  if (score >= 60) return 'D'
  return 'F'
}

function GpaPage() {
  const storeCourses = useStore((state) => state.gpaCourses)
  const setStoreCourses = useStore((state) => state.setGpaCourses)
  const [courses, setCourses] = useState<GpaCourse[]>(storeCourses)
  const [name, setName] = useState('')
  const [credit, setCredit] = useState('')
  const [score, setScore] = useState('')

  const stats = useMemo(() => {
    if (courses.length === 0) {
      return { totalCredits: 0, weightedScore: 0, gpa: 0 }
    }
    const totalCredits = courses.reduce((sum, c) => sum + c.credit, 0)
    const weightedScore =
      courses.reduce((sum, c) => sum + c.score * c.credit, 0) / totalCredits
    const gpa =
      courses.reduce((sum, c) => sum + scoreToGpa(c.score) * c.credit, 0) /
      totalCredits
    return {
      totalCredits,
      weightedScore: Number(weightedScore.toFixed(2)),
      gpa: Number(gpa.toFixed(2)),
    }
  }, [courses])

  const nextIdRef = useRef(Math.max(...storeCourses.map((c) => c.id), 0) + 1)

  const handleAdd = () => {
    const creditNum = parseFloat(credit)
    const scoreNum = parseFloat(score)
    if (!name.trim() || isNaN(creditNum) || isNaN(scoreNum)) {
      Toast.info('请填写完整的课程信息')
      return
    }
    if (creditNum <= 0) {
      Toast.info('学分必须大于 0')
      return
    }
    if (scoreNum < 0 || scoreNum > 100) {
      Toast.info('成绩请输入 0-100 之间的数字')
      return
    }
    setCourses((prev) => [
      ...prev,
      { id: nextIdRef.current++, name: name.trim(), credit: creditNum, score: scoreNum },
    ])
    setName('')
    setCredit('')
    setScore('')
  }

  const handleDelete = (id: number) => {
    setCourses((prev) => prev.filter((c) => c.id !== id))
  }

  useEffect(() => {
    setStoreCourses(courses)
  }, [courses])

  const handleClear = async () => {
    const answer = await Taro.showModal({
      title: "清空全部课程？",
      content: `将删除${courses.length} 门课程和当前输入，此操作无法撤销。`,
      confirmText: "清空",
      confirmColor: "#b52532",
    }).catch(() => null);
    if (!answer?.confirm) return;
    setCourses([])
    setName('')
    setCredit('')
    setScore('')
  }

  return (
    <View className="gpa-page">
      <View className="gpa-form">
        <View className="form-row">
          <Text className="form-label">课程名</Text>
          <Input
            className="form-input"
            type="text"
            placeholderClass="station-placeholder" placeholder="请输入课程名"
            value={name}
            onInput={(e) => setName(e.detail.value)}
          />
        </View>
        <View className="form-row">
          <Text className="form-label">学分</Text>
          <Input
            className="form-input"
            type="digit"
            placeholderClass="station-placeholder" placeholder="请输入学分"
            value={credit}
            onInput={(e) => setCredit(e.detail.value)}
          />
        </View>
        <View className="form-row">
          <Text className="form-label">成绩</Text>
          <Input
            className="form-input"
            type="digit"
            placeholderClass="station-placeholder" placeholder="请输入成绩 (0-100)"
            value={score}
            onInput={(e) => setScore(e.detail.value)}
          />
        </View>
        <View className="form-actions">
          <Button className="btn-add" type="primary" onClick={handleAdd}>
            添加课程
          </Button>
          <Button className="btn-clear" onClick={handleClear}>
            清空全部课程
          </Button>
        </View>
      </View>

      {courses.length > 0 && (
        <View className="gpa-stats">
          <View className="stat-card">
            <Text className="stat-value">{String(stats.totalCredits)}</Text>
            <Text className="stat-label">总学分</Text>
          </View>
          <View className="stat-card">
            <Text className="stat-value">{String(stats.weightedScore)}</Text>
            <Text className="stat-label">加权平均分</Text>
          </View>
          <View className="stat-card">
            <Text className="stat-value">{String(stats.gpa)}</Text>
            <Text className="stat-label">GPA (4.0)</Text>
          </View>
        </View>
      )}

      <View className="course-list">
        {courses.length === 0 ? (
          <View className="empty-tip">
            <Text className="empty-text">暂无课程，请添加</Text>
          </View>
        ) : (
          courses.map((course) => (
            <View key={course.id} className="course-item">
              <View className="course-info">
                <Text className="course-name">{course.name}</Text>
                <Text className="course-detail">
                  {course.credit} 学分 · {course.score} 分 · {scoreToGrade(course.score)} ({scoreToGpa(course.score)})
                </Text>
              </View>
              <Button
                className="btn-delete"
                size="mini"
                onClick={() => handleDelete(course.id)}
              >
                删除
              </Button>
            </View>
          ))
        )}
      </View>
    </View>
  )
}

export default withTheme(GpaPage);
