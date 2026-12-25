<script setup>
import {ref, computed, onMounted, watch} from 'vue'
import {Users, Bot, RotateCcw, Undo2, Volume2, VolumeX, BookOpen, X, History, Maximize, Minimize, ChevronRight, Trophy, Handshake} from 'lucide-vue-next'

const game=ref(null), busy=ref(false), error=ref('')
const modal=ref(), prompt=ref(''), sound=ref(localStorage.sound!=='off'), full=ref(false)
const result=ref()
const letters='ABCDEFGHIJKLMNO', modes={pve:'人机对战',pvp:'玩家对决'}
const color=s=>s===1?'黑方':'白方'
const position=m=>letters[m.col]+(m.row+1)
const ai=computed(()=>game.value?.mode==='pve')
const waiting=computed(()=>game.value?.status==='ai_pending')
const sourceLabel=m=>{
  if(m.source==='deepseek')return 'DeepSeek 选点'
  if(m.source!=='local')return ''
  const reason={win:'取胜',block:'防守',only:'唯一候选',timeout:'模型超时',
    network:'网络异常',no_key:'离线',truncated:'回复截断',empty:'空回复',
    invalid_id:'编号无效',format:'格式异常'}[m.reason] || '服务异常'
  return '本地落子 · '+reason
}
const title=computed(()=>({black_won:ai.value?'你赢了！':'黑方获胜',white_won:ai.value?'AI 获胜':'白方获胜',draw:'双方和棋',
  ai_pending:error.value?'等待白方落子':'AI正在思考'}[game.value.status] || '轮到'+color(game.value.next_stone)+'落子'))
const points=Array.from({length:225},(_,i)=>({row:Math.floor(i/15),col:i%15}))
let ctx, confirmAction
function clickSound(){
  if(!sound.value||!ctx) return
  const tone=ctx.createOscillator(), gain=ctx.createGain(), t=ctx.currentTime
  tone.frequency.setValueAtTime(850,t)
  tone.frequency.exponentialRampToValueAtTime(210,t+.05)
  gain.gain.setValueAtTime(.22,t)
  gain.gain.exponentialRampToValueAtTime(.0001,t+.09)
  tone.connect(gain).connect(ctx.destination)
  tone.start();tone.stop(t+.1)
}
function toggleSound(){
  sound.value=!sound.value
  localStorage.sound=sound.value?'on':'off'
  if(sound.value){ctx??=new AudioContext();clickSound()}
}
async function api(path='',body){
  const res=await fetch('/games'+path,{signal:AbortSignal.timeout(15000),
    ...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})})
  const data=await res.json()
  if(!res.ok) throw Object.assign(new Error(data.detail),{status:res.status})
  return data
}
function update(g){
  game.value=g
  localStorage.game=g.id
  error.value=''
}
async function start(mode,restore=false){
  busy.value=true
  try{
    let saved
    if(restore && localStorage.game){
      try{saved=await api('/'+localStorage.game)}catch(e){if(e.status!==404)throw e}
    }
    const resume=saved?.next_stone && saved.history.length>0
    update(resume?saved:await api('',{mode}))
    if(waiting.value)think()
  }catch{error.value='无法连接对局服务，请重试'}
  finally{busy.value=false}
}
async function move(path,body){
  if(busy.value)return
  const g=game.value
  busy.value=true
  try{
    update(await api('/'+g.id+path,{version:g.version,...body}))
    if(path==='/moves')clickSound()
    if(waiting.value)think()
  }catch(e){
    try{
      update(await api('/'+g.id))
      if(waiting.value)think()
      else error.value=e.status===409?'棋局已刷新，请确认后操作':'操作未完成，请重试'
    }catch{error.value='连接中断，请刷新页面'}
  }finally{busy.value=false}
}
async function think(){
  const g=game.value
  const current=()=>game.value===g
  error.value=''
  try{
    const next=await api('/'+g.id+'/ai-move',{version:g.version})
    if(current()){update(next);clickSound()}
  }catch(e){
    if(!current())return
    try{
      for(let i=0;i<(e.status===409?14:1)&&current();i++){
        if(e.status===409)await new Promise(resolve=>setTimeout(resolve,1000))
        const snap=await api('/'+g.id)
        if(!current())return
        if(snap.version>g.version){update(snap);return}
      }
    }catch{}
    if(current())error.value=e.status===503?e.message:'白棋尚未落子'
  }
}
function play(p){
  if(sound.value && window.AudioContext)ctx??=new AudioContext()
  move('/moves',p)
}
function show(text='',fn){
  prompt.value=text;confirmAction=fn;modal.value.showModal()
}
function restart(mode){
  if(!game.value.history.length||!game.value.next_stone)return start(mode)
  show(mode===game.value.mode?'重新开始本局？':'切换到'+modes[mode]+'？',()=>start(mode))
}
function undo(){
  const g=game.value, run=()=>move('/undo',{requester:g.undo_for})
  if(g.winning_line.length)show('确认由'+color(g.undo_for)+'撤回获胜手？',run)
  else run()
}
watch(()=>game.value?.status,()=>{
  if(game.value?.next_stone===null){
    modal.value.close()
    result.value.showModal()
  }
},{flush:'post'})
onMounted(()=>start('pve',true))
</script>

