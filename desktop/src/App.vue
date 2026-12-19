<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { invoke } from '@tauri-apps/api/core'
import {
  ArrowDownToLine,
  History,
  Settings2,
  FolderOpen,
  Folder,
  ChevronDown,
  Globe2,
  Link2,
  ClipboardPaste,
  ListPlus,
  Search,
  X,
  SlidersHorizontal,
  MonitorPlay,
  RotateCw,
  Trash2,
  FileVideo,
  Check,
  ExternalLink,
  CircleAlert,
  Layers,
  RefreshCw,
  Download,
} from 'lucide-vue-next'
import icon from '../src-tauri/icons/icon.ico?url'
import defaults from './platforms.json'
type Task = {
  id: number
  url: string
  platform: string
  quality: number
  folder: string
  title: string
  status: string
  progress: number
  detail: string
  file: string
  created: number
}
type Info = {
  engine: string
  ready: boolean
  activity: string
  error: string
  app: string
  latest: string
  app_status: string
  checked: boolean
}
type Snapshot = {
  tools: Info
  folder: string
  cache: string
  tasks: Task[] | null
  revision: number
  warning: string
}
const page = ref('tasks'),
  mode = ref(false),
  single = ref(''),
  batch = ref(''),
  filter = ref('all'),
  query = ref('')
const platform = ref(''),
  folder = ref(localStorage.folder || ''),
  quality = ref(Number(localStorage.quality) || 0)
const concurrency = ref(Number(localStorage.concurrency) || 3)
const tasks = ref<Task[]>([]),
  tools = ref<Info>(),
  cache = ref(''),
  warning = ref(''),
  loading = ref(false),
  adding = ref(false)
const active = computed(() => tasks.value.filter((t) => ['queued', 'running', 'stopping'].includes(t.status)))
const recent = computed(() =>
  tasks.value.filter((t) => !['queued', 'running', 'stopping'].includes(t.status)),
)
const visible = computed(() =>
  page.value === 'history'
    ? recent.value.filter((t) =>
        (t.title + t.url + t.file + t.platform).toLowerCase().includes(query.value.trim().toLowerCase()),
      )
    : active.value.filter((t) => filter.value === 'all' || t.status === filter.value),
)
const input = computed({
  get: () => (mode.value ? batch.value : single.value),
  set: (v: string) => {
    if (mode.value) batch.value = v
    else single.value = v
  },
})
const urls = computed(() =>
  input.value
    .split(/\r?\n/)
    .map((x) => x.trim())
    .filter(Boolean),
)
const levels = [0, 4320, 2160, 1440, 1080, 720, 480, 360]
const label = (q: number) =>
  q
    ? ({ 4320: '8K · 4320p', 2160: '4K · 2160p', 1440: '2K · 1440p' } as Record<number, string>)[q] || q + 'p'
    : '最佳画质'
const aliases: Record<string, string> = {
  bilibili: '哔哩哔哩 B 站',
  youtube: 'YouTube',
  douyin: '抖音',
  ixigua: '西瓜视频',
  weibo: '微博',
  xiaohongshu: '小红书',
  youku: '优酷',
  iqiyi: '爱奇艺',
  mangotv: '芒果 TV',
  cctv: '央视网',
  zhihu: '知乎',
  'vqq:video': '腾讯视频',
  'vqq:series': '腾讯视频剧集',
  twitter: 'X / Twitter',
  generic: '通用网页 / 直链',
}
const display = (p: string) => (p ? aliases[p.toLowerCase()] || p : '自动识别')
const statuses: Record<string, string> = {
  done: '已完成',
  failed: '失败',
  cancelled: '已取消',
  running: '下载中',
  queued: '等待中',
  stopping: '取消中',
}
const catalog = ref(defaults),
  search = ref(''),
  modal = ref(''),
  searchField = ref<HTMLInputElement>()
const platforms = computed(() => {
  const rank = (p: string) => {
    let i = Object.keys(aliases).indexOf(p.toLowerCase())
    return i < 0 ? 999 : i
  }
  return ['', ...catalog.value.slice().sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))]
})
const matches = computed(() =>
  platforms.value.filter((p) =>
    (display(p) + p)
      .toLowerCase()
      .replaceAll(' ', '')
      .includes(search.value.toLowerCase().replaceAll(' ', '')),
  ),
)
const notice = ref(''),
  error = ref(false)
