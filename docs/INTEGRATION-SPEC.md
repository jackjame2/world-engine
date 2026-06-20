# 司命 SIMING × 世界引擎 Web —— 完全对接 · 冻结契约 (FROZEN SPEC)

> 这是多智能体协同实现的**唯一事实源**。每个智能体只写自己负责的文件,严格按本契约的接口/数据形状实现,**不得自行更改契约**。若发现契约缺陷,在返回里报告,不要擅自偏离(否则集成会断)。
> 目标:把 `world_engine/web` 从临时暗色界面**完全升级为司命 SIMING 设计系统的整机形态**(app-shell 左栏 + 顶栏 + 5 视图),零依赖、离线、不泄密、fail-closed。

## 0. 全局原则(所有智能体共同遵守)

- **零外部依赖 / 离线**:不引入 React、不连 CDN、不外链字体/图标。纯原生 ES + DOM。
- **fail-closed / 不泄密**:后端只投影玩家视角;**绝不**回传 `sealed` / `committed` 内容。边界之外只回**计数**,前端渲染为遮罩(？？？),永不含真实文本。
- **设计系统保真**:复用已 vendor 的 `siming/styles.css`(tokens)、`siming/kit.css`(视图布局)、`siming/components.css`(组件样式 sm-*)。组件 DOM 必须产出与 components.css 匹配的 class。
- **图标**:用内联 SVG(见 §4 `icon()`),不要 Phosphor `<i class="ph">`。设计系统明确允许替换图标集。
- **中文文案风格**:界面=无衬线;叙事=衬线;事实/id=等宽。verdict 用 PASS/REJECT 大写。间隔号「·」。无 emoji。

## 1. 文件与职责(各智能体分工)

| 文件 | 负责智能体 | 说明 |
|---|---|---|
| `world_engine/web/app.py` | **A·backend** | WebApp:扩展 state/command/reset 的 JSON(§3),活的本局指标,laws/knows/hidden/facts/checks 投影,全部 fail-closed。 |
| `world_engine/web/static/components.js` | **B·components** | `window.SM`:§4 全部组件工厂 + `el()` + `icon()`。产出 sm-* DOM。 |
| `world_engine/web/static/views.js` | **C·views** | `window.SK`:§5 app-shell + 5 视图,消费 §3 数据,调用 `window.SM`。 |
| `world_engine/web/static/app.js` | **D·app** | §6 启动/取数/状态/路由/事件/指标板/盖章;`window.SK` 渲染进 #root。 |
| `world_engine/web/static/index.html` | **D·app** | §7 外壳:link/script 顺序、#root。 |
| `world_engine/web/static/app.css` | **E·glue** | §8 少量胶水:夜主题应用、响应式断点、stamp 叠层定位、滚动条。 |
| `world_engine/web/static/siming/components.css` | (已由主控写好,勿动) | 组件样式,已就绪。 |
| `tests/test_web.py` | **A·backend** | 既有 14 测试必须继续全绿;新增字段不得破坏 `test_state_never_leaks_sealed`。可**新增**针对新字段的 no-leak 断言。 |

> 命名空间约定:组件挂 `window.SM`;视图挂 `window.SK`;app.js 自持状态,不污染全局(除 `window.__APP__` 调试可选)。加载顺序:components.js → views.js → app.js(见 §7)。

## 2. 引擎 API 配方(A·backend 必读;来自实测)

