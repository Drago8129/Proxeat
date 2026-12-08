"""2026 'Graffiti-Luxury' theme: CSS, pure-CSS splash screen, neon SVG doodles."""

PINK, CYAN, LIME, PURPLE, ORANGE = "#FF2D78", "#00F5FF", "#BFFF00", "#7B2FFF", "#FF9D00"


def _svg(body: str, color: str, size: int = 64, extra: str = "") -> str:
    return (f'<svg class="doodle" width="{size}" height="{size}" viewBox="0 0 64 64" fill="none" '
            f'stroke="{color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" '
            f'style="filter:drop-shadow(0 0 6px {color});{extra}">{body}</svg>')


PIZZA = '<path d="M8 14 Q32 2 56 14 L32 58 Z"/><circle cx="26" cy="22" r="3"/><circle cx="38" cy="24" r="3"/><circle cx="32" cy="38" r="3"/>'
BURGER = '<path d="M10 26 Q32 6 54 26 Z"/><path d="M8 34 H56"/><path d="M10 42 H54"/><path d="M12 50 Q32 58 52 50 L54 42 H10 Z"/>'
CUP = '<path d="M12 18 H44 L40 50 H16 Z"/><path d="M44 24 H52 Q56 30 50 36 H42"/><path d="M20 8 Q24 2 28 8 M32 8 Q36 2 40 8"/>'
FORK = '<path d="M20 6 V26 M14 6 V22 Q14 28 20 28 Q26 28 26 22 V6 M20 28 V58"/><path d="M44 6 Q54 14 50 32 H44 V58"/>'
CHILI = '<path d="M14 40 Q14 18 40 14 Q46 12 50 8"/><path d="M14 40 Q30 56 52 30 Q44 38 26 36"/>'


def _doodles(items, extra_cls=""):
    out = []
    for i, (body, color, size, style) in enumerate(items):
        out.append(f'<div class="dd {extra_cls} dd{i}" style="{style}">{_svg(body, color, size)}</div>')
    return "".join(out)


DOODLE_HTML = '<div class="doodle-layer right">' + _doodles([
    (PIZZA, PINK, 54, "right:10px;top:12%;"),
    (CUP, CYAN, 48, "right:60px;top:42%;"),
    (BURGER, LIME, 50, "right:14px;top:68%;"),
    (CHILI, ORANGE, 46, "right:70px;top:88%;"),
]) + "</div>"

SIDEBAR_DOODLE_HTML = '<div class="doodle-layer side">' + _doodles([
    (FORK, CYAN, 44, "left:8px;top:0;"),
    (PIZZA, PINK, 40, "right:10px;top:46%;"),
    (CHILI, LIME, 40, "left:20px;top:78%;"),
]) + "</div>"

TITLE_DOODLE = _svg(FORK, CYAN, 22).replace('class="doodle"', 'class="doodle title-doodle"')