let timer: number,
  refreshTimer: number,
  revision = 0,
  engine = '',
  stopped = false
function toast(text: unknown, fail = false) {
  notice.value = String(text)
  error.value = fail
  clearTimeout(timer)
  timer = window.setTimeout(() => (notice.value = ''), fail ? 6000 : 2800)
}
async function run(name: string, args?: Record<string, unknown>) {
  try {
    await invoke(name, args)
  } catch (e) {
    toast(e, true)
  }
}
async function poll() {
  try {
    const s = await invoke<Snapshot>('snapshot', { revision })
    if (s.tasks) {
      const ended = s.tasks.filter(
        (t) => active.value.some((a) => a.id === t.id) && ['done', 'failed'].includes(t.status),
      )
      if (ended.length) {
        const failed = ended.filter((t) => t.status === 'failed').length
        toast(failed ? failed + ' 个任务失败，请查看历史记录' : ended.length + ' 个视频下载完成', !!failed)
      }
      tasks.value = s.tasks
    }
    tools.value = s.tools
    cache.value = s.cache
    revision = s.revision
    warning.value = s.warning
    if (!folder.value) folder.value = s.folder
    if (s.tools.engine && engine !== s.tools.engine && !s.tools.activity) {
      engine = s.tools.engine
      invoke<string[]>('platforms')
        .then((list) => {
          if (list.length) catalog.value = list
        })
        .catch(() => toast('暂时使用内置平台列表'))
    }
  } catch (e) {
    warning.value = '无法连接本地下载服务 · ' + String(e)
  }
  if (!stopped)
    refreshTimer = window.setTimeout(poll, active.value.length || tools.value?.activity ? 350 : 950)
}
watch(
  concurrency,
  (v) => {
    localStorage.concurrency = String(v)
    run('limit', { value: v })
  },
  { immediate: true },
)
watch(quality, (v) => (localStorage.quality = String(v)))
watch(page, () => {
  modal.value = ''
  filter.value = 'all'
})
onMounted(poll)
onUnmounted(() => {
  stopped = true
  clearTimeout(refreshTimer)
  clearTimeout(timer)
})
async function choose() {
  try {
    const path = await invoke<string | null>('select_folder', { initial: folder.value })
    if (path) folder.value = localStorage.folder = path
  } catch (e) {
    toast(e, true)
  }
}
async function paste() {
  try {
    const v = (await navigator.clipboard.readText()).trim()
    if (v.includes('\n')) mode.value = true
    input.value = v
  } catch {
    toast('请在链接框内按 Ctrl + V 粘贴', true)
  }
}
function onPaste(e: ClipboardEvent) {
  const text = e.clipboardData?.getData('text').trim()
  if (!mode.value && text?.includes('\n')) {
    e.preventDefault()
    mode.value = true
    batch.value = text
  }
}
async function submit(task?: Task) {
  if (adding.value) return
  if (!task && !urls.value.length) {
    toast('请先输入视频链接', true)
    return
  }
  adding.value = true
  try {
    const links = task ? [task.url] : urls.value
    const n = await invoke<number>('enqueue', {
      links,
      folder: task?.folder ?? folder.value,
      quality: task?.quality ?? quality.value,
      platform: task?.platform ?? platform.value,
    })
    if (!task) input.value = ''
    page.value = 'tasks'
    filter.value = 'all'
    toast('已加入 ' + n + ' 个下载任务' + (n < links.length ? '，已跳过重复链接' : ''))
  } catch (e) {
    toast(e, true)
  } finally {
    adding.value = false
  }
}
async function openPlatforms() {
  modal.value = 'platform'
  search.value = ''
  await nextTick()
  searchField.value?.focus()
}
function select(p: string) {
  platform.value = p
  modal.value = ''
}
function clearHistory() {
  modal.value = ''
  run('clear_history')
}
async function update() {
  loading.value = true
  try {
    await invoke('refresh')
    toast('下载组件已就绪')
  } catch (e) {
    toast(e, true)
  } finally {
    loading.value = false
  }
}
function date(s: number) {
  return new Date(s * 1000).toLocaleString('zh-CN', { hour12: false })
}
function source(t: Task) {
  try {
    return t.platform ? display(t.platform) : new URL(t.url).hostname.replace(/^www\./, '')
  } catch {
    return t.url
  }
}
const nav = [
  { id: 'tasks', name: '下载任务', icon: ArrowDownToLine },
  { id: 'history', name: '历史记录', icon: History },
  { id: 'settings', name: '设置', icon: Settings2 },
]
const tabs = [
  ['all', '全部'],
  ['running', '下载中'],
  ['queued', '等待中'],
]
</script>