- 装配:`from world_engine.cli.play import build_engine, handle_command, HELP, PLAYER`。`eng = build_engine()`。
- **Engine 无 `.metrics`** —— 严禁 `eng.metrics`(会 AttributeError)。指标在 WebApp 层自行累计(§3.4)。
- 投影:`view = eng.epi.project(PLAYER)` → `WorldView(viewer_id, visible_self:Character, location_name:str|None, visible_others:list[Character], known_facts:list[Proposition], perceivable_now)`。`view.render()` → 文本。
- 快照:`snap = eng.canon.snapshot()` → `snap.locations: dict[id,Location]`, `snap.characters: dict[id,Character]`, `snap.items: dict[id,Item]`。
- `Character`: `id,name,persona,life(LifeStatus: .value=="alive"/"dead"),location_id,inventory:list[str],is_player,sealed`。
- `Location`: `id,name,connections:list[str],sealed?`。`Item`: `id,name,holder_id,location_id?,sealed`。
- `Proposition`: `subject:str, predicate:str, object`(str|int|bool|None);`.key()`→(s,p,o)。
- 知识(显著度/状态):`eng.epi.active_knowledge()` → `list[Knowledge]`,每个 `Knowledge(holder_id, proposition, status:KnowledgeStatus(.value "known"/"false_belief"/"forgotten"), salience:float[0..1])`。按 `holder_id==PLAYER` 过滤。
- 命令:`result, msg = handle_command(eng, raw)`。`result:TurnResult|None`,`msg:str|None`(`"__quit__"` / `HELP` / 解析提示)。
- `TurnResult`: `accepted:bool, render:str, npc_lines:list[(name,line)], violations:list[Violation(rule,severity,reason)], committed:list[Event]`。**无 `revelations`**(SimpleDirector 不揭示;前端 revelations 永远空)。
- 硬规则(世界律源):`from world_engine.validator.rules import DEFAULT_HARD_RULES`(6 条,`rule.name`)。
- sealed 演示桩:`char_traitor`(潜伏的背叛者,SQUARE,sealed=True)——必须永不出现在任何回传字段。

## 3. 后端 JSON 契约(A·backend 实现;C/D 消费)——**冻结**

### 3.1 `GET /api/state` 与每个 command 结果里的 `state` 字段,形状一致:
```json
{
  "world": {"title":"世界引擎","genre":"民国·荒村","turn":0,"seed":"…","provider":"StubProvider","director":true},
  "pov":   {"id":"char_player","name":"无名旅人","role":"玩家角色","initial":"无","tone":"seal","alive":true},
  "scene": {"place":"村口广场","time":"第 0 回合"},
  "render":"…投影文本…",
  "present":[{"id":"char_blacksmith","name":"铁匠老吴","initial":"铁","tone":"jade","role":"NPC"}],
  "exits":[{"id":"loc_smithy","name":"铁铺"}],
  "inventory":[{"id":"item_coin","name":"铜钱"}],
  "knows":[{"id":"k1","text":"你 · 持有 铜钱","salience":5,"state":"held"}],
  "hidden_count":1,
  "laws":[{"id":"epistemic_leak","kind":"认知","text":"不得泄漏认知边界之外的事"}],
  "facts":[{"k":"alive","subj":"无名旅人","v":"在世","state":"verified","turn":0}],
  "threads":[],
  "characters":[{"id":"char_blacksmith","name":"铁匠老吴","role":"NPC","initial":"铁","tone":"jade","alive":true,"loc":"村口广场","present":true,"pov":false}],
  "checks":[{"line":"环顾四周","verdict":"PASS","why":"无硬事实冲突","state":"verified"}],
  "metrics":{"turns":0,"player_rejections":0,"npc_lines":0,"npc_stalls":0,"hard_rejections":0,"breakage_session":0.0}
}
```
**字段语义与配方:**
- `world.title`="世界引擎";`genre`="民国·荒村"(自拟,合调性);`turn`=`eng.clock.turn`;`seed`=固定串如 `"we-m1-0001"`;`provider`=`eng.provider.__class__.__name__`;`director`=true。
- `pov`:来自 `view.visible_self`。`initial`=name[0]。`tone`="seal"(玩家)。`role`="玩家角色"。`alive`=`me.life.value=="alive"`。
- `scene.place`=`view.location_name`;`scene.time`=`f"第 {turn} 回合"`。
- `present`:`view.visible_others` → 每个 `{id,name,initial=name[0],tone:"jade",role:"NPC"}`。
- `exits`:当前 location.connections 中**非 sealed** 的地点 `{id,name}`。
- `inventory`:`me.inventory` 中**非 sealed** 物品 `{id,name}`。
- `knows`:由 `view.known_facts` 生成可读标签;对每个 Proposition 用 `.key()` 在 `active_knowledge()`(holder==PLAYER)里查 salience/state;查不到则 `salience=1.0,state="known"`(可感知事实)。映射:`level=max(1,round(salience*5))`(0..5);`state`: known→"held", forgotten→"forgotten", false_belief→"fading"。`text` 用 §3.3 标签格式。`id` 用 `s|p|o` 串。
- `hidden_count`:玩家当前地点内 **sealed 角色 + sealed 物品** 的总数(仅计数,**不含任何文本**)。
- `laws`:`DEFAULT_HARD_RULES` 映射(§3.2)。
- `facts`:从 snapshot 合成的**非 sealed** 权威事实:每个非 sealed 角色 → `{k:"alive",subj:name,v:("在世"/"亡"),state:("verified"/"rejected"),turn}` 与 `{k:"loc",subj:name,v:loc_name,state:"verified",turn}`;每个非 sealed 且有 holder 的物品 → `{k:"holds",subj:holder_name,v:item_name,state:"verified",turn}`。`turn`=当前回合。
- `threads`:`[]`(SimpleDirector 无伏线;前端据空显示诚实说明)。
- `characters`:**非 sealed** 全角色名册:`{id,name,role:("玩家角色" if is_player else "NPC"),initial,tone:("seal" if is_player else "jade"),alive,loc:loc_name_or_"？",present:(在玩家当前地点),pov:(id==PLAYER)}`。
- `checks`:WebApp 维护的**最近 ≤6 条**核对记录环(§3.4)。
- `metrics`:本局活指标(§3.4)。