SPLASH_HTML = f"""
<input type="checkbox" id="sp-dismiss">
<div id="proxeat-splash">
  <div class="sp-blob b1"></div><div class="sp-blob b2"></div><div class="sp-blob b3"></div>
  <div class="sp-drip d1"></div><div class="sp-drip d2"></div><div class="sp-drip d3"></div><div class="sp-drip d4"></div>
  <div class="sp-food f1">{_svg(PIZZA, PINK, 72)}</div>
  <div class="sp-food f2">{_svg(BURGER, LIME, 64)}</div>
  <div class="sp-food f3">{_svg(CUP, CYAN, 60)}</div>
  <div class="sp-food f4">{_svg(CHILI, ORANGE, 56)}</div>
  <div class="sp-center">
    <div class="sp-title">Proxeat</div>
    <div class="sp-sub">find food. fast. everywhere.</div>
    <label for="sp-dismiss" class="sp-swipe-btn" role="button" tabindex="0">
      <span class="sp-arrows" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="17 14 12 9 7 14"></polyline>
          <polyline points="17 20 12 15 7 20" opacity="0.55"></polyline>
        </svg>
      </span>
      <span>Swipe Up to Explore</span>
    </label>
  </div>
</div>
"""

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Rubik+Spray+Paint&family=Space+Grotesk:wght@400;500;700&family=Inter:wght@400;500;600&display=swap');
:root{--pink:#FF2D78;--cyan:#00F5FF;--lime:#BFFF00;--purple:#7B2FFF;--orange:#FF9D00;--bg:#08080F;--card:#0D0D18;}
.stApp{background:
  radial-gradient(900px 500px at 8% -5%,rgba(255,45,120,.16),transparent 60%),
  radial-gradient(800px 500px at 95% 5%,rgba(0,245,255,.12),transparent 60%),
  radial-gradient(900px 600px at 50% 110%,rgba(123,47,255,.18),transparent 60%),var(--bg);
  font-family:'Inter',sans-serif;color:#e8e8f2;}
header[data-testid="stHeader"]{background:transparent;}
.block-container{padding-top:1.2rem;padding-bottom:1rem;max-width:1500px;}
[data-testid="stSidebar"]{background:rgba(13,13,24,.92);border-right:1px solid rgba(255,45,120,.25);}
[data-testid="stSidebarContent"]{position:relative;}
[data-testid="stSidebarHeader"]{height:3.2rem!important;margin-bottom:-2.75rem!important;position:relative;z-index:2;pointer-events:none;}
[data-testid="stSidebarCollapseButton"]{pointer-events:auto;}
h1,h2,h3,.sb-h{font-family:'Space Grotesk',sans-serif;}
.logo{font-family:'Rubik Spray Paint',cursive;font-size:2.1rem;line-height:1;padding-right:2.6rem;
  background:linear-gradient(90deg,var(--pink),var(--orange));-webkit-background-clip:text;color:transparent;
  filter:drop-shadow(0 0 10px rgba(255,45,120,.45));}
.badge{display:inline-block;margin-top:.5rem;padding:.25rem .65rem;border-radius:999px;font-size:.72rem;
  border:1px solid var(--cyan);color:var(--cyan);background:rgba(0,245,255,.07);}
.badge.demo{border-color:var(--orange);color:var(--orange);background:rgba(255,157,0,.08);}
.sb-h{font-weight:700;font-size:.8rem;letter-spacing:.12em;text-transform:uppercase;color:var(--lime);margin:1.1rem 0 .3rem;}
.loc-chip{margin-top:.5rem;padding:.5rem .7rem;border-radius:10px;background:var(--card);
  border:1px solid rgba(123,47,255,.45);font-size:.82rem;}
.loc-chip b{color:var(--cyan);} .loc-chip span{color:#9a9ab5;font-size:.74rem;}
.legend-row{display:flex;align-items:center;gap:.55rem;font-size:.8rem;margin:.22rem 0;color:#cfcfe0;}
.legend-dot{width:11px;height:11px;border-radius:50%;box-shadow:0 0 8px currentColor;}
.topbar{display:flex;flex-wrap:wrap;gap:.6rem 1.2rem;align-items:center;padding:.6rem 1rem;margin-bottom:.7rem;
  border-radius:14px;background:rgba(13,13,24,.8);border:1px solid rgba(255,255,255,.08);backdrop-filter:blur(8px);}
.topbar .brand{font-family:'Rubik Spray Paint',cursive;font-size:1.5rem;color:var(--pink);text-shadow:0 0 12px rgba(255,45,120,.6);}
.topbar .chip{font-size:.78rem;color:#b8b8cf;} .topbar .chip b{color:var(--lime);font-weight:600;}
.stat-bar{display:flex;gap:.5rem;margin-bottom:.6rem;}
.stat-pill{flex:1;text-align:center;padding:.45rem .3rem;border-radius:12px;background:var(--card);
  border:1px solid rgba(0,245,255,.25);} .stat-pill .v{font-family:'Space Grotesk';font-weight:700;font-size:1.05rem;color:var(--cyan);}
.stat-pill .l{font-size:.68rem;color:#8d8da8;text-transform:uppercase;letter-spacing:.08em;}
.sel-panel{padding:.7rem .9rem;margin-bottom:.6rem;border-radius:14px;background:var(--card);
  border:1px solid var(--orange);box-shadow:0 0 18px rgba(255,157,0,.25);}
.sel-panel .t{font-family:'Space Grotesk';font-weight:700;color:var(--orange);font-size:1rem;}
.sel-panel .m{font-size:.8rem;color:#c5c5d8;} .sel-panel a{color:var(--cyan);}
.sec-h{font-family:'Space Grotesk';font-weight:700;font-size:.85rem;letter-spacing:.08em;text-transform:uppercase;margin:.8rem 0 .3rem;}
.meta-grid{display:grid;grid-template-columns:1fr 1fr;gap:.45rem;margin-top:.5rem;}
.meta-grid div{padding:.45rem .6rem;border-radius:10px;background:var(--card);border:1px solid rgba(123,47,255,.35);font-size:.78rem;}
.meta-grid b{display:block;color:var(--cyan);font-size:.92rem;}
.about-note{padding:.75rem .95rem;margin-bottom:.75rem;border-radius:12px;background:rgba(0,245,255,.06);border:1px solid rgba(0,245,255,.28);font-size:.82rem;line-height:1.5;color:#d8d8ec;}
.about-note b{color:var(--cyan);}
.about-note .dev{margin-top:.3rem;font-size:.78rem;color:#a5a5c4;}
.about-note .dev span{color:var(--pink);font-weight:600;white-space:nowrap;}
.footer-note{margin-top:1.1rem;padding:.75rem 1rem;border-top:1px solid rgba(255,255,255,.08);text-align:center;font-size:.78rem;line-height:1.5;color:#9a9ab5;display:flex;flex-wrap:wrap;justify-content:center;gap:.25rem .7rem;}
.footer-note b{color:var(--cyan);} .footer-note .dev{color:var(--pink);font-weight:600;white-space:nowrap;}
.stTextInput input{background:var(--card)!important;border:1px solid rgba(255,45,120,.45)!important;color:#fff!important;border-radius:12px!important;}
.stTextInput input:focus{box-shadow:0 0 0 2px rgba(255,45,120,.4)!important;}
.stButton>button{background:var(--card);color:#e8e8f2;border:1px solid rgba(255,255,255,.12);border-radius:12px;text-align:left;
  justify-content:flex-start;transition:all .15s;}
.stButton>button:hover{border-color:var(--pink);color:#fff;box-shadow:0 0 12px rgba(255,45,120,.35);transform:translateX(2px);}
[class*="st-key-sec_nn"] .stButton>button{border-left:4px solid #ef4444;}
[class*="st-key-sec_knn"] .stButton>button{border-left:4px solid #10b981;}
[class*="st-key-sec_range"] .stButton>button{border-left:4px solid #3b82f6;}
[class*="st-key-sec_search"] .stButton>button{border-left:4px solid #8b5cf6;}
[data-testid="stExpander"]{background:rgba(13,13,24,.7);border:1px solid rgba(255,255,255,.08);border-radius:12px;}
.doodle-layer{position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:0;}
.doodle-layer.right{position:fixed;right:0;top:0;bottom:0;width:140px;}
.doodle-layer .dd{position:absolute;opacity:.16;animation:floaty 7s ease-in-out infinite;pointer-events:none;}
.doodle-layer .dd1{animation-delay:-2s}.doodle-layer .dd2{animation-delay:-4s}.doodle-layer .dd3{animation-delay:-5.5s}
.title-doodle{vertical-align:middle;margin-left:.4rem;opacity:.9;}
@keyframes floaty{0%,100%{transform:translateY(0) rotate(-6deg)}50%{transform:translateY(-16px) rotate(8deg)}}

/* ---------- splash (CSS + touch swipe-up cover) ---------- */
div[data-testid="stElementContainer"]:has(iframe[height="0"]){position:absolute;width:0;height:0;overflow:hidden;margin:0;padding:0;pointer-events:none;}
#sp-dismiss{position:fixed;opacity:0;pointer-events:none;width:1px;height:1px;}
#proxeat-splash{position:fixed;inset:0;height:100dvh;z-index:999999;display:flex;align-items:center;justify-content:center;overflow:hidden;padding:1.5rem;
  touch-action:none;overscroll-behavior:none;-webkit-user-select:none;user-select:none;
  background:radial-gradient(700px 500px at 20% 20%,rgba(255,45,120,.35),transparent 60%),
             radial-gradient(700px 500px at 80% 80%,rgba(0,245,255,.28),transparent 60%),#08080F;
  transform:translateY(0);transition:transform .72s cubic-bezier(.22,1,.36,1),opacity .55s ease .15s,visibility .72s;}
#sp-dismiss:checked ~ #proxeat-splash, #proxeat-splash.dismissed{transform:translateY(-105%)!important;opacity:0;visibility:hidden;pointer-events:none;}
.sp-blob{position:absolute;border-radius:50%;filter:blur(60px);opacity:.55;animation:blob 9s ease-in-out infinite;}
.sp-blob.b1{width:380px;height:380px;background:var(--pink);left:-80px;top:-60px;}
.sp-blob.b2{width:340px;height:340px;background:var(--cyan);right:-60px;bottom:-40px;animation-delay:-3s;}
.sp-blob.b3{width:300px;height:300px;background:var(--purple);left:40%;top:55%;animation-delay:-6s;}
.sp-drip{position:absolute;top:0;width:12px;border-radius:0 0 12px 12px;background:var(--pink);box-shadow:0 0 14px var(--pink);animation:drip 3.4s ease-in infinite;}
.sp-drip.d1{left:12%;height:90px}.sp-drip.d2{left:37%;height:140px;background:var(--cyan);box-shadow:0 0 14px var(--cyan);animation-delay:-1s}
.sp-drip.d3{left:63%;height:110px;background:var(--lime);box-shadow:0 0 14px var(--lime);animation-delay:-2s}.sp-drip.d4{left:86%;height:160px;animation-delay:-.5s}
.sp-food{position:absolute;opacity:.9;animation:floaty 5s ease-in-out infinite;}
.sp-food.f1{left:14%;top:62%}.sp-food.f2{right:16%;top:20%;animation-delay:-1.5s}.sp-food.f3{left:20%;top:16%;animation-delay:-3s}.sp-food.f4{right:20%;top:68%;animation-delay:-2s}
.sp-center{position:relative;z-index:2;text-align:center;max-width:92vw;}
.sp-title{font-family:'Rubik Spray Paint',cursive;font-size:clamp(3.4rem,11vw,7.5rem);line-height:1;color:#fff;
  text-shadow:0 0 18px var(--pink),0 0 42px var(--pink),0 0 80px var(--purple);}
.sp-sub{margin-top:.6rem;font-family:'Space Grotesk';letter-spacing:.2em;text-transform:uppercase;color:var(--cyan);text-shadow:0 0 10px var(--cyan);font-size:clamp(.75rem,2.4vw,1rem);}
.sp-swipe-btn{display:inline-flex;align-items:center;justify-content:center;gap:10px;margin-top:2rem;padding:14px 28px;min-height:48px;
  border-radius:999px;border:1px solid rgba(0,245,255,.55);cursor:pointer;user-select:none;-webkit-tap-highlight-color:transparent;touch-action:manipulation;
  background:linear-gradient(135deg,rgba(255,45,120,.26),rgba(0,245,255,.16)),rgba(13,13,24,.88);
  color:#fff;font-family:'Space Grotesk',sans-serif;font-weight:700;font-size:1rem;letter-spacing:.04em;
  box-shadow:0 0 22px rgba(255,45,120,.32),0 0 12px rgba(0,245,255,.22),inset 0 1px 0 rgba(255,255,255,.15);
  animation:swipeFloat 1.9s ease-in-out infinite;transition:transform .2s ease,border-color .2s ease,box-shadow .2s ease;}
.sp-swipe-btn:hover{border-color:var(--pink);box-shadow:0 0 30px rgba(255,45,120,.55),0 0 18px rgba(0,245,255,.35);}
.sp-swipe-btn:active{transform:translateY(-6px) scale(.98);}
.sp-arrows{display:inline-flex;align-items:center;color:var(--cyan);animation:swipeArrows 1.3s ease-in-out infinite;}
#sp-dismiss:checked ~ #proxeat-splash .sp-swipe-btn{transform:translateY(-18px);opacity:.6;}
@keyframes swipeFloat{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
@keyframes swipeArrows{0%{transform:translateY(3px);opacity:.55}50%{transform:translateY(-4px);opacity:1}100%{transform:translateY(3px);opacity:.55}}
@keyframes blob{0%,100%{transform:translate(0,0) scale(1)}50%{transform:translate(40px,-30px) scale(1.15)}}
@keyframes drip{0%{transform:translateY(-100%)}60%,100%{transform:translateY(0)}}

/* ---------- mobile responsive ---------- */
@media (max-width:768px){
  .block-container{padding:.7rem .65rem 1.2rem!important;}
  .doodle-layer.right{display:none;}
  .topbar{padding:.5rem .75rem;gap:.35rem .7rem;margin-bottom:.5rem;}
  .topbar .brand{font-size:1.25rem;}
  .topbar .chip{font-size:.72rem;}
  iframe[title="streamlit_folium.st_folium"]{height:340px!important;}
  .st-key-results_scroll, .st-key-results_scroll > div{height:auto!important;max-height:none!important;overflow:visible!important;}
  .stat-pill{padding:.4rem .2rem;}
  .stat-pill .v{font-size:.92rem;}
  .stat-pill .l{font-size:.6rem;}
  .stButton>button{min-height:44px;padding:.55rem .75rem;font-size:.86rem;}
  .sp-food{opacity:.42;transform:scale(.7);}
  .sp-food.f1{left:4%;top:68%}.sp-food.f2{right:4%;top:14%}.sp-food.f3{left:6%;top:12%}.sp-food.f4{right:6%;top:72%}
  .sp-swipe-btn{margin-top:1.7rem;padding:13px 24px;font-size:.94rem;}
}
</style>
"""

SPLASH_JS = """
<script>
(function () {
  var tries = 0;
  function attach() {
    try {
      var win = window.parent;
      var doc = win.document;
      var splash = doc.getElementById("proxeat-splash");
      var cb = doc.getElementById("sp-dismiss");
      if (!splash) {
        if (++tries < 25) setTimeout(attach, 80);
        return;
      }
      if (win.__proxeatSplashDismissed) {
        if (cb) cb.checked = true;
        splash.classList.add("dismissed");
        splash.style.display = "none";
        return;
      }
      if (splash.dataset.swipeBound === "1") return;
      splash.dataset.swipeBound = "1";

      function dismiss() {
        win.__proxeatSplashDismissed = true;
        splash.style.transition = "";
        splash.style.transform = "";
        if (cb) cb.checked = true;
        splash.classList.add("dismissed");
      }

      var btn = splash.querySelector(".sp-swipe-btn");
      if (btn) {
        btn.addEventListener("click", function (e) {
          e.preventDefault();
          dismiss();
        });
      }

      var startY = null, startT = 0, lastY = null;
      splash.addEventListener("touchstart", function (e) {
        if (!e.touches || !e.touches.length) return;
        startY = lastY = e.touches[0].clientY;
        startT = Date.now();
        splash.style.transition = "none";
      }, { passive: true });

      splash.addEventListener("touchmove", function (e) {
        if (startY === null || !e.touches || !e.touches.length) return;
        lastY = e.touches[0].clientY;
        var dy = lastY - startY;
        if (dy < 0) {
          e.preventDefault();
          splash.style.transform = "translateY(" + dy + "px)";
        }
      }, { passive: false });

      function endTouch() {
        if (startY === null) return;
        var dy = (lastY !== null ? lastY : startY) - startY;
        var dt = Math.max(Date.now() - startT, 1);
        var velocity = -dy / dt;
        startY = lastY = null;
        splash.style.transition = "";
        if (dy <= -40 || (dy <= -15 && velocity > 0.3)) {
          dismiss();
        } else {
          splash.style.transform = "";
        }
      }

      splash.addEventListener("touchend", endTouch, { passive: true });
      splash.addEventListener("touchcancel", endTouch, { passive: true });
    } catch (err) {}
  }
  attach();
})();
</script>
"""
