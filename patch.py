#!/usr/bin/env python3
"""
سكربت التجهيز — يعمل تلقائياً داخل GitHub Actions (ولا تحتاج لتشغيله بنفسك).

python3 patch.py web      ← يجهّز ملف اللعبة (خطوط داخلية + زر الرجوع + مقدّمة اسم المطوّر والشعار)
python3 patch.py android  ← يعدّل مشروع أندرويد (أفقي + ملء الشاشة + رقم الإصدار + معرّف تطبيق AdMob)

ملف اللعبة الأصلي (index.html) في المستودع لا يتغيّر؛ التعديلات تحدث على نسخة البناء فقط،
لذلك يمكنك استبدال index.html بنسخة أحدث من لعبتك متى شئت.
"""
import base64
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HTML = ROOT / "www" / "index.html"
FONTS = ROOT / "node_modules" / "@fontsource"

# نطاقات الحروف (مثل خطوط Google) حتى يُستخدم الملف الصحيح لكل حرف
AR = ("U+0600-06FF,U+0750-077F,U+0870-088E,U+0890-0891,U+0897-08E1,U+08E3-08FF,"
      "U+200C-200E,U+2010-2011,U+204F,U+2E41,U+FB50-FDFF,U+FE70-FE74,U+FE76-FEFC")
LA = ("U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,"
      "U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD")

# (اسم الخط، مجلد الحزمة، الوزن)
FONT_SPECS = [
    ("Amiri", "amiri", 400), ("Amiri", "amiri", 700),
    ("Reem Kufi", "reem-kufi", 500), ("Reem Kufi", "reem-kufi", 700),
]

BACK_BUTTON_JS = r"""
<script id="cap-back-button">
/* زر الرجوع في أندرويد: إيقاف مؤقت أثناء اللعب، ورجوع للقائمة، والخروج من القائمة الرئيسية */
(function () {
  var C = window.Capacitor;
  if (!C || !C.Plugins || !C.Plugins.App) return;
  var App = C.Plugins.App, last = 0;
  App.addListener('backButton', function () {
    var now = Date.now(); if (now - last < 250) return; last = now;
    var br = document.getElementById('brand'); if (br) { br.click(); return; }
    try {
      var s = Game.state, $ = function (id) { return document.getElementById(id); };
      var shown = function (id) { var e = $(id); return e && e.classList.contains('show'); };
      if (s === 'loading' || s === 'revive') return;   /* لوحة «شاهد إعلانًا»: اللاعب يختار من أزرارها */
      if (s === 'play') return Game.pause(true);
      if (s === 'pause') return Game.pause(false);
      if (s === 'editor') { if (shown('pubBox') || shown('res')) { closeOverlays(); $('ed').classList.add('show'); return; } return $('edBack').click(); }
      if (shown('comm')) return $('cmBack').click();
      if (s === 'menu') return App.exitApp();
      Game.showMenu();
    } catch (e) { App.exitApp(); }
  });
})();
</script>
"""


# معرّف تطبيق AdMob (App ID) — يُكتب في AndroidManifest.xml حتى لا ينهار التطبيق عند فتحه
# (معرّف وحدة الإعلان نفسه موجود داخل index.html في الثابت Ads.UNIT_ID)
ADMOB_APP_ID = "ca-app-pub-4399025548645078~8276119723"

DEV_NAME = "amine moutaouekkil"      # اسم المطوّر الذي يظهر أولاً عند فتح اللعبة
LOGO_GIF = ROOT / "logo.gif"         # الشعار المتحرك الذي يظهر بعد اسم المطوّر

BRAND_CSS = """
#brand{position:fixed;inset:0;z-index:99999;background:#000;display:flex;align-items:center;justify-content:center;transition:opacity .8s;cursor:pointer}
#brand.out{opacity:0;pointer-events:none}
#brandName{position:absolute;max-width:92vw;padding:0 4vw;box-sizing:border-box;text-align:center;direction:ltr;font:400 clamp(1.5rem,5.4vw,3.4rem)/1.25 'Amiri',Georgia,serif;letter-spacing:.14em;color:#ebe7de;text-shadow:0 0 .55em rgba(235,231,222,.32);opacity:0;transition:opacity .9s}
#brandLogo{position:absolute;width:min(82vw,120vh);height:auto;opacity:0;transition:opacity .7s}
#brandName.on,#brandLogo.on{opacity:1}
"""