### 3.2 laws 映射(A·backend 硬编码此表,key=rule.name):
```
epistemic_leak  → kind="认知", text="不得泄漏认知边界之外的事(对话/断言)"
epistemic_reach → kind="认知", text="对他人的状态变更须在你的感知范围内(存在且同地)"
life_status     → kind="生死", text="死者不可再行动或说话"
location        → kind="位置", text="移动目标须存在且与当前地相邻"
possession      → kind="持有", text="给出的物品须确实在你手上"
timeline        → kind="时序", text="引用的回合不得早于 0 或晚于当前(不剧透未来)"
```
顺序按 DEFAULT_HARD_RULES。若出现表中没有的 rule.name,kind="规则",text=rule.name。

### 3.3 knows 标签格式(可读、简短):
- subj 解析为实体名(characters/items),subj==PLAYER 显示"你"。
- predicate=="location" → `"{subj} · 身处 {objName}"`(obj 解析为地点名)
- predicate=="status" → `"{subj} · " + ("在世" if obj=="alive" else "已故")`
- predicate=="holds" → `"{subj} · 持有 {objName}"`(obj 解析为物名)
- predicate 以 "relation:" 开头 → `"{subj} · 关系:{predicate去前缀} {obj}"`
- 其它 → `"{subj} · {predicate} {obj}"`

### 3.4 本局活指标 + 核对环(WebApp 内部状态;reset 清零):
WebApp 维护:`_metrics = {"turns":0,"player_rejections":0,"npc_lines":0,"npc_stalls":0,"hard_rejections":0}`;`_checks=[]`(deque/list,保留最近 6)。
每次 command 产生 `TurnResult` 时(type=="turn"):
- `turns += 1`
- `npc_lines += len(result.npc_lines)`
- `npc_stalls += max(0, len(present_others) - len(result.npc_lines))`
- `hard = [v for v in result.violations if v.severity=="hard"]`;`hard_rejections += len(hard)`
- 若 `not result.accepted`:`player_rejections += 1`
- 推一条 check:`{"line": 玩家这条命令的简述, "verdict": ("PASS" if result.accepted else "REJECT"), "why": (hard[0].reason if hard else ("无硬事实冲突" if result.accepted else "被引擎挡下")), "state": ("verified" if result.accepted else "rejected")}`
- `breakage_session`(导出时算):被接受却仍含硬违规的回合占比 = (accepted 且 hard 非空 计数)/turns;**设计上恒为 0**(fail-closed 的证明)。需另存一个计数器 `_breakage_hits` 累加 `accepted and hard`。
`metrics` 导出 = `{turns,player_rejections,npc_lines,npc_stalls,hard_rejections, breakage_session: (_breakage_hits/turns if turns else 0.0)}`。

