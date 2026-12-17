import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Activity } from '../types'

// ponytail: chemin du dépôt en dur, un userConfig si quelqu'un d'autre l'installe
const REPO = 'C:/Users/VLDC9821/Documents/Dev/GITLAB/oshi'
const PY = ['python', '-X', 'utf8']

const frame = atom({ plugin: 'oshi', key: 'frame' } as const, '')
const activity = atom({ plugin: 'oshi', key: 'activity' } as const, {
  tokens: 0,
  added: 0,
  removed: 0,
} as Activity)

const BASE16 = [
  '000000', '800000', '008000', '808000', '000080', '800080', '008080', 'c0c0c0',
  '808080', 'ff0000', '00ff00', 'ffff00', '0000ff', 'ff00ff', '00ffff', 'ffffff',
]
const hex = (n: number): string => {
  if (n < 16) return `#${BASE16[n]}`
  if (n >= 232) {
    const v = (8 + 10 * (n - 232)).toString(16).padStart(2, '0')
    return `#${v}${v}${v}`
  }
  const c = n - 16
  const lv = (x: number) => (x ? 55 + 40 * x : 0).toString(16).padStart(2, '0')
  return `#${lv(Math.floor(c / 36))}${lv(Math.floor(c / 6) % 6)}${lv(c % 6)}`
}

// Teintes pastel du terminal -> plus vives dans l'app (le terminal garde les siennes)
const VIVID: Record<number, number> = {
  218: 205, // cœurs, rose
  230: 221, // Œuf
  225: 213, // Chaton
  223: 215, // Minou
  189: 141, // Matou
  216: 209, // Gros chat
  117: 39, // cyan
  114: 76, // vert
  179: 214, // jaune
  167: 203, // rouge
  240: 245, // texte grisé, plus lisible sur fond sombre
}

// Une ligne ANSI (couleurs 256, reset) en morceaux { text, color, italic } ; *action* -> italique
const spans = (line: string) => {
  const out: { text: string; color?: string; italic?: boolean }[] = []
  let color: string | undefined
  const parts = line.split(/\x1b\[([\d;]*)m/)
  parts.forEach((p, i) => {
    if (i % 2 === 0) {
      p.split(/\*([^*\n]+)\*/).forEach((t, j) => {
        if (t) out.push({ text: t, color, italic: j % 2 === 1 })
      })
      return
    }
    const m = p.match(/^38;5;(\d+)$/)
    color = m ? hex(VIVID[Number(m[1])] ?? Number(m[1])) : undefined
  })
  return out
}

const countLines = (s: unknown) => (typeof s === 'string' && s ? s.split('\n').length : 0)

async function draw($: EngineInterface, sid: string) {
  const a = await read($, activity)
  const usage = await $.session.usage()
  const d = {
    session_id: sid,
    context_window: { total_output_tokens: a.tokens, used_percentage: usage.context.percent ?? 0 },
    cost: { total_lines_added: a.added, total_lines_removed: a.removed, total_cost_usd: usage.cost?.usd ?? 0 },
  }
  const ran = await $.process.run([...PY, `${REPO}/oshi_statusline.py`], {
    stdin: JSON.stringify(d),
    timeoutMs: 5000,
  })
  if (ran.exitCode === 0) await update($, frame, () => ran.stdout)
}

function pet($: EngineInterface, ...args: string[]) {
  return $.process.run([...PY, `${REPO}/statusline_pet.py`, ...args], { timeoutMs: 5000 })
}

export const register: Register = on => {
  let sid = 'desktop'

  on('session.start', async ($, e, next) => {
    const path = (await $.session.info()).transcriptPath
    sid = path.split(/[\\/]/).pop()?.replace(/\.jsonl$/, '') || 'desktop'
    await $.command.register({
      name: 'oshi',
      description: 'Oshi : feed [friandise], feed aide, skin [set]',
    })
    // Refusé là où une commande /feed existe déjà (celle du dépôt) : le hook ci-dessous y répond quand même
    await $.command
      .register({ name: 'feed', description: 'Nourrir Oshi (friandise optionnelle)' })
      .catch(() => {})
    $.clock.every(1000, () => draw($, sid).catch(() => {}))
    return next(e)
  })

  // Répond à /feed sans appel au modèle, y compris à la commande /feed du dépôt
  on('command.run', { command: 'feed' }, async ($, e) => {
    const { stdout } = await pet($, 'feed', e.args.trim())
    return { text: stdout.replace(/\x1b\[[\d;]*m/g, '').trim() || 'Miam.' }
  })

  on('command.run', { command: 'oshi' }, async ($, e) => {
    const args = e.args.trim().split(/\s+/).filter(Boolean)
    const [cmd = 'feed', ...rest] = args
    if (cmd !== 'feed' && cmd !== 'skin') return { text: 'Usage : /oshi feed [friandise] · /oshi skin [set]' }
    const { stdout } = await pet($, cmd, rest.join(' '))
    return { text: stdout.replace(/\x1b\[[\d;]*m/g, '').trim() || 'Miam.' }
  })

  on('prompt.submit', async ($, e, next) => {
    if (!e.command) void pet($, 'prompt', 'start', sid).catch(() => {})
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const ran = await next(e)
    void pet($, 'prompt', 'stop', sid).catch(() => {})
    const out = ran.usage?.output_tokens ?? 0
    if (out) await update($, activity, a => ({ ...a, tokens: a.tokens + out }))
    return ran
  })

  on('tool.call', { tool: 'Edit' }, async ($, e, next) => {
    const ran = await next(e)
    if (ran.deny === undefined && !ran.isError) {
      await update($, activity, a => ({
        ...a,
        added: a.added + countLines(e.new_string),
        removed: a.removed + countLines(e.old_string),
      }))
    }
    return ran
  })

  on('tool.call', { tool: 'Write' }, async ($, e, next) => {
    const ran = await next(e)
    if (ran.deny === undefined && !ran.isError) {
      await update($, activity, a => ({ ...a, added: a.added + countLines(e.content) }))
    }
    return ran
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const text = await read($, frame)
    if (!text || e.props.hasSurvey) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    return (
      <Box flexDirection="column">
        {text.split('\n').map(line => (
          <Text>
            {spans(line).map(s => (
              <Text color={s.color} italic={s.italic}>{s.text}</Text>
            ))}
          </Text>
        ))}
      </Box>
    )
  })
}