BRAND_JS = r"""
(function () {
  var B = document.getElementById('brand'), N = document.getElementById('brandName'), L = document.getElementById('brandLogo');
  if (!B) return;
  var LOGO = '__LOGO__', done = false, timers = [];
  function T(f, ms) { timers.push(setTimeout(f, ms)); }
  function finish() {
    if (done) return; done = true; timers.forEach(clearTimeout);
    B.classList.add('out'); setTimeout(function () { if (B.parentNode) B.parentNode.removeChild(B); }, 900);
  }
  B.addEventListener('click', finish);          /* لمسة واحدة لتخطّي المقدّمة */
  T(function () { N.classList.add('on'); }, 300);       /* اسم المطوّر */
  T(function () { N.classList.remove('on'); }, 2500);
  if (LOGO) {
    T(function () { L.src = LOGO; L.classList.add('on'); }, 3300);   /* الشعار المتحرك */
    T(finish, 7200);
  } else { T(finish, 3400); }
})();
"""


def build_intro() -> str:
    import html as _html
    logo = ("data:image/gif;base64," + b64(LOGO_GIF)) if LOGO_GIF.exists() else ""
    if not logo:
        print("تحذير: logo.gif غير موجود — ستظهر مقدّمة اسم المطوّر فقط")
    js = BRAND_JS.replace("__LOGO__", logo)
    return ('<style id="brand-css">' + BRAND_CSS + '</style>\n'
            '<div id="brand" role="presentation"><div id="brandName">' + _html.escape(DEV_NAME) + '</div>'
            '<img id="brandLogo" alt="عين الفجر" draggable="false"></div>\n'
            '<script id="brand-intro">' + js + '</script>\n')


def b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def build_font_css() -> str:
    faces, missing = [], []
    for family, pkg, weight in FONT_SPECS:
        for subset, rng in (("arabic", AR), ("latin", LA)):
            f = FONTS / pkg / "files" / f"{pkg}-{subset}-{weight}-normal.woff2"
            if not f.exists():
                missing.append(str(f))
                continue
            faces.append(
                "@font-face{font-family:'%s';font-style:normal;font-weight:%d;font-display:swap;"
                "src:url(data:font/woff2;base64,%s) format('woff2');unicode-range:%s}"
                % (family, weight, b64(f), rng)
            )
    if missing:
        print("تحذير: ملفات خطوط غير موجودة:", *missing, sep="\n  ")
    return "<style id=\"local-fonts\">" + "".join(faces) + "</style>" if faces else ""


def patch_web():
    html = HTML.read_text(encoding="utf-8")

    # 1) خطوط محلية بدل Google Fonts (تعمل بدون إنترنت)
    if 'id="local-fonts"' not in html:
        css = build_font_css()
        if css:
            html, n1 = re.subn(r'<link[^>]+rel="preconnect"[^>]+fonts\.googleapis\.com[^>]*>\s*', "", html)
            html, n2 = re.subn(r'<link[^>]+fonts\.googleapis\.com/css2[^>]*>\s*', css + "\n", html)
            if n2 == 0:  # لم نجد وسم الخطوط: ضع الخطوط قبل </head>
                html = html.replace("</head>", css + "\n</head>", 1)
            print(f"الخطوط المحلية: تم (حُذف {n1 + n2} وسم من Google Fonts)")

    # 2) زر الرجوع
    if 'id="cap-back-button"' not in html:
        idx = html.rfind("</body>")
        html = (html[:idx] + BACK_BUTTON_JS + html[idx:]) if idx != -1 else html + BACK_BUTTON_JS
        print("زر الرجوع: تم")

    # 3) مقدّمة: اسم المطوّر ثم الشعار المتحرك (فوق كل شيء من أول إطار)
    if 'id="brand-intro"' not in html:
        html, nb = re.subn(r'(<body[^>]*>)', lambda m: m.group(1) + '\n' + build_intro(), html, count=1)
        print('المقدّمة (اسم المطوّر + الشعار):', 'تم' if nb else 'لم يُعثر على وسم body')

    HTML.write_text(html, encoding="utf-8")
    print(f"حجم index.html الآن: {HTML.stat().st_size / 1024 / 1024:.2f} MB")