### 3.5 command 结果(每个 POST /api/command):
```json
{"type":"turn","accepted":true,"verdict":"pass","render":"…","npc_lines":[{"name":"铁匠老吴","line":"…"}],
 "revelations":[],"violations":[{"rule":"location","severity":"hard","reason":"…"}],"state":{…§3.1…}}
```
- `type`∈ turn|notice|help|error|quit|noop|reset。
- `verdict`: type=="turn" 时 = "pass" if accepted else "reject";否则缺省 null/不含。
- notice/help/error:含 `"text"`。
- 始终带刷新后的 `"state"`(reset 与 noop 也带)。
- 维持现有路由:`GET /`、`GET /static/<path>`(支持子目录,已实现)、`GET /api/state`、`POST /api/command`、`POST /api/reset`。

## 4. components.js —— `window.SM`(B·components 实现)——**冻结接口**

通用:
- `SM.el(tag, props?, ...children)`:创建元素。props 支持 `class`(字符串)、`text`、`html`(谨慎,仅内部可信)、`onClick`/`onInput`/`onKeyDown`(绑定事件)、`attrs`(对象→setAttribute)、`style`(对象)、`title`、`dataset`。children 可为 Node / 字符串 / null(忽略) / 数组。返回 Element。
- `SM.icon(name, {size=18, fill=false})`:返回内联 `<svg>` Element(currentColor)。**至少**支持:`snowflake,eye,eye-slash,book-open,archive,users,globe,scroll,lock,brain,quotes,walk,arrow-up,gear,plus,refresh,sign-in,check,cloud,trash,pencil,book-bookmark`。未知名 → 一个小圆点 svg。简洁线性风格即可(非 Phosphor 原样)。
- `SM.clear(node)`:清空子节点(可选工具)。

