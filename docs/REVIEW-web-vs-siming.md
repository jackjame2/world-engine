# 验证与测试报告 · Web UI 进度 × 司命 SIMING 设计系统

- 日期:2026-06-20
- 被验对象:「另一个进度」= worktree `trusting-raman-4f0c9d` 的 Web UI(`world_engine/web/`),
  其 `docs/progress/WEB.md` 声明「前端 UI 完成」,212 测试全绿(实测复现:212 passed)。
- 基准:`司命 SIMING — Design System (Remix).zip`(tokens / core+world 组件 / guidelines / `ui_kits/siming` 参考整机)。
- 方法:源码逐文件比对(两侧 CSS/HTML/JS 全文)+ 真起服务实测命令闭环 + 浏览器三宽截图 + 跑全量测试。
- 说明:被验进度处于**未提交工作树**状态(WEB.md 判「完成」);本报告反映该快照。

---

## 结论速览

**Web UI 是一个合格、自包含、性能极佳的 M1 可玩界面;但它与 SIMING 设计系统基本「未对接」——
只有「中式·墨色·暗夜」的气质相似,没有任何 token / 组件 / 字体 / 信息架构层面的实际接入。**
它显然先于(或独立于)设计系统构建(WEB.md 全文未提 SIMING)。因此本报告的「偏差」绝大多数
不是「对接得不好」,而是「尚未对接」。引擎理念(fail-closed / 防泄密 / 写不崩)反而落实得相当好。

| 验收面 | 判定 |
|---|---|
| 视觉元素匹配度 | ❌ 低(主色语义反转 + 冷蓝 vs 暖墨 + 大圆角 vs 近方 + 非品牌字/印记) |
| 交互逻辑一致性 | ⚠ 骨架方向一致;但「说/做/想」控制台、盖章裁决、POV 三段式侧栏缺席 |
| 响应式适配 | ✅ Web 有 820px 断点(反而优于 SIMING 参考整机的定宽) |
| 功能完整性 | ✅ M1 闭环完整;⚠ 认知边界/记忆/导演秘密无 UI 承载 |
| 用户体验流畅性 | ✅ 基础扎实;⚠ 叙事字号偏小、无减动效、无裁决仪式 |
| 性能指标 | ✅ 首屏 2.8KB/~2.5ms,命令往返 1.5–4ms(Stub) |
| 业务目标(写不崩) | ✅ 崩坏率看板上 UI(亮点);⚠ 其余卖点未上 UI |

---

## 一、对接验证

### 1.1 视觉元素匹配度(偏差表)

| 维度 | SIMING 规范 | Web 实现 | 判定 |
|---|---|---|---|
| 主品牌/主操作色 | 朱砂 seal `#B53A2A`(夜 `#D2533C`),**唯一强调色** | 金/琥珀 `#c8a45c` 渐变做主按钮/标题/聚焦 | ❌ 语义反转:金/琥珀在 SIMING 仅是「导演之手」次级色 |
| 基调与阴影 | 暖墨 `#1A1611`「绝不纯黑」;阴影 `rgba(26,22,17,…)`「绝不发蓝/发亮」 | 冷蓝近黑 `#0e1116` + 蓝色装饰径向渐变 `#1a2230` + 纯黑阴影 `rgba(0,0,0,.45)` | ❌ 冷/蓝/亮,违背 warm-never-blue |
| 验证色(青玉) | jade `#2E6E5B`/`#4FA083` | `#7fb89a`(更浅、偏色) | ⚠ 近似非规范 |
| 隐藏/边界色(雾) | fog `#6F7682`,认知边界核心视觉 | 无 fog 概念 | ❌ 缺失 |
| 圆角 | 近方形 2/4/7px「档案,非应用商店」 | 9/11/14/999px 大圆角 | ❌ 恰是 SIMING 反对的 app-store 观感 |
| 字体 | 三声部 Noto Serif SC / Noto Sans SC / IBM Plex Mono | 系统字体(Songti/SimSun + system-ui),无 mono「事实」声部 | ⚠ 离线取舍可理解,但丢品牌字与「事实」声部 |
| Logo/印记 | 圆形印章(被认知边界一分为二)`assets/seal.svg` | 金色圆角方块 + 「世」字 | ❌ 品牌标识不一致 |
| 间距 | 8px 节奏 + token | 自定义像素(14/18/22),未用 token | ⚠ 节奏接近、未用 token |

