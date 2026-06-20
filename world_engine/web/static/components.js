/* 司命 SIMING × 世界引擎 — components.js
 * window.SM —— 组件工厂 + el() + icon()。纯原生 ES + DOM,无模块、无外部依赖、离线。
 * 产出的 DOM/class 严格匹配 siming/components.css(sm-* 体系)。
 * 见 INTEGRATION-SPEC.md §4(冻结接口)。 */
(function (window, document) {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";

  /* ----------------------------------------------------------------------
   * el(tag, props?, ...children)
   * props: class | text | html | onClick | onInput | onKeyDown |
   *        attrs(对象) | style(对象) | title | dataset(对象)
   * children: Node | string | null(忽略) | 数组(递归)
   * -------------------------------------------------------------------- */
  function el(tag, props) {
    var node = document.createElement(tag);
    var i;
    if (props && typeof props === "object" && !isAppendable(props)) {
      applyProps(node, props);
    } else if (props != null) {
      // props 位置直接传了 child
      append(node, props);
    }
    for (i = 2; i < arguments.length; i++) {
      append(node, arguments[i]);
    }
    return node;
  }

  function isAppendable(v) {
    return (
      typeof v === "string" ||
      typeof v === "number" ||
      v instanceof Node ||
      Array.isArray(v)
    );
  }

  function applyProps(node, props) {
    var k;
    for (k in props) {
      if (!Object.prototype.hasOwnProperty.call(props, k)) continue;
      var v = props[k];
      if (v == null) continue;
      if (k === "class" || k === "className") {
        node.setAttribute("class", v);
      } else if (k === "text") {
        node.textContent = v;
      } else if (k === "html") {
        node.innerHTML = v;
      } else if (k === "onClick") {
        node.addEventListener("click", v);
      } else if (k === "onInput") {
        node.addEventListener("input", v);
      } else if (k === "onKeyDown") {
        node.addEventListener("keydown", v);
      } else if (k === "onChange") {
        node.addEventListener("change", v);
      } else if (k === "title") {
        node.setAttribute("title", v);
      } else if (k === "style" && typeof v === "object") {
        for (var sk in v) {
          if (Object.prototype.hasOwnProperty.call(v, sk)) {
            node.style.setProperty(cssProp(sk), v[sk]);
          }
        }
      } else if (k === "attrs" && typeof v === "object") {
        for (var ak in v) {
          if (Object.prototype.hasOwnProperty.call(v, ak) && v[ak] != null) {
            node.setAttribute(ak, v[ak]);
          }
        }
      } else if (k === "dataset" && typeof v === "object") {
        for (var dk in v) {
          if (Object.prototype.hasOwnProperty.call(v, dk) && v[dk] != null) {
            node.dataset[dk] = v[dk];
          }
        }
      } else if (k === "children") {
        append(node, v);
      } else {
        // 其它原样作为 attribute(如 id / type / role / aria-*)
        node.setAttribute(k, v);
      }
    }
  }

  // 把含 -- 的自定义属性原样保留;camelCase → kebab(仅普通样式)
  function cssProp(name) {
    if (name.indexOf("--") === 0) return name;
    return name.replace(/[A-Z]/g, function (m) {
      return "-" + m.toLowerCase();
    });
  }

  function append(node, child) {
    if (child == null || child === false) return;
    if (Array.isArray(child)) {
      for (var i = 0; i < child.length; i++) append(node, child[i]);
      return;
    }
    if (child instanceof Node) {
      node.appendChild(child);
      return;
    }
    node.appendChild(document.createTextNode(String(child)));
  }

  /* clear(node) —— 清空子节点 */
  function clear(node) {
    if (!node) return node;
    while (node.firstChild) node.removeChild(node.firstChild);
    return node;
  }

  /* ----------------------------------------------------------------------
   * icon(name, {size=18, fill=false}) → <svg> (currentColor, viewBox 0 0 24 24)
   * 简洁线性图标(非 Phosphor 原样)。未知名 → 小圆点。
   * -------------------------------------------------------------------- */
  var ICONS = {
    // 雪花(司命/冻结的印记)
    snowflake:
      'M12 2v20M4.2 6.5l15.6 9M19.8 6.5L4.2 15.5M12 5l-2.4 2.4M12 5l2.4 2.4M12 19l-2.4-2.4M12 19l2.4 2.4M4.6 8.8l3.3.4M4.6 8.8l.4 3.3M19.4 15.2l-3.3-.4M19.4 15.2l-.4-3.3M19.4 8.8l-3.3.4M19.4 8.8l-.4 3.3M4.6 15.2l3.3-.4M4.6 15.2l.4-3.3',
    eye:
      'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z|circle:12,12,3',
    "eye-slash":
      'M3 3l18 18M10.6 6.2A9.8 9.8 0 0 1 12 6c6.4 0 10 6 10 6a17 17 0 0 1-3.1 3.6M6.3 7.7A16.7 16.7 0 0 0 2 12s3.6 6 10 6a9.6 9.6 0 0 0 3.2-.5M9.9 9.9a3 3 0 0 0 4.2 4.2',
    "book-open":
      'M12 6.5C10.6 5.3 8.5 4.6 5 4.6V18c3.5 0 5.6.7 7 2 1.4-1.3 3.5-2 7-2V4.6c-3.5 0-5.6.7-7 1.9zM12 6.5V20',
    archive:
      'M3 7h18M5 7v12.5h14V7M3 4.5h18V7H3zM9.5 11h5',
    users:
      'M16 18v-1.5a3.5 3.5 0 0 0-3.5-3.5h-5A3.5 3.5 0 0 0 4 16.5V18|circle:10,7,3|M22 18v-1.4a3.5 3.5 0 0 0-2.6-3.4M16.5 4.2a3 3 0 0 1 0 5.6',
    globe:
      'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c2.6 2.5 4 5.6 4 9s-1.4 6.5-4 9c-2.6-2.5-4-5.6-4-9s1.4-6.5 4-9z',
    scroll:
      'M6 4h11a2 2 0 0 1 2 2v1H8M6 4a2 2 0 0 0-2 2v1a1.5 1.5 0 0 0 1.5 1.5H8M6 4a2 2 0 0 1 2 2v11a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-3h-9M19 7v7',
    lock:
      'M7 10V7.5a5 5 0 0 1 10 0V10|rect:5,10,14,10,2|circle:12,15,1.3',
    brain:
      'M9 4.5a2.5 2.5 0 0 0-2.5 2.5 2.4 2.4 0 0 0-1.5 2.2A2.5 2.5 0 0 0 5 12a2.5 2.5 0 0 0 .8 4 2.5 2.5 0 0 0 3.2 2.4V4.5zM15 4.5a2.5 2.5 0 0 1 2.5 2.5 2.4 2.4 0 0 1 1.5 2.2A2.5 2.5 0 0 1 19 12a2.5 2.5 0 0 1-.8 4 2.5 2.5 0 0 1-3.2 2.4V4.5z',
    quotes:
      'M7 7H4v5h3l-1.5 4M17 7h-3v5h3l-1.5 4',
    walk:
      '|circle:13,4.5,1.6|M11 9l3 1.5 1 3.5M11 9l-2 4-2 1M11 9v3l-1 8M14 12l1 2 3 1',
    "arrow-up":
      'M12 19V5M5 12l7-7 7 7',
    gear:
      'M19.4 13a7.8 7.8 0 0 0 0-2l2-1.5-2-3.4-2.4 1a7.6 7.6 0 0 0-1.7-1l-.3-2.6H8l-.3 2.6a7.6 7.6 0 0 0-1.7 1l-2.4-1-2 3.4L3.6 11a7.8 7.8 0 0 0 0 2l-2 1.5 2 3.4 2.4-1c.5.4 1.1.7 1.7 1l.3 2.6h4l.3-2.6c.6-.3 1.2-.6 1.7-1l2.4 1 2-3.4-2-1.5z|circle:12,12,3',
    plus:
      'M12 5v14M5 12h14',
    refresh:
      'M3.5 12a8.5 8.5 0 0 1 14.5-6M20.5 12A8.5 8.5 0 0 1 6 18M18 3.5V8h-4.5M6 20.5V16h4.5',
    "sign-in":
      'M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l4-4-4-4M3 12h11',
    check:
      'M4 12.5l5 5L20 6',
    cloud:
      'M7 18a4 4 0 0 1-.5-7.97A5.5 5.5 0 0 1 17 9.5a3.5 3.5 0 0 1 .5 8.5H7z',
    "cloud-check":
      'M7 18a4 4 0 0 1-.5-7.97A5.5 5.5 0 0 1 17 9.5a3.5 3.5 0 0 1 1.5 7.1|M9.5 14l2 2 3.5-3.5',
    trash:
      'M4 7h16M9 7V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 5v2M6 7l1 12.5a1.5 1.5 0 0 0 1.5 1.5h7a1.5 1.5 0 0 0 1.5-1.5L18 7M10 11v6M14 11v6',
    pencil:
      'M16.5 4.5l3 3M4 20l1-4L16 5l3 3L8 19l-4 1z',
    "book-bookmark":
      'M6 4h11a2 2 0 0 1 2 2v14l-3-2-3 2V4M6 4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h2'
  };

  function icon(name, opts) {
    opts = opts || {};
    var size = opts.size == null ? 18 : opts.size;
    var fill = !!opts.fill;
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("xmlns", SVG_NS);
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", size);
    svg.setAttribute("height", size);
    svg.setAttribute("fill", fill ? "currentColor" : "none");
    svg.setAttribute("stroke", fill ? "none" : "currentColor");
    svg.setAttribute("stroke-width", "1.6");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");

    var spec = ICONS[name];
    if (spec == null) {
      // 未知名 → 小圆点 fallback
      var dot = document.createElementNS(SVG_NS, "circle");
      dot.setAttribute("cx", "12");
      dot.setAttribute("cy", "12");
      dot.setAttribute("r", "3");
      dot.setAttribute("fill", "currentColor");
      dot.setAttribute("stroke", "none");
      svg.appendChild(dot);
      return svg;
    }

    // spec 用 | 分段:无前缀=path d;circle:cx,cy,r;rect:x,y,w,h[,r]
    var parts = spec.split("|");
    for (var i = 0; i < parts.length; i++) {
      var seg = parts[i];
      if (seg === "") continue;
      if (seg.indexOf("circle:") === 0) {
        var c = seg.slice(7).split(",");
        var ce = document.createElementNS(SVG_NS, "circle");
        ce.setAttribute("cx", c[0]);
        ce.setAttribute("cy", c[1]);
        ce.setAttribute("r", c[2]);
        svg.appendChild(ce);
      } else if (seg.indexOf("rect:") === 0) {
        var r = seg.slice(5).split(",");
        var re = document.createElementNS(SVG_NS, "rect");
        re.setAttribute("x", r[0]);
        re.setAttribute("y", r[1]);
        re.setAttribute("width", r[2]);
        re.setAttribute("height", r[3]);
        if (r[4] != null) {
          re.setAttribute("rx", r[4]);
          re.setAttribute("ry", r[4]);
        }
        svg.appendChild(re);
      } else {
        var pe = document.createElementNS(SVG_NS, "path");
        pe.setAttribute("d", seg);
        svg.appendChild(pe);
      }
    }
    return svg;
  }

  /* ----------------------------------------------------------------------
   * small helpers
   * -------------------------------------------------------------------- */
  function clamp(n, lo, hi) {
    n = Number(n);
    if (isNaN(n)) n = lo;
    return n < lo ? lo : n > hi ? hi : n;
  }
  function firstChar(s) {
    s = s == null ? "" : String(s);
    // 取首个码位(对中文/代理对安全)
    var arr = Array.from(s);
    return arr.length ? arr[0] : "";
  }
  function cls() {
    var out = [];
    for (var i = 0; i < arguments.length; i++) {
      var a = arguments[i];
      if (a) out.push(a);
    }
    return out.join(" ");
  }

  /* ----------------------------------------------------------------------
   * Seal —— 印记/盖章
   * -------------------------------------------------------------------- */
  var SEAL_PRESETS = {
    pass: { glyph: "核验", en: "CONSISTENT", tone: "pass" },
    reject: { glyph: "驳回", en: "CONTRADICTION", tone: "reject" },
    director: { glyph: "导演", en: "DIRECTOR", tone: "director" }
  };

  function Seal(opts) {
    opts = opts || {};
    var preset = opts.preset ? SEAL_PRESETS[opts.preset] : null;
    var glyph = opts.glyph != null ? opts.glyph : preset ? preset.glyph : "印";
    var en = opts.en != null ? opts.en : preset ? preset.en : null;
    var tone = opts.tone != null ? opts.tone : preset ? preset.tone : "reject";
    var size = opts.size || "md";
    var rotate = opts.rotate == null ? -8 : opts.rotate;
    var pressed = !!opts.pressed;

    var span = el("span", {
      class: cls(
        "sm-seal",
        "sm-seal--" + size,
        "sm-seal--" + tone,
        pressed ? "sm-seal--pressed" : null
      ),
      style: {
        transform: "rotate(" + rotate + "deg)",
        "--rot": rotate + "deg"
      }
    });
    span.appendChild(el("span", { class: "sm-seal__gly", text: glyph }));
    if (en) span.appendChild(el("span", { class: "sm-seal__en", text: en }));
    return span;
  }

  /* ----------------------------------------------------------------------
   * FogVeil —— 边界之外的遮罩
   * -------------------------------------------------------------------- */
  function FogVeil(opts) {
    opts = opts || {};
    var veiled = opts.veiled !== false; // 默认 true
    var reveal = !!opts.reveal;
    var label = opts.label != null ? opts.label : "边界之外";
    var block = !!opts.block;

    var span = el("span", {
      class: cls(
        "sm-veil",
        veiled ? "sm-veil--on" : "sm-veil--off",
        reveal ? "sm-veil--reveal" : null,
        block ? "sm-veil--block" : null
      )
    });
    var content = el("span", { class: "sm-veil__content" });
    append(content, opts.children);
    span.appendChild(content);

    var cover = el("span", {
      class: "sm-veil__cover",
      attrs: { "aria-hidden": veiled ? "false" : "true" }
    });
    cover.appendChild(el("span", { text: label }));
    span.appendChild(cover);
    return span;
  }

  /* ----------------------------------------------------------------------
   * KnowledgeMeter —— 记忆显著度
   * -------------------------------------------------------------------- */
  function KnowledgeMeter(opts) {
    opts = opts || {};
    var label = opts.label != null ? opts.label : "";
    var total = opts.total == null ? 5 : opts.total;
    var level = opts.level == null ? 3 : opts.level;
    var state = opts.state || "held";
    var lit = state === "forgotten" ? 0 : clamp(level, 0, total);

    var tag;
    if (opts.tag != null) tag = opts.tag;
    else if (state === "forgotten") tag = "已淡忘";
    else if (state === "fading") tag = "待重估";
    else tag = lit + "/" + total;

    var root = el("div", { class: cls("sm-know", "sm-know--" + state) });

    var top = el("div", { class: "sm-know__top" });
    top.appendChild(el("span", { class: "sm-know__label", text: label }));
    top.appendChild(el("span", { class: "sm-know__tag", text: tag }));
    root.appendChild(top);

    var bar = el("div", {
      class: "sm-know__bar",
      attrs: {
        role: "meter",
        "aria-valuenow": lit,
        "aria-valuemax": total
      }
    });
    for (var i = 0; i < total; i++) {
      bar.appendChild(
        el("span", {
          class: cls("sm-know__seg", i < lit ? "sm-know__seg--on" : null)
        })
      );
    }
    root.appendChild(bar);
    return root;
  }

  /* ----------------------------------------------------------------------
   * FactChip —— 一则本地真相
   * -------------------------------------------------------------------- */
  function FactChip(opts) {
    opts = opts || {};
    var label = opts.label;
    var value = opts.value;
    var state = opts.state || "neutral";
    var dot = opts.dot !== false; // 默认 true

    var root = el("span", { class: cls("sm-fact", "sm-fact--" + state) });
    if (dot) root.appendChild(el("span", { class: "sm-fact__dot" }));
    if (label != null && label !== "") {
      root.appendChild(el("span", { class: "sm-fact__k", text: label }));
    }
    var v = state === "hidden" ? "？？？" : value;
    root.appendChild(el("span", { class: "sm-fact__v", text: v == null ? "" : v }));
    return root;
  }

  /* ----------------------------------------------------------------------
   * Avatar
   * -------------------------------------------------------------------- */
  function Avatar(opts) {
    opts = opts || {};
    var name = opts.name != null ? opts.name : "";
    var size = opts.size || "md";
    var square = !!opts.square;
    var tone = opts.tone || "default";
    var pov = !!opts.pov;
    var verified = !!opts.verified;

    var initials = Array.from(String(name)).slice(0, square ? 2 : 1).join("") || "?";

    var root = el("span", {
      class: cls(
        "sm-avatar",
        "sm-avatar--" + size,
        square ? "sm-avatar--square" : null,
        tone && tone !== "default" ? "sm-avatar--" + tone : null
      ),
      title: name
    });
    root.appendChild(el("span", { text: initials }));
    if (verified) root.appendChild(el("span", { class: "sm-avatar__ring" }));
    if (pov) root.appendChild(el("span", { class: "sm-avatar__pov" }));
    return root;
  }

  /* ----------------------------------------------------------------------
   * Badge
   * -------------------------------------------------------------------- */
  function Badge(opts) {
    opts = opts || {};
    var tone = opts.tone || "neutral";
    var root = el("span", {
      class: cls(
        "sm-badge",
        "sm-badge--" + tone,
        opts.dot ? "sm-badge--dot" : null,
        opts.mono ? "sm-badge--mono" : null,
        opts.square ? "sm-badge--square" : null
      )
    });
    if (opts.children != null) append(root, opts.children);
    else if (opts.text != null) root.appendChild(document.createTextNode(opts.text));
    return root;
  }

  /* ----------------------------------------------------------------------
   * Button
   * -------------------------------------------------------------------- */
  function Button(opts) {
    opts = opts || {};
    var variant = opts.variant || "primary";
    var size = opts.size || "md";
    var loading = !!opts.loading;
    var disabled = !!opts.disabled;

    var btn = el("button", {
      class: cls(
        "sm-btn",
        "sm-btn--" + variant,
        "sm-btn--" + size,
        opts.block ? "sm-btn--block" : null
      ),
      attrs: { type: opts.type || "button" }
    });
    if (disabled || loading) btn.setAttribute("disabled", "");
    if (opts.onClick) btn.addEventListener("click", opts.onClick);

    if (loading) btn.appendChild(el("span", { class: "sm-btn__sp" }));
    if (opts.leftIcon) append(btn, opts.leftIcon);
    if (opts.children != null) {
      append(btn, el("span", null, opts.children));
    } else if (opts.text != null) {
      btn.appendChild(el("span", { text: opts.text }));
    }
    if (opts.rightIcon) append(btn, opts.rightIcon);
    return btn;
  }

  /* ----------------------------------------------------------------------
   * IconButton
   * -------------------------------------------------------------------- */
  function IconButton(opts) {
    opts = opts || {};
    var size = opts.size || "md";
    var variant = opts.variant || "plain";
    var btn = el("button", {
      class: cls(
        "sm-iconbtn",
        "sm-iconbtn--" + size,
        variant && variant !== "plain" ? "sm-iconbtn--" + variant : null
      ),
      attrs: { "aria-label": opts.label != null ? opts.label : "" }
    });
    if (opts.disabled) btn.setAttribute("disabled", "");
    if (opts.onClick) btn.addEventListener("click", opts.onClick);
    append(btn, opts.children != null ? opts.children : opts.icon);
    return btn;
  }

  /* ----------------------------------------------------------------------
   * Switch
   * -------------------------------------------------------------------- */
  function Switch(opts) {
    opts = opts || {};
    var label = el("label", {
      class: cls("sm-switch", opts.disabled ? "sm-switch--disabled" : null)
    });
    var input = el("input", {
      attrs: { type: "checkbox", role: "switch" }
    });
    if (opts.checked) input.checked = true;
    if (opts.disabled) input.setAttribute("disabled", "");
    if (opts.onChange) input.addEventListener("change", opts.onChange);
    label.appendChild(input);

    var track = el("span", { class: "sm-switch__track" });
    track.appendChild(el("span", { class: "sm-switch__thumb" }));
    label.appendChild(track);

    if (opts.label != null && opts.label !== "") {
      label.appendChild(el("span", { text: opts.label }));
    }
    return label;
  }

  /* ----------------------------------------------------------------------
   * Tabs
   * -------------------------------------------------------------------- */
  function Tabs(opts) {
    opts = opts || {};
    var items = opts.items || [];
    var value = opts.value;
    var root = el("div", { class: "sm-tabs", attrs: { role: "tablist" } });
    items.forEach(function (item) {
      var selected = item.id === value;
      var btn = el("button", {
        class: "sm-tab",
        attrs: {
          type: "button",
          role: "tab",
          "aria-selected": selected ? "true" : "false"
        }
      });
      btn.appendChild(document.createTextNode(item.label != null ? item.label : ""));
      if (item.count != null) {
        btn.appendChild(el("span", { class: "sm-tab__count", text: item.count }));
      }
      if (opts.onChange) {
        btn.addEventListener("click", function () {
          opts.onChange(item.id, item);
        });
      }
      root.appendChild(btn);
    });
    return root;
  }

  /* ----------------------------------------------------------------------
   * Card
   * -------------------------------------------------------------------- */
  function Card(opts) {
    opts = opts || {};
    var variant = opts.variant || "default";
    var root = el("div", {
      class: cls("sm-card", variant && variant !== "default" ? "sm-card--" + variant : null)
    });

    if (opts.eyebrow != null || opts.title != null || opts.action != null) {
      var hd = el("div", { class: "sm-card__hd" });
      var titleWrap = el("div", { class: "sm-card__titles" });
      if (opts.eyebrow != null) {
        titleWrap.appendChild(el("div", { class: "sm-card__eyebrow", text: opts.eyebrow }));
      }
      if (opts.title != null) {
        titleWrap.appendChild(el("div", { class: "sm-card__title", text: opts.title }));
      }
      hd.appendChild(titleWrap);
      if (opts.action != null) {
        var act = el("div", { class: "sm-card__action" });
        append(act, opts.action);
        hd.appendChild(act);
      }
      root.appendChild(hd);
    }

    if (opts.children != null) {
      var body = el("div", {
        class: cls("sm-card__body", opts.bodyClass)
      });
      append(body, opts.children);
      root.appendChild(body);
    }

    if (opts.footer != null) {
      var foot = el("div", { class: "sm-card__foot" });
      append(foot, opts.footer);
      root.appendChild(foot);
    }
    return root;
  }

  /* ----------------------------------------------------------------------
   * Field —— .sm-field / .sm-input-wrap / .sm-input(本项目主用自定义输入,Field 备用)
   * -------------------------------------------------------------------- */
  function Field(opts) {
    opts = opts || {};
    var size = opts.size || "md";
    var root = el("div", {
      class: cls("sm-field", "sm-h-" + size)
    });

    if (opts.label != null && opts.label !== "") {
      root.appendChild(el("label", {
        class: "sm-field__label",
        attrs: opts.id ? { for: opts.id } : null,
        text: opts.label
      }));
    }

    var wrap = el("div", { class: "sm-input-wrap" });
    if (opts.disabled) wrap.classList.add("sm-input-wrap--disabled");
    if (opts.invalid) wrap.classList.add("sm-input-wrap--invalid");

    if (opts.leftAdorn != null) {
      var la = el("span", { class: "sm-field__adorn" });
      append(la, opts.leftAdorn);
      wrap.appendChild(la);
    }

    var input = el("input", {
      class: cls("sm-input", opts.mono ? "sm-input--mono" : null),
      attrs: {
        type: opts.type || "text",
        id: opts.id,
        placeholder: opts.placeholder != null ? opts.placeholder : ""
      }
    });
    if (opts.value != null) input.value = opts.value;
    if (opts.disabled) input.setAttribute("disabled", "");
    if (opts.onInput) input.addEventListener("input", opts.onInput);
    if (opts.onKeyDown) input.addEventListener("keydown", opts.onKeyDown);
    wrap.appendChild(input);

    if (opts.rightAdorn != null) {
      var ra = el("span", { class: "sm-field__adorn" });
      append(ra, opts.rightAdorn);
      wrap.appendChild(ra);
    }

    root.appendChild(wrap);

    if (opts.hint != null && opts.hint !== "") {
      root.appendChild(el("div", {
        class: cls("sm-field__hint", opts.invalid ? "sm-field__hint--err" : null),
        text: opts.hint
      }));
    }

    // 暴露 input 供调用方取值(不影响 DOM 结构)
    root._input = input;
    return root;
  }

  /* ----------------------------------------------------------------------
   * 挂到 window.SM
   * -------------------------------------------------------------------- */
  window.SM = {
    el: el,
    icon: icon,
    clear: clear,
    Seal: Seal,
    FogVeil: FogVeil,
    KnowledgeMeter: KnowledgeMeter,
    FactChip: FactChip,
    Avatar: Avatar,
    Badge: Badge,
    Button: Button,
    IconButton: IconButton,
    Switch: Switch,
    Tabs: Tabs,
    Card: Card,
    Field: Field
  };
})(window, document);
