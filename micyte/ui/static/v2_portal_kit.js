/**
 * MiCyte kit: the motions every surface shares (kit.css holds the looks).
 *
 * A surface writes markup with the kit's classes and `data-kit="<name>"`, then calls
 * `MyCiteKit.adopt(root)` once on what it drew. Each primitive can also be made by hand
 * (`MyCiteKit.sheet(el, options)` and so on) when the surface needs what it returns.
 *
 *   sheet     three stops, a grip that is a button, a thumb it follows, a flick it carries
 *   seg       the chosen mark of a segmented control glides to the option pressed
 *   search    a field that widens when typed in; its Cancel empties and leaves it
 *   hold      a button that acts only when held to the end
 *   busy      a button shows the work it started, and is not pressed twice
 *   menu      a panel opens out of the button that opened it
 *   switch    `role="switch"` flips on a press and says so
 *   handoff   a skeleton gives way to the thing it stood for
 *
 * Every primitive says what happened with an event on its own element (`kit:detent`,
 * `kit:confirm`, `kit:cancel`, `kit:toggle`), so a surface listens and holds no second
 * copy of the state. Adopting an element twice is harmless: the second call returns the
 * first one's handle.
 */
(function () {
  "use strict";

  var HANDLE = "__myciteKit";

  function say(el, name, detail) {
    el.dispatchEvent(new CustomEvent(name, { bubbles: true, detail: detail || {} }));
  }

  function once(el, name, make) {
    var held = el[HANDLE] || (el[HANDLE] = {});
    if (!held[name]) held[name] = make();
    return held[name];
  }

  function reduced() {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  // ── sheet ───────────────────────────────────────────────────────────────────────────
  // `el` is a `.kit-sheet` holding a `.kit-sheet__grip` button, a `.kit-sheet__head` and a
  // `.kit-sheet__body`. PEEK is as tall as the grip and the head, measured, so a surface
  // never spells a height. The grip and the head's bare ground take the drag; a control in
  // the head stays a control.
  var STOPS = ["peek", "half", "full"];
  var FLICK = 0.6; // px a millisecond: a release faster than this goes one stop further

  function sheet(el, options) {
    return once(el, "sheet", function () {
      var opts = options || {};
      var stops = (opts.stops || STOPS).slice();
      var grip = el.querySelector(".kit-sheet__grip");
      var head = el.querySelector(".kit-sheet__head");
      var labels = opts.labels || { peek: "Open the panel", half: "Open the panel fully", full: "Close the panel" };

      function get() { return el.getAttribute("data-detent") || stops[0]; }

      function measure() {
        var px = (grip ? grip.offsetHeight : 0) + (head ? head.offsetHeight : 0);
        if (px > 0) el.style.setProperty("--kit-sheet-peek", px + "px");
        return px;
      }

      function set(next, by) {
        if (stops.indexOf(next) < 0) next = stops[0];
        var from = get();
        el.setAttribute("data-detent", next);
        if (grip) {
          grip.setAttribute("aria-expanded", next === stops[0] ? "false" : "true");
          grip.setAttribute("aria-label", labels[next] || labels.peek);
        }
        if (from !== next) say(el, "kit:detent", { detent: next, from: from, by: by || "api" });
      }

      function px(name) {
        var box = el.parentElement ? el.parentElement.getBoundingClientRect().height : window.innerHeight;
        if (name === "peek") return measure() || 96;
        return box * (name === "half" ? 0.54 : 0.94);
      }

      function nearest(height) {
        return stops.reduce(function (best, name) {
          return Math.abs(px(name) - height) < Math.abs(px(best) - height) ? name : best;
        }, stops[0]);
      }

      var drag = null;
      function begin(event) {
        if (event.pointerType === "mouse" && event.button !== 0) return;
        if (event.currentTarget === head && event.target.closest &&
            event.target.closest("a, button, input, select, textarea, [role=option], [tabindex]")) return;
        drag = { y: event.clientY, h: el.getBoundingClientRect().height, id: event.pointerId,
                 moved: false, v: 0, t: Date.now(), on: event.currentTarget };
        try { drag.on.setPointerCapture(event.pointerId); } catch (_e) {}
      }
      function move(event) {
        if (!drag || event.pointerId !== drag.id) return;
        var dy = drag.y - event.clientY;
        if (!drag.moved) {
          if (Math.abs(dy) < 4) return;
          drag.moved = true;
          el.setAttribute("data-dragging", "");
        }
        var now = Date.now();
        var next = Math.max(px(stops[0]), Math.min(px(stops[stops.length - 1]), drag.h + dy));
        drag.v = (next - el.getBoundingClientRect().height) / Math.max(1, now - drag.t);
        drag.t = now;
        el.style.height = next + "px";
      }
      function end(event) {
        if (!drag || (event && event.pointerId !== drag.id)) return;
        var was = drag;
        drag = null;
        try { was.on.releasePointerCapture(was.id); } catch (_e) {}
        if (!was.moved) return; // a tap: the grip's click decides
        var landed = nearest(el.getBoundingClientRect().height);
        // A flick is a thumb still moving as it lets go. One that stopped first (no move
        // for a moment) set the sheet down where it is, however fast it got there.
        if (Date.now() - was.t > 90) was.v = 0;
        if (Math.abs(was.v) > FLICK) {
          var to = stops.indexOf(landed) + (was.v > 0 ? 1 : -1);
          if (to >= 0 && to < stops.length) landed = stops[to];
        }
        el.style.height = "";
        el.removeAttribute("data-dragging");
        el.__kitDragged = Date.now();
        set(landed, "drag");
      }
      [grip, head].forEach(function (part) {
        if (!part) return;
        part.addEventListener("pointerdown", begin);
        part.addEventListener("pointermove", move);
        part.addEventListener("pointerup", end);
        part.addEventListener("pointercancel", end);
      });
      if (grip) {
        grip.addEventListener("click", function () {
          // The click that ends a drag is the drag's, not a press.
          if (el.__kitDragged && Date.now() - el.__kitDragged < 350) return;
          set(stops[(stops.indexOf(get()) + 1) % stops.length], "press");
        });
      }
      el.addEventListener("keydown", function (event) {
        if (event.key !== "Escape" || get() === stops[0] || event.defaultPrevented) return;
        set(stops[0], "escape");
        if (grip) grip.focus();
      });
      if (window.ResizeObserver && head) new ResizeObserver(measure).observe(head);
      measure();
      set(get(), "api");
      return { el: el, get: get, set: set, measure: measure, px: px, stops: stops };
    });
  }

  // ── seg ─────────────────────────────────────────────────────────────────────────────
  // `el` is a row of options, one of them `aria-pressed="true"` (or `aria-selected`, or
  // `aria-current`). The mark is placed under it and follows when another is pressed.
  var CHOSEN = '[aria-pressed="true"], [aria-selected="true"], [aria-current]:not([aria-current="false"])';

  function seg(el) {
    return once(el, "seg", function () {
      var thumb = document.createElement("span");
      thumb.className = "kit-seg__thumb";
      thumb.setAttribute("aria-hidden", "true");
      el.insertBefore(thumb, el.firstChild);
      el.classList.add("kit-seg");
      var placed = false;

      function place() {
        var chosen = null;
        Array.prototype.some.call(el.children, function (child) {
          if (child !== thumb && !child.hidden && child.matches(CHOSEN)) { chosen = child; return true; }
          return false;
        });
        if (!chosen || !chosen.offsetWidth) {
          el.setAttribute("data-kit-none", "");
          return;
        }
        // The first placing, and one that follows nothing, are not journeys.
        if (!placed || el.hasAttribute("data-kit-none")) {
          el.setAttribute("data-kit-still", "");
          window.requestAnimationFrame(function () { el.removeAttribute("data-kit-still"); });
        }
        el.removeAttribute("data-kit-none");
        el.style.setProperty("--kit-seg-x", chosen.offsetLeft + "px");
        el.style.setProperty("--kit-seg-w", chosen.offsetWidth + "px");
        el.setAttribute("data-kit-ready", "");
        placed = true;
      }

      new MutationObserver(place).observe(el, {
        attributes: true, subtree: true, childList: true,
        attributeFilter: ["aria-pressed", "aria-selected", "aria-current", "hidden"],
      });
      if (window.ResizeObserver) new ResizeObserver(place).observe(el);
      place();
      return { el: el, place: place };
    });
  }

  // ── search ──────────────────────────────────────────────────────────────────────────
  // `el` is a `.kit-search` holding an input and a `.kit-search__cancel` button. Cancel
  // empties the field, tells whoever listens to it (`input`), and gives the focus back to
  // the page.
  function search(el) {
    return once(el, "search", function () {
      var input = el.querySelector("input");
      var cancel = el.querySelector(".kit-search__cancel");
      if (!input) return { el: el };
      function open(on) {
        if (on) el.setAttribute("data-expanded", "");
        else el.removeAttribute("data-expanded");
        if (cancel) cancel.tabIndex = on ? 0 : -1;
      }
      input.addEventListener("focus", function () { open(true); });
      input.addEventListener("blur", function () {
        window.setTimeout(function () {
          if (!el.contains(document.activeElement) && !input.value) open(false);
        }, 0);
      });
      if (cancel) {
        // The press must not take the focus first, or the field would close under it.
        cancel.addEventListener("pointerdown", function (event) { event.preventDefault(); });
        cancel.addEventListener("click", function () {
          input.value = "";
          input.dispatchEvent(new Event("input", { bubbles: true }));
          input.blur();
          open(false);
          say(el, "kit:cancel");
        });
      }
      open(document.activeElement === input || !!input.value);
      return { el: el, input: input, open: open };
    });
  }

  // ── hold ────────────────────────────────────────────────────────────────────────────
  // A `.kit-hold` button. Held for `data-kit-ms` (900 by default) it says `kit:confirm`;
  // let go sooner and nothing happened. A plain click never reaches the page's own
  // listener. Space or Enter held down is the same hold for a keyboard.
  function hold(el, options) {
    return once(el, "hold", function () {
      var ms = Number((options || {}).ms || el.getAttribute("data-kit-ms")) || 900;
      var started = 0;
      var frame = 0;

      function stop(confirmed) {
        window.cancelAnimationFrame(frame);
        started = 0;
        el.removeAttribute("data-holding");
        if (confirmed) {
          el.setAttribute("data-confirmed", "");
          el.style.setProperty("--kit-hold", "1");
          say(el, "kit:confirm");
        } else {
          el.style.setProperty("--kit-hold", "0");
        }
      }
      function tick() {
        if (!started) return;
        var part = Math.min(1, (Date.now() - started) / ms);
        el.style.setProperty("--kit-hold", String(part));
        if (part >= 1) stop(true);
        else frame = window.requestAnimationFrame(tick);
      }
      function start() {
        if (started || el.disabled || el.getAttribute("aria-disabled") === "true") return;
        el.removeAttribute("data-confirmed");
        el.setAttribute("data-holding", "");
        started = Date.now();
        tick();
      }
      el.addEventListener("pointerdown", function (event) {
        if (event.pointerType === "mouse" && event.button !== 0) return;
        start();
      });
      ["pointerup", "pointerleave", "pointercancel", "blur"].forEach(function (name) {
        el.addEventListener(name, function () { if (started) stop(false); });
      });
      el.addEventListener("keydown", function (event) {
        if ((event.key === " " || event.key === "Enter") && !event.repeat) start();
      });
      el.addEventListener("keyup", function (event) {
        if ((event.key === " " || event.key === "Enter") && started) stop(false);
      });
      // The click a press ends in is never the act: the act is `kit:confirm`.
      el.addEventListener("click", function (event) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }, true);
      el.addEventListener("contextmenu", function (event) { event.preventDefault(); });
      if (!el.title) el.title = "Press and hold";
      return { el: el, reset: function () { el.removeAttribute("data-confirmed"); stop(false); } };
    });
  }

  // ── busy ────────────────────────────────────────────────────────────────────────────
  // `button` (a `.kit-progress`) shows `work`, a promise, until it settles: it keeps its
  // width, refuses a second press, and says done for a moment when the work succeeded.
  // `progress(part)` on the returned handle fills the bar when the length is known.
  function busy(button, work) {
    button.classList.add("kit-progress");
    button.style.minWidth = button.getBoundingClientRect().width + "px";
    button.setAttribute("data-busy", "");
    button.setAttribute("aria-busy", "true");
    button.setAttribute("aria-disabled", "true");
    function refuse(event) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
    button.addEventListener("click", refuse, true);
    function settle(ok) {
      button.removeEventListener("click", refuse, true);
      button.removeAttribute("data-busy");
      button.removeAttribute("aria-busy");
      button.removeAttribute("aria-disabled");
      button.style.removeProperty("--kit-progress");
      if (ok) {
        button.setAttribute("data-done", "");
        window.setTimeout(function () {
          button.removeAttribute("data-done");
          button.style.minWidth = "";
        }, reduced() ? 0 : 700);
      } else {
        button.style.minWidth = "";
      }
    }
    Promise.resolve(work).then(function () { settle(true); }, function () { settle(false); });
    return {
      progress: function (part) {
        button.style.setProperty("--kit-progress", String(Math.max(0, Math.min(1, Number(part) || 0))));
      },
    };
  }

  // ── menu ────────────────────────────────────────────────────────────────────────────
  // `panel` (a `.kit-menu`, `hidden` when shut) opens out of `trigger`. A press outside,
  // or Escape, shuts it and gives the focus back to the trigger.
  function menu(trigger, panel) {
    return once(panel, "menu", function () {
      panel.classList.add("kit-menu");

      function origin() {
        var p = panel.getBoundingClientRect();
        var t = trigger.getBoundingClientRect();
        var x = Math.max(0, Math.min(p.width, t.left + t.width / 2 - p.left));
        var y = Math.max(0, Math.min(p.height, t.top + t.height / 2 - p.top));
        panel.style.transformOrigin = x + "px " + y + "px";
      }
      function isOpen() { return !panel.hidden && panel.hasAttribute("data-open"); }
      function open() {
        if (isOpen()) return;
        panel.hidden = false;
        origin();
        // One frame at the small size, so the growing is drawn.
        window.requestAnimationFrame(function () { panel.setAttribute("data-open", ""); });
        trigger.setAttribute("aria-expanded", "true");
        document.addEventListener("pointerdown", outside, true);
        document.addEventListener("keydown", escape, true);
        say(panel, "kit:toggle", { open: true });
      }
      function close(focus) {
        if (panel.hidden) return;
        panel.removeAttribute("data-open");
        trigger.setAttribute("aria-expanded", "false");
        document.removeEventListener("pointerdown", outside, true);
        document.removeEventListener("keydown", escape, true);
        var done = function () { if (!panel.hasAttribute("data-open")) panel.hidden = true; };
        if (reduced()) done();
        else window.setTimeout(done, 230);
        if (focus) trigger.focus();
        say(panel, "kit:toggle", { open: false });
      }
      function outside(event) {
        if (panel.contains(event.target) || trigger.contains(event.target)) return;
        close(false);
      }
      // Escape shuts it wherever the focus is: on the button that opened it as much as in it.
      function escape(event) {
        if (event.key !== "Escape") return;
        event.stopPropagation();
        close(true);
      }
      trigger.addEventListener("click", function (event) {
        event.preventDefault();
        if (isOpen()) close(false);
        else open();
      });
      trigger.setAttribute("aria-expanded", String(isOpen()));
      return { open: open, close: close, isOpen: isOpen };
    });
  }

  // ── switch ──────────────────────────────────────────────────────────────────────────
  function flip(el) {
    return once(el, "switch", function () {
      if (!el.querySelector(".kit-switch__knob")) {
        var knob = document.createElement("span");
        knob.className = "kit-switch__knob";
        knob.setAttribute("aria-hidden", "true");
        el.appendChild(knob);
      }
      if (!el.hasAttribute("aria-checked")) el.setAttribute("aria-checked", "false");
      el.addEventListener("click", function () {
        if (el.disabled || el.getAttribute("aria-disabled") === "true") return;
        var on = el.getAttribute("aria-checked") !== "true";
        el.setAttribute("aria-checked", String(on));
        say(el, "kit:toggle", { on: on });
      });
      return { el: el };
    });
  }

  // ── handoff ─────────────────────────────────────────────────────────────────────────
  function handoff(el, loading) {
    if (loading) el.setAttribute("data-kit-loading", "");
    else el.removeAttribute("data-kit-loading");
    el.setAttribute("aria-busy", String(!!loading));
  }

  var ADOPT = { sheet: sheet, seg: seg, search: search, hold: hold, switch: flip };

  function adopt(root) {
    var scope = root || document;
    var found = Array.prototype.slice.call(scope.querySelectorAll("[data-kit]"));
    if (scope.nodeType === 1 && scope.hasAttribute("data-kit")) found.unshift(scope);
    found.forEach(function (el) {
      var make = ADOPT[el.getAttribute("data-kit")];
      if (make) make(el);
    });
    return found.length;
  }

  window.MyCiteKit = {
    adopt: adopt, sheet: sheet, seg: seg, search: search, hold: hold, busy: busy, menu: menu,
    flip: flip, handoff: handoff, STOPS: STOPS,
  };
})();