<template>
  <div class="shell" @keydown.esc="modal = ''">
    <aside>
      <div class="brand"><img :src="icon" alt="自由之翼" />VideoDW</div>
      <nav>
        <button v-for="n in nav" :key="n.id" :class="{ selected: page === n.id }" @click="page = n.id">
          <component :is="n.icon" />{{ n.name
          }}<i v-if="n.id === 'tasks' && active.length">{{ active.length }}</i
          ><i v-if="n.id === 'settings' && tools?.latest">新</i>
        </button>
      </nav>
      <div class="spacer"></div>
      <button class="engine" @click="page = 'settings'">
        <span class="dot" :class="{ ready: tools?.ready, issue: tools?.error }"></span
        >{{
          tools?.activity
            ? '准备组件中'
            : tools?.ready
              ? '下载引擎就绪'
              : tools?.error
                ? '检查下载组件'
                : '组件按需安装'
        }}
      </button>
      <div class="version">VideoDW &nbsp; v{{ tools?.app || '2.0.0' }}</div>
    </aside>
    <main>
      <header>
        <h1>{{ nav.find((n) => n.id === page)?.name }}</h1>
        <label class="threads" v-if="page === 'tasks'"
          ><SlidersHorizontal />并发下载 <b>{{ concurrency }}</b><ChevronDown /><select
            v-model.number="concurrency"
            aria-label="并发下载数"
          >
            <option v-for="i in 5" :key="i" :value="i">{{ i }} 个任务</option>
          </select></label
        >
        <button v-if="page === 'history'" class="text" :disabled="!recent.length" @click="modal = 'clear'">
          <Trash2 />清空记录
        </button>
      </header>
      <div class="alert" v-if="warning"><CircleAlert />{{ warning }}</div>
      <div class="alert info" v-if="tools?.latest && page !== 'settings'">
        <Download />{{ tools.app_status }}<button @click="run('releases')">前往下载 <ExternalLink /></button>
      </div>
      <template v-if="page === 'tasks'">
        <section class="composer">
          <div class="row titleline">
            <h2>新建下载</h2>
            <div class="seg">
              <button :class="{ on: !mode }" @click="mode = false"><Link2 />单条链接</button
              ><button :class="{ on: mode }" @click="mode = true"><ListPlus />批量下载</button>
            </div>
          </div>
          <div class="urlbox" :class="{ multi: mode }">
            <Link2 v-if="!mode" />
            <textarea
              v-if="mode"
              v-model="input"
              placeholder="每行粘贴一个视频链接，最多 200 条"
              @keydown.ctrl.enter.prevent="submit()"
            ></textarea>
            <input
              v-else
              v-model="input"
              @paste="onPaste"
              @keydown.enter="submit()"
              placeholder="粘贴视频链接，支持 B 站、YouTube 等平台"
              spellcheck="false"
              aria-label="视频链接"
            />
            <button class="paste" @click="paste"><ClipboardPaste />粘贴</button>
          </div>
          <div class="controls">
            <button class="field" @click="openPlatforms" :title="display(platform)">
              <Globe2 /><span>{{ display(platform) }}</span
              ><ChevronDown />
            </button>
            <label class="field" title="选择画质上限，自动匹配可用的最高画质"
              ><MonitorPlay /><span>{{ label(quality) }}</span
              ><ChevronDown /><select v-model.number="quality" aria-label="清晰度">
                <option v-for="q in levels" :key="q" :value="q">{{ label(q) }}</option>
              </select></label
            >
            <button class="field folder" @click="choose" :title="folder">
              <Folder /><span dir="ltr">{{ folder || '选择保存文件夹' }}</span>
            </button>
            <button class="primary" @click="submit()" :disabled="adding">
              <Download />开始下载{{ mode && urls.length ? ' (' + urls.length + ')' : '' }}
            </button>
          </div>
        </section>
        <div v-if="tools?.activity" class="alert info">
          <RefreshCw class="spin" />{{ tools.activity }}<small>首次使用需下载组件，完成后自动复用</small>
        </div>
        <div v-else-if="tools?.error" class="alert">
          <CircleAlert /><span>{{ tools.error }}</span
          ><button @click="page = 'settings'">查看设置</button>
        </div>
        <div class="row sub">
          <h2>
            下载队列 <em>{{ active.length }}</em>
          </h2>
          <div class="tabs">
            <button v-for="[id, title] in tabs" :key="id" :class="{ on: filter === id }" @click="filter = id">
              {{ title }}
            </button>
          </div>
        </div>
      </template>
      <div class="urlbox find" v-if="page === 'history'">
        <Search /><input v-model="query" placeholder="搜索视频名称、平台或链接" />
      </div>
      <template v-if="page !== 'settings'">
        <section v-if="!visible.length" class="empty">
          <svg
            v-if="page === 'tasks'"
            width="186"
            height="116"
            viewBox="0 0 186 116"
            fill="none"
            aria-hidden="true"
          >
            <defs>
              <linearGradient id="a" x1="0" y1="0" x2="0.8" y2="1">
                <stop stop-color="#96c4ff" />
                <stop offset="1" stop-color="#3973ec" />
              </linearGradient>
              <linearGradient id="b" x2="0.2" y2="1">
                <stop stop-color="#f8fcff" />
                <stop offset="1" stop-color="#c6ddff" />
              </linearGradient>
            </defs>
            <ellipse cx="93" cy="99" rx="60" ry="5" fill="#e9f1ff" />
            <circle cx="93" cy="55" r="49" fill="#f2f7ff" />
            <path
              d="M27 60h10m-5-5v10m107-40h10m-5-5v10"
              stroke="#91baff"
              stroke-width="2.7"
              stroke-linecap="round"
            />
            <circle cx="155" cy="72" r="4" fill="#c4dbff" />
            <circle cx="51" cy="29" r="3" fill="#87afff" />
            <rect x="53" y="33" width="78" height="54" rx="9" fill="#c6ddff" transform="rotate(-10 92 60)" />
            <rect
              x="57"
              y="30"
              width="75"
              height="57"
              rx="9"
              fill="url(#b)"
              stroke="#97bfff"
              stroke-width="1.5"
            />
            <path
              d="M51 69h23l7 10h25l7-10h23v19q0 9-9 9H60q-9 0-9-9Z"
              fill="url(#a)"
              stroke="#639bf9"
              stroke-linejoin="round"
              stroke-width="2"
            />
            <path
              d="M94 15v39m-13-12 13 13 13-13"
              stroke="white"
              stroke-width="13"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <path
              d="M94 15v39m-13-12 13 13 13-13"
              stroke="#407eff"
              stroke-width="8"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          <History v-else class="historyIcon" />
          <h3>
            {{
              page === 'history'
                ? query
                  ? '没有匹配的记录'
                  : '暂无下载历史'
                : active.length
                  ? '当前分类暂无任务'
                  : '暂无下载任务'
            }}
          </h3>
          <p>
            {{
              page === 'history'
                ? '完成、取消和失败的任务会显示在这里'
                : active.length
                  ? '切换上方分类查看其他任务'
                  : '在上方粘贴视频链接，开始第一次下载'
            }}
          </p>
          <button v-if="page === 'tasks' && recent.length" class="text" @click="page = 'history'">
            查看历史记录
          </button>
        </section>
        <section v-else class="list">
          <article v-for="t in visible" :key="t.id">
            <div class="thumb"><FileVideo /></div>
            <div class="task">
              <div class="row">
                <strong :title="t.url">{{ t.title || t.url }}</strong
                ><b :class="t.status"
                  >{{ statuses[t.status] }}
                  {{ t.status === 'running' && t.progress ? t.progress.toFixed(1) + '%' : '' }}</b
                >
              </div>
              <div class="meta">{{ source(t) }} · {{ label(t.quality) }} · {{ date(t.created) }}</div>
              <progress v-if="t.status === 'running'" :value="t.progress || undefined" max="100"></progress>
              <div class="detail" :class="t.status" :title="t.file || t.detail">{{ t.file || t.detail }}</div>
            </div>
            <div class="actions">
              <button v-if="page === 'tasks'" @click="run('cancel', { id: t.id })" title="取消下载">
                <X /></button
              ><button v-else-if="t.status !== 'done'" title="重试下载" @click="submit(t)">
                <RotateCw /></button
              ><button title="打开保存文件夹" @click="run('reveal', { path: t.folder })">
                <FolderOpen />
              </button>
            </div>
          </article>
        </section>
      </template>
      <template v-else>
        <section class="settings">
          <h2><Folder />下载偏好</h2>
          <div class="setting">
            <div>
              默认保存位置
              <p>{{ folder }}</p>
            </div>
            <button class="outline" @click="choose">更改文件夹</button>
          </div>
          <div class="setting">
            <div>
              同时下载任务数
              <p>降低并发数可减少带宽占用</p>
            </div>
            <select v-model.number="concurrency">
              <option v-for="i in 5" :value="i">{{ i }} 个任务</option>
            </select>
          </div>
          <div class="setting">
            <div>
              默认清晰度
              <p>在所选分辨率范围内优先下载最高画质</p>
            </div>
            <select v-model.number="quality">
              <option v-for="q in levels" :value="q">{{ label(q) }}</option>
            </select>
          </div>
        </section>
        <section class="settings">
          <h2><Layers />组件与更新</h2>
          <div class="setting">
            <div>
              下载引擎 {{ tools?.engine ? '· yt-dlp ' + tools.engine : '' }}
              <p>{{ catalog.length }} 个解析器 · 启动时自动更新已安装的引擎</p>
              <p>
                {{
                  tools?.activity ||
                  (tools?.ready ? 'yt-dlp、FFmpeg、Deno 已就绪' : '首次下载时自动安装组件，约 173 MB')
                }}
              </p>
              <p v-if="tools?.error" class="failed">{{ tools.error }}</p>
            </div>
            <button
              class="outline"
              :disabled="loading || !!tools?.activity || !!active.length"
              @click="update"
            >
              <RefreshCw :class="{ spin: loading }" />{{ tools?.ready ? '检查更新' : '安装组件' }}
            </button>
          </div>
          <div class="setting">
            <div>
              组件目录
              <p>{{ cache }}</p>
            </div>
            <button class="outline" @click="run('reveal', { path: cache })"><FolderOpen />打开目录</button>
          </div>
          <div class="setting">
            <div>
              VideoDW v{{ tools?.app }}
              <p>启动时检查 GitHub Releases · {{ tools?.app_status }}</p>
            </div>
            <button class="outline" v-if="tools?.latest" @click="run('releases')">
              下载新版<ExternalLink /></button
            ><button class="outline" v-else @click="run('check_app')">检查更新</button>
          </div>
        </section>
      </template>
    </main>
    <div v-if="modal" class="overlay" @click.self="modal = ''">
      <section class="dialog" role="dialog" aria-modal="true">
        <div class="row">
          <h2>{{ modal === 'platform' ? '选择平台' : '清空历史记录' }}</h2>
          <button @click="modal = ''" aria-label="关闭"><X /></button>
        </div>
        <template v-if="modal === 'platform'">
          <div class="urlbox">
            <Search /><input
              v-model="search"
              ref="searchField"
              placeholder="搜索平台名称"
              @keydown.enter="matches.length && select(matches[0])"
            />
          </div>
          <p>{{ matches.filter(Boolean).length }} 个解析器</p>
          <div class="options">
            <button v-for="p in matches" :key="p" @click="select(p)" :class="{ chosen: platform === p }">
              {{ display(p) }}<small v-if="p && display(p) !== p">{{ p }}</small
              ><Check v-if="p === platform" />
            </button>
          </div>
        </template>
        <template v-else
          ><p>将清空所有历史记录，已下载的视频会保留。</p>
          <div class="confirm">
            <button class="outline" @click="modal = ''">取消</button
            ><button
              class="primary"
              @click="clearHistory"
            >
              清空记录
            </button>
          </div></template
        >
      </section>
    </div>
    <div v-if="notice" role="status" class="toast" :class="{ error }">
      <CircleAlert v-if="error" /><Check v-else />{{ notice }}
    </div>
  </div>
</template>