<template>
<header><div class="bar">
  <div class="brand"><svg width="36" height="36" viewBox="0 0 36 36" fill="currentColor">
    <rect width="36" height="36" rx="10"/><path d="M11 5v26M25 5v26M5 11h26M5 25h26" stroke="#15302c" stroke-width="1.5"/>
    <circle cx="11" cy="11" r="5" fill="#122320"/><circle cx="25" cy="25" r="5" fill="#fff"/>
  </svg>弈境</div><span class="subtitle">五子棋</span>
  <button class="rules" @click="show()"><BookOpen/>游戏规则</button>
  <button class="icon" :title="sound?'关闭音效':'开启音效'" @click="toggleSound"><Volume2 v-if="sound"/><VolumeX v-else/></button>
  <button class="icon fullscreen" :title="full?'退出专注模式':'专注模式'" @click="full=!full"><Minimize v-if="full"/><Maximize v-else/></button>
</div></header>
<main v-if="game" :class="{full}">
  <section class="wood" aria-label="棋盘">
    <div class="grid">
      <template v-for="(_,i) in letters" :key="i">
        <span class="letter" :style="{left:i*100/14+'%'}">{{letters[i]}}</span>
        <span class="digit" :style="{top:i*100/14+'%'}">{{i+1}}</span>
      </template>
      <div class="cells" :class="{whiteTurn:game.next_stone===-1}">
        <button v-for="p in points" :key="position(p)" :aria-label="position(p)"
          :class="{star:['D4','L4','H8','D12','L12'].includes(position(p))}"
          :disabled="busy||game.status!=='human_turn'||!!game.board[p.row][p.col]" @click="play(p)">
          <i v-if="game.board[p.row][p.col]" class="stone"
            :class="{white:game.board[p.row][p.col]===-1,last:game.last_move&&position(game.last_move)===position(p),
            win:game.winning_line.some(([r,c])=>r===p.row&&c===p.col)}"></i>
        </button>
      </div>
    </div>
  </section>
  <aside>
    <nav><button v-for="(name,key) in modes" :class="{selected:key===game.mode}" :disabled="busy" @click="key!==game.mode&&restart(key)">
      <Users v-if="key==='pvp'"/><Bot v-else/>{{name}}</button></nav>
    <section class="panel">
      <div class="scene" aria-live="polite"><small><b></b>{{game.next_stone?'对局中':'已结束'}}</small>
        <h1>{{title}}</h1></div>
      <div class="players">
        <div class="player" v-for="s in [1,-1]" :class="{active:game.next_stone===s}">
          <i class="stone" :class="{white:s===-1}"></i>
          <strong>{{ai?(s===1?'我方':'混合 AI'):(s===1?'玩家一':'玩家二')}}</strong>
          <span>{{color(s)}}{{s===1?' · 先手':''}}</span><ChevronRight v-if="game.next_stone===s"/>
        </div>
      </div>
    </section>
    <section class="record panel">
      <div><History/>落子记录 <span>共 {{game.history.length}} 手</span></div>
      <div class="moves" v-if="game.history.length">
        <span v-for="m in game.history.slice(-4)" :key="position(m)" :title="sourceLabel(m)"><i class="stone" :class="{white:m.stone===-1}"></i>{{position(m)}}</span>
      </div>
      <p v-else>暂无落子</p>
    </section>
    <div v-if="ai && game.last_move?.stone===-1" class="origin" role="status">白棋 {{position(game.last_move)}} · {{sourceLabel(game.last_move)}}</div>
    <div v-if="error" class="warning">{{error}}<button v-if="waiting" @click="think">重试</button></div>
    <footer>
      <button :disabled="!game.undo_for||busy" @click="undo"><Undo2/>{{game.undo_for&&!ai?color(game.undo_for):''}}悔棋</button>
      <button class="primary" :disabled="busy" @click="restart(game.mode)"><RotateCcw/>重新开始</button>
    </footer>
  </aside>
</main>
<div class="empty" v-else>{{error||'正在准备棋盘…'}}<button v-if="error" @click="start('pve',true)">重试</button></div>
<dialog ref="result" class="result" aria-labelledby="outcome">
  <template v-if="game?.next_stone===null">
    <div class="medal"><Handshake v-if="game.status==='draw'"/><Trophy v-else/></div>
    <h2 id="outcome">{{title}}</h2>
    <p>
      <template v-if="game.winning_line.length">
        <i class="stone" :class="{white:game.last_move.stone===-1}"></i>
        {{color(game.last_move.stone)}} {{position(game.last_move)}} 成{{game.winning_line.length}}连
      </template>
      <template v-else>棋盘已满</template>
      · 共 {{game.history.length}} 手
    </p>
    <footer>
      <button @click="result.close()">查看棋盘</button>
      <button class="primary" :disabled="busy" @click="result.close();start(game.mode)"><RotateCcw/>再来一局</button>
    </footer>
  </template>
</dialog>
<dialog ref="modal">
  <button class="close" aria-label="关闭" @click="modal.close()"><X/></button>
  <h2>{{prompt||'游戏规则'}}</h2>
  <template v-if="!prompt">
    <p>棋盘为 15 × 15，黑方先手，双方轮流在空交叉点落下一子。玩家对决由两人同屏操作，人机对战由你执黑。</p>
    <p>横、竖或斜向连续五子及以上即胜，无禁手。棋盘下满无人获胜则和棋。红点标记最近一手。</p>
    <p>人机对战时，本地算法优先取胜或防守。其余回合由 DeepSeek 从候选点中选择，超过 4.5 秒或回复无效时由本地算法落子。</p>
    <p>只能撤回最近一步，不能连续悔棋。双人对局由最后落子方撤回。人机对战会一并撤回 AI 的回应，AI 获胜后无法悔棋。</p>
  </template>
  <template v-else><p>{{game?.next_stone?'当前对局将不会保留。':'撤回后将恢复对局。'}}</p>
    <footer><button @click="modal.close()">取消</button><button class="primary" @click="modal.close();confirmAction()">确认</button></footer>
  </template>
</dialog>
</template>