组件工厂(均返回 Element,DOM/class 必须匹配 components.css):
- `SM.Seal({preset,glyph,en,tone,size="md",rotate=-8,pressed=false})` → `<span class="sm-seal sm-seal--{size} sm-seal--{tone}[ sm-seal--pressed]" style="transform:rotate(Ndeg);--rot:Ndeg"><span class="sm-seal__gly">…</span>[<span class="sm-seal__en">…</span>]</span>`。preset: pass={核验,CONSISTENT,pass} / reject={驳回,CONTRADICTION,reject} / director={导演,DIRECTOR,director}。tone 默认随 preset,否则 "reject"。
- `SM.FogVeil({children,veiled=true,reveal=false,label="边界之外",block=false})` → `<span class="sm-veil sm-veil--on|off[ sm-veil--reveal][ sm-veil--block]"><span class="sm-veil__content">…children…</span><span class="sm-veil__cover" aria-hidden="…"><span>label</span></span></span>`。
- `SM.KnowledgeMeter({label,level=3,total=5,state="held",tag})` → `<div class="sm-know sm-know--{state}"><div class="sm-know__top"><span class="sm-know__label">…</span><span class="sm-know__tag">…</span></div><div class="sm-know__bar" role="meter" aria-valuenow aria-valuemax>total×<span class="sm-know__seg[ sm-know__seg--on]"></span></div></div>`。lit=state=="forgotten"?0:clamp(level,0,total);tag 缺省: forgotten→"已淡忘", fading→"待重估", else `lit/total`。
- `SM.FactChip({label,value,state="neutral",dot=true})` → `<span class="sm-fact sm-fact--{state}">[dot]<span class="sm-fact__dot">][label]<span class="sm-fact__k">]<span class="sm-fact__v">{state=="hidden"?"？？？":value}</span></span>`。
- `SM.Avatar({name,size="md",square=false,tone="default",pov=false,verified=false})` → `<span class="sm-avatar sm-avatar--{size}[ sm-avatar--square][ sm-avatar--{tone}]" title=name><span>{initials}</span>[ring][pov]</span>`。initials=name.slice(0, square?2:1)||"?"。
- `SM.Badge({tone="neutral",dot,mono,square,text/children})` → `<span class="sm-badge sm-badge--{tone}[ --dot][ --mono][ --square]">…</span>`。
- `SM.Button({variant="primary",size="md",block,loading,disabled,leftIcon,rightIcon,text/children,onClick,type="button"})` → `<button class="sm-btn sm-btn--{variant} sm-btn--{size}[ --block]">[spinner][leftIcon][<span>text</span>][rightIcon]</button>`。
- `SM.IconButton({label,size="md",variant="plain",disabled,children/icon,onClick})` → `<button class="sm-iconbtn sm-iconbtn--{size}[ --{variant}]" aria-label=label>…</button>`。
- `SM.Switch({checked,onChange,label,disabled})` → `<label class="sm-switch[ --disabled]"><input type=checkbox role=switch …><span class="sm-switch__track"><span class="sm-switch__thumb"></span></span>[<span>label</span>]</label>`。onChange(e)。
- `SM.Tabs({items:[{id,label,count}],value,onChange})` → `<div class="sm-tabs" role=tablist>buttons.sm-tab[aria-selected]</div>`。
- `SM.Card({variant="default",eyebrow,title,action,footer,children,bodyClass})` → `<div class="sm-card[ sm-card--{variant}]">[hd:eyebrow+title+action][<div class="sm-card__body">children</div>][foot]</div>`。
- `SM.Field({label,mono,size="md",placeholder,value,leftAdorn,rightAdorn,onInput,onKeyDown,id,...})` → §components.css `.sm-field`/`.sm-input-wrap`/`.sm-input` 结构(本项目主要用 play 控制台的自定义输入,Field 仅备用)。

## 5. views.js —— `window.SK`(C·views 实现)——复用 kit.css 类

所有视图函数签名:`SK.<View>(state, actions) -> Element`。`actions`(由 app.js 提供):
- `actions.nav(viewId)` 切视图;`actions.command(raw)` 跑命令(返回 Promise);`actions.reset()`;`actions.think(text)`(本地私念,不走后端);`actions.setMode(m)`;`actions.getMode()`;`actions.toggleDirector(bool)`。
- play 还需:`actions.log`(数组,叙事条目 {who,name,text,mode,you,kind,reason});app.js 维护并在 command 后追加。

