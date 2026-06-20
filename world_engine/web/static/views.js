// 司命 SIMING × 世界引擎 — views.js
// window.SK：app-shell + 5 视图。消费 §3.1 的 state JSON,调用 window.SM.* 组件与 SM.el。
// 纯原生 ES,无模块、无外部依赖、离线、fail-closed、不泄密。
// 加载顺序:components.js → views.js → app.js(本文件假定 window.SM 已就绪)。
"use strict";

(function () {
  var SM = window.SM;
  // SM 兜底:若组件库未加载,退化为最小实现,保证页面不至于整体崩溃。
  var el = (SM && SM.el) ? SM.el : function (tag, props) {
    var node = document.createElement(tag);
    var rest = Array.prototype.slice.call(arguments, 2);
    if (props && typeof props === "object") {
      if (props.class) node.className = props.class;
      if (props.text != null) node.textContent = props.text;
    }
    (function add(ch) {
      if (ch == null || ch === false) return;
      if (Array.isArray(ch)) { ch.forEach(add); return; }
      node.appendChild(ch.nodeType ? ch : document.createTextNode(String(ch)));
    })(rest);
    return node;
  };
  function icon(name, opts) {
    if (SM && SM.icon) return SM.icon(name, opts);
    return el("span", { class: "sk-ico-fallback" });
  }

  // ——— 印记 SVG(几何来自 siming/assets/seal.svg;内联,不外链) ———
  // 着色印记:朱砂全彩(hero / 品牌)。
  function sealSVG(size) {
    var ns = "http://www.w3.org/2000/svg";
    var holder = document.createElement("div");
    holder.innerHTML =
      '<svg width="' + size + '" height="' + size + '" viewBox="0 0 100 100" fill="none" ' +
      'xmlns="' + ns + '" role="img" aria-label="司命 SIMING">' +
      '<defs><clipPath id="sk-disc-' + size + '"><circle cx="50" cy="50" r="35"></circle></clipPath></defs>' +
      '<circle cx="50" cy="50" r="45.5" stroke="#B53A2A" stroke-width="3"></circle>' +
      '<g clip-path="url(#sk-disc-' + size + ')">' +
      '<rect x="13" y="54" width="74" height="35" fill="#B53A2A"></rect>' +
      '<line x1="22" y1="65" x2="78" y2="65" stroke="#FBF7EE" stroke-width="2" opacity="0.55"></line>' +
      '<line x1="22" y1="73" x2="78" y2="73" stroke="#FBF7EE" stroke-width="2" opacity="0.55"></line>' +
      '<line x1="22" y1="81" x2="64" y2="81" stroke="#FBF7EE" stroke-width="2" opacity="0.55"></line>' +
      '</g>' +
      '<line x1="14" y1="50" x2="86" y2="50" stroke="#B53A2A" stroke-width="3"></line>' +
      '<circle cx="50" cy="33" r="6.5" stroke="#B53A2A" stroke-width="3"></circle>' +
      '</svg>';
    return holder.firstChild;
  }
  // currentColor 印记(品牌字旁的小印,继承文字色)。
  function sealMark(size) {
    var ns = "http://www.w3.org/2000/svg";
    var holder = document.createElement("div");
    holder.innerHTML =
      '<svg width="' + size + '" height="' + size + '" viewBox="0 0 100 100" fill="none" ' +
      'xmlns="' + ns + '" role="img" aria-label="司命">' +
      '<defs><clipPath id="sk-discm-' + size + '"><circle cx="50" cy="50" r="35"></circle></clipPath></defs>' +
      '<circle cx="50" cy="50" r="45.5" stroke="currentColor" stroke-width="3"></circle>' +
      '<g clip-path="url(#sk-discm-' + size + ')"><rect x="13" y="54" width="74" height="35" fill="currentColor"></rect></g>' +
      '<line x1="14" y1="50" x2="86" y2="50" stroke="currentColor" stroke-width="3"></line>' +
      '<circle cx="50" cy="33" r="6.5" stroke="currentColor" stroke-width="3"></circle>' +
      '</svg>';
    return holder.firstChild;
  }

  // ——— 小工具 ———
  function txt(s) { return document.createTextNode(s == null ? "" : String(s)); }

  // knows.state → KnowledgeMeter 的 state(已与 §3 对齐:held/forgotten/fading 透传)。
  function meterState(s) {
    if (s === "held") return "held";
    if (s === "forgotten") return "forgotten";
    if (s === "fading") return "fading";
    return "held";
  }
  // facts/checks 的 state → FactChip/cx-check 的 state。
  function factState(s) {
    if (s === "verified") return "verified";
    if (s === "rejected") return "rejected";
    if (s === "pending") return "pending";
    if (s === "hidden") return "hidden";
    return "neutral";
  }

  // 构造一个 <select>(沙盒编辑的下拉:导演律种类 / 连接场景 / 角色落点)。
  function buildSelect(opts, current) {
    var sel = el("select", { class: "rl-select" });
    (opts || []).forEach(function (o) {
      var op = el("option", { attrs: { value: o.value } }, o.label);
      if (current != null && o.value === current) op.setAttribute("selected", "selected");
      sel.appendChild(op);
    });
    return sel;
  }

  // =====================================================================
  // AppShell(state, actions, activeId, dark, contentEl)
  // =====================================================================
  function AppShell(state, actions, activeId, dark, contentEl) {
    var world = (state && state.world) || {};
    var nav = [
      { id: "world", label: "世界", icon: "globe" },
      { id: "play", label: "对局", icon: "walk" },
      { id: "codex", label: "档案馆", icon: "book-open" },
      { id: "char", label: "角色", icon: "users" },
      { id: "director", label: "导演", icon: "scroll", pip: true }
    ];

    var navItems = nav.map(function (n) {
      var children = [icon(n.icon, { size: 19 }), el("span", { text: n.label })];
      if (n.pip && world.director) children.push(el("i", { class: "sk-rail__pip", text: "●" }));
      return el("button", {
        class: "sk-rail__item" + (activeId === n.id ? " is-active" : ""),
        onClick: function () { actions.nav(n.id); },
        attrs: { type: "button" }
      }, children);
    });

    var brand = el("div", { class: "sk-rail__brand" }, [
      sealMark(30),
      el("span", { class: "sk-rail__word", text: "司命" })
    ]);

    var foot = el("div", { class: "sk-rail__foot" }, [
      SM.Avatar({ name: "无", size: "sm", tone: "seal" }),
      el("div", {}, [
        el("div", { class: "sk-rail__name", text: "造物者" }),
        el("div", { class: "sk-rail__sub", text: "WorldEngine" })
      ])
    ]);

    var rail = el("aside", { class: "sk-rail" }, [
      brand,
      el("nav", { class: "sk-rail__nav" }, navItems),
      foot
    ]);

    // —— 顶栏 ——
    var title = el("div", { class: "sk-top__title" }, [
      el("h1", { text: world.title || "世界引擎" }),
      SM.Badge({ tone: "neutral", text: world.genre || "" })
    ]);

    var turnPill = el("span", { class: "sk-top__turn" }, [
      txt("第 "), el("b", { text: String(world.turn != null ? world.turn : 0) }), txt(" 回合")
    ]);
    var seedPill = el("span", { class: "sk-top__seed", text: "seed " + (world.seed || "—") });

    var dirSwitch = el("label", { class: "sk-top__dir" }, [
      SM.Switch({
        checked: !!world.director,
        label: "导演",
        onChange: function (e) {
          var on = e && e.target ? !!e.target.checked : !world.director;
          actions.toggleDirector(on);
        }
      })
    ]);

    var gearBtn = SM.IconButton({
      label: "设置", size: "md", variant: "plain",
      icon: icon("gear", { size: 19 }),
      onClick: function () { actions.nav("director"); }
    });
    var resetBtn = SM.IconButton({
      label: "重开", size: "md", variant: "plain",
      icon: icon("refresh", { size: 19 }),
      onClick: function () { actions.reset(); }
    });

    var meta = el("div", { class: "sk-top__meta" }, [turnPill, seedPill, dirSwitch, gearBtn, resetBtn]);
    var top = el("header", { class: "sk-top" }, [title, meta]);

    var content = el("div", { class: "sk-content" }, contentEl ? [contentEl] : []);
    var main = el("div", { class: "sk-main" }, [top, content]);

    return el("div", { class: "sk-app" + (dark ? " theme-night sk-app--dark" : "") }, [rail, main]);
  }

  // =====================================================================
  // WorldView(state, actions) → .wd
  // =====================================================================
  function WorldView(state, actions) {
    var pov = (state && state.pov) || {};
    var characters = (state && state.characters) || [];
    var facts = (state && state.facts) || [];
    var laws = (state && state.laws) || [];
    var world = (state && state.world) || {};

    var hero = el("div", { class: "wd-hero" }, [
      sealSVG(76),
      el("div", {}, [
        el("h2", { text: "世界引擎" }),
        el("p", { text: "一座以认知为脊、以硬规则为骨的世界。叙事自有其声,而真实只在边界之内被看见——边界之外,只余遮罩。" }),
        el("div", { class: "wd-pov" }, [
          icon("eye", { size: 15 }),
          txt("透过 "), el("b", { text: pov.name || "无名旅人" }), txt(" 的眼睛")
        ]),
        el("div", { style: { display: "flex", gap: "10px", marginTop: "16px", flexWrap: "wrap" } }, [
          SM.Button({
            variant: "primary", size: "md", text: "进入对局",
            leftIcon: icon("walk", { size: 16 }),
            onClick: function () { actions.nav("play"); }
          }),
          SM.Button({
            variant: "secondary", size: "md", text: "查看档案",
            leftIcon: icon("book-open", { size: 16 }),
            onClick: function () { actions.nav("codex"); }
          })
        ])
      ])
    ]);

    function stat(n, label) {
      return el("div", { class: "wd-stat" }, [
        el("div", { class: "wd-stat__n", text: String(n) }),
        el("div", { class: "wd-stat__l", text: label })
      ]);
    }
    var stats = el("div", { class: "wd-stats" }, [
      stat(world.turn != null ? world.turn : 0, "回合"),
      stat(characters.length, "在册角色"),
      stat(facts.length, "硬事实"),
      stat(laws.length, "世界律")
    ]);

    return el("div", { class: "wd" }, [hero, stats]);
  }

  // =====================================================================
  // PlayView(state, actions) → .pv
  // =====================================================================
  function PlayView(state, actions) {
    var pov = (state && state.pov) || {};
    var scene = (state && state.scene) || {};
    var knows = (state && state.knows) || [];
    var laws = (state && state.laws) || [];
    var hiddenCount = (state && state.hidden_count) || 0;
    var log = (actions && actions.log) || [];
    var mode = (actions && actions.getMode) ? actions.getMode() : "say";

    // —— 场景条 ——
    var scenePov = el("span", { class: "pv-scene__pov" }, [
      icon("eye", { size: 13 }),
      txt("透过 " + (pov.name || "你") + " 的眼睛")
    ]);
    var sceneRow = el("div", { class: "pv-scene" }, [
      icon("snowflake", { size: 14 }),
      el("span", { text: scene.place || "无名之地" }),
      el("span", { class: "pv-dot", text: "·" }),
      el("span", { text: scene.time || "第 0 回合" }),
      scenePov
    ]);

    // —— 叙事日志 ——
    var logRows = log.map(renderLogEntry).filter(Boolean);
    var logEl = el("div", { class: "pv-log" }, logRows.length ? logRows : [
      el("div", { class: "pv-narr", text: "世界静默如初。说点什么,或做点什么,让它转动起来。" })
    ]);

    // —— 控制台 ——
    var alive = pov.alive !== false;
    var modeDefs = [
      { id: "say", label: "说", icon: "quotes" },
      { id: "act", label: "做", icon: "walk" },
      { id: "think", label: "想", icon: "brain" }
    ];
    var modes = el("div", { class: "pv-modes" }, modeDefs.map(function (m) {
      return el("button", {
        class: "pv-mode" + (mode === m.id ? " is-active" : ""),
        attrs: { type: "button" },
        onClick: function () { actions.setMode(m.id); }
      }, [icon(m.icon, { size: 14 }), el("span", { text: m.label })]);
    }));

    var consoleId = el("div", { class: "pv-console__id" }, [
      SM.Avatar({ name: pov.name || "你", size: "md", tone: "seal", pov: true }),
      el("div", { class: "pv-console__who" }, [
        el("div", { class: "pv-console__name", text: "你此刻是 " + (pov.name || "无名旅人") }),
        el("div", {
          class: "pv-console__sub",
          text: (pov.role || "玩家角色") + " · " + hiddenCount + " 项在你边界之外"
        })
      ]),
      modes
    ]);

    var badgeGlyph = mode === "say" ? "说" : mode === "act" ? "做" : "想";
    var placeholder = mode === "say" ? "说出口的话(在场的人会回应)……"
      : mode === "act" ? "你做的事,如「推开门」;也可「去 茶馆」「给 铜钱 老吴」……"
      : "心里的念头(仅你可见,不推进回合,会浮起一段心声)……";

    var input = el("input", {
      class: "pv-input",
      attrs: { type: "text", placeholder: placeholder, "aria-label": "对局输入", autocomplete: "off" }
    });
    if (!alive) {
      input.disabled = true;
      input.placeholder = "你已不在人世……(点上方「重开」再来一局)";
    }

    function submit() {
      if (!alive) return;
      var t = (input.value || "").trim();
      if (!t) return;
      input.value = "";
      var m = (actions.getMode ? actions.getMode() : mode);
      if (m === "say") actions.command("say " + t, t);
      else if (m === "act") actions.command("act " + t, t);
      else actions.think(t);
    }
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); submit(); }
    });

    var sendBtn = el("button", {
      class: "pv-send", attrs: { type: "button" }, onClick: submit
    }, [icon("arrow-up", { size: 16 }), el("span", { text: "推进" })]);
    if (!alive) sendBtn.disabled = true;

    var field = el("div", { class: "pv-field pv-field--" + mode }, [
      el("div", { class: "pv-field__badge", text: badgeGlyph }),
      input,
      sendBtn
    ]);

    var console_ = el("div", { class: "pv-console" }, [consoleId, field]);

    var read = el("div", { class: "pv-read" }, [sceneRow, logEl, console_]);

    // —— 右侧 POV 边栏 ——
    var side = renderPovSide(state, pov, knows, hiddenCount, laws);

    return el("div", { class: "pv" }, [read, side]);
  }

  // 单条日志渲染。entry: {who,name,text,mode,you,kind,reason}
  function renderLogEntry(e) {
    if (!e) return null;
    var kind = e.kind || e.mode;
    // 玩家自述:这是你的输入,靠你这一侧。按 mode 决定呈现形态。
    if (kind === "player") {
      var pe = { name: e.name || "你", role: e.role, text: e.text, you: true };
      if (e.mode === "act") {
        return el("div", { class: "pv-act" }, [
          el("span", { class: "pv-act__who", text: pe.name }),
          txt(pe.text || "")
        ]);
      }
      if (e.mode === "think") return renderLogEntry({ kind: "think", text: e.text });
      // say(缺省):靠右气泡
      return sayBubble(pe, true);
    }
    // 旁白 / 叙事
    if (kind === "narr" || kind === "narration") {
      if (!e.text) return null;
      return el("div", { class: "pv-narr", text: e.text });
    }
    // 说(对话)
    if (kind === "say") {
      return sayBubble(e, !!e.you);
    }
    // 做(第三人称动作叙述)
    if (kind === "act") {
      var who = e.name || (e.you ? "你" : "");
      return el("div", { class: "pv-act" }, [
        who ? el("span", { class: "pv-act__who", text: who }) : null,
        txt(e.text || "")
      ]);
    }
    // 想(私念 / 心声)—— 玩家敲下的念头 vs 引擎浮起的内心独白,标签区分。
    if (kind === "think") {
      var tag = e.inner ? "心声 · 内心浮起" : "私念 · 仅你可见";
      return el("div", { class: "pv-think" }, [
        el("div", { class: "pv-think__tag" }, [icon("brain", { size: 12 }), txt(tag)]),
        el("div", { class: "pv-think__text", text: e.text || "" })
      ]);
    }
    // 通知 / 错误 —— 以中性旁白色呈现(诚实、不喧宾夺主)
    if (kind === "notice") {
      return el("div", { class: "pv-think" }, [
        el("div", { class: "pv-think__tag" }, [icon("snowflake", { size: 12 }), txt("提示")]),
        el("div", { class: "pv-think__text", text: e.text || "" })
      ]);
    }
    if (kind === "error") {
      return el("div", { class: "pv-think" }, [
        el("div", { class: "pv-think__tag", style: { color: "var(--seal)" } },
          [icon("eye-slash", { size: 12 }), txt("失联")]),
        el("div", { class: "pv-think__text", text: e.text || "" })
      ]);
    }
    // 兜底:有文字就当旁白
    if (e.text) return el("div", { class: "pv-narr", text: e.text });
    return null;
  }

  function sayBubble(e, you) {
    var name = e.name || (you ? "你" : "某人");
    var body = el("div", { class: "pv-say__body" }, [
      el("div", { class: "pv-say__name" }, [
        el("span", { text: name }),
        e.role ? el("span", { class: "pv-say__role", text: e.role }) : null
      ]),
      el("div", { class: "pv-say__text", text: e.text || "" })
    ]);
    var avatar = SM.Avatar({
      name: name, size: "sm",
      tone: you ? "seal" : "jade", pov: !!you
    });
    return el("div", { class: "pv-say" + (you ? " pv-say--you" : "") }, [avatar, body]);
  }

  // POV 右侧栏(PlayView 复用)
  function renderPovSide(state, pov, knows, hiddenCount, laws) {
    var hd = el("div", { class: "pv-side__hd" }, [
      SM.Avatar({ name: pov.name || "你", size: "lg", tone: "seal", pov: true }),
      el("div", {}, [
        el("div", { class: "pv-side__name", text: pov.name || "无名旅人" }),
        el("div", { class: "pv-side__role", text: pov.role || "玩家角色" })
      ])
    ]);

    // 你所知道的
    var knowSec = el("div", { class: "pv-side__sec" }, [icon("brain", { size: 13 }), txt("你所知道的")]);
    var knowBody;
    if (knows.length) {
      knowBody = el("div", { class: "pv-know" }, knows.map(function (k) {
        return SM.KnowledgeMeter({
          label: k.text, level: k.salience != null ? k.salience : 3,
          total: 5, state: meterState(k.state)
        });
      }));
    } else {
      knowBody = el("div", { class: "pv-know" }, [
        el("div", { class: "cx-note", text: "你尚无确知之事——去看、去问,认知会在这里点亮。" })
      ]);
    }

    // 边界之外 · 不可见(仅计数,渲染遮罩,绝不含真实文本)
    var hideSec = el("div", { class: "pv-side__sec" }, [icon("eye-slash", { size: 13 }), txt("边界之外 · 不可见")]);
    var hideBody;
    if (hiddenCount > 0) {
      var chips = [];
      for (var i = 0; i < hiddenCount; i++) {
        chips.push(SM.FactChip({ label: "？", value: "？？？", state: "hidden", dot: true }));
      }
      hideBody = el("div", { class: "pv-hidden" }, chips);
    } else {
      hideBody = el("div", { class: "pv-hidden" }, [
        el("div", { class: "cx-note", text: "此处边界之内,一览无遗。" })
      ]);
    }

    // 世界律
    var lawSec = el("div", { class: "pv-side__sec" }, [icon("scroll", { size: 13 }), txt("世界律")]);
    var lawBody = el("div", { class: "pv-laws" }, laws.map(function (law) {
      return el("div", { class: "pv-law" }, [
        icon("lock", { size: 13 }),
        el("div", { class: "pv-law__text", text: law.text || "" }),
        el("div", { class: "pv-law__kind", text: law.kind || "规则" })
      ]);
    }));

    return el("aside", { class: "pv-side" }, [
      hd, knowSec, knowBody, hideSec, hideBody, lawSec, lawBody
    ]);
  }

  // =====================================================================
  // CodexView(state, actions) → .cx
  // =====================================================================
  function CodexView(state, actions) {
    var facts = (state && state.facts) || [];
    var threads = (state && state.threads) || [];
    var checks = (state && state.checks) || [];

    // —— 左列 ——
    var factChips = facts.map(function (f) {
      return SM.FactChip({
        label: f.k, value: (f.subj || "") + " = " + (f.v || ""),
        state: factState(f.state), dot: true
      });
    });
    var ledgerBody = facts.length
      ? el("div", { class: "cx-facts" }, factChips)
      : el("div", { class: "cx-note", text: "尚无权威事实落定。" });
    var ledgerCard = SM.Card({
      variant: "ledger", eyebrow: "册", title: "硬事实 · 权威",
      children: ledgerBody
    });

    var threadBody;
    if (threads.length) {
      threadBody = el("div", { class: "cx-threads" }, threads.map(function (t) {
        return el("div", {}, [
          el("div", { class: "cx-thread__top" }, [
            el("div", { class: "cx-thread__name", text: t.name || t.title || "伏线" }),
            el("div", { class: "cx-thread__meta", text: t.meta || "" })
          ]),
          el("div", { class: "cx-thread__note", text: t.note || "" })
        ]);
      }));
    } else {
      threadBody = el("div", { class: "cx-note" }, [
        txt("本局导演为 SimpleDirector,暂无伏线编排(StoryDirector 接线后此处亮起)。")
      ]);
    }
    var threadCard = SM.Card({ eyebrow: "线", title: "伏线 · 埋下的线", children: threadBody });

    var leftCol = el("div", { class: "cx-col" }, [ledgerCard, threadCard]);

    // —— 右列 ——
    var checkBody;
    if (checks.length) {
      checkBody = el("div", { class: "cx-checks" }, checks.map(function (c) {
        var st = c.state === "rejected" ? "rejected" : "verified";
        var pass = c.verdict === "PASS";
        return el("div", { class: "cx-check cx-check--" + st }, [
          el("div", { class: "cx-check__verdict" }, [
            icon(pass ? "check" : "eye-slash", { size: 13 }),
            txt(c.verdict || (pass ? "PASS" : "REJECT"))
          ]),
          el("div", { class: "cx-check__line", text: c.line || "" }),
          el("div", { class: "cx-check__why", text: c.why || "" })
        ]);
      }));
    } else {
      checkBody = el("div", { class: "cx-note", text: "尚无核对入册——任何命令都会在此留下盖章记录。" });
    }
    var checksCard = SM.Card({
      variant: "seal", eyebrow: "印", title: "一致性核对 · 盖章入册",
      children: checkBody
    });

    var checkerBody = el("div", { class: "cx-checker" }, [
      SM.Seal({ preset: "director", size: "sm" }),
      el("div", {}, [
        el("div", { class: "cx-checker__t", text: "谁来核对这个核对者?" }),
        el("div", {
          class: "cx-checker__d",
          text: "答案是:不靠核对者。能变成硬规则的都变成硬规则——核对从『靠感觉』变成『在不在集合里』,于是无人需要被信任。"
        })
      ])
    ]);
    var checkerCard = SM.Card({ variant: "sunken", children: checkerBody });

    var rightCol = el("div", { class: "cx-col" }, [checksCard, checkerCard]);

    return el("div", { class: "cx" }, [leftCol, rightCol]);
  }

  // =====================================================================
  // CharacterView(state, actions) → .cv
  // =====================================================================
  var _cvSelected = null; // 选中角色 id(模块内记忆,跨重渲染保持)

  function CharacterView(state, actions) {
    var characters = (state && state.characters) || [];
    var knows = (state && state.knows) || [];
    var hiddenCount = (state && state.hidden_count) || 0;
    var locations = (state && state.locations) || [];

    // 选中项校验/缺省
    var selected = null;
    for (var i = 0; i < characters.length; i++) {
      if (characters[i].id === _cvSelected) { selected = characters[i]; break; }
    }
    if (!selected && characters.length) {
      selected = characters[0]; _cvSelected = selected.id;
    }

    // —— 左列名册 ——
    var listHd = el("div", { class: "cv-list__hd", text: "在册角色" });
    var cards = characters.map(function (c) {
      var active = selected && c.id === selected.id;
      var avatar = SM.Avatar({
        name: c.name, size: "md",
        tone: c.pov ? "seal" : "jade", pov: !!c.pov
      });
      var tail = c.pov
        ? SM.Badge({ tone: "seal", text: "POV" })
        : el("button", {
            class: "rl-act rl-act--del cv-del", attrs: { type: "button", "aria-label": "删除角色" },
            onClick: (function (id) {
              return function (ev) { ev.stopPropagation(); actions.removeCharacter(id); };
            })(c.id)
          }, [icon("trash", { size: 15 })]);
      var select = (function (id) {
        return function () {
          _cvSelected = id;
          if (actions && actions.rerender) actions.rerender();
          else if (actions && actions.nav) actions.nav("char");
        };
      })(c.id);
      return el("div", {
        class: "cv-card" + (active ? " is-active" : ""),
        attrs: { role: "button", tabindex: "0" },
        onClick: select,
        // 键盘可达:Enter/Space 选中(div[role=button] 不像原生 button 自带这能力)。
        // target===currentTarget:删除按钮上的回车不该顺带选中整张卡。
        onKeyDown: function (e) {
          if (e.target !== e.currentTarget) return;
          if (e.key === "Enter" || e.key === " " || e.key === "Spacebar") {
            e.preventDefault();
            select();
          }
        }
      }, [
        avatar,
        el("div", { class: "cv-card__body" }, [
          el("div", { class: "cv-card__name", text: c.name }),
          el("div", { class: "cv-card__role", text: c.role || "" })
        ]),
        tail
      ]);
    });
    var listBody = cards.length ? cards : [el("div", { class: "cx-note", text: "名册空空。" })];

    // —— 添加角色 composer ——
    var nameInput = el("input", {
      class: "rl-input", attrs: { type: "text", placeholder: "角色名,如「卖花姑娘」", "aria-label": "新角色名" }
    });
    var sumInput = el("input", {
      class: "rl-input", attrs: { type: "text", placeholder: "一句话性情(可留空)", "aria-label": "性情" }
    });
    var locSel = buildSelect(
      locations.map(function (l) { return { value: l.id, label: l.name }; }), null);
    function submitChar() {
      var n = (nameInput.value || "").trim();
      if (!n) return;
      var s = sumInput.value;
      nameInput.value = ""; sumInput.value = "";
      actions.addCharacter({ name: n, summary: s, location_id: locSel.value || null });
    }
    nameInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); submitChar(); }
    });
    var compose = el("div", { class: "cv-compose" }, [
      el("div", { class: "cv-compose__hd" }, [icon("users", { size: 13 }), txt("添加角色")]),
      nameInput, sumInput, locSel,
      SM.Button({ variant: "primary", size: "sm", block: true, text: "添加角色", leftIcon: icon("plus", { size: 14 }), onClick: submitChar })
    ]);

    var list = el("aside", { class: "cv-list" }, [listHd].concat(listBody).concat([compose]));

    // —— 右列卷宗 ——
    var dossier;
    if (!selected) {
      dossier = el("div", { class: "cv-dossier" }, [
        el("div", { class: "cx-note", text: "选择一位角色以查看卷宗。" })
      ]);
    } else {
      dossier = renderDossier(state, selected, knows, hiddenCount);
    }

    return el("div", { class: "cv" }, [list, dossier]);
  }

  function renderDossier(state, c, knows, hiddenCount) {
    var isPlayer = !!c.pov;

    var hd = el("div", { class: "cv-doss__hd" }, [
      SM.Avatar({ name: c.name, size: "lg", tone: isPlayer ? "seal" : "jade", pov: isPlayer }),
      el("div", { class: "cv-doss__id" }, [
        el("div", { class: "cv-doss__name", text: c.name }),
        el("div", { class: "cv-doss__role" }, [
          el("span", { class: "cv-doss__kind", style: { background: isPlayer ? "var(--seal)" : "var(--jade)" } }),
          txt(c.role || "")
        ]),
        el("div", { class: "cv-doss__blurb", text: c.blurb || (isPlayer ? "此身即你。世界透过这双眼睛被看见。" : "这一位在世界之中,有自己的去处与所知。") })
      ])
    ]);

    // alive / loc 事实
    var facts = el("div", { class: "cv-doss__facts" }, [
      SM.FactChip({
        label: "alive", value: c.alive === false ? "亡" : "在世",
        state: c.alive === false ? "rejected" : "verified", dot: true
      }),
      SM.FactChip({ label: "loc", value: c.loc || "？", state: "verified", dot: true })
    ]);

    // 认知集合 · TA 知道什么
    var knowCard;
    if (isPlayer) {
      var meters = knows.length
        ? knows.map(function (k) {
            return SM.KnowledgeMeter({
              label: k.text, level: k.salience != null ? k.salience : 3,
              total: 5, state: meterState(k.state)
            });
          })
        : [el("div", { class: "cx-note", text: "尚无确知之事。" })];
      knowCard = SM.Card({
        eyebrow: "知", title: "认知集合 · TA 知道什么",
        children: el("div", { class: "cv-know" }, meters)
      });
    } else {
      knowCard = SM.Card({
        eyebrow: "知", title: "认知集合 · TA 知道什么",
        children: el("div", { class: "cv-hidden__note" }, [
          txt("他者认知边界外 · 不可见。引擎只投影玩家视角,他人所知不予回传。")
        ])
      });
    }

    // 边界之外 · TA 看不见什么
    var hideCard;
    if (isPlayer) {
      var body;
      if (hiddenCount > 0) {
        var chips = [];
        for (var i = 0; i < hiddenCount; i++) {
          chips.push(SM.FactChip({ label: "？", value: "？？？", state: "hidden", dot: true }));
        }
        body = el("div", { class: "cv-hidden" }, chips);
      } else {
        body = el("div", { class: "cv-hidden__note", text: "此刻边界之内,一览无遗。" });
      }
      hideCard = SM.Card({
        eyebrow: "雾", title: "边界之外 · TA 看不见什么", children: body
      });
    } else {
      hideCard = SM.Card({
        eyebrow: "雾", title: "边界之外 · TA 看不见什么",
        children: el("div", { class: "cv-hidden__note", text: "（已过滤）他者边界不予回传。" })
      });
    }

    var grid = el("div", { class: "cv-grid" }, [knowCard, hideCard]);

    return el("div", { class: "cv-dossier" }, [hd, facts, grid]);
  }

  // =====================================================================
  // DirectorView(state, actions) → .wd（容器复用 wd,内部用 rl-*）
  // =====================================================================
  function DirectorView(state, actions) {
    var laws = (state && state.laws) || [];
    var world = (state && state.world) || {};
    var turn = world.turn != null ? world.turn : 0;
    var locations = (state && state.locations) || [];

    var builtins = laws.filter(function (l) { return l.locked; });
    var house = laws.filter(function (l) { return !l.locked; });

    var head = el("div", { class: "rl-head" }, [
      el("div", {}, [
        el("div", { class: "rl-cloudpill" }, [icon("cloud", { size: 13 }), txt("云端 LLM 执行")]),
        el("h2", { text: "导演 · 世界律与场景" }),
        el("p", {}, [
          txt("六条"), el("b", { text: "硬规则" }),
          txt("由引擎内置、只读 —— 任何越界都在落定前被挡下。此外你可写下"),
          el("b", { text: "导演律" }),
          txt("(自然语言世界指令,会融入角色言行),也能在此增删场景与路网。")
        ])
      ]),
      el("div", { class: "rl-status" }, [
        el("span", { class: "rl-status__dot" }),
        txt("执行中 · 第 " + turn + " 回合")
      ])
    ]);

    // ---- 世界律(内置只读 + 自定义导演律可增删)----
    var rulesTop = el("div", { class: "rl-rules__top" }, [
      el("div", { class: "rl-rules__hd" }, [icon("scroll", { size: 18 }), txt("世界律")]),
      el("span", { class: "rl-count", text: laws.length + " 条" })
    ]);
    var lockedList = el("div", { class: "rl-list" }, builtins.map(function (law) {
      return el("div", { class: "rl-rule rl-rule--locked" }, [
        icon("lock", { size: 15 }),
        el("span", { class: "rl-rule__kind", text: law.kind || "规则" }),
        el("span", { class: "rl-rule__text", text: law.text || "" }),
        el("span", { class: "rl-rule__tag", text: "硬规则" })
      ]);
    }));

    var kindSel = buildSelect([
      { value: "导演", label: "导演" }, { value: "氛围", label: "氛围" },
      { value: "禁忌", label: "禁忌" }, { value: "节奏", label: "节奏" }
    ], "导演");
    var ruleInput = el("input", {
      class: "rl-input",
      attrs: { type: "text", placeholder: "写一条导演律,如「天色将晚,村民焦躁」……", "aria-label": "新增导演律" }
    });
    function submitRule() {
      var t = (ruleInput.value || "").trim();
      if (!t) return;
      ruleInput.value = "";
      actions.addRule(t, kindSel.value);
    }
    ruleInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); submitRule(); }
    });
    var composer = el("div", { class: "rl-composer" }, [
      kindSel, ruleInput,
      SM.Button({ variant: "primary", size: "sm", text: "添加", leftIcon: icon("plus", { size: 14 }), onClick: submitRule })
    ]);

    var houseBody;
    if (house.length) {
      houseBody = el("div", { class: "rl-list" }, house.map(function (law) {
        var del = el("button", {
          class: "rl-act rl-act--del", attrs: { type: "button", "aria-label": "删除导演律" },
          onClick: (function (id) { return function () { actions.removeRule(id); }; })(law.id)
        }, [icon("trash", { size: 16 })]);
        return el("div", { class: "rl-rule" }, [
          icon("scroll", { size: 15 }),
          el("span", { class: "rl-rule__kind", text: law.kind || "导演" }),
          el("span", { class: "rl-rule__text", text: law.text || "" }),
          del
        ]);
      }));
    } else {
      houseBody = el("div", { class: "rl-note" }, [
        icon("pencil", { size: 15 }),
        txt("还没有导演律。写一条,给此刻的世界添一层氛围或规矩 —— 它会融入角色的言行。")
      ]);
    }

    var rulesCard = el("div", { class: "rl-rules" }, [
      rulesTop, lockedList,
      el("div", { class: "rl-subhd" }, [icon("pencil", { size: 14 }), txt("自定义导演律 · 可增删")]),
      composer, houseBody
    ]);

    // ---- 场景 · 路网(增删)----
    var sceneTop = el("div", { class: "rl-rules__top" }, [
      el("div", { class: "rl-rules__hd" }, [icon("globe", { size: 18 }), txt("场景 · 路网")]),
      el("span", { class: "rl-count", text: locations.length + " 处" })
    ]);
    var locInput = el("input", {
      class: "rl-input",
      attrs: { type: "text", placeholder: "新场景名,如「破庙」……", "aria-label": "新增场景" }
    });
    var connectSel = buildSelect(
      [{ value: "", label: "连到…(默认当前地)" }].concat(
        locations.map(function (l) { return { value: l.id, label: l.name }; })
      ), "");
    function submitLoc() {
      var n = (locInput.value || "").trim();
      if (!n) return;
      locInput.value = "";
      actions.addLocation(n, connectSel.value || null);
    }
    locInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); submitLoc(); }
    });
    var sceneComposer = el("div", { class: "rl-composer" }, [
      locInput, connectSel,
      SM.Button({ variant: "primary", size: "sm", text: "添加", leftIcon: icon("plus", { size: 14 }), onClick: submitLoc })
    ]);
    var sceneList = el("div", { class: "rl-list" }, locations.map(function (l) {
      var del = el("button", {
        class: "rl-act rl-act--del", attrs: { type: "button", "aria-label": "删除场景" },
        onClick: (function (id) { return function () { actions.removeLocation(id); }; })(l.id)
      }, [icon("trash", { size: 16 })]);
      return el("div", { class: "rl-rule" }, [
        icon("globe", { size: 15 }),
        el("span", { class: "rl-rule__text", text: l.name }),
        del
      ]);
    }));
    var sceneCard = el("div", { class: "rl-rules" }, [sceneTop, sceneComposer, sceneList]);

    return el("div", { class: "wd" }, [head, rulesCard, sceneCard]);
  }

  // =====================================================================
  window.SK = {
    AppShell: AppShell,
    WorldView: WorldView,
    PlayView: PlayView,
    CodexView: CodexView,
    CharacterView: CharacterView,
    DirectorView: DirectorView
  };
})();