### 1.2 组件保真度

SIMING 供:core(Button/IconButton/Input/Badge/Switch/Tabs/Avatar/Card/Dialog)+ **world 签名组件**
(FactChip/FogVeil/KnowledgeMeter/Seal)。Web 实现:零 React、零 SIMING 组件,全手写 div/ul/button。
**四个签名世界组件全部缺席**:

- **Seal(盖章裁决 + ease-seal 落章 + 2px 模糊压暗)** —— 产品「心脏视觉」。Web 用红色左边框文本块表「驳回」,无盖章仪式。
- **FogVeil(边界之外斜纹遮罩 + hover 揭示)** —— 认知边界的核心视觉语言,缺失。
- **KnowledgeMeter(记忆显著度 held/fading/forgotten)** —— 缺失。
- **FactChip(本地真值单元)** —— 缺失(Web 的 chip 是普通胶囊,语义不同)。

### 1.3 交互逻辑一致性

- **化身控制台 说/做/想(say/act/think)** —— SIMING 称「产品的心脏」:不是「打提示词」,而是以角色身份说/做/想(想=私念不出口,强化边界)。Web 只有单一文本框「行动」,**三模态缺席**。
- **盖章裁决反馈** —— SIMING 裁决落定用 Seal 盖章;Web 用文本条,无情绪锚点。
- **POV 侧栏(你所知道的 / 边界之外 / 世界律)** —— SIMING Play 视图签名信息架构;Web 侧栏是引擎状态(此地/在场/去向/随身/核对看板),功能强但不表达「认知边界」三段式。
- 一致处:命令式输入 + 即时叙事流 + 出口快捷(「去 X」)——交互骨架方向一致。

### 1.4 响应式适配

- Web:`@media (max-width:820px)` → 单列、面板上移、隐藏副标题;移动端可用(已截图验证 800px 与 375 区间)。
- SIMING `ui_kits/siming/kit.css`:基本桌面定宽(`height:100vh`、rail 204px、多处定宽),**响应式弱**。
- 判定:此项 **Web 反优于 SIMING 参考整机**;但因结构不同(Web 2 列 vs SIMING 5 视图 app-shell),不能称「按 SIMING 规范做了响应式」。

### 1.5 一句话对接判定

> 视觉 / 结构 / 组件三层,实际对接度 ≈ 0:无 `@import styles.css`,未用一个 token、一个组件。
> 两者只共享「中式·墨色·暗夜」气质方向。**这是「尚未对接」,不是「对接失败」。**

---

## 二、设计理念达成测试

### 2.1 功能完整性
- ✅ M1 闭环完整:look / go / say / give / help / 重开,全部实测跑通。
- ✅ fail-closed:非法/不可识别 → notice/reject,不掀翻世界。
- ✅ 防泄密:`/api/state` 仅回玩家视角投影,sealed/committed 绝不外泄(`test_state_never_leaks_sealed` 钉死 + 实测未见暗桩)。
- ⚠ 产品级理念表达不完整:认知边界、记忆与遗忘、导演/秘密、世界律——SIMING 视为「脊柱」,UI 上要么只剩一行「你知道的事:N 条」,要么没有。**根因之一:后端 API 太窄**(不吐 knowledge/hidden/laws/threads/modes),前端想画也喂不到数据。

### 2.2 用户体验流畅性
- ✅ autofocus、回车提交、忙碌禁用、出口快捷条、`aria-live` 叙事区——基础扎实。
- ⚠ 无 `prefers-reduced-motion`(SIMING 强制);叙事正文 16px/1.7,SIMING 规定夜读 21–24px/1.95(沉浸差一档);裁决无仪式感。

### 2.3 性能指标
- 极佳:首屏 2.8KB / ~2.5ms;命令往返 1.5–4ms(Stub)。纯 stdlib + 原生 DOM,启动/内存成本极低,无性能风险。
- 真实 LLM 下往返由模型决定(与前端无关);前端单写者 RLock 串行,符合「单写者事务」。

