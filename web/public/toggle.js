/**
 * KROVEX website toggle helper (public/toggle.js)
 * A small vanilla-JS utility for simple interactive toggles.
 * Usage:
 *   - Add data-krovex-toggle="targetId" to a button
 *   - Add id="targetId" and class "is-collapsed" (optional) to the target
 *   - Optional: data-toggle-group="name" to make it behave like an accordion
 */
(function () {
  "use strict";

  function setState(btn, target, open) {
    btn.setAttribute("aria-expanded", String(open));
    target.classList.toggle("is-collapsed", !open);
    target.style.maxHeight = open ? target.scrollHeight + "px" : "0px";
    target.style.opacity = open ? "1" : "0";
  }

  function initToggle(btn) {
    var id = btn.getAttribute("data-krovex-toggle");
    if (!id) return;
    var target = document.getElementById(id);
    if (!target) return;

    target.style.overflow = "hidden";
    target.style.transition = "max-height 220ms ease, opacity 220ms ease";

    var startOpen = btn.getAttribute("aria-expanded") === "true" || !target.classList.contains("is-collapsed");
    setState(btn, target, startOpen);

    btn.addEventListener("click", function () {
      var open = btn.getAttribute("aria-expanded") === "true";
      var group = btn.getAttribute("data-toggle-group");
      if (group && !open) {
        document.querySelectorAll('[data-toggle-group="' + group + '"][data-krovex-toggle]').forEach(function (other) {
          if (other === btn) return;
          var otherId = other.getAttribute("data-krovex-toggle");
          var otherTarget = otherId ? document.getElementById(otherId) : null;
          if (otherTarget) setState(other, otherTarget, false);
        });
      }
      setState(btn, target, !open);
    });
  }

  function initAll() {
    document.querySelectorAll("[data-krovex-toggle]").forEach(initToggle);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initAll);
  } else {
    initAll();
  }

  // Expose a tiny API for manual use.
  window.KrovexToggle = { init: initAll, initToggle: initToggle };
})();
