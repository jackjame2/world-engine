// 司命 SIMING · 世界引擎 Web —— app.js(D·app 层)
// 职责:启动取数 / 状态-模式-叙事日志三个 store / 路由 / 事件 / 渲染。
// 世界规则全在后端;此处只把 §3 的 JSON 翻成画面,调用 window.SK 渲染进 #root。
// 纯原生 ES,无模块、无依赖。假定 window.SM / window.SK 已由前序 <script> 加载。
"use strict";

(function () {
  // ---- store ----------------------------------------------------------------
  var state = null;        // 最近一次 /api 返回的 state(形状见 §3.1)
  var active = "world";    // 当前视图 id:world|play|codex|char|director
  var mode = "say";        // 对局控制台模式:say|act|think
  var log = [];            // play 叙事条目数组:{who,name,text,mode,you,kind,reason}
  var busy = false;        // 并发锁(一次只跑一个命令)

  // ---- API client(fetch → /api/*)------------------------------------------
  function api(path, body) {
    var opt = body === undefined
      ? { method: "GET" }
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    return fetch(path, opt).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    });
  }

  // ---- 叙事日志 helpers ------------------------------------------------------
  function pushLog(entry) { log.push(entry); }

  // 把一条命令结果翻成 log 条目(narration / npc / notice / error)。
  function logResult(r) {
    switch (r.type) {
      case "turn":
        if (r.render) pushLog({ kind: "narr", text: r.render });
        var lines = r.npc_lines || [];
        for (var i = 0; i < lines.length; i++) {
          pushLog({ kind: "say", name: lines[i].name, who: lines[i].name, text: lines[i].line });
        }
        if (!r.accepted) {
          var vs = r.violations || [];
          var why = vs.length ? (vs[0].reason || vs[0].rule) : "被引擎挡下";
          pushLog({ kind: "reject", text: "这一步不合规,被引擎挡下", reason: why });
        }
        break;
      case "notice": pushLog({ kind: "notice", text: r.text }); break;
      case "help": pushLog({ kind: "notice", text: r.text }); break;
      case "error": pushLog({ kind: "error", text: r.text }); break;
      case "quit": pushLog({ kind: "notice", text: "网页里无法真正退出 —— 重开即可开新局。" }); break;
      default: break; // noop / reset
    }
  }

  // ---- actions(交给 window.SK 的视图调用)----------------------------------
  var actions = {
    log: log,

    // 同视图内重绘(供 CharacterView 切换名册选中项时调用)。
    rerender: function () { render(); },

    nav: function (viewId) {
      if (!viewId || viewId === active) { return; }
      active = viewId;
      render();
    },

    setMode: function (m) {
      if (m !== "say" && m !== "act" && m !== "think") return;
      mode = m;
      render();
    },
    getMode: function () { return mode; },

    toggleDirector: function (on) {
      // 导演开关为只读展示位(引擎恒为 director:true)。仅做一次重渲染保持反馈。
      render();
    },

    // 本地私念:不调后端、不前进回合,仅推一条 think 条目。
    think: function (text) {
      var t = (text || "").trim();
      if (!t) return;
      pushLog({ kind: "think", text: t, you: true, mode: "think" });
      render();
    },

    // 跑一条命令:禁并发 → 推玩家条目 → POST → 推结果条目 → 更新 state → 渲染。
    command: function (raw) {
      var cmd = (raw || "").trim();
      if (!cmd || busy) return Promise.resolve();
      busy = true;

      // 玩家这一步进 log(保留触发它的 mode,供视图区分 say/act)。
      pushLog({ kind: "player", who: "you", you: true, text: cmd, mode: mode });
      render();

      return api("/api/command", { command: cmd }).then(function (r) {
        logResult(r);
        if (r.state) state = r.state;
        render();
      }).catch(function (e) {
        pushLog({ kind: "error", text: "与世界失联了(" + e.message + ");请重试。" });
        render();
      }).then(function () {
        busy = false;
      });
    },

    // 重开:POST /api/reset → 清 log → 重置 state → 渲染。
    reset: function () {
      if (busy) return Promise.resolve();
      busy = true;
      return api("/api/reset", {}).then(function (r) {
        log.length = 0;
        pushLog({ kind: "notice", text: "—— 新的一局 ——" });
        if (r.state) {
          state = r.state;
          if (state.render) pushLog({ kind: "narr", text: state.render });
        }
        render();
      }).catch(function (e) {
        pushLog({ kind: "error", text: "重开失败(" + e.message + ")。" });
        render();
      }).then(function () {
        busy = false;
      });
    }
  };

  // ---- 路由 → 视图工厂 ------------------------------------------------------
  function viewFor(id) {
    var SK = window.SK;
    switch (id) {
      case "play": return SK.PlayView(state, actions);
      case "codex": return SK.CodexView(state, actions);
      case "char": return SK.CharacterView(state, actions);
      case "director": return SK.DirectorView(state, actions);
      case "world":
      default: return SK.WorldView(state, actions);
    }
  }

  // ---- render():整体替换 #root --------------------------------------------
  function render() {
    var root = document.getElementById("root");
    if (!root || !state) return;
    var dark = active === "play";
    var content = viewFor(active);
    var shell = window.SK.AppShell(state, actions, active, dark, content);

    root.textContent = "";
    root.appendChild(shell);

    // play 视图:渲染后聚焦输入、日志滚到底。
    if (active === "play") {
      var input = root.querySelector(".pv-input");
      if (input && state.pov && state.pov.alive !== false) {
        try { input.focus(); } catch (e) {}
      }
      var logEl = root.querySelector(".pv-log");
      if (logEl) logEl.scrollTop = logEl.scrollHeight;
    }
  }

  // ---- 启动:GET /api/state → 建首条 log → 渲染 -----------------------------
  function boot() {
    api("/api/state").then(function (s) {
      state = s;
      active = "world";
      mode = "say";
      log.length = 0;
      pushLog({ kind: "notice", text: "司命 · 世界引擎 —— 你睁开了眼。" });
      if (s && s.render) pushLog({ kind: "narr", text: s.render });
      render();
    }).catch(function (e) {
      // 取数失败:在 #root 落一条诚实的离线提示(无 state 时视图无法渲染)。
      var root = document.getElementById("root");
      if (root) {
        root.textContent = "";
        root.appendChild(window.SM.el("div", {
          class: "pv-log",
          style: { padding: "32px" }
        }, [
          window.SM.el("div", { class: "pv-narr", text: "无法连接世界引擎(" + e.message + ")。请确认服务已启动后刷新。" })
        ]));
      }
    });
  }

  // 调试钩子(可选,不污染其它全局)。
  window.__APP__ = {
    getState: function () { return state; },
    getActive: function () { return active; },
    getMode: function () { return mode; },
    getLog: function () { return log; },
    actions: actions
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