### 2.4 业务目标(「写不崩」卖点)
- 引擎层:✅ **崩坏率看板(实测 0%)+ 软核对触发率 + 硬核对打回数直接上 UI** —— 与卖点最契合的亮点,把「写不崩」变成可见指标。
- 产品层:⚠ SIMING 主张「造世界 + 公平地活在里面 + 认知边界/记忆/导演秘密」。当前 UI 只兑现「活在里面(可玩闭环)」+「写不崩(指标)」;认知边界可视化、记忆显著度、导演秘密择机揭示等 demo 卖点无 UI 承载(引擎能力已具备)。

---

## 三、问题清单(按严重度)

**P0 — 阻断「对接」目标**
1. 完全未引入 SIMING 设计系统(无 token/组件/字体);主操作色用了 SIMING 的次级语义色(金/琥珀),与品牌印章红冲突。
2. 四个签名世界组件(Seal/FogVeil/KnowledgeMeter/FactChip)与 说/做/想 控制台全部缺席——正是 SIMING 区别于「普通文字 AI」的识别点。

**P1 — 理念表达**
3. 后端 API 不暴露 认知/隐藏/世界律/线索/模态 数据 → SIMING 的 POV 侧栏与世界组件即便接入也无数据可喂。
4. 信息架构为单视图,缺 app-shell 左栏 + 5 视图(世界/对局/档案馆/角色/导演),只兑现「对局」。

**P2 — 规范细节**
5. 圆角(大 vs 近方)、阴影(纯黑亮 vs 暖低)、背景(蓝冷渐变 vs 暖墨无装饰)、字号(叙事偏小)、缺 `prefers-reduced-motion`。
6. Logo 用「世」字方块,非 SIMING 圆形印记。

**非问题(澄清,避免误判)**
- git-bash/curl 直发中文命令出现 `「??」` 是**终端编码假象**,服务端 UTF-8 正常(Python/浏览器实测通过)——不是 bug。
- 响应式上 Web 优于 SIMING 参考套件,不算缺陷。

---

## 四、优化建议(分阶段、可执行)

**阶段 0 · 先定方向(半天)**
Web 要「对接 SIMING」还是「保持独立轻量」?二者都正当。若对接 → 走下列阶段;若保持独立 → 把阶段 1 视觉清单择优采纳即可。

**阶段 1 · 低成本拉近视觉(~0.5–1 天,纯前端)**
- 引入 `tokens/*.css`(可删 Google Fonts 那行保持离线,字体走系统回退),把 style.css 硬编码改成语义变量:主色→`--accent`(朱砂)、验证→`--verified`(青玉)、隐藏→`--hidden`(雾)、圆角→`--radius-sm/md/lg`、阴影→`--shadow-1..3`、夜主题加 `.theme-night`。
- 叙事正文 → 21–24px / 1.9–1.95;加 `prefers-reduced-motion`;Logo 换 `assets/seal.svg`。

**阶段 2 · 接入签名组件 + 控制台(~2–4 天,需后端配合)**
- 后端 `/api/state` 扩字段(仅投影、保持 fail-closed):`knows[]`(text+salience+state)、`hidden[]`、`laws[]`、可选 `threads[]`;`/api/command` 在已有 `violations`/`revelations` 上补 `verdict`(pass/reject)供盖章。
- 前端接 SIMING 的 Seal(裁决盖章)、FogVeil(边界之外)、KnowledgeMeter(你所知道的)、FactChip;侧栏改 POV 三段式。
- 化身控制台加 说/做/想 三模态。

**阶段 3 · 完整产品形态(按需)**
- 按 SIMING app-shell 加左栏 + 档案馆/角色/导演视图(消费引擎已有的 facts/threads/checks/secrets)。

**落地取舍**
- 拉 React/Babel/Phosphor CDN 与「零依赖离线」原则冲突。建议二选一:(a) 把 SIMING 组件按需移植成原生 JS(保留离线);(b) 接受一次性本地 vendored 打包(`_ds_bundle.js` + 字体子集本地化),不走 CDN。