MAIN_ACTIVITY = """package {pkg};

import android.os.Build;
import android.os.Bundle;
import android.view.Window;
import android.view.WindowManager;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {{
    @Override
    public void onCreate(Bundle savedInstanceState) {{
        super.onCreate(savedInstanceState);
        Window w = getWindow();
        // إبقاء الشاشة مضاءة أثناء اللعب
        w.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        // استخدام كامل الشاشة حتى حول الحافة (النوتش)
        if (Build.VERSION.SDK_INT >= 30) {{
            w.getAttributes().layoutInDisplayCutoutMode =
                WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
        }} else if (Build.VERSION.SDK_INT >= 28) {{
            w.getAttributes().layoutInDisplayCutoutMode =
                WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        }}
        hideSystemBars();
    }}

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {{
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideSystemBars();
    }}

    // وضع ملء الشاشة (إخفاء شريط الحالة وأزرار التنقل؛ تظهر مؤقتاً بالسحب من الحافة)
    private void hideSystemBars() {{
        WindowCompat.setDecorFitsSystemWindows(getWindow(), false);
        WindowInsetsControllerCompat c =
            WindowCompat.getInsetsController(getWindow(), getWindow().getDecorView());
        c.setSystemBarsBehavior(WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
        c.hide(WindowInsetsCompat.Type.systemBars());
    }}
}}
"""


def patch_android():
    android = ROOT / "android"
    main = android / "app" / "src" / "main"

    # 1) الاتجاه أفقي دائماً
    mf = main / "AndroidManifest.xml"
    t = mf.read_text(encoding="utf-8")
    if "screenOrientation" not in t:
        t = t.replace('android:name=".MainActivity"',
                      'android:name=".MainActivity"\n            android:screenOrientation="sensorLandscape"', 1)
        print("الاتجاه الأفقي: تم")

    # 1-ب) AdMob: معرّف التطبيق داخل <application> + إذن معرّف الإعلانات (مطلوب لأندرويد 13 فما فوق)
    if "com.google.android.gms.ads.APPLICATION_ID" not in t:
        meta = '\n        <meta-data android:name="com.google.android.gms.ads.APPLICATION_ID" android:value="@string/admob_app_id"/>'
        t, n = re.subn(r"(<application\b[^>]*>)", lambda m: m.group(1) + meta, t, count=1)
        if not n:
            sys.exit("خطأ: لم يُعثر على وسم <application> في AndroidManifest.xml")
        print("AdMob (معرّف التطبيق في المانيفست): تم")
    if "permission.AD_ID" not in t:
        t = t.replace("</manifest>", '    <uses-permission android:name="com.google.android.gms.permission.AD_ID"/>\n</manifest>', 1)
    mf.write_text(t, encoding="utf-8")

    sx = main / "res" / "values" / "strings.xml"
    x = sx.read_text(encoding="utf-8")
    if 'name="admob_app_id"' not in x:
        x = x.replace("</resources>", '    <string name="admob_app_id">%s</string>\n</resources>' % ADMOB_APP_ID, 1)
        sx.write_text(x, encoding="utf-8")
        print("AdMob (strings.xml): تم")

    # 2) MainActivity: ملء الشاشة + النوتش + إبقاء الشاشة مضاءة
    java = next((main / "java").rglob("MainActivity.java"))
    pkg = re.search(r"^package\s+([\w.]+);", java.read_text(encoding="utf-8"), re.M).group(1)
    java.write_text(MAIN_ACTIVITY.format(pkg=pkg), encoding="utf-8")
    print("ملء الشاشة: تم")

    # 3) رقم الإصدار يزيد تلقائياً مع كل بناء
    code = os.environ.get("VERSION_CODE", "1")
    name = os.environ.get("VERSION_NAME", "1.0")
    bg = android / "app" / "build.gradle"
    g = bg.read_text(encoding="utf-8")
    g = re.sub(r"versionCode\s+\d+", f"versionCode {code}", g, count=1)
    g = re.sub(r'versionName\s+"[^"]*"', f'versionName "{name}"', g, count=1)
    bg.write_text(g, encoding="utf-8")
    print(f"الإصدار: {name} (versionCode {code})")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "web":
        patch_web()
    elif mode == "android":
        patch_android()
    else:
        sys.exit(__doc__)
