import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { AgentRow, Stats } from '../types'

const PANE = 'cm-cockpit'
const TITLE = 'CM 작업 현황'

const agents = atom({ plugin: 'cm-cockpit', key: 'agents' } as const, [] as AgentRow[], { shape: 'agents-1' })
const stats = atom(
  { plugin: 'cm-cockpit', key: 'stats' } as const,
  { edits: 0, bash: 0, reads: 0, web: 0, files: [] } as Stats,
  { shape: 'stats-1' },
)

// 작업 난이도 판정: 판정·책임이 걸린 작업은 Opus, 단순 수집·정리는 Haiku, 나머지는 Sonnet
const HEAVY = /검토|판정|구조|안전|설계|보고서|의견서|시정|공문|리스크|분석|review|audit|design|architect|security|analy/i
const LIGHT = /검색|찾|목록|리스트|정리|요약|변환|번역|이름|파일명|list|find|search|fetch|grep|rename|format|summar|explore/i

function pick(text: string): { model: string; reason: string } {
  if (HEAVY.test(text)) return { model: 'opus', reason: '검토·판정 작업' }
  if (LIGHT.test(text)) return { model: 'haiku', reason: '단순 수집·정리' }
  return { model: 'sonnet', reason: '일반 작업' }
}

const MARK = { running: '●', completed: '✓', failed: '✗', stopped: '■' } as const

function summary(model: string, list: AgentRow[], s: Stats): string {
  const lines = [
    `세션 모델: ${model}`,
    `작업 횟수: 수정 ${s.edits} · 명령 ${s.bash} · 조회 ${s.reads} · 웹 ${s.web}`,
    `서브에이전트: ${list.filter(a => a.status === 'running').length} 실행 중 / ${list.length}`,
    ...(list.length === 0
      ? ['  (아직 없음)']
      : list.slice(-10).map(a => `  ${MARK[a.status]} ${a.desc} → ${a.model} · ${a.reason}`)),
    `최근 수정 파일:`,
    ...(s.files.length === 0 ? ['  (없음)'] : s.files.map(f => `  ${f}`)),
  ]
  return lines.join('\n')
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'cm', description: 'CM 작업 현황 보기 (패널 + 텍스트 요약)' })
    return next(e)
  })

  // 패널을 띄우지 못하는 화면(클라우드·모바일 등)에서도 보이도록 요약을 텍스트로 함께 돌려준다
  on('command.run', { command: 'cm' }, async $ => {
    const opened = await $.ui.open({ id: PANE, title: TITLE })
    const text = summary(await $.session.model(), await read($, agents), await read($, stats))
    const where = opened.isPlaced ? '패널: 열림' : `패널: 이 화면에서는 표시 불가 (${opened.reason}) → 아래 텍스트로 대신 표시`
    return { text: `${where}\n\n${text}` }
  })

  // ③ 서브에이전트 모델 자동 선택: 호출자가 모델을 지정하지 않았을 때만 개입
  on('agent.spawn', async ($, e, next) => {
    const isFork = e.subagentType === 'fork'
    const choice = e.model || isFork ? undefined : pick(`${e.description} ${e.prompt.slice(0, 400)}`)
    const ran = await next(choice ? { ...e, model: choice.model } : e)
    if (ran.deny === undefined && ran.agentId) {
      const row: AgentRow = {
        id: ran.agentId,
        desc: e.description,
        model: ran.model,
        reason: choice ? choice.reason : isFork ? '포크(상속)' : '지정 모델',
        status: 'running',
      }
      await update($, agents, list => [...list, row].slice(-30))
      if (choice) $.ui.toast(`${e.description} → ${choice.model} (${choice.reason})`)
    }
    return ran
  })

  on('agent.report', async ($, e, next) => {
    await update($, agents, list => list.map(a => (a.id === e.agentId ? { ...a, status: e.status } : a)))
    return next(e)
  })

  on('tool.call', async ($, e, next) => {
    const t = e.tool
    const file = (e as { file_path?: unknown }).file_path
    await update($, stats, s => ({
      edits: s.edits + (t === 'Edit' || t === 'Write' ? 1 : 0),
      bash: s.bash + (t === 'Bash' ? 1 : 0),
      reads: s.reads + (t === 'Read' || t === 'Grep' || t === 'Glob' ? 1 : 0),
      web: s.web + (t === 'WebFetch' || t === 'WebSearch' ? 1 : 0),
      files:
        (t === 'Edit' || t === 'Write') && typeof file === 'string'
          ? [...s.files.filter(f => f !== file), file].slice(-8)
          : s.files,
    }))
    return next(e)
  })

  // 토스트가 안 보이는 화면용: 입력창 위 한 줄에 최근 모델 배정 표시
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const list = await read($, agents)
    const last = list[list.length - 1]
    if (e.props.hasSurvey || !last) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const running = list.filter(a => a.status === 'running').length
    return (
      <Box>
        <Text dimColor>
          CM │ 서브에이전트 {running} 실행 중 │ 최근 {MARK[last.status]} {last.desc} → {last.model} ({last.reason})
        </Text>
      </Box>
    )
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text } = $.ui.resolve(e)
    const list = await read($, agents)
    const s = await read($, stats)
    const model = await $.session.model()

    return (
      <Box flexDirection="column">
        <Text bold>세션 모델: {model}</Text>
        <Text dimColor>
          수정 {s.edits} · 명령 {s.bash} · 조회 {s.reads} · 웹 {s.web}
        </Text>
        <Text> </Text>
        <Text bold>서브에이전트 ({list.filter(a => a.status === 'running').length} 실행 중 / {list.length})</Text>
        {list.length === 0 && <Text dimColor>아직 없음. 작업을 맡기면 난이도별로 모델을 자동 배정합니다.</Text>}
        {list.slice(-10).map(a => (
          <Text dimColor={a.status !== 'running'}>
            {MARK[a.status]} {a.desc} — {a.model} · {a.reason}
          </Text>
        ))}
        <Text> </Text>
        <Text bold>최근 수정 파일</Text>
        {s.files.length === 0 && <Text dimColor>없음</Text>}
        {s.files.map(f => (
          <Text dimColor>{f}</Text>
        ))}
      </Box>
    )
  })
}