视图清单(kit.css class 前缀已知):
- `SK.AppShell(state, actions, activeId, dark, contentEl)` → `.sk-app[ theme-night sk-app--dark]` 含 `.sk-rail`(品牌 seal SVG 30px + "司命" 字 + 5 导航 `.sk-rail__item[.is-active]`:world 世界/play 对局/codex 档案馆/char 角色/director 导演,各带 icon;director 带 `.sk-rail__pip`;脚 `.sk-rail__foot` 作者 Avatar) + `.sk-main`(`.sk-top`:`<h1>world.title</h1>` + genre Badge + `第 N 回合`(b 等宽)+ `seed …` + 导演 Switch + 设置 IconButton + **重开** IconButton/Button(refresh icon,onClick actions.reset);`.sk-content` 装 `contentEl`)。play 时 dark=true。
- `SK.WorldView(state,actions)` → `.wd`:`.wd-hero`(seal.svg 76px + 标题"世界引擎" + 一段理念文 + `.wd-pov` 透过 {pov.name} 的眼睛 + 两个 Button:进入对局(nav play)/查看档案(nav codex)) + `.wd-stats`(4 格:回合/在册角色 characters.length/硬事实 facts.length/世界律 laws.length)。
- `SK.PlayView(state,actions)` → `.pv`:左 `.pv-read`(`.pv-scene`:snowflake + place + · + time + `.pv-scene__pov` 透过 {pov.name} 的眼睛;`.pv-log`:遍历 actions.log 渲染 narr/say/act/think 条目,人物 say 用 Avatar + `.pv-say__text`,think 用 `.pv-think`;`.pv-console`:Avatar(pov,md) + "你此刻是 {pov.name}" + "{role} · {hidden_count} 项在你边界之外" + `.pv-modes`(说/做/想 三 `.pv-mode[.is-active]`)+ `.pv-field.pv-field--{mode}`(`.pv-field__badge` 字 + `.pv-input` 输入 + `.pv-send` 推进 按钮);`.pv-stamp` 叠层在 command 后由 app.js 控制) + 右 `.pv-side`(头 Avatar+name+role;`你所知道的` 段 → knows 映射 KnowledgeMeter;`边界之外 · 不可见` 段 → hidden_count 个 FactChip(state=hidden);`世界律` 段 → laws 渲染 `.pv-law`(lock icon + text + `.pv-law__kind`))。
  - 输入提交:mode=say → `actions.command("say "+text)`;mode=act → `actions.command(text)`(原样,后端解析 go/give/对话);mode=think → `actions.think(text)`(仅本地 pv-think,不调后端,显示私念盖章)。Enter 提交。快捷:可在 console 上方放 `去 X` / 环顾四周(可选)。
- `SK.CodexView(state,actions)` → `.cx`(2 列):左列 Card(ledger,"硬事实·权威") 内 `.cx-facts` 用 facts→FactChip(label=k,value=`{subj} = {v}`,state) + Card("伏线·埋下的线") 内若 threads 空显示诚实说明"本局导演为 SimpleDirector,暂无伏线编排(StoryDirector 接线后此处亮起)";右列 Card(seal,"一致性核对·盖章入册") 内 `.cx-checks` 用 checks→`.cx-check.cx-check--{state}`(verdict icon + line + why) + Card(sunken) `.cx-checker`(Seal director sm + "谁来核对这个核对者?" + 说明:能变成硬规则的都变成硬规则)。
- `SK.CharacterView(state,actions)` → `.cv`:左 `.cv-list`(characters→`.cv-card[.is-active]`:Avatar + name + role + POV Badge 或色点) + 右 `.cv-dossier`(选中角色:头 Avatar+name+role+blurb;`.cv-doss__facts` alive/loc FactChip;`.cv-grid` 两 Card:"认知集合·TA 知道什么"(若是玩家→knows 的 KnowledgeMeter;否则诚实显示"他者认知边界外·不可见");"边界之外·TA 看不见什么"(玩家→hidden_count 个 hidden FactChip;否则"（已过滤）"))。注:非玩家角色的 knows/hidden 后端不提供(不泄密),据此诚实留白。
- `SK.DirectorView(state,actions)` → `.wd`:`.rl-head`(`.rl-cloudpill` 云端 LLM 执行 + h2 "导演 · 世界律" + 说明 + `.rl-status` 执行中·第 N 回合) + `.rl-rules`(`.rl-rules__top`:scroll icon + "世界律 · 引擎内置" + count) + `.rl-list`(laws→`.rl-rule`:`.rl-rule__kind` + text + `.rl-rule__tag` "硬规则" + lock 图标,**只读,不可增删**) + `.rl-note`(cloud-check icon + "能变成硬规则的都变成硬规则,核对从『靠感觉』变成『在不在集合里』")。

## 6. app.js(D·app 实现)
- 启动:`GET /api/state` → 存 `state`;`active="world"`;`mode="say"`;`log=[]`(play 叙事);首条系统提示 + 初始 render 推入 log。
- 渲染:`render()` 重建 AppShell(active, dark=active==="play")并把当前视图渲染进 `.sk-content`,挂到 `#root`(整体替换)。渲染后:若 play,聚焦 `.pv-input`、`.pv-log` 滚到底。
- `actions.command(raw)`:禁并发(busy 锁);POST `/api/command`;把玩家输入推 log(player 条目);依结果推 log(narration/npc/notice/error);更新 `state`;若 type=="turn" 调 `showStamp(verdict, cap)`(在 .pv-read 叠 `.pv-stamp` + Seal,~1.4s 后移除);`render()`。
- `actions.think(text)`:仅本地推一条 think 条目 + 私念盖章(`showStamp("director"?` 否 —— 用一个中性盖章 cap "私念 · 仅你可见",可用 Seal preset=director size=lg 或不盖章只加条目);不调后端,不前进回合。
- `actions.reset()`:POST `/api/reset`;清 log;重置 state;render。
- 死亡:`state.pov.alive===false` → play 输入禁用 + 占位"你已不在人世……(重开)"。
- 错误:fetch 异常 → log error "与世界失联了(…)"。

## 7. index.html(D·app)
```html
<!doctype html><html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>司命 SIMING · 世界引擎</title>
<link rel="stylesheet" href="/static/siming/styles.css">
<link rel="stylesheet" href="/static/siming/kit.css">
<link rel="stylesheet" href="/static/siming/components.css">
<link rel="stylesheet" href="/static/app.css">
</head><body>
<div id="root"></div>
<script src="/static/components.js"></script>
<script src="/static/views.js"></script>
<script src="/static/app.js"></script>
</body></html>
```
(注:旧 `style.css` 不再被 index.html 引用;可保留文件或交由 E 处理。)

## 8. app.css(E·glue)
- 仅放 kit.css/components.css 未覆盖的少量胶水:
  - `#root, .sk-app{height:100vh}` 确保铺满;`html,body{margin:0;height:100%}`。
  - `.pv-read{position:relative}` 确保 `.pv-stamp` 叠层定位(kit.css 已设则免)。
  - **响应式**(SIMING 参考整机偏定宽,这里补上):窄屏 `@media (max-width: 900px)`:`.sk-rail` 收成横向顶部条或隐藏文字(保留图标);`.pv` 改单列(`.pv-side` 移到下方或可折叠);`.cx`/`.cv-grid` 单列;`.sk-top` 允许换行。`@media (max-width: 560px)` 进一步缩。目标:手机可用、不溢出。
  - 自定义滚动条(暖色,低调),与原 style.css 一致风格但用 token 色。
  - 不得重定义 token 或 sm-* 组件(避免与 components.css 冲突);只做布局/响应式/夜主题应用细节。
- **减动效**:tokens/effects.css 已含 `prefers-reduced-motion` 把时长清零;E 无需重复,但任何新增动画须尊重它。

## 9. 验收门槛(VERIFY 阶段据此)
1. `python -m pytest`(worktree)全绿,**含** `test_state_never_leaks_sealed`;新增 no-leak 断言覆盖 knows/facts/characters/hidden 不含"潜伏的背叛者"/sealed。
2. 起服 `python -m world_engine.web.server` → `/` 200;`/api/state` 含 §3.1 全字段;5 视图可切换、可渲染。
3. 视觉:主操作色=朱砂(非金);近方圆角;暖墨;seal 印记 logo;play 夜主题;说/做/想 控制台;POV 三段侧栏;盖章动画。
4. 边界:任意命令后 `/api/state` 与 command 回包均不含 sealed 文本(仅 hidden_count 计数)。
5. 响应式:桌面三栏、窄屏单列,无溢出。
6. 离线:不请求任何外部 URL(无 CDN/字体外链)。
