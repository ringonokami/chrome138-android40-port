#!/usr/bin/env python3
"""
Generate & compile Android 4.0 ICS (API 14/15) Java compatibility library (`icscompat`):
  - Reuses all 147 kkcompat classes (Java 8 + API 20-26 shims), patched for API 15 clean compilation
  - Adds all 125 missing API 16-19 classes (Choreographer, DisplayManager, ArrayMap, LongSparseArray,
    SparseLongArray, AtomicFile, Settings$Global, X509TrustManagerExtensions, Objects, StandardCharsets,
    dual-mode MediaCodec/MediaFormat/MediaCodecInfo/MediaCodecList/MediaCrypto, IcsMediaConfig, etc.)
  - Adds j$.AndroidIcsCompat for all 293 missing API 16-19 methods & 6 missing fields
  - Compiles strictly against <ANDROID_SDK>/platforms/android-15/android.jar (-source 7 -target 7 -> DEX 035)!
"""
import os
import re
import shutil
import subprocess
import zipfile

PROJ = r"."
KK_PROJ = r"../chrome138-kk-port"
M_J8_SRC = r"../chrome138-m-port\j8compat_src"
SRC_DIR = os.path.join(PROJ, "icscompat_src")
CLS_DIR = os.path.join(PROJ, "icscompat_cls")
SMALI_DIR = os.path.join(PROJ, "icscompat_smali")

JAVAC = r"javac"
JAVA = r"java"
ANDROID_15 = r"<ANDROID_SDK>/platforms/android-15/android.jar"
DX = r"<ANDROID_SDK>/build-tools/28.0.3/lib/dx.jar"
APKTOOL = r"tools/apktool.jar"

os.makedirs(PROJ, exist_ok=True)
for d in (SRC_DIR, CLS_DIR, SMALI_DIR):
    if os.path.exists(d):
        shutil.rmtree(d)
    os.makedirs(d, exist_ok=True)

# 1. Copy all kkcompat_src Java files from chrome138-kk-port (already includes M_J8_SRC + all API 20-26 shims)
kk_src = os.path.join(KK_PROJ, "kkcompat_src")
shutil.copytree(kk_src, SRC_DIR, dirs_exist_ok=True)

# Patch any API 16-19 usages inside copied kkcompat_src so they compile cleanly against android-15.jar!
for dp, _, fns in os.walk(SRC_DIR):
    for fn in fns:
        if not fn.endswith(".java"):
            continue
        fp = os.path.join(dp, fn)
        t = open(fp, "r", encoding="utf-8").read()
        nt = t
        # Replace java.nio.charset.StandardCharsets / java.util.Objects / java.lang.AutoCloseable if any
        nt = nt.replace("import java.util.Objects;", "import j$.util.Objects;")
        nt = nt.replace("import java.nio.charset.StandardCharsets;", "import j$.nio.charset.StandardCharsets;")
        nt = nt.replace("java.util.Objects.", "j$.util.Objects.")
        nt = nt.replace("java.nio.charset.StandardCharsets.", "j$.nio.charset.StandardCharsets.")
        nt = nt.replace("android.util.ArrayMap", "j$.util.ArrayMap")
        nt = nt.replace("android.util.LongSparseArray", "j$.util.LongSparseArray")
        nt = nt.replace("android.os.UserHandle", "j$.os.UserHandle")
        nt = nt.replace("android.os.CancellationSignal", "j$.os.CancellationSignal")
        nt = nt.replace("android.transition.Transition", "j$.transition.Transition")
        nt = nt.replace("android.transition.Fade", "j$.transition.Fade")
        nt = nt.replace("android.bluetooth.BluetoothManager", "j$.bluetooth.BluetoothManager")
        nt = nt.replace("Context.DISPLAY_SERVICE", '"display"')
        nt = nt.replace("Context.MEDIA_ROUTER_SERVICE", '"media_router"')
        nt = nt.replace("Context.USER_SERVICE", '"user"')
        nt = nt.replace("Context.CAPTIONING_SERVICE", '"captioning"')
        nt = nt.replace("Context.APP_OPS_SERVICE", '"appops"')
        nt = nt.replace("Context.BLUETOOTH_SERVICE", '"bluetooth"')
        nt = nt.replace("Context.PRINT_SERVICE", '"print"')
        nt = nt.replace("View.LAYOUT_DIRECTION_LTR", "0")
        nt = nt.replace("android.media.MediaCodecInfo", "j$.media.MediaCodecInfo")
        nt = nt.replace("android.media.MediaCodecList", "j$.media.MediaCodecList")
        nt = nt.replace("android.media.MediaCodec", "j$.media.MediaCodec")
        nt = nt.replace("android.media.MediaFormat", "j$.media.MediaFormat")
        nt = nt.replace("android.media.MediaCrypto", "j$.media.MediaCrypto")
        nt = nt.replace("android.media.MediaDrm", "j$.media.MediaDrm")
        nt = nt.replace("android.media.AudioTimestamp", "j$.media.AudioTimestamp")
        nt = nt.replace("android.media.Image", "j$.media.Image")
        nt = nt.replace("android.app.ActivityOptions", "j$.app.ActivityOptions")
        nt = nt.replace("android.app.AppOpsManager", "j$.app.AppOpsManager")
        nt = nt.replace("android.app.Notification.Action", "j$.app.NotificationAction")
        nt = nt.replace("Notification.Action", "j$.app.NotificationAction")
        nt = nt.replace("Notification.BigPictureStyle", "j$.app.NotificationBigPictureStyle")
        nt = nt.replace("Notification.BigTextStyle", "j$.app.NotificationBigTextStyle")
        nt = nt.replace("Notification.Style", "j$.app.NotificationStyle")
        nt = nt.replace("AccessibilityNodeInfo.CollectionInfo", "j$.view.accessibility.CollectionInfo")
        nt = nt.replace("AccessibilityNodeInfo.CollectionItemInfo", "j$.view.accessibility.CollectionItemInfo")
        nt = nt.replace("AccessibilityNodeInfo.RangeInfo", "j$.view.accessibility.RangeInfo")
        nt = nt.replace("android.media.MediaRouter", "j$.media.MediaRouter")
        nt = nt.replace("android.media.MediaExtractor", "j$.media.MediaExtractor")
        nt = nt.replace("android.os.UserManager", "j$.os.UserManager")
        nt = nt.replace("android.text.TextDirectionHeuristic", "j$.text.TextDirectionHeuristic")
        nt = nt.replace("android.text.TextDirectionHeuristics", "j$.text.TextDirectionHeuristics")
        nt = nt.replace("Process.myUserHandle()", "j$.os.UserHandle.OWNER")
        nt = nt.replace("android.graphics.Path.Op", "j$.graphics.PathOp")
        nt = nt.replace("android.print.", "j$.print.")
        nt = nt.replace("android.service.notification.StatusBarNotification", "j$.service.notification.StatusBarNotification")
        nt = nt.replace("android.hardware.display.DisplayManager", "j$.hardware.display.DisplayManager")
        nt = nt.replace("android.view.Choreographer", "j$.view.Choreographer")
        nt = nt.replace("android.view.ViewOverlay", "j$.view.ViewOverlay")
        nt = nt.replace("android.view.ViewGroupOverlay", "j$.view.ViewGroupOverlay")
        nt = nt.replace("android.view.WindowId", "j$.view.WindowId")
        nt = nt.replace("android.view.accessibility.AccessibilityNodeProvider", "j$.view.accessibility.AccessibilityNodeProvider")
        nt = nt.replace("android.view.accessibility.CaptioningManager", "j$.view.accessibility.CaptioningManager")
        # Fix specific API 16-19 method calls inside AndroidMCompat.java
        if fn == "AndroidMCompat.java":
            nt = nt.replace("v.requestFitSystemWindows();", "{}")
            nt = nt.replace("km.isKeyguardSecure()", "j$.AndroidIcsCompat.isKeyguardSecure(km)")
            nt = nt.replace("b.addAction(a.icon, a.title, a.actionIntent);", "j$.AndroidIcsCompat.addAction(b, a.icon, a.title, a.actionIntent);")
            nt = nt.replace("b.setExtras(extras);", "{}")
            nt = nt.replace("cfg.setLocale(locales.get(0));", "cfg.locale = locales.get(0);")
            nt = nt.replace("tv.setTextLocale(locales.get(0));", "{}")
            nt = nt.replace("p.setTextLocale(locales.get(0));", "{}")
            nt = nt.replace(
                "public static Canvas lockHardwareCanvas(Surface s) { return s.lockCanvas(null); }",
                "public static Canvas lockHardwareCanvas(Surface s) { try { return s != null ? s.lockCanvas(null) : null; } catch (Throwable t) { return null; } }"
            )
            nt = nt.replace(
                "public static Object getSystemService(Context ctx, String name) {",
                "public static Object getSystemService(Context ctx, String name) {\n"
                "        if (ctx != null && name != null) {\n"
                "            if (\"display\".equals(name)) return new j$.hardware.display.DisplayManager(ctx);\n"
                "            if (\"input\".equals(name)) return new j$.hardware.input.InputManager();\n"
                "            if (\"user\".equals(name)) return new j$.os.UserManager();\n"
                "            if (\"appops\".equals(name)) return new j$.app.AppOpsManager();\n"
                "            if (\"bluetooth\".equals(name)) return new j$.bluetooth.BluetoothManager();\n"
                "            if (\"print\".equals(name)) return new j$.print.PrintManager();\n"
                "            if (\"captioning\".equals(name)) return new j$.view.accessibility.CaptioningManager();\n"
                "            if (\"media_router\".equals(name)) return new j$.media.MediaRouter();\n"
                "        }",
                1,
            )
            nt = nt.replace(
                "public static <T> T getSystemService(Context ctx, Class<T> cls) {",
                "public static <T> T getSystemService(Context ctx, Class<T> cls) {\n"
                "        if (cls == j$.hardware.display.DisplayManager.class) return (T) new j$.hardware.display.DisplayManager(ctx);\n"
                "        if (cls == j$.hardware.input.InputManager.class) return (T) new j$.hardware.input.InputManager();\n"
                "        if (cls == j$.os.UserManager.class) return (T) new j$.os.UserManager();\n"
                "        if (cls == j$.app.AppOpsManager.class) return (T) new j$.app.AppOpsManager();\n"
                "        if (cls == j$.bluetooth.BluetoothManager.class) return (T) new j$.bluetooth.BluetoothManager();\n"
                "        if (cls == j$.print.PrintManager.class) return (T) new j$.print.PrintManager();\n"
                "        if (cls == j$.view.accessibility.CaptioningManager.class) return (T) new j$.view.accessibility.CaptioningManager();\n"
                "        if (cls == j$.media.MediaRouter.class) return (T) new j$.media.MediaRouter();",
                1,
            )
            assert 'if ("display".equals(name))' in nt, "AndroidMCompat getSystemService(String) patch failed!"
            nt = nt.replace("tv.getCompoundDrawablesRelative()", "tv.getCompoundDrawables()")
            nt = nt.replace("d.getRealMetrics(dm);", "j$.AndroidIcsCompat.getRealMetrics(d, dm);")
            nt = nt.replace("d.getRealSize(p);", "j$.AndroidIcsCompat.getRealSize(d, p);")
            nt = nt.replace("Integer.compare(", "j$.AndroidIcsCompat.intCompare(")
            nt = nt.replace("Long.compare(", "j$.AndroidIcsCompat.longCompare(")
            nt = nt.replace("Boolean.compare(", "j$.AndroidIcsCompat.boolCompare(")
            nt = nt.replace("b.getNotification()", "b.getNotification()")
            nt = nt.replace("nb.build()", "nb.getNotification()")
            nt = nt.replace("v.setBackground(", "v.setBackgroundDrawable(")
            nt = nt.replace("v.isAttachedToWindow()", "(v.getWindowToken() != null)")
            nt = nt.replace("v.isLaidOut()", "(v.getWidth() > 0 || v.getHeight() > 0)")
            nt = nt.replace("v.getPaddingStart()", "v.getPaddingLeft()")
            nt = nt.replace("v.getPaddingEnd()", "v.getPaddingRight()")
            nt = nt.replace("v.setPaddingRelative(", "v.setPadding(")
            nt = nt.replace("v.postOnAnimation(", "v.post(")
            nt = nt.replace("v.postInvalidateOnAnimation()", "v.postInvalidate()")
            nt = nt.replace("a.isDestroyed()", "a.isFinishing()")
            nt = nt.replace("ctx.startActivity(i, b);", "ctx.startActivity(i);")
            nt = nt.replace("a.startActivity(i, b);", "a.startActivity(i);")
            nt = nt.replace("a.startActivityForResult(i, r, b);", "a.startActivityForResult(i, r);")
            # Remove API 19 MediaCodecInfo.CodecCapabilities methods in AndroidMCompat if they conflict
            nt = nt.replace("public static MediaCodecInfo.CodecCapabilities mci_getCapabilitiesForType(",
                            "public static j$.media.MediaCodecInfo.CodecCapabilities mci_getCapabilitiesForType(")
            nt = nt.replace("mci.getCapabilitiesForType(type)", "mci.getCapabilitiesForType(type)")
            # Replace mergeKitKatPerfArgs body to delegate to IcsMediaConfig! (Matches String[] existing OR orig)
            nt = re.sub(
                r"public static String\[\] mergeKitKatPerfArgs\(String\[\] \w+\) \{[\s\S]*?\n    \}",
                "public static String[] mergeKitKatPerfArgs(String[] orig) {\n        return j$.media.IcsMediaConfig.mergeIcsPerfArgs(orig);\n    }",
                nt,
                count=1,
            )
            # Wire real ViewOutlineProvider + setClipToOutline rounded corners on Android 4.0!
            nt = nt.replace(
                "public static boolean getClipToOutline(View v) { return false; }",
                "public static boolean getClipToOutline(View v) { return j$.AndroidIcsCompat.getClipToOutline(v); }",
            )
            nt = nt.replace(
                "public static void setClipToOutline(View v, boolean clip) {}",
                "public static void setClipToOutline(View v, boolean clip) { j$.AndroidIcsCompat.setClipToOutline(v, clip); }",
            )
            nt = nt.replace(
                "public static ViewOutlineProvider getOutlineProvider(View v) { return ViewOutlineProvider.BACKGROUND; }",
                "public static ViewOutlineProvider getOutlineProvider(View v) { return j$.AndroidIcsCompat.getOutlineProvider(v); }",
            )
            nt = nt.replace(
                "public static void setOutlineProvider(View v, ViewOutlineProvider p) {}",
                "public static void setOutlineProvider(View v, ViewOutlineProvider p) { j$.AndroidIcsCompat.setOutlineProvider(v, p); }",
            )
            nt = nt.replace(
                "public static void invalidateOutline(View v) {}",
                "public static void invalidateOutline(View v) { j$.AndroidIcsCompat.invalidateOutline(v); }",
            )
            # Guard API 21-23 virtual-overload recursion bombs (StackOverflowError on Android 5.0-6.0!):
            #   - Drawable.inflate(r,p,a) -> calls this.inflate(r,p,a,null) on API 21+ (SurfaceColorDrawable)
            #   - EdgeEffect.onPull(f) -> calls this.onPull(f, 0.5f) on API 21+ (id2)
            #   - TextView.setTextAppearance(ctx, id) -> calls this.setTextAppearance(id) on API 23+ (Chip)
            #   - Activity.requestPermissions -> forward via reflection on API 23+ so runtime permissions work!
            nt = nt.replace(
                "public static void requestPermissions(Activity a, String[] perms, int reqCode) {}",
                "public static void requestPermissions(Activity a, String[] perms, int reqCode) {\n"
                "        if (a != null && Build.VERSION.SDK_INT >= 23) {\n"
                "            try {\n"
                "                Activity.class.getMethod(\"requestPermissions\", String[].class, int.class).invoke(a, perms, reqCode);\n"
                "            } catch (Throwable ignored) {}\n"
                "        }\n"
                "    }",
            )
            nt = nt.replace(
                "public static void inflate(Drawable d, Resources r, XmlPullParser p, AttributeSet a, Resources.Theme t) throws Exception {\n        d.inflate(r, p, a);\n    }",
                "private static final ThreadLocal<Boolean> sInInflate = new ThreadLocal<Boolean>();\n"
                "    public static void inflate(Drawable d, Resources r, XmlPullParser p, AttributeSet a, Resources.Theme t) throws Exception {\n"
                "        if (d == null || Boolean.TRUE.equals(sInInflate.get())) return;\n"
                "        sInInflate.set(Boolean.TRUE);\n"
                "        try { d.inflate(r, p, a); } finally { sInInflate.remove(); }\n"
                "    }",
            )
            nt = nt.replace(
                "public static void onPull(EdgeEffect ee, float delta, float disp) { ee.onPull(delta); }",
                "private static final ThreadLocal<Boolean> sInOnPull = new ThreadLocal<Boolean>();\n"
                "    public static void onPull(EdgeEffect ee, float delta, float disp) {\n"
                "        if (ee == null || Boolean.TRUE.equals(sInOnPull.get())) return;\n"
                "        sInOnPull.set(Boolean.TRUE);\n"
                "        try { ee.onPull(delta); } finally { sInOnPull.remove(); }\n"
                "    }",
            )
            nt = nt.replace(
                "public static void setTextAppearance(TextView tv, int resId) {\n        if (tv != null) tv.setTextAppearance(tv.getContext(), resId);\n    }",
                "private static final ThreadLocal<Boolean> sInSetTextApp = new ThreadLocal<Boolean>();\n"
                "    public static void setTextAppearance(TextView tv, int resId) {\n"
                "        if (tv == null || Boolean.TRUE.equals(sInSetTextApp.get())) return;\n"
                "        sInSetTextApp.set(Boolean.TRUE);\n"
                "        try { tv.setTextAppearance(tv.getContext(), resId); } finally { sInSetTextApp.remove(); }\n"
                "    }",
            )
            nt = nt.replace(
                "public static boolean clipOutPath(Canvas c, Path p) { return c.clipPath(p, Region.Op.DIFFERENCE); }",
                "public static boolean clipOutPath(Canvas c, Path p) { return j$.AndroidIcsCompat.clipPath(c, p, Region.Op.DIFFERENCE); }",
            )
            nt = nt.replace(
                "public static boolean clipOutRect(Canvas c, float l, float t, float r, float b) { return c.clipRect(l, t, r, b, Region.Op.DIFFERENCE); }",
                "public static boolean clipOutRect(Canvas c, float l, float t, float r, float b) { return j$.AndroidIcsCompat.clipRect(c, l, t, r, b, Region.Op.DIFFERENCE); }",
            )
            nt = nt.replace(
                "public static boolean clipOutRect(Canvas c, int l, int t, int r, int b) { return c.clipRect(l, t, r, b, Region.Op.DIFFERENCE); }",
                "public static boolean clipOutRect(Canvas c, int l, int t, int r, int b) { return j$.AndroidIcsCompat.clipRect(c, (float) l, (float) t, (float) r, (float) b, Region.Op.DIFFERENCE); }",
            )
            nt = nt.replace(
                "public static boolean clipOutRect(Canvas c, Rect r) { return c.clipRect(r, Region.Op.DIFFERENCE); }",
                "public static boolean clipOutRect(Canvas c, Rect r) { return j$.AndroidIcsCompat.clipRect(c, r, Region.Op.DIFFERENCE); }",
            )
            nt = nt.replace(
                "public static boolean clipOutRect(Canvas c, RectF r) { return c.clipRect(r, Region.Op.DIFFERENCE); }",
                "public static boolean clipOutRect(Canvas c, RectF r) { return j$.AndroidIcsCompat.clipRect(c, r, Region.Op.DIFFERENCE); }",
            )
            nt = nt.replace(
                "public static AudioDeviceInfo[] getDevices(AudioManager am, int flags) { return new AudioDeviceInfo[0]; }",
                "private static final AudioDeviceInfo[] SINK_SPEAKER = new AudioDeviceInfo[] { new AudioDeviceInfo() };\n"
                "    private static final AudioDeviceInfo[] NO_DEVICES = new AudioDeviceInfo[0];\n"
                "    public static AudioDeviceInfo[] getDevices(AudioManager am, int flags) { return ((flags & 2) != 0) ? SINK_SPEAKER : NO_DEVICES; }",
            )
            # Eliminate per-call RectF / TypedValue GC allocations inside hot onDraw() / inflation paths
            nt = nt.replace(
                "public static int getType(TypedArray ta, int index) {\n        TypedValue tv = new TypedValue();\n        return ta.getValue(index, tv) ? tv.type : TypedValue.TYPE_NULL;\n    }",
                "private static final ThreadLocal<TypedValue> sTmpTv = new ThreadLocal<TypedValue>();\n"
                "    public static int getType(TypedArray ta, int index) {\n"
                "        TypedValue tv = sTmpTv.get();\n"
                "        if (tv == null) { tv = new TypedValue(); sTmpTv.set(tv); }\n"
                "        return ta.getValue(index, tv) ? tv.type : TypedValue.TYPE_NULL;\n"
                "    }",
            )
            nt = nt.replace(
                "public static void drawArc(Canvas c, float l, float t, float r, float b, float sa, float sw, boolean uc, Paint p) {\n"
                "        c.drawArc(new RectF(l, t, r, b), sa, sw, uc, p);\n"
                "    }\n"
                "    public static void drawOval(Canvas c, float l, float t, float r, float b, Paint p) {\n"
                "        c.drawOval(new RectF(l, t, r, b), p);\n"
                "    }\n"
                "    public static void drawRoundRect(Canvas c, float l, float t, float r, float b, float rx, float ry, Paint p) {\n"
                "        c.drawRoundRect(new RectF(l, t, r, b), rx, ry, p);\n"
                "    }",
                "private static final ThreadLocal<RectF> sTmpRectF = new ThreadLocal<RectF>();\n"
                "    private static RectF tmpRectF(float l, float t, float r, float b) {\n"
                "        RectF rf = sTmpRectF.get();\n"
                "        if (rf == null) { rf = new RectF(); sTmpRectF.set(rf); }\n"
                "        rf.set(l, t, r, b);\n"
                "        return rf;\n"
                "    }\n"
                "    public static void drawArc(Canvas c, float l, float t, float r, float b, float sa, float sw, boolean uc, Paint p) {\n"
                "        c.drawArc(tmpRectF(l, t, r, b), sa, sw, uc, p);\n"
                "    }\n"
                "    public static void drawOval(Canvas c, float l, float t, float r, float b, Paint p) {\n"
                "        c.drawOval(tmpRectF(l, t, r, b), p);\n"
                "    }\n"
                "    public static void drawRoundRect(Canvas c, float l, float t, float r, float b, float rx, float ry, Paint p) {\n"
                "        c.drawRoundRect(tmpRectF(l, t, r, b), rx, ry, p);\n"
                "    }",
            )
            # Remove duplicated second getCompoundDrawables() loop (caused by getCompoundDrawablesRelative rewrite)
            nt = nt.replace(
                "        Drawable[] rds = tv.getCompoundDrawables();\n"
                "        if (rds != null) {\n"
                "            for (int i = 0; i < rds.length; i++) {\n"
                "                if (rds[i] != null) {\n"
                "                    Drawable m = safeMutate(rds[i]);\n"
                "                    if (c != null) m.setColorFilter(col, PorterDuff.Mode.SRC_IN);\n"
                "                    else m.clearColorFilter();\n"
                "                }\n"
                "            }\n"
                "        }\n",
                "",
            )
            # Fix Android 6.0 RecyclerView crash: AccessibilityNodeInfo.addAction(int) throws
            # IllegalArgumentException for API 23+ R.id.accessibilityAction* IDs (e.g. 16908343)!
            nt = nt.replace(
                "public static void addAction(AccessibilityNodeInfo n, AccessibilityAction a) {\n        if (n != null && a != null) n.addAction(a.getId());\n    }",
                "public static void addAction(AccessibilityNodeInfo n, AccessibilityAction a) {\n"
                "        if (n == null || a == null) return;\n"
                "        int id = a.getId();\n"
                "        if (id > 0 && (id & (id - 1)) == 0 && id <= 0x00200000) {\n"
                "            try { n.addAction(id); } catch (Throwable ignored) {}\n"
                "        }\n"
                "    }",
            )
            # Fix Android 5.0-6.0 3-dot Menu never opening:
            # Returning stub CONSUMED(0,0,0,0) made AndroidX WindowInsetsCompat.Impl20 mix real reflected
            # mVisibleInsets.bottom (nav bar = 126px) with fake systemBars.bottom (0px), fooling Chrome's
            # KeyboardVisibilityDelegate (rU2.a) into thinking the soft keyboard is permanently open!
            nt = nt.replace(
                "public static WindowInsets getRootWindowInsets(View v) { return WindowInsets.CONSUMED; }",
                "private static boolean sWiInit;\n"
                "    private static java.lang.reflect.Method sGetRootWi, sWiSysL, sWiSysT, sWiSysR, sWiSysB, sWiStbL, sWiStbT, sWiStbR, sWiStbB;\n"
                "    private static void initWindowInsetsReflect() {\n"
                "        if (sWiInit) return;\n"
                "        sWiInit = true;\n"
                "        if (Build.VERSION.SDK_INT >= 23) {\n"
                "            try {\n"
                "                sGetRootWi = View.class.getMethod(\"getRootWindowInsets\");\n"
                "                Class<?> wic = Class.forName(\"android.view.WindowInsets\");\n"
                "                sWiSysL = wic.getMethod(\"getSystemWindowInsetLeft\");\n"
                "                sWiSysT = wic.getMethod(\"getSystemWindowInsetTop\");\n"
                "                sWiSysR = wic.getMethod(\"getSystemWindowInsetRight\");\n"
                "                sWiSysB = wic.getMethod(\"getSystemWindowInsetBottom\");\n"
                "                sWiStbL = wic.getMethod(\"getStableInsetLeft\");\n"
                "                sWiStbT = wic.getMethod(\"getStableInsetTop\");\n"
                "                sWiStbR = wic.getMethod(\"getStableInsetRight\");\n"
                "                sWiStbB = wic.getMethod(\"getStableInsetBottom\");\n"
                "            } catch (Throwable ignored) {}\n"
                "        }\n"
                "    }\n"
                "    public static WindowInsets getRootWindowInsets(View v) {\n"
                "        if (v == null) return WindowInsets.CONSUMED;\n"
                "        if (Build.VERSION.SDK_INT >= 23) {\n"
                "            initWindowInsetsReflect();\n"
                "            if (sGetRootWi != null && sWiSysB != null) {\n"
                "                try {\n"
                "                    Object rwi = sGetRootWi.invoke(v);\n"
                "                    if (rwi == null) return WindowInsets.CONSUMED;\n"
                "                    int l = (Integer) sWiSysL.invoke(rwi);\n"
                "                    int t = (Integer) sWiSysT.invoke(rwi);\n"
                "                    int r = (Integer) sWiSysR.invoke(rwi);\n"
                "                    int b = (Integer) sWiSysB.invoke(rwi);\n"
                "                    int sl = sWiStbL != null ? (Integer) sWiStbL.invoke(rwi) : l;\n"
                "                    int st = sWiStbT != null ? (Integer) sWiStbT.invoke(rwi) : t;\n"
                "                    int sr = sWiStbR != null ? (Integer) sWiStbR.invoke(rwi) : r;\n"
                "                    int sb = sWiStbB != null ? (Integer) sWiStbB.invoke(rwi) : b;\n"
                "                    return new WindowInsets(l, t, r, b, sl, st, sr, sb);\n"
                "                } catch (Throwable ignored) {}\n"
                "            }\n"
                "        } else if (Build.VERSION.SDK_INT >= 20) {\n"
                "            try {\n"
                "                View root = v.getRootView();\n"
                "                if (root != null && root.getHeight() > 0) {\n"
                "                    Rect vis = new Rect();\n"
                "                    root.getWindowVisibleDisplayFrame(vis);\n"
                "                    int t = Math.max(0, vis.top);\n"
                "                    int b = Math.max(0, root.getHeight() - vis.bottom);\n"
                "                    int r = Math.max(0, root.getWidth() - vis.right);\n"
                "                    int l = Math.max(0, vis.left);\n"
                "                    return new WindowInsets(l, t, r, b, l, t, r, b);\n"
                "                }\n"
                "            } catch (Throwable ignored) {}\n"
                "        }\n"
                "        return WindowInsets.CONSUMED;\n"
                "    }",
            )
            assert "sInOnPull" in nt and "sInSetTextApp" in nt and "sInInflate" in nt, "AndroidMCompat recursion guards failed!"
            assert "0x00200000" in nt and "initWindowInsetsReflect" in nt, "AndroidMCompat API 23 fixes failed!"
            # Fix Notification.Builder.setSmallIcon(Icon): never leave a notification without a valid small icon
            # (fixes IllegalArgumentException / RemoteServiceException on Android 5.0-7.0 downloads & foreground services!)
            nt = nt.replace(
                "    public static Notification.Builder setSmallIcon(Notification.Builder b, Icon i) {\n"
                "        if (b != null && i != null && i.getResId() != 0) b.setSmallIcon(i.getResId());\n"
                "        return b;\n"
                "    }",
                "    public static Notification.Builder setSmallIcon(Notification.Builder b, Icon i) {\n"
                "        if (b != null) {\n"
                "            int rid = (i != null && i.getResId() != 0) ? i.getResId() : android.R.drawable.stat_sys_download_done;\n"
                "            b.setSmallIcon(rid);\n"
                "        }\n"
                "        return b;\n"
                "    }",
                1,
            )
            # Harden DownloadManager.addCompletedDownload against empty metadata, length<=0, or SecurityException
            nt = nt.replace(
                "    public static long addCompletedDownload(DownloadManager dm, String title, String desc, boolean scannable,\n"
                "            String mimeType, String path, long length, boolean showNotification, Uri uri, Uri referer) {\n"
                "        return dm.addCompletedDownload(title, desc, scannable, mimeType, path, length, showNotification);\n"
                "    }",
                "    public static long addCompletedDownload(DownloadManager dm, String title, String desc, boolean scannable,\n"
                "            String mimeType, String path, long length, boolean showNotification, Uri uri, Uri referer) {\n"
                "        if (dm == null || path == null || path.length() == 0) return -1L;\n"
                "        if (title == null || title.length() == 0) title = \"Download\";\n"
                "        if (desc == null || desc.length() == 0) desc = title;\n"
                "        if (mimeType == null || mimeType.length() == 0) mimeType = \"application/octet-stream\";\n"
                "        if (length <= 0L) length = 1L;\n"
                "        try {\n"
                "            return dm.addCompletedDownload(title, desc, scannable, mimeType, path, length, showNotification);\n"
                "        } catch (Throwable ignored) {\n"
                "            return -1L;\n"
                "        }\n"
                "    }",
                1,
            )
            assert "stat_sys_download_done" in nt and "if (length <= 0L) length = 1L;" in nt, "AndroidMCompat download/notif fixes failed!"
            # Fix Resources.Theme.getResources(): never return Resources.getSystem() for app themes!
            nt = nt.replace(
                "    public static Resources getResources(Resources.Theme theme) { return Resources.getSystem(); }",
                "    private static volatile java.lang.reflect.Method sThemeGetRes;\n"
                "    private static volatile java.lang.reflect.Field sThemeOuterRes;\n"
                "    private static volatile boolean sThemeResInit;\n"
                "    public static Resources getResources(Resources.Theme theme) {\n"
                "        if (theme != null) {\n"
                "            if (!sThemeResInit) {\n"
                "                if (Build.VERSION.SDK_INT >= 23) {\n"
                "                    try { sThemeGetRes = Resources.Theme.class.getMethod(\"getResources\"); } catch (Throwable ignored) {}\n"
                "                }\n"
                "                if (sThemeGetRes == null) {\n"
                "                    try {\n"
                "                        java.lang.reflect.Field f = Resources.Theme.class.getDeclaredField(\"this$0\");\n"
                "                        f.setAccessible(true);\n"
                "                        sThemeOuterRes = f;\n"
                "                    } catch (Throwable ignored) {\n"
                "                        for (java.lang.reflect.Field f : Resources.Theme.class.getDeclaredFields()) {\n"
                "                            if (Resources.class.isAssignableFrom(f.getType())) {\n"
                "                                try { f.setAccessible(true); sThemeOuterRes = f; break; } catch (Throwable ignored2) {}\n"
                "                            }\n"
                "                        }\n"
                "                    }\n"
                "                }\n"
                "                sThemeResInit = true;\n"
                "            }\n"
                "            try {\n"
                "                if (sThemeGetRes != null) {\n"
                "                    Resources r = (Resources) sThemeGetRes.invoke(theme);\n"
                "                    if (r != null) return r;\n"
                "                } else if (sThemeOuterRes != null) {\n"
                "                    Resources r = (Resources) sThemeOuterRes.get(theme);\n"
                "                    if (r != null) return r;\n"
                "                }\n"
                "            } catch (Throwable ignored) {}\n"
                "        }\n"
                "        Context app = j$.media.IcsMediaConfig.getAppContext();\n"
                "        if (app != null && app.getResources() != null) return app.getResources();\n"
                "        return Resources.getSystem();\n"
                "    }",
                1,
            )
            # Delegate shouldShowRequestPermissionRationale on API 23+
            nt = nt.replace(
                "    public static boolean shouldShowRequestPermissionRationale(Activity a, String perm) { return false; }",
                "    private static volatile java.lang.reflect.Method sShowPermRat;\n"
                "    private static volatile boolean sShowPermRatInit;\n"
                "    public static boolean shouldShowRequestPermissionRationale(Activity a, String perm) {\n"
                "        if (a != null && perm != null && Build.VERSION.SDK_INT >= 23) {\n"
                "            if (!sShowPermRatInit) {\n"
                "                try { sShowPermRat = Activity.class.getMethod(\"shouldShowRequestPermissionRationale\", String.class); } catch (Throwable ignored) {}\n"
                "                sShowPermRatInit = true;\n"
                "            }\n"
                "            if (sShowPermRat != null) {\n"
                "                try { return Boolean.TRUE.equals(sShowPermRat.invoke(a, perm)); } catch (Throwable ignored) {}\n"
                "            }\n"
                "        }\n"
                "        return false;\n"
                "    }",
                1,
            )
            # Delegate Window status/nav bar colors & CompoundButton tint on API 21+
            nt = nt.replace(
                "    public static int getStatusBarColor(Window w) { return 0xff000000; }\n"
                "    public static int getNavigationBarColor(Window w) { return 0xff000000; }\n"
                "    public static void setStatusBarColor(Window w, int color) {}\n"
                "    public static void setNavigationBarColor(Window w, int color) {}",
                "    private static volatile boolean sBarColorInit;\n"
                "    private static java.lang.reflect.Method sGetSbColor, sGetNbColor, sSetSbColor, sSetNbColor;\n"
                "    private static void initBarColorReflect() {\n"
                "        if (sBarColorInit) return;\n"
                "        if (Build.VERSION.SDK_INT >= 21) {\n"
                "            try { sGetSbColor = Window.class.getMethod(\"getStatusBarColor\"); } catch (Throwable ignored) {}\n"
                "            try { sGetNbColor = Window.class.getMethod(\"getNavigationBarColor\"); } catch (Throwable ignored) {}\n"
                "            try { sSetSbColor = Window.class.getMethod(\"setStatusBarColor\", int.class); } catch (Throwable ignored) {}\n"
                "            try { sSetNbColor = Window.class.getMethod(\"setNavigationBarColor\", int.class); } catch (Throwable ignored) {}\n"
                "        }\n"
                "        sBarColorInit = true;\n"
                "    }\n"
                "    public static int getStatusBarColor(Window w) {\n"
                "        if (w != null && Build.VERSION.SDK_INT >= 21) {\n"
                "            initBarColorReflect();\n"
                "            if (sGetSbColor != null) try { return ((Integer) sGetSbColor.invoke(w)).intValue(); } catch (Throwable ignored) {}\n"
                "        }\n"
                "        return 0xff000000;\n"
                "    }\n"
                "    public static int getNavigationBarColor(Window w) {\n"
                "        if (w != null && Build.VERSION.SDK_INT >= 21) {\n"
                "            initBarColorReflect();\n"
                "            if (sGetNbColor != null) try { return ((Integer) sGetNbColor.invoke(w)).intValue(); } catch (Throwable ignored) {}\n"
                "        }\n"
                "        return 0xff000000;\n"
                "    }\n"
                "    public static void setStatusBarColor(Window w, int color) {\n"
                "        if (w != null && Build.VERSION.SDK_INT >= 21) {\n"
                "            initBarColorReflect();\n"
                "            if (sSetSbColor != null) try { sSetSbColor.invoke(w, Integer.valueOf(color)); } catch (Throwable ignored) {}\n"
                "        }\n"
                "    }\n"
                "    public static void setNavigationBarColor(Window w, int color) {\n"
                "        if (w != null && Build.VERSION.SDK_INT >= 21) {\n"
                "            initBarColorReflect();\n"
                "            if (sSetNbColor != null) try { sSetNbColor.invoke(w, Integer.valueOf(color)); } catch (Throwable ignored) {}\n"
                "        }\n"
                "    }",
                1,
            )
            nt = nt.replace(
                "    public static void setButtonTintList(CompoundButton cb, ColorStateList c) {}",
                "    private static volatile boolean sBtnTintInit;\n"
                "    private static java.lang.reflect.Method sSetBtnTint;\n"
                "    public static void setButtonTintList(CompoundButton cb, ColorStateList c) {\n"
                "        if (cb != null && Build.VERSION.SDK_INT >= 21) {\n"
                "            if (!sBtnTintInit) {\n"
                "                try { sSetBtnTint = CompoundButton.class.getMethod(\"setButtonTintList\", ColorStateList.class); } catch (Throwable ignored) {}\n"
                "                sBtnTintInit = true;\n"
                "            }\n"
                "            if (sSetBtnTint != null) try { sSetBtnTint.invoke(cb, c); } catch (Throwable ignored) {}\n"
                "        }\n"
                "    }",
                1,
            )
            # Live CONNECTIVITY_ACTION BroadcastReceiver for NetworkCallback (fixes offline->online & Wi-Fi<->4G transitions!)
            nt = nt.replace(
                "    public static Network getActiveNetwork(ConnectivityManager cm) {\n"
                "        if (cm == null) return null;\n"
                "        NetworkInfo ni = cm.getActiveNetworkInfo();\n"
                "        return (ni != null && ni.isConnected()) ? new Network(100) : null;\n"
                "    }\n"
                "    public static Network[] getAllNetworks(ConnectivityManager cm) {\n"
                "        Network n = getActiveNetwork(cm);\n"
                "        return n != null ? new Network[] { n } : new Network[0];\n"
                "    }\n"
                "    public static NetworkInfo getNetworkInfo(ConnectivityManager cm, Network n) {\n"
                "        return cm != null ? cm.getActiveNetworkInfo() : null;\n"
                "    }\n"
                "    public static NetworkCapabilities getNetworkCapabilities(ConnectivityManager cm, Network n) {\n"
                "        NetworkInfo ni = cm != null ? cm.getActiveNetworkInfo() : null;\n"
                "        return new NetworkCapabilities(ni == null || ni.getType() == ConnectivityManager.TYPE_WIFI);\n"
                "    }",
                "    private static NetworkInfo safeGetActiveNetworkInfo(ConnectivityManager cm) {\n"
                "        if (cm == null) return null;\n"
                "        try { return cm.getActiveNetworkInfo(); } catch (Throwable t) { return null; }\n"
                "    }\n"
                "    public static Network getActiveNetwork(ConnectivityManager cm) {\n"
                "        NetworkInfo ni = safeGetActiveNetworkInfo(cm);\n"
                "        return (ni != null && ni.isConnected()) ? new Network(100 + Math.max(0, ni.getType())) : null;\n"
                "    }\n"
                "    public static Network[] getAllNetworks(ConnectivityManager cm) {\n"
                "        Network n = getActiveNetwork(cm);\n"
                "        return n != null ? new Network[] { n } : new Network[0];\n"
                "    }\n"
                "    public static NetworkInfo getNetworkInfo(ConnectivityManager cm, Network n) {\n"
                "        return safeGetActiveNetworkInfo(cm);\n"
                "    }\n"
                "    public static NetworkCapabilities getNetworkCapabilities(ConnectivityManager cm, Network n) {\n"
                "        NetworkInfo ni = safeGetActiveNetworkInfo(cm);\n"
                "        return new NetworkCapabilities(ni == null || ni.getType() == ConnectivityManager.TYPE_WIFI);\n"
                "    }",
                1,
            )
            nt = nt.replace(
                "    private static void notifyNetworkAvailable(final ConnectivityManager cm, final ConnectivityCallbacks.NetworkCallback cb, Handler h) {\n"
                "        if (cm == null || cb == null) return;\n"
                "        final Network net = getActiveNetwork(cm);\n"
                "        if (net == null) return;\n"
                "        final NetworkCapabilities caps = getNetworkCapabilities(cm, net);\n"
                "        Runnable r = new Runnable() {\n"
                "            @Override public void run() {\n"
                "                try {\n"
                "                    cb.onAvailable(net);\n"
                "                    cb.onCapabilitiesChanged(net, caps);\n"
                "                } catch (Throwable ignored) {}\n"
                "            }\n"
                "        };\n"
                "        if (h != null) h.post(r);\n"
                "        else new Handler(android.os.Looper.getMainLooper()).post(r);\n"
                "    }\n"
                "    public static void registerNetworkCallback(ConnectivityManager cm, NetworkRequest req, ConnectivityCallbacks.NetworkCallback cb) {\n"
                "        notifyNetworkAvailable(cm, cb, null);\n"
                "    }\n"
                "    public static void registerNetworkCallback(ConnectivityManager cm, NetworkRequest req, ConnectivityCallbacks.NetworkCallback cb, Handler h) {\n"
                "        notifyNetworkAvailable(cm, cb, h);\n"
                "    }\n"
                "    public static void registerDefaultNetworkCallback(ConnectivityManager cm, ConnectivityCallbacks.NetworkCallback cb) {\n"
                "        notifyNetworkAvailable(cm, cb, null);\n"
                "    }\n"
                "    public static void registerDefaultNetworkCallback(ConnectivityManager cm, ConnectivityCallbacks.NetworkCallback cb, Handler h) {\n"
                "        notifyNetworkAvailable(cm, cb, h);\n"
                "    }\n"
                "    public static void unregisterNetworkCallback(ConnectivityManager cm, ConnectivityCallbacks.NetworkCallback cb) {}",
                "    private static final java.util.Map<ConnectivityCallbacks.NetworkCallback, BroadcastReceiver> sNetReceivers =\n"
                "        new java.util.HashMap<ConnectivityCallbacks.NetworkCallback, BroadcastReceiver>();\n"
                "    private static void registerNetworkCallbackImpl(final ConnectivityManager cm, final ConnectivityCallbacks.NetworkCallback cb, final Handler h) {\n"
                "        if (cm == null || cb == null) return;\n"
                "        final Handler targetH = (h != null) ? h : new Handler(android.os.Looper.getMainLooper());\n"
                "        final Network[] lastNet = new Network[] { getActiveNetwork(cm) };\n"
                "        if (lastNet[0] != null) {\n"
                "            final Network initNet = lastNet[0];\n"
                "            final NetworkCapabilities initCaps = getNetworkCapabilities(cm, initNet);\n"
                "            targetH.post(new Runnable() {\n"
                "                @Override public void run() {\n"
                "                    try {\n"
                "                        cb.onAvailable(initNet);\n"
                "                        cb.onCapabilitiesChanged(initNet, initCaps);\n"
                "                    } catch (Throwable ignored) {}\n"
                "                }\n"
                "            });\n"
                "        }\n"
                "        Context app = j$.media.IcsMediaConfig.getAppContext();\n"
                "        if (app == null) return;\n"
                "        synchronized (sNetReceivers) {\n"
                "            BroadcastReceiver prev = sNetReceivers.remove(cb);\n"
                "            if (prev != null) try { app.unregisterReceiver(prev); } catch (Throwable ignored) {}\n"
                "            BroadcastReceiver br = new BroadcastReceiver() {\n"
                "                @Override public void onReceive(Context c, Intent intent) {\n"
                "                    final Network cur = getActiveNetwork(cm);\n"
                "                    final Network old = lastNet[0];\n"
                "                    lastNet[0] = cur;\n"
                "                    final NetworkCapabilities caps = (cur != null) ? getNetworkCapabilities(cm, cur) : null;\n"
                "                    targetH.post(new Runnable() {\n"
                "                        @Override public void run() {\n"
                "                            try {\n"
                "                                if (old != null && (cur == null || !old.equals(cur))) {\n"
                "                                    cb.onLost(old);\n"
                "                                }\n"
                "                                if (cur != null) {\n"
                "                                    if (old == null || !old.equals(cur)) cb.onAvailable(cur);\n"
                "                                    cb.onCapabilitiesChanged(cur, caps);\n"
                "                                }\n"
                "                            } catch (Throwable ignored) {}\n"
                "                        }\n"
                "                    });\n"
                "                }\n"
                "            };\n"
                "            try {\n"
                "                app.registerReceiver(br, new android.content.IntentFilter(ConnectivityManager.CONNECTIVITY_ACTION));\n"
                "                sNetReceivers.put(cb, br);\n"
                "            } catch (Throwable ignored) {}\n"
                "        }\n"
                "    }\n"
                "    public static void registerNetworkCallback(ConnectivityManager cm, NetworkRequest req, ConnectivityCallbacks.NetworkCallback cb) {\n"
                "        registerNetworkCallbackImpl(cm, cb, null);\n"
                "    }\n"
                "    public static void registerNetworkCallback(ConnectivityManager cm, NetworkRequest req, ConnectivityCallbacks.NetworkCallback cb, Handler h) {\n"
                "        registerNetworkCallbackImpl(cm, cb, h);\n"
                "    }\n"
                "    public static void registerDefaultNetworkCallback(ConnectivityManager cm, ConnectivityCallbacks.NetworkCallback cb) {\n"
                "        registerNetworkCallbackImpl(cm, cb, null);\n"
                "    }\n"
                "    public static void registerDefaultNetworkCallback(ConnectivityManager cm, ConnectivityCallbacks.NetworkCallback cb, Handler h) {\n"
                "        registerNetworkCallbackImpl(cm, cb, h);\n"
                "    }\n"
                "    public static void unregisterNetworkCallback(ConnectivityManager cm, ConnectivityCallbacks.NetworkCallback cb) {\n"
                "        if (cb == null) return;\n"
                "        Context app = j$.media.IcsMediaConfig.getAppContext();\n"
                "        synchronized (sNetReceivers) {\n"
                "            BroadcastReceiver br = sNetReceivers.remove(cb);\n"
                "            if (br != null && app != null) try { app.unregisterReceiver(br); } catch (Throwable ignored) {}\n"
                "        }\n"
                "    }",
                1,
            )
            # MediaCodec API 21+ getInputBuffer/getOutputBuffer & API 23+ setOutputSurface delegation
            nt = nt.replace(
                "    @SuppressWarnings(\"deprecation\")\n"
                "    public static ByteBuffer getInputBuffer(MediaCodec mc, int idx) {\n"
                "        ByteBuffer[] arr = mc.getInputBuffers();\n"
                "        return (arr != null && idx >= 0 && idx < arr.length) ? arr[idx] : null;\n"
                "    }\n"
                "    @SuppressWarnings(\"deprecation\")\n"
                "    public static ByteBuffer getOutputBuffer(MediaCodec mc, int idx) {\n"
                "        ByteBuffer[] arr = mc.getOutputBuffers();\n"
                "        return (arr != null && idx >= 0 && idx < arr.length) ? arr[idx] : null;\n"
                "    }",
                "    private static volatile boolean sMcBufInit;\n"
                "    private static java.lang.reflect.Method sMcGetInBuf, sMcGetOutBuf, sMcSetOutSurf;\n"
                "    private static void initMcReflect() {\n"
                "        if (sMcBufInit) return;\n"
                "        if (Build.VERSION.SDK_INT >= 21) {\n"
                "            try { sMcGetInBuf = MediaCodec.class.getMethod(\"getInputBuffer\", int.class); } catch (Throwable ignored) {}\n"
                "            try { sMcGetOutBuf = MediaCodec.class.getMethod(\"getOutputBuffer\", int.class); } catch (Throwable ignored) {}\n"
                "        }\n"
                "        if (Build.VERSION.SDK_INT >= 23) {\n"
                "            try { sMcSetOutSurf = MediaCodec.class.getMethod(\"setOutputSurface\", Surface.class); } catch (Throwable ignored) {}\n"
                "        }\n"
                "        sMcBufInit = true;\n"
                "    }\n"
                "    @SuppressWarnings(\"deprecation\")\n"
                "    public static ByteBuffer getInputBuffer(MediaCodec mc, int idx) {\n"
                "        if (mc == null) return null;\n"
                "        if (Build.VERSION.SDK_INT >= 21) {\n"
                "            initMcReflect();\n"
                "            if (sMcGetInBuf != null) {\n"
                "                try { return (ByteBuffer) sMcGetInBuf.invoke(mc, Integer.valueOf(idx)); } catch (Throwable ignored) {}\n"
                "            }\n"
                "        }\n"
                "        ByteBuffer[] arr = mc.getInputBuffers();\n"
                "        return (arr != null && idx >= 0 && idx < arr.length) ? arr[idx] : null;\n"
                "    }\n"
                "    @SuppressWarnings(\"deprecation\")\n"
                "    public static ByteBuffer getOutputBuffer(MediaCodec mc, int idx) {\n"
                "        if (mc == null) return null;\n"
                "        if (Build.VERSION.SDK_INT >= 21) {\n"
                "            initMcReflect();\n"
                "            if (sMcGetOutBuf != null) {\n"
                "                try { return (ByteBuffer) sMcGetOutBuf.invoke(mc, Integer.valueOf(idx)); } catch (Throwable ignored) {}\n"
                "            }\n"
                "        }\n"
                "        ByteBuffer[] arr = mc.getOutputBuffers();\n"
                "        return (arr != null && idx >= 0 && idx < arr.length) ? arr[idx] : null;\n"
                "    }",
                1,
            )
            nt = nt.replace(
                "    public static void setOutputSurface(MediaCodec mc, Surface s) {\n"
                "        throw new IllegalStateException(\"MediaCodec.setOutputSurface not supported on API 19\");\n"
                "    }",
                "    public static void setOutputSurface(MediaCodec mc, Surface s) {\n"
                "        if (mc != null && Build.VERSION.SDK_INT >= 23) {\n"
                "            initMcReflect();\n"
                "            if (sMcSetOutSurf != null) {\n"
                "                try { sMcSetOutSurf.invoke(mc, s); return; } catch (java.lang.reflect.InvocationTargetException ite) {\n"
                "                    Throwable c = ite.getCause();\n"
                "                    if (c instanceof RuntimeException) throw (RuntimeException) c;\n"
                "                } catch (Throwable ignored) {}\n"
                "            }\n"
                "        }\n"
                "        throw new IllegalStateException(\"MediaCodec.setOutputSurface not supported on API \" + Build.VERSION.SDK_INT);\n"
                "    }",
                1,
            )
            # API 26+ startForegroundService & Paint.getFontVariationSettings
            nt = nt.replace(
                "    public static ComponentName startForegroundService(Context ctx, Intent intent) { return ctx.startService(intent); }",
                "    private static volatile boolean sStartFgInit;\n"
                "    private static java.lang.reflect.Method sStartFgSvc;\n"
                "    public static ComponentName startForegroundService(Context ctx, Intent intent) {\n"
                "        if (ctx == null) return null;\n"
                "        if (Build.VERSION.SDK_INT >= 26) {\n"
                "            if (!sStartFgInit) {\n"
                "                try { sStartFgSvc = Context.class.getMethod(\"startForegroundService\", Intent.class); } catch (Throwable ignored) {}\n"
                "                sStartFgInit = true;\n"
                "            }\n"
                "            if (sStartFgSvc != null) {\n"
                "                try { return (ComponentName) sStartFgSvc.invoke(ctx, intent); } catch (Throwable ignored) {}\n"
                "            }\n"
                "        }\n"
                "        return ctx.startService(intent);\n"
                "    }",
                1,
            )
            nt = nt.replace(
                "    public static boolean setFontVariationSettings(Paint p, String settings) { return false; }",
                "    public static String getFontVariationSettings(Paint p) { return null; }\n"
                "    public static boolean setFontVariationSettings(Paint p, String settings) { return false; }",
                1,
            )
            nt = nt.replace(
                "    public static void endTransitions(ViewGroup sceneRoot) {}",
                "    public static void endTransitions(ViewGroup sceneRoot) { j$.transition.TransitionManager.endTransitions(sceneRoot); }",
                1,
            )
            assert "sThemeOuterRes" in nt and "sNetReceivers" in nt and "sMcGetInBuf" in nt and "getFontVariationSettings(Paint" in nt and "TransitionManager.endTransitions" in nt, "AndroidMCompat audit fixes failed!"
        if fn == "WindowInsets.java":
            nt = (
                "package j$.view;\n"
                "import j$.util.Size;\n"
                "import java.util.Collections;\n"
                "import java.util.List;\n"
                "public final class WindowInsets {\n"
                "    public static final WindowInsets CONSUMED = new WindowInsets(0, 0, 0, 0);\n"
                "    private final int mLeft, mTop, mRight, mBottom;\n"
                "    private final int mStableL, mStableT, mStableR, mStableB;\n"
                "    public WindowInsets(int l, int t, int r, int b) { this(l, t, r, b, l, t, r, b); }\n"
                "    public WindowInsets(int l, int t, int r, int b, int sl, int st, int sr, int sb) {\n"
                "        mLeft = l; mTop = t; mRight = r; mBottom = b;\n"
                "        mStableL = sl; mStableT = st; mStableR = sr; mStableB = sb;\n"
                "    }\n"
                "    public WindowInsets(WindowInsets src) {\n"
                "        if (src != null) {\n"
                "            mLeft = src.mLeft; mTop = src.mTop; mRight = src.mRight; mBottom = src.mBottom;\n"
                "            mStableL = src.mStableL; mStableT = src.mStableT; mStableR = src.mStableR; mStableB = src.mStableB;\n"
                "        } else {\n"
                "            mLeft = mTop = mRight = mBottom = mStableL = mStableT = mStableR = mStableB = 0;\n"
                "        }\n"
                "    }\n"
                "    public int getSystemWindowInsetLeft() { return mLeft; }\n"
                "    public int getSystemWindowInsetTop() { return mTop; }\n"
                "    public int getSystemWindowInsetRight() { return mRight; }\n"
                "    public int getSystemWindowInsetBottom() { return mBottom; }\n"
                "    public int getStableInsetLeft() { return mStableL; }\n"
                "    public int getStableInsetTop() { return mStableT; }\n"
                "    public int getStableInsetRight() { return mStableR; }\n"
                "    public int getStableInsetBottom() { return mStableB; }\n"
                "    public boolean hasSystemWindowInsets() { return (mLeft | mTop | mRight | mBottom) != 0; }\n"
                "    public boolean isConsumed() { return (mLeft | mTop | mRight | mBottom) == 0; }\n"
                "    public boolean isRound() { return false; }\n"
                "    public boolean isVisible(int typeMask) { return false; }\n"
                "    public WindowInsets consumeSystemWindowInsets() { return new WindowInsets(0, 0, 0, 0, mStableL, mStableT, mStableR, mStableB); }\n"
                "    public WindowInsets consumeStableInsets() { return new WindowInsets(mLeft, mTop, mRight, mBottom, 0, 0, 0, 0); }\n"
                "    public WindowInsets consumeDisplayCutout() { return this; }\n"
                "    public WindowInsets replaceSystemWindowInsets(int l, int t, int r, int b) { return new WindowInsets(l, t, r, b, mStableL, mStableT, mStableR, mStableB); }\n"
                "    public WindowInsets inset(int l, int t, int r, int b) {\n"
                "        return new WindowInsets(Math.max(0, mLeft - l), Math.max(0, mTop - t), Math.max(0, mRight - r), Math.max(0, mBottom - b),\n"
                "            Math.max(0, mStableL - l), Math.max(0, mStableT - t), Math.max(0, mStableR - r), Math.max(0, mStableB - b));\n"
                "    }\n"
                "    public Size getFrame() { return new Size(0, 0); }\n"
                "    public List<?> getBoundingRects(int typeMask) { return Collections.emptyList(); }\n"
                "}\n"
            )
        if fn == "Outline.java":
            nt = (
                "package j$.graphics;\n"
                "import android.graphics.Path;\n"
                "import android.graphics.Rect;\n"
                "public final class Outline {\n"
                "    public int mLeft, mTop, mRight, mBottom;\n"
                "    public float mRadius;\n"
                "    public boolean mHasRoundRect;\n"
                "    public Outline() {}\n"
                "    public Outline(Outline src) { set(src); }\n"
                "    public boolean canClip() { return mHasRoundRect; }\n"
                "    public void set(Outline src) {\n"
                "        if (src != null) { mLeft = src.mLeft; mTop = src.mTop; mRight = src.mRight; mBottom = src.mBottom; mRadius = src.mRadius; mHasRoundRect = src.mHasRoundRect; }\n"
                "    }\n"
                "    public void setAlpha(float alpha) {}\n"
                "    public void setConvexPath(Path path) {}\n"
                "    public void setPath(Path path) {}\n"
                "    public void setEmpty() { mHasRoundRect = false; mRadius = 0f; }\n"
                "    public void setRect(int l, int t, int r, int b) { mLeft = l; mTop = t; mRight = r; mBottom = b; mRadius = 0f; mHasRoundRect = false; }\n"
                "    public void setRect(Rect r) { if (r != null) setRect(r.left, r.top, r.right, r.bottom); }\n"
                "    public void setRoundRect(int l, int t, int r, int b, float radius) {\n"
                "        mLeft = l; mTop = t; mRight = r; mBottom = b; mRadius = radius; mHasRoundRect = (radius > 0f);\n"
                "    }\n"
                "    public void setRoundRect(Rect r, float radius) { if (r != null) setRoundRect(r.left, r.top, r.right, r.bottom, radius); }\n"
                "}\n"
            )
        if fn == "J8Compat.java":
            if "forEach(java.util.Map" not in nt and "BiConsumer" not in nt:
                nt = nt.replace(
                    "public static <T> void forEach(Iterable<T> it, Consumer<? super T> action) {",
                    "public static <K, V> void forEach(java.util.Map<K, V> map, j$.util.function.BiConsumer<? super K, ? super V> action) {\n"
                    "        if (map == null || action == null) return;\n"
                    "        for (java.util.Map.Entry<K, V> e : map.entrySet()) action.accept(e.getKey(), e.getValue());\n"
                    "    }\n"
                    "    public static <T> void forEach(Iterable<T> it, Consumer<? super T> action) {",
                    1,
                )
        if fn == "Java8Compat.java":
            nt = nt.replace("Integer.compare(", "j$.AndroidIcsCompat.intCompare(")
            nt = nt.replace("Long.compare(", "j$.AndroidIcsCompat.longCompare(")
            nt = nt.replace("Boolean.compare(", "j$.AndroidIcsCompat.boolCompare(")
        if fn == "MultiDexCompat.java":
            # Preload OpenKKES right alongside aaudio & mediandk so dlopen("libOpenKKES.so") works on Android 4.0-4.2!
            nt = nt.replace(
                '        try { System.loadLibrary("mediandk"); } catch (Throwable t) { Log.w(TAG, "preload mediandk: " + t); }',
                '        try { System.loadLibrary("mediandk"); } catch (Throwable t) { Log.w(TAG, "preload mediandk: " + t); }\n'
                '        try { System.loadLibrary("OpenKKES"); } catch (Throwable t) { Log.w(TAG, "preload OpenKKES: " + t); }',
                1,
            )
            old_md = (
                '        Method makeDexElements = findMethod(dexPathList, "makeDexElements", ArrayList.class, File.class, ArrayList.class);\n'
                '        Object[] extraElements = (Object[]) makeDexElements.invoke(dexPathList, new ArrayList<File>(files), optDir, suppressed);'
            )
            new_md = (
                '        Object[] extraElements;\n'
                '        try {\n'
                '            Method makeDexElements = findMethod(dexPathList, "makeDexElements", ArrayList.class, File.class, ArrayList.class);\n'
                '            extraElements = (Object[]) makeDexElements.invoke(dexPathList, new ArrayList<File>(files), optDir, suppressed);\n'
                '        } catch (NoSuchMethodException nsme) {\n'
                '            Method makeDexElements = findMethod(dexPathList, "makeDexElements", ArrayList.class, File.class);\n'
                '            extraElements = (Object[]) makeDexElements.invoke(dexPathList, new ArrayList<File>(files), optDir);\n'
                '        }'
            )
            assert old_md in nt, "MultiDexCompat target not found!"
            nt = nt.replace(old_md, new_md, 1)
        if fn == "Os.java":
            nt = (
                "package j$.system;\n"
                "import java.io.FileDescriptor;\n"
                "import java.lang.reflect.Field;\n"
                "import java.lang.reflect.InvocationTargetException;\n"
                "import java.lang.reflect.Method;\n"
                "public final class Os {\n"
                "    private static volatile boolean sInit;\n"
                "    private static Object sOs;\n"
                "    private static Method sChmod, sStat, sLseek, sKill;\n"
                "    private static Field sStMode;\n"
                "    private static void ensureInit() throws Exception {\n"
                "        if (sInit) return;\n"
                "        synchronized (Os.class) {\n"
                "            if (sInit) return;\n"
                "            Class<?> libcore = Class.forName(\"libcore.io.Libcore\");\n"
                "            Object os = libcore.getField(\"os\").get(null);\n"
                "            sOs = os;\n"
                "            if (os != null) {\n"
                "                Class<?> c = os.getClass();\n"
                "                try { sChmod = c.getMethod(\"chmod\", String.class, int.class); } catch (Throwable ignored) {}\n"
                "                try { sStat = c.getMethod(\"stat\", String.class); } catch (Throwable ignored) {}\n"
                "                try { sLseek = c.getMethod(\"lseek\", FileDescriptor.class, long.class, int.class); } catch (Throwable ignored) {}\n"
                "                try { sKill = c.getMethod(\"kill\", int.class, int.class); } catch (Throwable ignored) {}\n"
                "            }\n"
                "            sInit = true;\n"
                "        }\n"
                "    }\n"
                "    private static ErrnoException wrapErrno(String fn, Throwable t) {\n"
                "        Throwable cause = (t instanceof InvocationTargetException && t.getCause() != null) ? t.getCause() : t;\n"
                "        int errno = 1;\n"
                "        try { errno = cause.getClass().getField(\"errno\").getInt(cause); } catch (Throwable ignored) {}\n"
                "        return new ErrnoException(fn, errno, cause);\n"
                "    }\n"
                "    public static void chmod(String path, int mode) throws ErrnoException {\n"
                "        try { ensureInit(); sChmod.invoke(sOs, path, Integer.valueOf(mode)); } catch (Throwable t) { throw wrapErrno(\"chmod\", t); }\n"
                "    }\n"
                "    public static StructStat stat(String path) throws ErrnoException {\n"
                "        try {\n"
                "            ensureInit();\n"
                "            Object st = sStat.invoke(sOs, path);\n"
                "            Field f = sStMode;\n"
                "            if (f == null && st != null) { f = st.getClass().getField(\"st_mode\"); sStMode = f; }\n"
                "            return new StructStat(f.getInt(st));\n"
                "        } catch (Throwable t) { throw wrapErrno(\"stat\", t); }\n"
                "    }\n"
                "    public static long lseek(FileDescriptor fd, long offset, int whence) throws ErrnoException {\n"
                "        try { ensureInit(); return ((Long) sLseek.invoke(sOs, fd, Long.valueOf(offset), Integer.valueOf(whence))).longValue(); } catch (Throwable t) { throw wrapErrno(\"lseek\", t); }\n"
                "    }\n"
                "    public static void kill(int pid, int sig) throws ErrnoException {\n"
                "        try { ensureInit(); sKill.invoke(sOs, Integer.valueOf(pid), Integer.valueOf(sig)); } catch (Throwable t) { throw wrapErrno(\"kill\", t); }\n"
                "    }\n"
                "    public static FileDescriptor memfd_create(String name, int flags) throws ErrnoException {\n"
                "        throw new ErrnoException(\"memfd_create\", 38);\n"
                "    }\n"
                "}\n"
            )
        if fn == "MediaCodecCompat.java":
            nt = (
                "package j$.media;\n"
                "import j$.media.MediaCodec;\n"
                "import j$.media.MediaFormat;\n"
                "import android.os.Handler;\n"
                "import android.os.Looper;\n"
                "import java.util.IdentityHashMap;\n"
                "public final class MediaCodecCompat {\n"
                "    public static abstract class Callback {\n"
                "        public Callback() {}\n"
                "        public abstract void onInputBufferAvailable(MediaCodec codec, int index);\n"
                "        public abstract void onOutputBufferAvailable(MediaCodec codec, int index, MediaCodec.BufferInfo info);\n"
                "        public abstract void onError(MediaCodec codec, CodecException e);\n"
                "        public abstract void onOutputFormatChanged(MediaCodec codec, MediaFormat format);\n"
                "    }\n"
                "    public interface OnFrameRenderedListener {\n"
                "        void onFrameRendered(MediaCodec codec, long presentationTimeUs, long nanoTime);\n"
                "    }\n"
                "    public static final class CodecException extends IllegalStateException {\n"
                "        public String getDiagnosticInfo() { return getMessage(); }\n"
                "        public int getErrorCode() { return 0; }\n"
                "        public boolean isRecoverable() { return false; }\n"
                "    }\n"
                "    private static final IdentityHashMap<MediaCodec, AsyncPump> sPumps = new IdentityHashMap<MediaCodec, AsyncPump>();\n"
                "    private static final class AsyncPump implements Runnable {\n"
                "        final MediaCodec mc;\n"
                "        final Callback cb;\n"
                "        final Handler handler;\n"
                "        final Object lock = new Object();\n"
                "        final int[] inIds = new int[16];\n"
                "        final int[] outIds = new int[16];\n"
                "        final MediaCodec.BufferInfo[] outInfos = new MediaCodec.BufferInfo[16];\n"
                "        final MediaCodec.BufferInfo scratchInfo = new MediaCodec.BufferInfo();\n"
                "        boolean started;\n"
                "        volatile boolean active;\n"
                "        volatile boolean released;\n"
                "        volatile int gen;\n"
                "        int idleStreak;\n"
                "        AsyncPump(MediaCodec mc, Callback cb, Handler h) {\n"
                "            this.mc = mc; this.cb = cb;\n"
                "            this.handler = (h != null) ? h : new Handler(Looper.getMainLooper());\n"
                "        }\n"
                "        void schedule(long delayMs) {\n"
                "            handler.removeCallbacks(this);\n"
                "            if (delayMs <= 0L) handler.post(this);\n"
                "            else handler.postDelayed(this, delayMs);\n"
                "        }\n"
                "        @Override public void run() {\n"
                "            int myGen = gen;\n"
                "            if (released || !active) return;\n"
                "            int inCnt = 0, outCnt = 0;\n"
                "            MediaFormat newFmt = null;\n"
                "            boolean fatal = false;\n"
                "            synchronized (lock) {\n"
                "                if (released || !active || myGen != gen) return;\n"
                "                try {\n"
                "                    while (inCnt < 16) {\n"
                "                        int idx = mc.dequeueInputBuffer(0L);\n"
                "                        if (idx >= 0) inIds[inCnt++] = idx;\n"
                "                        else break;\n"
                "                    }\n"
                "                    while (outCnt < 16) {\n"
                "                        int idx = mc.dequeueOutputBuffer(scratchInfo, 0L);\n"
                "                        if (idx >= 0) {\n"
                "                            MediaCodec.BufferInfo copy = new MediaCodec.BufferInfo();\n"
                "                            copy.set(scratchInfo.offset, scratchInfo.size, scratchInfo.presentationTimeUs, scratchInfo.flags);\n"
                "                            outIds[outCnt] = idx;\n"
                "                            outInfos[outCnt] = copy;\n"
                "                            outCnt++;\n"
                "                        } else if (idx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {\n"
                "                            try { newFmt = mc.getOutputFormat(); } catch (Throwable ignored) {}\n"
                "                        } else if (idx == MediaCodec.INFO_OUTPUT_BUFFERS_CHANGED) {\n"
                "                            continue;\n"
                "                        } else {\n"
                "                            break;\n"
                "                        }\n"
                "                    }\n"
                "                } catch (IllegalStateException e) {\n"
                "                    fatal = true;\n"
                "                } catch (Throwable ignored) {}\n"
                "            }\n"
                "            if (fatal || released || !active || myGen != gen) return;\n"
                "            if (newFmt != null) {\n"
                "                try { cb.onOutputFormatChanged(mc, newFmt); } catch (Throwable ignored) {}\n"
                "            }\n"
                "            for (int i = 0; i < inCnt; i++) {\n"
                "                if (released || !active || myGen != gen) return;\n"
                "                try { cb.onInputBufferAvailable(mc, inIds[i]); } catch (Throwable ignored) {}\n"
                "            }\n"
                "            for (int i = 0; i < outCnt; i++) {\n"
                "                MediaCodec.BufferInfo bi = outInfos[i];\n"
                "                outInfos[i] = null;\n"
                "                if (released || !active || myGen != gen) return;\n"
                "                try { cb.onOutputBufferAvailable(mc, outIds[i], bi); } catch (Throwable ignored) {}\n"
                "            }\n"
                "            if (!released && active && myGen == gen) {\n"
                "                if (inCnt > 0 || outCnt > 0 || newFmt != null) {\n"
                "                    idleStreak = 0;\n"
                "                    schedule(2L);\n"
                "                } else {\n"
                "                    idleStreak++;\n"
                "                    schedule(idleStreak > 5 ? 16L : 8L);\n"
                "                }\n"
                "            }\n"
                "        }\n"
                "    }\n"
                "    public static void setCallback(MediaCodec mc, Callback cb, Handler h) {\n"
                "        if (mc == null) return;\n"
                "        synchronized (sPumps) {\n"
                "            if (cb == null) {\n"
                "                AsyncPump old = sPumps.remove(mc);\n"
                "                if (old != null) {\n"
                "                    synchronized (old.lock) { old.active = false; old.gen++; old.handler.removeCallbacks(old); }\n"
                "                }\n"
                "                return;\n"
                "            }\n"
                "            sPumps.put(mc, new AsyncPump(mc, cb, h));\n"
                "        }\n"
                "    }\n"
                "    public static void start(MediaCodec mc) {\n"
                "        if (mc == null) return;\n"
                "        AsyncPump p;\n"
                "        synchronized (sPumps) { p = sPumps.get(mc); }\n"
                "        if (p == null) { mc.start(); return; }\n"
                "        synchronized (p.lock) {\n"
                "            if (!p.started) { mc.start(); p.started = true; }\n"
                "            p.active = true; p.idleStreak = 0; p.gen++;\n"
                "        }\n"
                "        p.schedule(0L);\n"
                "    }\n"
                "    public static void flush(MediaCodec mc) {\n"
                "        if (mc == null) return;\n"
                "        AsyncPump p;\n"
                "        synchronized (sPumps) { p = sPumps.get(mc); }\n"
                "        if (p == null) { mc.flush(); return; }\n"
                "        synchronized (p.lock) { p.active = false; p.gen++; p.handler.removeCallbacks(p); mc.flush(); }\n"
                "    }\n"
                "    public static void stop(MediaCodec mc) {\n"
                "        if (mc == null) return;\n"
                "        AsyncPump p;\n"
                "        synchronized (sPumps) { p = sPumps.get(mc); }\n"
                "        if (p != null) {\n"
                "            synchronized (p.lock) { p.active = false; p.started = false; p.gen++; p.handler.removeCallbacks(p); mc.stop(); return; }\n"
                "        }\n"
                "        mc.stop();\n"
                "    }\n"
                "    public static void release(MediaCodec mc) {\n"
                "        if (mc == null) return;\n"
                "        AsyncPump p;\n"
                "        synchronized (sPumps) { p = sPumps.remove(mc); }\n"
                "        if (p != null) {\n"
                "            synchronized (p.lock) { p.active = false; p.started = false; p.released = true; p.gen++; p.handler.removeCallbacks(p); mc.release(); return; }\n"
                "        }\n"
                "        mc.release();\n"
                "    }\n"
                "}\n"
            )
        if nt != t:
            open(fp, "w", encoding="utf-8").write(nt)

def add(rel_path, code):
    fp = os.path.join(SRC_DIR, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, "w", encoding="utf-8").write(code.lstrip("\n"))

# =========================================================================
# 2. Core Java 7 / API 19 stdlib backports (AutoCloseable, Objects, StandardCharsets, ReflectiveOperationException)
# =========================================================================
add("j$/lang/AutoCloseable.java", """
package j$.lang;
public interface AutoCloseable {
    void close() throws Exception;
}
""")

add("j$/lang/ReflectiveOperationException.java", """
package j$.lang;
public class ReflectiveOperationException extends Exception {
    public ReflectiveOperationException() { super(); }
    public ReflectiveOperationException(String msg) { super(msg); }
    public ReflectiveOperationException(String msg, Throwable cause) { super(msg, cause); }
    public ReflectiveOperationException(Throwable cause) { super(cause); }
}
""")

add("j$/nio/charset/StandardCharsets.java", """
package j$.nio.charset;
import java.nio.charset.Charset;
public final class StandardCharsets {
    public static final Charset US_ASCII = Charset.forName("US-ASCII");
    public static final Charset ISO_8859_1 = Charset.forName("ISO-8859-1");
    public static final Charset UTF_8 = Charset.forName("UTF-8");
    public static final Charset UTF_16BE = Charset.forName("UTF-16BE");
    public static final Charset UTF_16LE = Charset.forName("UTF-16LE");
    public static final Charset UTF_16 = Charset.forName("UTF-16");
    private StandardCharsets() {}
}
""")

add("j$/util/Objects.java", """
package j$.util;
import java.util.Arrays;
import java.util.Comparator;
public final class Objects {
    private Objects() {}
    public static boolean equals(Object a, Object b) { return (a == b) || (a != null && a.equals(b)); }
    public static boolean deepEquals(Object a, Object b) {
        if (a == b) return true;
        if (a == null || b == null) return false;
        return Arrays.deepEquals(new Object[]{a}, new Object[]{b});
    }
    public static int hashCode(Object o) { return o != null ? o.hashCode() : 0; }
    public static int hash(Object... values) { return Arrays.hashCode(values); }
    public static String toString(Object o) { return String.valueOf(o); }
    public static String toString(Object o, String nullDefault) { return (o != null) ? o.toString() : nullDefault; }
    public static <T> int compare(T a, T b, Comparator<? super T> c) { return (a == b) ? 0 : c.compare(a, b); }
    public static <T> T requireNonNull(T obj) { if (obj == null) throw new NullPointerException(); return obj; }
    public static <T> T requireNonNull(T obj, String message) { if (obj == null) throw new NullPointerException(message); return obj; }
    public static boolean isNull(Object obj) { return obj == null; }
    public static boolean nonNull(Object obj) { return obj != null; }
}
""")

# =========================================================================
# 3. Core Android 4.1-4.4 Collections & Utilities (ArrayMap, LongSparseArray, SparseLongArray, AtomicFile)
# =========================================================================
add("j$/util/ArrayMap.java", """
package j$.util;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.ArrayList;
public final class ArrayMap<K, V> extends LinkedHashMap<K, V> {
    public ArrayMap() { super(); }
    public ArrayMap(int capacity) { super(capacity); }
    public ArrayMap(ArrayMap<K, V> map) { super(); if (map != null) putAll(map); }
    public void ensureCapacity(int minimumCapacity) {}
    public void append(K key, V value) { put(key, value); }
    public int indexOfKey(Object key) {
        int i = 0;
        for (K k : keySet()) {
            if (Objects.equals(k, key)) return i;
            i++;
        }
        return -1;
    }
    public int indexOfValue(Object value) {
        int i = 0;
        for (V v : values()) {
            if (Objects.equals(v, value)) return i;
            i++;
        }
        return -1;
    }
    public K keyAt(int index) {
        if (index < 0 || index >= size()) throw new ArrayIndexOutOfBoundsException(index);
        int i = 0;
        for (K k : keySet()) {
            if (i == index) return k;
            i++;
        }
        throw new ArrayIndexOutOfBoundsException(index);
    }
    public V valueAt(int index) {
        if (index < 0 || index >= size()) throw new ArrayIndexOutOfBoundsException(index);
        int i = 0;
        for (V v : values()) {
            if (i == index) return v;
            i++;
        }
        throw new ArrayIndexOutOfBoundsException(index);
    }
    public V setValueAt(int index, V value) { K k = keyAt(index); return put(k, value); }
    public V removeAt(int index) { K k = keyAt(index); return remove(k); }
    public boolean containsAll(Collection<?> collection) {
        for (Object o : collection) if (!containsKey(o)) return false;
        return true;
    }
    public boolean removeAll(Collection<?> collection) {
        boolean changed = false;
        for (Object o : collection) if (containsKey(o)) { remove(o); changed = true; }
        return changed;
    }
    public boolean retainAll(Collection<?> collection) {
        boolean changed = false;
        for (K k : new ArrayList<K>(keySet())) {
            if (!collection.contains(k)) { remove(k); changed = true; }
        }
        return changed;
    }
}
""")

add("j$/util/LongSparseArray.java", """
package j$.util;
import java.util.Arrays;
public class LongSparseArray<E> implements Cloneable {
    private long[] mKeys;
    private Object[] mValues;
    private int mSize;
    public LongSparseArray() { this(10); }
    public LongSparseArray(int initialCapacity) {
        int cap = initialCapacity <= 0 ? 4 : initialCapacity;
        mKeys = new long[cap];
        mValues = new Object[cap];
        mSize = 0;
    }
    @SuppressWarnings("unchecked")
    @Override public LongSparseArray<E> clone() {
        try {
            LongSparseArray<E> c = (LongSparseArray<E>) super.clone();
            c.mKeys = mKeys.clone();
            c.mValues = mValues.clone();
            return c;
        } catch (CloneNotSupportedException e) { return new LongSparseArray<E>(); }
    }
    public E get(long key) { return get(key, null); }
    @SuppressWarnings("unchecked")
    public E get(long key, E defaultValue) {
        int i = Arrays.binarySearch(mKeys, 0, mSize, key);
        return i < 0 ? defaultValue : (E) mValues[i];
    }
    public void delete(long key) { remove(key); }
    public void remove(long key) {
        int i = Arrays.binarySearch(mKeys, 0, mSize, key);
        if (i >= 0) removeAt(i);
    }
    public void removeAt(int index) {
        if (index < 0 || index >= mSize) return;
        System.arraycopy(mKeys, index + 1, mKeys, index, mSize - index - 1);
        System.arraycopy(mValues, index + 1, mValues, index, mSize - index - 1);
        mValues[--mSize] = null;
    }
    public void put(long key, E value) {
        int i = Arrays.binarySearch(mKeys, 0, mSize, key);
        if (i >= 0) { mValues[i] = value; return; }
        i = ~i;
        if (mSize >= mKeys.length) {
            int n = Math.max(mSize + 1, mKeys.length * 2);
            mKeys = Arrays.copyOf(mKeys, n);
            mValues = Arrays.copyOf(mValues, n);
        }
        if (mSize - i > 0) {
            System.arraycopy(mKeys, i, mKeys, i + 1, mSize - i);
            System.arraycopy(mValues, i, mValues, i + 1, mSize - i);
        }
        mKeys[i] = key;
        mValues[i] = value;
        mSize++;
    }
    public void append(long key, E value) { put(key, value); }
    public int size() { return mSize; }
    public long keyAt(int index) { return mKeys[index]; }
    @SuppressWarnings("unchecked")
    public E valueAt(int index) { return (E) mValues[index]; }
    public void setValueAt(int index, E value) { mValues[index] = value; }
    public int indexOfKey(long key) { return Arrays.binarySearch(mKeys, 0, mSize, key); }
    public int indexOfValue(E value) {
        for (int i = 0; i < mSize; i++) if (mValues[i] == value) return i;
        return -1;
    }
    public void clear() { Arrays.fill(mValues, 0, mSize, null); mSize = 0; }
}
""")

add("j$/util/SparseLongArray.java", """
package j$.util;
import java.util.Arrays;
public class SparseLongArray implements Cloneable {
    private int[] mKeys;
    private long[] mValues;
    private int mSize;
    public SparseLongArray() { this(10); }
    public SparseLongArray(int initialCapacity) {
        int cap = initialCapacity <= 0 ? 4 : initialCapacity;
        mKeys = new int[cap];
        mValues = new long[cap];
        mSize = 0;
    }
    @Override public SparseLongArray clone() {
        try {
            SparseLongArray c = (SparseLongArray) super.clone();
            c.mKeys = mKeys.clone();
            c.mValues = mValues.clone();
            return c;
        } catch (CloneNotSupportedException e) { return new SparseLongArray(); }
    }
    public long get(int key) { return get(key, 0L); }
    public long get(int key, long defaultValue) {
        int i = Arrays.binarySearch(mKeys, 0, mSize, key);
        return i < 0 ? defaultValue : mValues[i];
    }
    public void delete(int key) {
        int i = Arrays.binarySearch(mKeys, 0, mSize, key);
        if (i >= 0) removeAt(i);
    }
    public void removeAt(int index) {
        if (index < 0 || index >= mSize) return;
        System.arraycopy(mKeys, index + 1, mKeys, index, mSize - index - 1);
        System.arraycopy(mValues, index + 1, mValues, index, mSize - index - 1);
        mSize--;
    }
    public void put(int key, long value) {
        int i = Arrays.binarySearch(mKeys, 0, mSize, key);
        if (i >= 0) { mValues[i] = value; return; }
        i = ~i;
        if (mSize >= mKeys.length) {
            int n = Math.max(mSize + 1, mKeys.length * 2);
            mKeys = Arrays.copyOf(mKeys, n);
            mValues = Arrays.copyOf(mValues, n);
        }
        if (mSize - i > 0) {
            System.arraycopy(mKeys, i, mKeys, i + 1, mSize - i);
            System.arraycopy(mValues, i, mValues, i + 1, mSize - i);
        }
        mKeys[i] = key;
        mValues[i] = value;
        mSize++;
    }
    public void append(int key, long value) { put(key, value); }
    public int size() { return mSize; }
    public int keyAt(int index) { return mKeys[index]; }
    public long valueAt(int index) { return mValues[index]; }
    public int indexOfKey(int key) { return Arrays.binarySearch(mKeys, 0, mSize, key); }
    public int indexOfValue(long value) {
        for (int i = 0; i < mSize; i++) if (mValues[i] == value) return i;
        return -1;
    }
    public void clear() { mSize = 0; }
}
""")

add("j$/util/AtomicFile.java", """
package j$.util;
import java.io.*;
public class AtomicFile {
    private final File mBaseName;
    private final File mBackupName;
    public AtomicFile(File baseName) {
        mBaseName = baseName;
        mBackupName = new File(baseName.getPath() + ".bak");
    }
    public File getBaseFile() { return mBaseName; }
    public void delete() { mBaseName.delete(); mBackupName.delete(); }
    public FileOutputStream startWrite() throws IOException {
        if (mBaseName.exists()) {
            if (!mBackupName.exists()) mBaseName.renameTo(mBackupName);
            else mBaseName.delete();
        }
        File parent = mBaseName.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();
        return new FileOutputStream(mBaseName);
    }
    public void finishWrite(FileOutputStream str) {
        if (str != null) {
            try { str.getFD().sync(); } catch (IOException ignored) {}
            try { str.close(); } catch (IOException ignored) {}
            mBackupName.delete();
        }
    }
    public void failWrite(FileOutputStream str) {
        if (str != null) {
            try { str.close(); } catch (IOException ignored) {}
            mBaseName.delete();
            mBackupName.renameTo(mBaseName);
        }
    }
    public FileInputStream openRead() throws FileNotFoundException {
        if (mBackupName.exists()) {
            mBaseName.delete();
            mBackupName.renameTo(mBaseName);
        }
        return new FileInputStream(mBaseName);
    }
    public byte[] readFully() throws IOException {
        FileInputStream stream = openRead();
        try {
            ByteArrayOutputStream baos = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int r;
            while ((r = stream.read(buf)) != -1) baos.write(buf, 0, r);
            return baos.toByteArray();
        } finally {
            stream.close();
        }
    }
}
""")

# =========================================================================
# 4. Core ICS Graphics / Display / Settings / TLS Shims (Choreographer, DisplayManager, Settings$Global, X509TrustManagerExtensions)
# =========================================================================
add("j$/view/Choreographer.java", """
package j$.view;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.HashMap;
import java.util.Map;
import java.util.WeakHashMap;
public final class Choreographer {
    public interface FrameCallback {
        void doFrame(long frameTimeNanos);
    }
    private static volatile boolean sReflInit;
    private static Method sGetInst, sPostCb, sPostCbDelayed, sRemoveCb;
    private static Class<?> sCbIface;
    private static void ensureRefl() {
        if (sReflInit) return;
        synchronized (Choreographer.class) {
            if (sReflInit) return;
            if (Build.VERSION.SDK_INT >= 16) {
                try {
                    Class<?> cls = Class.forName("android.view.Choreographer");
                    Class<?> cb = Class.forName("android.view.Choreographer$FrameCallback");
                    sGetInst = cls.getMethod("getInstance");
                    sPostCb = cls.getMethod("postFrameCallback", cb);
                    sPostCbDelayed = cls.getMethod("postFrameCallbackDelayed", cb, long.class);
                    sRemoveCb = cls.getMethod("removeFrameCallback", cb);
                    sCbIface = cb;
                } catch (Throwable ignored) {}
            }
            sReflInit = true;
        }
    }
    private static final ThreadLocal<Choreographer> sThreadInstance = new ThreadLocal<Choreographer>() {
        @Override protected Choreographer initialValue() {
            ensureRefl();
            Object real = null;
            if (sGetInst != null && Looper.myLooper() != null) {
                try { real = sGetInst.invoke(null); } catch (Throwable ignored) {}
            }
            Looper l = Looper.myLooper();
            if (l == null) l = Looper.getMainLooper();
            return new Choreographer(l, real);
        }
    };
    private final Handler mHandler;
    private final Object mReal;
    private final Map<FrameCallback, Runnable> mCallbacks;
    private final WeakHashMap<FrameCallback, Object> mProxies;
    private Choreographer(Looper looper, Object real) {
        mHandler = new Handler(looper);
        mReal = real;
        mCallbacks = (real == null) ? new HashMap<FrameCallback, Runnable>() : null;
        mProxies = (real != null) ? new WeakHashMap<FrameCallback, Object>() : null;
    }
    public static Choreographer getInstance() { return sThreadInstance.get(); }
    private Object getOrCreateProxy(final FrameCallback callback) {
        synchronized (mProxies) {
            Object p = mProxies.get(callback);
            if (p != null) return p;
            p = Proxy.newProxyInstance(sCbIface.getClassLoader(), new Class<?>[] { sCbIface }, new InvocationHandler() {
                @Override public Object invoke(Object proxy, Method m, Object[] args) {
                    if ("doFrame".equals(m.getName()) && args != null && args.length > 0 && args[0] instanceof Long) {
                        callback.doFrame(((Long) args[0]).longValue());
                    }
                    return null;
                }
            });
            mProxies.put(callback, p);
            return p;
        }
    }
    public void postFrameCallback(final FrameCallback callback) {
        if (callback == null) return;
        if (mReal != null && sPostCb != null) {
            try {
                sPostCb.invoke(mReal, getOrCreateProxy(callback));
                return;
            } catch (Throwable ignored) {}
        }
        postFrameCallbackDelayed(callback, 0L);
    }
    public void postFrameCallbackDelayed(final FrameCallback callback, long delayMillis) {
        if (callback == null) return;
        if (mReal != null && sPostCbDelayed != null) {
            try {
                sPostCbDelayed.invoke(mReal, getOrCreateProxy(callback), Long.valueOf(delayMillis));
                return;
            } catch (Throwable ignored) {}
        }
        removeFrameCallback(callback);
        Runnable r = new Runnable() {
            @Override public void run() {
                synchronized (mCallbacks) { mCallbacks.remove(callback); }
                callback.doFrame(System.nanoTime());
            }
        };
        synchronized (mCallbacks) { mCallbacks.put(callback, r); }
        mHandler.postDelayed(r, delayMillis <= 0 ? 16L : delayMillis);
    }
    public void removeFrameCallback(FrameCallback callback) {
        if (callback == null) return;
        if (mReal != null && sRemoveCb != null) {
            Object p;
            synchronized (mProxies) { p = mProxies.get(callback); }
            if (p != null) {
                try { sRemoveCb.invoke(mReal, p); } catch (Throwable ignored) {}
            }
            return;
        }
        Runnable r;
        synchronized (mCallbacks) { r = mCallbacks.remove(callback); }
        if (r != null) mHandler.removeCallbacks(r);
    }
}
""")

add("j$/hardware/display/DisplayManager.java", """
package j$.hardware.display;
import android.content.Context;
import android.os.Handler;
import android.view.Display;
import android.view.WindowManager;
public final class DisplayManager {
    public interface DisplayListener {
        void onDisplayAdded(int displayId);
        void onDisplayRemoved(int displayId);
        void onDisplayChanged(int displayId);
    }
    private final Context mContext;
    public DisplayManager(Context ctx) { mContext = ctx != null ? ctx.getApplicationContext() : null; }
    public Display getDisplay(int displayId) {
        if (mContext == null) return null;
        WindowManager wm = (WindowManager) mContext.getSystemService(Context.WINDOW_SERVICE);
        return wm != null ? wm.getDefaultDisplay() : null;
    }
    public Display[] getDisplays() {
        Display d = getDisplay(Display.DEFAULT_DISPLAY);
        return d != null ? new Display[]{d} : new Display[0];
    }
    public Display[] getDisplays(String category) { return getDisplays(); }
    public void registerDisplayListener(DisplayListener listener, Handler handler) {}
    public void unregisterDisplayListener(DisplayListener listener) {}
}
""")

add("j$/provider/SettingsGlobal.java", """
package j$.provider;
import android.content.ContentResolver;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import java.lang.reflect.Method;
public final class SettingsGlobal {
    public static final String ADB_ENABLED = "adb_enabled";
    public static final String AIRPLANE_MODE_ON = "airplane_mode_on";
    public static final String ANIMATOR_DURATION_SCALE = "animator_duration_scale";
    public static final String AUTO_TIME = "auto_time";
    public static final String AUTO_TIME_ZONE = "auto_time_zone";
    public static final String DATA_ROAMING = "data_roaming";
    public static final String DEVELOPMENT_SETTINGS_ENABLED = "development_settings_enabled";
    public static final String DEVICE_NAME = "device_name";
    public static final String DEVICE_PROVISIONED = "device_provisioned";
    public static final String HTTP_PROXY = "http_proxy";
    public static final String STAY_ON_WHILE_PLUGGED_IN = "stay_on_while_plugged_in";
    public static final String TRANSITION_ANIMATION_SCALE = "transition_animation_scale";
    public static final String WINDOW_ANIMATION_SCALE = "window_animation_scale";
    private static volatile boolean sInit;
    private static Method sGetStr, sGetIntDef, sGetInt, sGetLongDef, sGetFloatDef, sGetUri, sPutInt, sPutStr;
    private static void initReflect() {
        if (sInit) return;
        if (Build.VERSION.SDK_INT >= 17) {
            try {
                Class<?> g = Class.forName("android.provider.Settings$Global");
                sGetStr = g.getMethod("getString", ContentResolver.class, String.class);
                sGetIntDef = g.getMethod("getInt", ContentResolver.class, String.class, int.class);
                sGetInt = g.getMethod("getInt", ContentResolver.class, String.class);
                sGetLongDef = g.getMethod("getLong", ContentResolver.class, String.class, long.class);
                sGetFloatDef = g.getMethod("getFloat", ContentResolver.class, String.class, float.class);
                sGetUri = g.getMethod("getUriFor", String.class);
                sPutInt = g.getMethod("putInt", ContentResolver.class, String.class, int.class);
                sPutStr = g.getMethod("putString", ContentResolver.class, String.class, String.class);
            } catch (Throwable ignored) {}
        }
        sInit = true;
    }
    public static String getString(ContentResolver cr, String name) {
        if (cr == null || name == null) return null;
        if (Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sGetStr != null) try { return (String) sGetStr.invoke(null, cr, name); } catch (Throwable ignored) {}
        }
        String v = Settings.System.getString(cr, name);
        return v != null ? v : Settings.Secure.getString(cr, name);
    }
    public static int getInt(ContentResolver cr, String name, int def) {
        if (cr == null || name == null) return def;
        if (Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sGetIntDef != null) try { return ((Integer) sGetIntDef.invoke(null, cr, name, Integer.valueOf(def))).intValue(); } catch (Throwable ignored) {}
        }
        try { return Settings.System.getInt(cr, name); } catch (Throwable ignored) {}
        try { return Settings.Secure.getInt(cr, name); } catch (Throwable ignored) {}
        return def;
    }
    public static int getInt(ContentResolver cr, String name) throws Settings.SettingNotFoundException {
        if (Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sGetInt != null) {
                try { return ((Integer) sGetInt.invoke(null, cr, name)).intValue(); } catch (java.lang.reflect.InvocationTargetException ite) {
                    if (ite.getCause() instanceof Settings.SettingNotFoundException) throw (Settings.SettingNotFoundException) ite.getCause();
                } catch (Throwable ignored) {}
            }
        }
        try { return Settings.System.getInt(cr, name); } catch (Settings.SettingNotFoundException e) {
            return Settings.Secure.getInt(cr, name);
        }
    }
    public static long getLong(ContentResolver cr, String name, long def) {
        if (cr == null || name == null) return def;
        if (Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sGetLongDef != null) try { return ((Long) sGetLongDef.invoke(null, cr, name, Long.valueOf(def))).longValue(); } catch (Throwable ignored) {}
        }
        try { return Settings.System.getLong(cr, name); } catch (Throwable ignored) {}
        try { return Settings.Secure.getLong(cr, name); } catch (Throwable ignored) {}
        return def;
    }
    public static float getFloat(ContentResolver cr, String name, float def) {
        if (cr == null || name == null) return def;
        if (Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sGetFloatDef != null) try { return ((Float) sGetFloatDef.invoke(null, cr, name, Float.valueOf(def))).floatValue(); } catch (Throwable ignored) {}
        }
        try { return Settings.System.getFloat(cr, name); } catch (Throwable ignored) {}
        try { return Settings.Secure.getFloat(cr, name); } catch (Throwable ignored) {}
        return def;
    }
    public static Uri getUriFor(String name) {
        if (Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sGetUri != null) try { return (Uri) sGetUri.invoke(null, name); } catch (Throwable ignored) {}
        }
        return Settings.System.getUriFor(name);
    }
    public static boolean putInt(ContentResolver cr, String name, int value) {
        if (Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sPutInt != null) try { return Boolean.TRUE.equals(sPutInt.invoke(null, cr, name, Integer.valueOf(value))); } catch (Throwable ignored) {}
        }
        try { return Settings.System.putInt(cr, name, value); } catch (Throwable t) { return false; }
    }
    public static boolean putString(ContentResolver cr, String name, String value) {
        if (Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sPutStr != null) try { return Boolean.TRUE.equals(sPutStr.invoke(null, cr, name, value)); } catch (Throwable ignored) {}
        }
        try { return Settings.System.putString(cr, name, value); } catch (Throwable t) { return false; }
    }
}
""")

add("j$/net/http/X509TrustManagerExtensions.java", """
package j$.net.http;
import android.os.Build;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.List;
import javax.net.ssl.X509TrustManager;
public class X509TrustManagerExtensions {
    private final X509TrustManager mTm;
    private final Object mReal;
    private static volatile boolean sInit;
    private static java.lang.reflect.Constructor<?> sCtor;
    private static Method sCheck3, sIsUserAdded, sIsSameCfg;
    private static void initReflect() {
        if (sInit) return;
        if (Build.VERSION.SDK_INT >= 17) {
            try {
                Class<?> c = Class.forName("android.net.http.X509TrustManagerExtensions");
                sCtor = c.getConstructor(X509TrustManager.class);
                sCheck3 = c.getMethod("checkServerTrusted", X509Certificate[].class, String.class, String.class);
                try { sIsUserAdded = c.getMethod("isUserAddedCertificate", X509Certificate.class); } catch (Throwable ignored) {}
                try { sIsSameCfg = c.getMethod("isSameTrustConfiguration", String.class, String.class); } catch (Throwable ignored) {}
            } catch (Throwable ignored) {}
        }
        sInit = true;
    }
    public X509TrustManagerExtensions(X509TrustManager tm) {
        mTm = tm;
        Object r = null;
        if (tm != null && Build.VERSION.SDK_INT >= 17) {
            initReflect();
            if (sCtor != null) try { r = sCtor.newInstance(tm); } catch (Throwable ignored) {}
        }
        mReal = r;
    }
    @SuppressWarnings("unchecked")
    public List<X509Certificate> checkServerTrusted(X509Certificate[] chain, String authType, String host)
            throws CertificateException {
        if (mReal != null && sCheck3 != null) {
            try {
                return (List<X509Certificate>) sCheck3.invoke(mReal, chain, authType, host);
            } catch (InvocationTargetException ite) {
                Throwable cause = ite.getCause();
                if (cause instanceof CertificateException) throw (CertificateException) cause;
                if (cause instanceof RuntimeException) throw (RuntimeException) cause;
            } catch (Throwable ignored) {}
        }
        if (mTm != null) mTm.checkServerTrusted(chain, authType);
        return chain != null ? Arrays.asList(chain) : java.util.Collections.<X509Certificate>emptyList();
    }
    public List<X509Certificate> checkServerTrusted(X509Certificate[] chain, byte[] ocsp, byte[] sct, String authType, String host)
            throws CertificateException {
        return checkServerTrusted(chain, authType, host);
    }
    public boolean isUserAddedCertificate(X509Certificate cert) {
        if (mReal != null && sIsUserAdded != null) {
            try { return Boolean.TRUE.equals(sIsUserAdded.invoke(mReal, cert)); } catch (Throwable ignored) {}
        }
        return false;
    }
    public boolean isSameTrustConfiguration(String hostname1, String hostname2) {
        if (mReal != null && sIsSameCfg != null) {
            try { return Boolean.TRUE.equals(sIsSameCfg.invoke(mReal, hostname1, hostname2)); } catch (Throwable ignored) {}
        }
        return true;
    }
}
""")

# =========================================================================
# 5. IcsMediaConfig (Settings Toggles + ICS Performance Flags + Dual-Mode HW Video + 720p Render Scale)
# =========================================================================
add("j$/media/IcsMediaConfig.java", """
package j$.media;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Matrix;
import android.graphics.Point;
import android.graphics.Rect;
import android.os.Build;
import android.util.DisplayMetrics;
import android.view.Display;
import android.view.MotionEvent;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Toast;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.Locale;
import java.util.WeakHashMap;

public final class IcsMediaConfig {
    private static final String PREFS_NAME = "ics_port_prefs";
    private static final String KEY_HW_VIDEO = "hw_video_codec";
    private static final String KEY_RENDER_720P = "render_720p_mode";
    private static final int TARGET_SHORT_SIDE = 720;

    private static volatile Context sAppContext;
    public static Context getAppContext() { return sAppContext; }
    private static volatile boolean sRenderInitDone = false;
    private static volatile boolean sRenderScaleActive = false;
    private static volatile float sRenderScale = 1.0f;
    private static volatile float sRenderInvScale = 1.0f;
    private static volatile int sRealShortSide = 0;
    private static volatile int sRealLongSide = 0;
    private static final Matrix sScaleMatrix = new Matrix();
    private static final WeakHashMap<SurfaceHolder, int[]> sSurfaceStates = new WeakHashMap<SurfaceHolder, int[]>();

    private static native void nativeInitIcsX86();
    private static native void nativeApplyCodecToggle();

    public static void init(Context ctx) {
        if (ctx != null && sAppContext == null) {
            sAppContext = ctx.getApplicationContext() != null ? ctx.getApplicationContext() : ctx;
            // Preload libEG_.so & libOpenKKES.so so dlopen("libEG_.so") and dlopen("libOpenKKES.so")
            // inside libmonochrome.so resolve immediately on Android 4.0-4.2 (where LD_LIBRARY_PATH omits app-lib)!
            try { System.loadLibrary("EG_"); } catch (Throwable ignored) {}
            try { System.loadLibrary("OpenKKES"); } catch (Throwable ignored) {}
            // Only needed on Android 4.0-4.4 Dalvik x86 (ART on 5.0+ uses libsigchain SIGSEGV for NPEs & aligns stack to 16B)
            if (Build.VERSION.SDK_INT < 21) {
                try { nativeInitIcsX86(); } catch (Throwable ignored) {}
            } else if (Build.VERSION.SDK_INT >= 24) {
                // Prevent Android 7.0+ FileUriExposedException when opening downloaded files via file:// fallback
                try {
                    android.os.StrictMode.class.getMethod("disableDeathOnFileUriExposure").invoke(null);
                } catch (Throwable ignored) {}
            }
        }
        if (!sRenderInitDone && sAppContext != null) {
            initRenderScale(sAppContext);
        }
        scheduleWidgetRefresh(sAppContext);
    }

    private static volatile boolean sWidgetRefreshScheduled;

    private static boolean isMainBrowserProcess() {
        java.io.FileInputStream fis = null;
        try {
            fis = new java.io.FileInputStream("/proc/self/cmdline");
            byte[] buf = new byte[128];
            int n = fis.read(buf);
            if (n <= 0) return false;
            int end = 0;
            while (end < n && buf[end] != 0) end++;
            String name = new String(buf, 0, end, "UTF-8");
            return name.length() > 0 && name.indexOf(':') < 0;
        } catch (Throwable ignored) {
            return false;
        } finally {
            if (fis != null) { try { fis.close(); } catch (Throwable ignored) {} }
        }
    }

    private static void scheduleWidgetRefresh(final Context ctx) {
        if (ctx == null || sWidgetRefreshScheduled) return;
        if (!isMainBrowserProcess()) return;
        sWidgetRefreshScheduled = true;
        try {
            new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(new Runnable() {
                @Override
                public void run() {
                    try {
                        android.appwidget.AppWidgetManager awm = android.appwidget.AppWidgetManager.getInstance(ctx);
                        if (awm == null) return;
                        String pkg = ctx.getPackageName();
                        String[] providers = new String[] {
                            "org.chromium.chrome.browser.quickactionsearchwidget.QuickActionSearchWidgetProvider$QuickActionSearchWidgetProviderSearch",
                            "org.chromium.chrome.browser.quickactionsearchwidget.QuickActionSearchWidgetProvider$QuickActionSearchWidgetProviderDino",
                            "org.chromium.chrome.browser.searchwidget.SearchWidgetProvider",
                            "com.google.android.apps.chrome.appwidget.bookmarks.BookmarkThumbnailWidgetProvider"
                        };
                        for (int i = 0; i < providers.length; i++) {
                            try {
                                android.content.ComponentName cn = new android.content.ComponentName(pkg, providers[i]);
                                int[] ids = awm.getAppWidgetIds(cn);
                                if (ids != null && ids.length > 0) {
                                    android.content.Intent upd = new android.content.Intent(android.appwidget.AppWidgetManager.ACTION_APPWIDGET_UPDATE);
                                    upd.setComponent(cn);
                                    upd.putExtra(android.appwidget.AppWidgetManager.EXTRA_APPWIDGET_IDS, ids);
                                    ctx.sendBroadcast(upd);
                                    android.util.Log.i("IcsMediaConfig", "Refreshed " + ids.length + " widget(s) for " + providers[i]);
                                }
                            } catch (Throwable ignored) {}
                        }
                    } catch (Throwable ignored) {}
                }
            }, 2500L);
        } catch (Throwable ignored) {}
    }

    /** Called right after System.loadLibrary("monochrome") so VP9/AV1 toggle can patch libmonochrome.so in memory. */
    public static void onNativeLibraryLoaded() {
        try {
            Context c = sAppContext;
            if (c != null) {
                java.io.File f = new java.io.File(c.getFilesDir(), "ics_vp9_av1_on");
                if (!f.exists()) return;
            }
            nativeApplyCodecToggle();
        } catch (Throwable ignored) {}
    }

    /**
     * On Android 4.0-4.4 (API < 21) tablets (sw600dp+), clamp Configuration.smallestScreenWidthDp
     * to 599 so Chrome loads Phone UI (ToolbarPhone) instead of layout-sw600dp / values-sw600dp
     * (ToolbarTablet + Compositor TabStripSceneLayer), preventing both 720p tab-strip stretching
     * and ToolbarTablet left-side Home/Back button doubling.
     */
    public static void forcePhoneUiOnPreLollipop(Context ctx) {
        if (ctx == null || Build.VERSION.SDK_INT >= 21) return;
        try {
            android.content.res.Resources res = ctx.getResources();
            if (res == null) return;
            android.content.res.Configuration cfg = res.getConfiguration();
            if (cfg != null && cfg.smallestScreenWidthDp >= 600) {
                android.content.res.Configuration nc = new android.content.res.Configuration(cfg);
                nc.smallestScreenWidthDp = 599;
                if (nc.screenWidthDp >= 600) nc.screenWidthDp = 599;
                res.updateConfiguration(nc, res.getDisplayMetrics());
            }
        } catch (Throwable ignored) {}
    }

    public static void postRequestLayout(final android.view.View v) {
        if (v == null) return;
        final Runnable fixPass = new Runnable() {
            private int mPass = 0;
            public void run() {
                int pass = mPass++;
                boolean fixed = false;
                try {
                    if (v instanceof android.view.ViewGroup) {
                        android.view.ViewGroup vg = (android.view.ViewGroup) v;
                        int w = vg.getWidth();
                        int h = vg.getHeight();
                        if (w > 0 && h > 0) {
                            for (int i = 0; i < vg.getChildCount(); i++) {
                                android.view.View c = vg.getChildAt(i);
                                if (c == null) continue;
                                String cn = c.getClass().getName();
                                if (c.getVisibility() == android.view.View.INVISIBLE
                                        && cn.indexOf("CompositorView") < 0) {
                                    c.setVisibility(android.view.View.VISIBLE);
                                    fixed = true;
                                }
                                if (c.getVisibility() == android.view.View.VISIBLE
                                        && (c.getWidth() == 0 || c.getHeight() == 0)) {
                                    int ws = android.view.View.MeasureSpec.makeMeasureSpec(w, android.view.View.MeasureSpec.EXACTLY);
                                    int hs = android.view.View.MeasureSpec.makeMeasureSpec(h, android.view.View.MeasureSpec.EXACTLY);
                                    c.measure(ws, hs);
                                    c.layout(0, 0, w, h);
                                    fixed = true;
                                }
                            }
                        }
                    }
                    if (pass == 0 || fixed) {
                        v.requestLayout();
                        v.invalidate();
                    }
                } catch (Throwable ignored) {}
            }
        };
        try {
            v.post(fixPass);
            v.postDelayed(fixPass, 120L);
            v.postDelayed(fixPass, 350L);
        } catch (Throwable ignored) {}
    }

    private static synchronized void initRenderScale(Context ctx) {
        if (sRenderInitDone) return;
        sRenderInitDone = true;
        int w = 0, h = 0;
        try {
            WindowManager wm = (WindowManager) ctx.getSystemService(Context.WINDOW_SERVICE);
            if (wm != null) {
                Display d = wm.getDefaultDisplay();
                if (d != null) {
                    Point pt = new Point();
                    boolean gotReal = false;
                    if (Build.VERSION.SDK_INT >= 17) {
                        try {
                            Method mReal = Display.class.getMethod("getRealSize", Point.class);
                            mReal.invoke(d, pt);
                            if (pt.x > 0 && pt.y > 0) gotReal = true;
                        } catch (Throwable ignored) {}
                    }
                    if (!gotReal) {
                        j$.AndroidIcsCompat.getRealSize(d, pt);
                    }
                    if (pt.x > 0 && pt.y > 0) {
                        w = pt.x;
                        h = pt.y;
                    } else {
                        DisplayMetrics dm = new DisplayMetrics();
                        d.getMetrics(dm);
                        w = dm.widthPixels;
                        h = dm.heightPixels;
                    }
                }
            }
        } catch (Throwable ignored) {}
        if (w <= 0 || h <= 0) {
            try {
                DisplayMetrics rdm = ctx.getResources().getDisplayMetrics();
                if (rdm != null) {
                    w = rdm.widthPixels;
                    h = rdm.heightPixels;
                }
            } catch (Throwable ignored) {}
        }
        int shortSide = Math.min(w, h);
        int longSide = Math.max(w, h);
        sRealShortSide = shortSide;
        sRealLongSide = longSide;
        boolean prefEnabled = isRender720pPrefEnabled();
        if (prefEnabled && shortSide > TARGET_SHORT_SIDE) {
            float scale = (float) TARGET_SHORT_SIDE / (float) shortSide;
            sRenderScale = scale;
            sRenderInvScale = (float) shortSide / (float) TARGET_SHORT_SIDE;
            sScaleMatrix.reset();
            sScaleMatrix.setScale(scale, scale);
            sRenderScaleActive = true;
            android.util.Log.i("IcsMediaConfig",
                "720p lightweight render ACTIVE: real=" + shortSide + "x" + longSide
                + " -> scaled=" + scaleEvenDim(shortSide) + "x" + scaleEvenDim(longSide)
                + " (scale=" + scale + ")");
        } else {
            sRenderScale = 1.0f;
            sRenderInvScale = 1.0f;
            sScaleMatrix.reset();
            sRenderScaleActive = false;
            android.util.Log.i("IcsMediaConfig",
                "Native render resolution: real=" + shortSide + "x" + longSide
                + " (pref720p=" + prefEnabled + ")");
        }
    }

    public static boolean isRender720pPrefEnabled() {
        Context ctx = sAppContext;
        if (ctx == null) return true;
        try {
            SharedPreferences sp = ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
            return sp.getBoolean(KEY_RENDER_720P, true);
        } catch (Throwable t) {
            return true;
        }
    }

    public static void setRender720pPrefEnabled(Context ctx, boolean enabled) {
        if (ctx != null) init(ctx);
        Context c = sAppContext;
        if (c == null) return;
        try {
            c.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
             .edit().putBoolean(KEY_RENDER_720P, enabled).commit();
        } catch (Throwable ignored) {}
    }

    public static boolean isRenderScaleActive() {
        return sRenderScaleActive;
    }

    public static float getRenderScale() {
        return sRenderScale;
    }

    public static float getRenderInvScale() {
        return sRenderInvScale;
    }

    public static int scalePx(int v) {
        if (!sRenderScaleActive || v == 0) return v;
        return Math.round(v * sRenderScale);
    }

    public static int scaleDim(int v) {
        if (!sRenderScaleActive || v <= 0) return v;
        int r = Math.round(v * sRenderScale);
        return r < 1 ? 1 : r;
    }

    public static int scaleEvenDim(int v) {
        if (!sRenderScaleActive || v <= 0) return v;
        int r = Math.round(v * sRenderScale);
        if (r < 2) return 2;
        return (r + 1) & ~1;
    }

    public static float scalePxF(float v) {
        if (!sRenderScaleActive || v == 0.0f) return v;
        return v * sRenderScale;
    }

    public static int unscalePx(int v) {
        if (!sRenderScaleActive || v == 0) return v;
        return Math.round(v * sRenderInvScale);
    }

    public static float unscalePxF(float v) {
        if (!sRenderScaleActive || v == 0.0f) return v;
        return v * sRenderInvScale;
    }

    public static void scaleBounds(int[] arr) {
        if (!sRenderScaleActive || arr == null) return;
        for (int i = 0; i < arr.length; i++) {
            if (arr[i] != 0) arr[i] = Math.round(arr[i] * sRenderScale);
        }
    }

    public static void scaleRect(Rect r) {
        if (!sRenderScaleActive || r == null) return;
        r.left = Math.round(r.left * sRenderScale);
        r.top = Math.round(r.top * sRenderScale);
        r.right = Math.round(r.right * sRenderScale);
        r.bottom = Math.round(r.bottom * sRenderScale);
    }

    public static Rect scaleRectCopy(Rect r) {
        if (!sRenderScaleActive || r == null) return r;
        return new Rect(
            Math.round(r.left * sRenderScale),
            Math.round(r.top * sRenderScale),
            Math.round(r.right * sRenderScale),
            Math.round(r.bottom * sRenderScale)
        );
    }

    public static boolean needsEventTransform(float offsetY) {
        return offsetY != 0.0f || sRenderScaleActive;
    }

    public static MotionEvent transformMotionEvent(MotionEvent src, float offsetY) {
        if (src == null) return null;
        if (offsetY == 0.0f && !sRenderScaleActive) return src;
        MotionEvent copy = MotionEvent.obtain(src);
        if (offsetY != 0.0f) {
            copy.offsetLocation(0.0f, offsetY);
        }
        if (sRenderScaleActive) {
            try {
                copy.transform(sScaleMatrix);
            } catch (Throwable ignored) {}
        }
        return copy;
    }

    public static void applyFixedSurfaceSizeForParent(SurfaceView sv, ViewGroup parent) {
        if (!sRenderScaleActive || sv == null || parent == null) return;
        int w = parent.getWidth();
        int h = parent.getHeight();
        if (w <= 0 || h <= 0) {
            w = parent.getMeasuredWidth();
            h = parent.getMeasuredHeight();
        }
        if (w > 0 && h > 0) {
            applyFixedSurfaceSize(sv, w, h);
        }
    }

    public static void applyFixedSurfaceSize(SurfaceView sv, int viewW, int viewH) {
        if (!sRenderScaleActive || sv == null || viewW <= 0 || viewH <= 0) return;
        SurfaceHolder holder = sv.getHolder();
        if (holder == null) return;
        int sw = scaleEvenDim(viewW);
        int sh = scaleEvenDim(viewH);
        synchronized (sSurfaceStates) {
            int[] st = sSurfaceStates.get(holder);
            if (st != null && st[0] == sw && st[1] == sh) return;
            if (st == null) {
                st = new int[] { sw, sh, 0 };
                sSurfaceStates.put(holder, st);
            } else {
                st[0] = sw;
                st[1] = sh;
                st[2] = 0;
            }
        }
        try {
            holder.setFixedSize(sw, sh);
        } catch (Throwable ignored) {}
    }

    public static void syncCompositorSurfaces(ViewGroup compositorView) {
        if (!sRenderScaleActive || compositorView == null) return;
        int mw = compositorView.getMeasuredWidth();
        int mh = compositorView.getMeasuredHeight();
        if (mw <= 0 || mh <= 0) return;
        int n = compositorView.getChildCount();
        for (int i = 0; i < n; i++) {
            View child = compositorView.getChildAt(i);
            if (child instanceof SurfaceView) {
                applyFixedSurfaceSize((SurfaceView) child, mw, mh);
            }
        }
    }

    public static boolean interceptUnscaledSurfaceChanged(SurfaceHolder holder, ViewGroup parent, int surfW, int surfH) {
        if (!sRenderScaleActive || holder == null || surfW <= 0 || surfH <= 0) return false;
        int expW, expH;
        int pw = parent != null ? parent.getWidth() : 0;
        int ph = parent != null ? parent.getHeight() : 0;
        if (pw > 0 && ph > 0) {
            expW = scaleEvenDim(pw);
            expH = scaleEvenDim(ph);
        } else {
            if (Math.min(surfW, surfH) <= TARGET_SHORT_SIDE + 20) return false;
            expW = scaleEvenDim(surfW);
            expH = scaleEvenDim(surfH);
        }
        if (Math.abs(surfW - expW) <= 4 && Math.abs(surfH - expH) <= 4) {
            synchronized (sSurfaceStates) {
                int[] st = sSurfaceStates.get(holder);
                if (st != null) st[2] = 0;
            }
            android.util.Log.i("IcsMediaConfig",
                "Compositor surface active at 720p scaled size: " + surfW + "x" + surfH
                + " (view=" + pw + "x" + ph + ")");
            return false;
        }
        synchronized (sSurfaceStates) {
            int[] st = sSurfaceStates.get(holder);
            if (st == null) {
                st = new int[] { expW, expH, 1 };
                sSurfaceStates.put(holder, st);
            } else {
                if (st[0] == expW && st[1] == expH) {
                    if (st[2] >= 2) {
                        android.util.Log.w("IcsMediaConfig",
                            "setFixedSize(" + expW + "x" + expH + ") not honored by driver; accepting " + surfW + "x" + surfH);
                        return false;
                    }
                    st[2]++;
                } else {
                    st[0] = expW;
                    st[1] = expH;
                    st[2] = 1;
                }
            }
        }
        android.util.Log.i("IcsMediaConfig",
            "Intercepted unscaled surfaceChanged " + surfW + "x" + surfH
            + " -> setFixedSize(" + expW + "x" + expH + ")");
        try {
            holder.setFixedSize(expW, expH);
        } catch (Throwable ignored) {
            return false;
        }
        return true;
    }

    public static boolean isApi16Plus() {
        return Build.VERSION.SDK_INT >= 16;
    }

    public static boolean isHwVideoCodecEnabled() {
        if (Build.VERSION.SDK_INT < 16) return false;
        Context ctx = sAppContext;
        if (ctx == null) return true;
        try {
            SharedPreferences sp = ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
            return sp.getBoolean(KEY_HW_VIDEO, true);
        } catch (Throwable t) {
            return true;
        }
    }

    public static void setHwVideoCodecEnabled(Context ctx, boolean enabled) {
        if (ctx != null) init(ctx);
        Context c = sAppContext;
        if (c == null) return;
        try {
            c.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
             .edit().putBoolean(KEY_HW_VIDEO, enabled).commit();
        } catch (Throwable ignored) {}
    }

    private static volatile long sTotalRamKb = -1L;
    private static volatile int sGlEsVersion = -1;

    public static long getTotalRamKb() {
        long cached = sTotalRamKb;
        if (cached >= 0L) return cached;
        long kb = 0L;
        java.io.BufferedReader br = null;
        try {
            br = new java.io.BufferedReader(new java.io.FileReader("/proc/meminfo"), 512);
            String line;
            while ((line = br.readLine()) != null) {
                if (line.startsWith("MemTotal:")) {
                    boolean seenDigit = false;
                    for (int i = 9; i < line.length(); i++) {
                        char c = line.charAt(i);
                        if (c >= '0' && c <= '9') {
                            kb = kb * 10L + (c - '0');
                            seenDigit = true;
                        } else if (seenDigit) {
                            break;
                        }
                    }
                    break;
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (br != null) { try { br.close(); } catch (Throwable ignored) {} }
        }
        sTotalRamKb = kb;
        return kb;
    }

    public static boolean isUltraLowRam() {
        // <= 768 MB RAM devices (e.g. Samsung GT-S7562i 768MB, Galaxy J1 mini 768MB)
        long kb = getTotalRamKb();
        return (kb > 0L && kb <= 850000L);
    }

    public static boolean isVeryLowRam() {
        // <= 1 GB RAM devices (e.g. Galaxy S2 LTE 1GB, GT-S7562i 768MB, Galaxy J1 mini 768MB)
        long kb = getTotalRamKb();
        if (kb > 0L && kb <= 1150000L) return true;
        try {
            if (sAppContext != null) {
                android.app.ActivityManager am = (android.app.ActivityManager) sAppContext.getSystemService(Context.ACTIVITY_SERVICE);
                if (am != null && am.getMemoryClass() <= 64) return true;
            }
        } catch (Throwable ignored) {}
        return false;
    }

    public static int getGlEsVersion() {
        int cached = sGlEsVersion;
        if (cached >= 0) return cached;
        int ver = 0;
        try {
            if (sAppContext != null) {
                android.app.ActivityManager am = (android.app.ActivityManager) sAppContext.getSystemService(Context.ACTIVITY_SERVICE);
                if (am != null) {
                    android.content.pm.ConfigurationInfo ci = am.getDeviceConfigurationInfo();
                    if (ci != null) ver = ci.reqGlEsVersion;
                }
            }
        } catch (Throwable ignored) {}
        sGlEsVersion = ver;
        return ver;
    }

    public static boolean isLegacyGles2() {
        // Detects GLES 2.0 GPUs (Adreno 200/220/225, Mali-400 MP2/MP4, PowerVR SGX) even on Android 5.0+!
        int ver = getGlEsVersion();
        return (ver > 0 && ver < 0x00030000);
    }

    public static String[] mergeIcsPerfArgs(String[] orig) {
        ArrayList<String> list = new ArrayList<String>();
        if (orig != null) {
            for (int i = 0; i < orig.length; i++) list.add(orig[i]);
        } else {
            list.add("chrome");
        }
        boolean hwVideo = isHwVideoCodecEnabled();
        int cores = 1;
        try { cores = Runtime.getRuntime().availableProcessors(); } catch (Throwable ignored) {}
        boolean veryLowRam = isVeryLowRam();
        boolean ultraLowRam = isUltraLowRam();
        boolean legacyGles2 = isLegacyGles2();
        boolean legacyGpu = (Build.VERSION.SDK_INT < 21) || legacyGles2;
        int rasterThreads = (veryLowRam || cores < 4) ? 1 : 2;
        String diskCacheFlag = veryLowRam ? "--disk-cache-size=6291456" : "--disk-cache-size=12582912";
        String mediaCacheFlag = veryLowRam ? "--media-cache-size=4194304" : "--media-cache-size=8388608";

        android.util.Log.i("IcsMediaConfig",
            "Perf profile: sdk=" + Build.VERSION.SDK_INT
            + " ramKb=" + getTotalRamKb()
            + " gles=0x" + Integer.toHexString(getGlEsVersion())
            + " legacyGpu=" + legacyGpu
            + " veryLowRam=" + veryLowRam
            + " ultraLowRam=" + ultraLowRam);

        String[] extra = new String[] {
            "--disable-site-isolation-trials",
            "--disable-back-forward-cache",
            "--disable-hang-monitor",
            "--process-per-site",
            "--renderer-process-limit=1",
            "--num-raster-threads=" + rasterThreads,
            "--disable-background-networking",
            "--disable-client-side-phishing-detection",
            "--disable-component-update",
            "--disable-domain-reliability",
            "--disable-smooth-scrolling",
            "--disable-gpu-shader-disk-cache",
            "--disable-gpu-program-cache",
            "--disable-vulkan",
            "--disable-notifications",
            "--disable-canvas-aa",
            "--disable-2d-canvas-clip-aa",
            "--disable-checker-imaging",
            "--disable-image-animation-resync",
            "--enable-aggressive-domstorage-flushing",
            "--disable-speech-api",
            "--no-pings",
            "--disable-breakpad",
            diskCacheFlag,
            mediaCacheFlag,
            "--disable-features=BackForwardCache,UseWritePixelsYUV,UseAAudioDriver,UseAAudioInput,FeedInteractiveRefresh,InterestFeedV2Autoplay,SpareRendererForSitePerProcess,AndroidWarmUpSpareRendererWithTimeout,Prerender2,Prerender2InNewTab,NoStatePrefetch,PreconnectToSearch,NavigationPredictor,SearchPrefetchServicePrefetching,SearchNavigationPrefetch,LoadingPredictorUseOptimizationGuide,LCPPAutoPreconnectLcpOrigin,OptimizationHints,OptimizationGuideModelDownloading,OptimizationGuideOnDeviceModel,OptimizationGuideFetching,PageEntitiesPageContentAnnotations,PageContentAnnotations,PaintPreviewShowOnStartup,SegmentationPlatform,PreloadMediaEngagementData,CommerceHintAndroid,CommerceMerchantViewer,ContextualPageActions,ShoppingList,PriceChangeModule,PriceInsights,TabResumptionModule,SafetyHub,SafetyHubMagicStack,MagicStackAndroid,Fledge,Topics,BrowsingTopics,AttributionReportingCrossAppWeb,BackgroundFetch,SpeculationRulesPrefetchFuture,AutofillServerCommunication,AutofillEnableAccountWalletStorage,AutofillPredictionImprovements,LiveCaption,ReadAnything,ReadAloud,ReadAloudPlayback,LensStandalone,LensCameraAssistedSearch,WebFeed,HistoryEmbeddings,Compose,TabOrganization,AuxiliarySearchDonation,AuxiliarySearch,ContextualSearch,WebPayments,PrivacySandboxAdsAPIsOverride,PrivacySandboxSettings4,TrackingProtection3pcd,MediaRouter,CastMediaRouteProvider,DialMediaRouteProvider,AndroidTabDeclutter,AndroidTabDeclutterArchiveAllButActiveTab,SafeBrowsingHashPrefixRealTimeLookups,PasswordLeakDetection,PlusAddressesEnabled,EducationalTipModule,AppSpecificHistory,HistoryOptInEducationalTip,NetworkTimeServiceQuerying,Prewarm,Glic,SyncEnableContactInfoDataType,ReportingApiEnableEnterpriseCookieIssues"
                + (isDiscoverEnabled() ? "" : ",InterestFeedV2")
                + (isYtBgPlayEnabled() ? ",PauseBackgroundMutedAudio" : "")
        };
        if (veryLowRam || Build.VERSION.SDK_INT < 19) {
            if (!list.contains("--enable-low-end-device-mode")) list.add("--enable-low-end-device-mode");
        }
        if (veryLowRam || Build.VERSION.SDK_INT < 19 || (getTotalRamKb() > 0 && getTotalRamKb() <= 1572864L)) {
            if (!list.contains("--js-flags=--optimize-for-size")) list.add("--js-flags=--optimize-for-size");
        }
        if (veryLowRam) {
            String[] lowRamGpu = new String[] {
                "--gpu-rasterization-msaa-sample-count=0",
                "--default-tile-width=256",
                "--default-tile-height=256",
                "--enable-low-res-tiling",
                "--force-gpu-mem-available-mb=32"
            };
            for (int i = 0; i < lowRamGpu.length; i++) {
                if (!list.contains(lowRamGpu[i])) list.add(lowRamGpu[i]);
            }
        }
        for (int i = 0; i < extra.length; i++) {
            if (!list.contains(extra[i])) list.add(extra[i]);
        }
        // On Android 4.0-4.4 AND any legacy GLES 2.0 GPU even on Android 5.0+ (Adreno 200/220/225, Mali-400 MP2/MP4, SGX):
        // Avoid Skia Ganesh GPU rasterization / 2D canvas / partial damage / broken GL extension rendering corruption!
        if (legacyGpu) {
            String[] legacyFlags = new String[] {
                "--disable-gpu-rasterization",
                "--disable-accelerated-2d-canvas",
                "--disable-partial-raster",
                "--disable-zero-copy",
                "--disable-gpu-memory-buffer-video-frames",
                "--gpu-rasterization-msaa-sample-count=0",
                "--disable-gl-extensions=EGL_KHR_surfaceless_context,EGL_KHR_partial_update,EGL_KHR_swap_buffers_with_damage,EGL_EXT_swap_buffers_with_damage,EGL_EXT_buffer_age,GL_EXT_texture_rg,GL_EXT_unpack_subimage,GL_QCOM_tiled_rendering,GL_EXT_multisampled_render_to_texture,GL_IMG_multisampled_render_to_texture,GL_EXT_discard_framebuffer,GL_OES_mapbuffer,GL_EXT_map_buffer_range"
            };
            for (int i = 0; i < legacyFlags.length; i++) {
                if (!list.contains(legacyFlags[i])) list.add(legacyFlags[i]);
            }
            if ((Build.VERSION.SDK_INT < 19 || legacyGles2) && !list.contains("--disable-webgl2")) {
                list.add("--disable-webgl2");
            }
        }
        if (sRenderScaleActive && !veryLowRam) {
            String[] lowResGpu = new String[] {
                "--gpu-rasterization-msaa-sample-count=0",
                "--default-tile-width=256",
                "--default-tile-height=256",
                "--enable-low-res-tiling",
                "--force-gpu-mem-available-mb=64"
            };
            for (int i = 0; i < lowResGpu.length; i++) {
                if (!list.contains(lowResGpu[i])) list.add(lowResGpu[i]);
            }
        }
        if (!hwVideo || isCpuVideo40Enabled()) {
            String[] swOnly = new String[] {
                "--disable-accelerated-video-decode",
                "--disable-accelerated-video-encode"
            };
            for (int i = 0; i < swOnly.length; i++) {
                if (!list.contains(swOnly[i])) list.add(swOnly[i]);
            }
        }
        return list.toArray(new String[list.size()]);
    }

    /**
     * Inject native Material 3 SwitchPreferences right into Chrome's MainSettings screen:
     *  1) Hardware Video Decode/Encode (Android 4.1+)
     *  2) Lightweight 720p Rendering (High-Res Devices -> toggle OFF for native resolution)
     */
    public static void attachSettingsToggle(Object fragment, Object prefScreen, final Context ctx) {
        if (prefScreen == null || ctx == null) return;
        init(ctx);
        try {
            final ClassLoader cl = prefScreen.getClass().getClassLoader();
            Class<?> prefCls = cl.loadClass("androidx.preference.Preference");
            Class<?> switchCls = cl.loadClass("org.chromium.components.browser_ui.settings.ChromeSwitchPreference");
            // Deduplicate if MainSettings.f2() is ever called more than once on the same PreferenceScreen
            try {
                Method mFindPref = prefScreen.getClass().getMethod("W", CharSequence.class);
                if (mFindPref.invoke(prefScreen, KEY_HW_VIDEO) != null) return;
            } catch (Throwable ignored) {}
            boolean isJa = Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());

            Method mSetKey = prefCls.getMethod("H", String.class);
            Method mSetTitle = prefCls.getMethod("O", CharSequence.class);
            Method mSetSummary = prefCls.getMethod("M", CharSequence.class);
            Method mSetEnabled = prefCls.getMethod("D", boolean.class);
            Method mSetChecked = switchCls.getMethod("V", boolean.class);
            Method mAddPref = prefScreen.getClass().getMethod("V", prefCls);
            java.lang.reflect.Field fOrder = null;
            try { fOrder = prefCls.getField("K"); } catch (Throwable ignored) {}
            java.lang.reflect.Field fListener = null;
            Class<?> listenerCls = null;
            try {
                fListener = prefCls.getField("I");
                listenerCls = fListener.getType();
            } catch (Throwable ignored) {}
            java.lang.reflect.Field fClickListener = null;
            Class<?> clickListenerCls = null;
            try {
                fClickListener = prefCls.getField("J");
                clickListenerCls = fClickListener.getType();
            } catch (Throwable ignored) {}

            // Group our custom Android 4.0 Port switches under a dedicated Material 3 section header!
            Object targetGroup = prefScreen;
            try {
                Class<?> catCls = cl.loadClass("androidx.preference.PreferenceCategory");
                Object cat = catCls.getConstructor(Context.class, android.util.AttributeSet.class).newInstance(ctx, null);
                mSetKey.invoke(cat, "ics_port_settings_category");
                mSetTitle.invoke(cat, isJa ? "互換性・パフォーマンス設定 (Android 4.0 Port)"
                                           : "Compatibility & Performance (Android 4.0 Port)");
                if (fOrder != null) { try { fOrder.setInt(cat, 997); } catch (Throwable ignored) {} }
                mAddPref.invoke(prefScreen, cat);
                targetGroup = cat;
            } catch (Throwable ignored) {}
            final Object addTarget = targetGroup;

            // 1) Hardware Video Codec toggle (Android 4.1+)
            {
                Object sw = switchCls.getConstructor(Context.class).newInstance(ctx);
                boolean api16 = isApi16Plus();
                boolean checked = isHwVideoCodecEnabled();
                String title = isJa ? "ハードウェア動画デコード/エンコード (Android 4.1+)"
                                    : "Hardware Video Decode/Encode (Android 4.1+)";
                String summary = api16
                    ? (isJa ? "ON: 4.1+ の MediaCodec を使用 / OFF: ソフトウェア再生（変更後は再起動）"
                            : "ON: Use Android 4.1+ MediaCodec / OFF: Software decode (restart to apply)")
                    : (isJa ? "Android 4.1 以降で利用可能（4.0 ではソフトウェア再生を使用）"
                            : "Requires Android 4.1+ (using software decoder on Android 4.0)");
                mSetKey.invoke(sw, KEY_HW_VIDEO);
                mSetTitle.invoke(sw, title);
                mSetSummary.invoke(sw, summary);
                mSetEnabled.invoke(sw, api16);
                mSetChecked.invoke(sw, checked);
                if (fOrder != null) { try { fOrder.setInt(sw, 998); } catch (Throwable ignored) {} }
                if (fListener != null && listenerCls != null) {
                    try {
                        Object proxy = Proxy.newProxyInstance(cl, new Class<?>[] { listenerCls }, new InvocationHandler() {
                            @Override
                            public Object invoke(Object p, Method m, Object[] args) {
                                if (args != null && args.length >= 2 && args[1] instanceof Boolean) {
                                    onToggleChanged(ctx, ((Boolean) args[1]).booleanValue());
                                }
                                return Boolean.TRUE;
                            }
                        });
                        fListener.set(sw, proxy);
                    } catch (Throwable ignored) {}
                }
                mAddPref.invoke(addTarget, sw);
                android.util.Log.i("IcsMediaConfig", "Attached HW Video Codec toggle (api16=" + api16 + ", checked=" + checked + ")");
            }

            // 2) Lightweight 720p Rendering toggle (High-Res Devices -> toggle OFF for native resolution)
            {
                Object sw = switchCls.getConstructor(Context.class).newInstance(ctx);
                boolean isHighRes = sRealShortSide > TARGET_SHORT_SIDE;
                boolean checked = isHighRes && isRender720pPrefEnabled();
                int scaledLong = isHighRes ? ((Math.round(sRealLongSide * ((float) TARGET_SHORT_SIDE / (float) sRealShortSide)) + 1) & ~1) : sRealLongSide;
                String realStr = sRealShortSide > 0 ? (sRealShortSide + "x" + sRealLongSide) : "";
                String scaledStr = TARGET_SHORT_SIDE + "x" + scaledLong;
                String title = isJa ? "軽量 720p 描画モード（高解像度端末向け）"
                                    : "Lightweight 720p Rendering (High-Res Devices)";
                String summary;
                if (isHighRes) {
                    summary = isJa
                        ? ("ON: " + scaledStr + " (720p) で軽量描画 / OFF: 本来の解像度 (" + realStr + ")（再起動で反映）")
                        : ("ON: Render at " + scaledStr + " (720p) / OFF: Native (" + realStr + ") (restart to apply)");
                } else {
                    summary = isJa
                        ? ("この端末 (" + realStr + ") は720p以下のため本来の解像度で描画されます")
                        : ("This device (" + realStr + ") is already <=720p and uses native resolution");
                }
                mSetKey.invoke(sw, KEY_RENDER_720P);
                mSetTitle.invoke(sw, title);
                mSetSummary.invoke(sw, summary);
                mSetEnabled.invoke(sw, isHighRes);
                mSetChecked.invoke(sw, checked);
                if (fOrder != null) { try { fOrder.setInt(sw, 999); } catch (Throwable ignored) {} }
                if (fListener != null && listenerCls != null) {
                    try {
                        Object proxy = Proxy.newProxyInstance(cl, new Class<?>[] { listenerCls }, new InvocationHandler() {
                            @Override
                            public Object invoke(Object p, Method m, Object[] args) {
                                if (args != null && args.length >= 2 && args[1] instanceof Boolean) {
                                    onRender720pToggleChanged(ctx, ((Boolean) args[1]).booleanValue());
                                }
                                return Boolean.TRUE;
                            }
                        });
                        fListener.set(sw, proxy);
                    } catch (Throwable ignored) {}
                }
                mAddPref.invoke(addTarget, sw);
                android.util.Log.i("IcsMediaConfig", "Attached 720p Render toggle (highRes=" + isHighRes + ", checked=" + checked + ", real=" + realStr + ")");
            }
            // 3) Discover Feed toggle (default ON, OFF disables InterestFeedV2 for lighter NTP)
            {
                Object sw = switchCls.getConstructor(Context.class).newInstance(ctx);
                boolean checked = isDiscoverEnabled();
                mSetKey.invoke(sw, "ics_discover_feed");
                mSetTitle.invoke(sw, isJa ? "Discover フィードを表示" : "Show Discover feed");
                mSetSummary.invoke(sw, isJa
                    ? "新しいタブの記事一覧（OFFにすると軽くなります・再起動で反映）"
                    : "News feed on New Tab Page (turn OFF to save memory; restart to apply)");
                mSetEnabled.invoke(sw, Boolean.TRUE);
                mSetChecked.invoke(sw, Boolean.valueOf(checked));
                if (fOrder != null) { try { fOrder.setInt(sw, 1000); } catch (Throwable ignored) {} }
                if (fListener != null && listenerCls != null) {
                    try {
                        Object proxy = Proxy.newProxyInstance(cl, new Class<?>[] { listenerCls }, new InvocationHandler() {
                            @Override
                            public Object invoke(Object p, Method m, Object[] args) {
                                if (args != null && args.length >= 2 && args[1] instanceof Boolean) {
                                    onDiscoverToggleChanged(ctx, ((Boolean) args[1]).booleanValue());
                                }
                                return Boolean.TRUE;
                            }
                        });
                        fListener.set(sw, proxy);
                    } catch (Throwable ignored) {}
                }
                mAddPref.invoke(addTarget, sw);
                android.util.Log.i("IcsMediaConfig", "Attached Discover Feed toggle (checked=" + checked + ")");
            }
            // 4) Android 4.0 CPU Video Mode toggle (default OFF; shows warning dialog when enabling)
            {
                final Object sw = switchCls.getConstructor(Context.class).newInstance(ctx);
                final Method fSetChecked = mSetChecked;
                boolean checked = isCpuVideo40Enabled();
                mSetKey.invoke(sw, "ics_cpu_video_40");
                mSetTitle.invoke(sw, isJa ? "Android 4.0 向け CPU 動画処理モード" : "CPU Video Mode (for Android 4.0)");
                mSetSummary.invoke(sw, isJa
                    ? "OFF: 通常 / ON: CPU ソフトウェア動画処理（動作が重くなる場合があります・再起動で反映）"
                    : "OFF: Default / ON: Force CPU software video processing (may be slow; restart to apply)");
                mSetEnabled.invoke(sw, Boolean.TRUE);
                mSetChecked.invoke(sw, Boolean.valueOf(checked));
                if (fOrder != null) { try { fOrder.setInt(sw, 1001); } catch (Throwable ignored) {} }
                if (fListener != null && listenerCls != null) {
                    try {
                        Object proxy = Proxy.newProxyInstance(cl, new Class<?>[] { listenerCls }, new InvocationHandler() {
                            @Override
                            public Object invoke(Object p, Method m, Object[] args) {
                                if (args != null && args.length >= 2 && args[1] instanceof Boolean) {
                                    boolean wantOn = ((Boolean) args[1]).booleanValue();
                                    if (wantOn) {
                                        showCpuVideo40ConfirmDialog(ctx, sw, fSetChecked);
                                        return Boolean.FALSE;
                                    } else {
                                        onCpuVideo40ToggleChanged(ctx, false);
                                        return Boolean.TRUE;
                                    }
                                }
                                return Boolean.TRUE;
                            }
                        });
                        fListener.set(sw, proxy);
                    } catch (Throwable ignored) {}
                }
                mAddPref.invoke(addTarget, sw);
                android.util.Log.i("IcsMediaConfig", "Attached CPU Video 4.0 toggle (checked=" + checked + ")");
            }
            // 5) VP9 / AV1 Video Codec toggle (default OFF on ARMv7 so H.264 HW decode is used; ON enables VP9/AV1)
            {
                Object sw = switchCls.getConstructor(Context.class).newInstance(ctx);
                boolean checked = isVp9Av1Enabled();
                mSetKey.invoke(sw, "ics_vp9_av1");
                mSetTitle.invoke(sw, isJa ? "VP9 / AV1 動画コーデックを有効化" : "Enable VP9 / AV1 Video Codecs");
                mSetSummary.invoke(sw, isJa
                    ? "OFF: H.264 優先（推奨・ピンク化防止） / ON: VP9・AV1 を有効化（再起動で反映）"
                    : "OFF: Prefer H.264 HW decode (recommended) / ON: Enable VP9 & AV1 (restart to apply)");
                mSetEnabled.invoke(sw, Boolean.TRUE);
                mSetChecked.invoke(sw, Boolean.valueOf(checked));
                if (fOrder != null) { try { fOrder.setInt(sw, 1002); } catch (Throwable ignored) {} }
                if (fListener != null && listenerCls != null) {
                    try {
                        Object proxy = Proxy.newProxyInstance(cl, new Class<?>[] { listenerCls }, new InvocationHandler() {
                            @Override
                            public Object invoke(Object p, Method m, Object[] args) {
                                if (args != null && args.length >= 2 && args[1] instanceof Boolean) {
                                    onVp9Av1ToggleChanged(ctx, ((Boolean) args[1]).booleanValue());
                                }
                                return Boolean.TRUE;
                            }
                        });
                        fListener.set(sw, proxy);
                    } catch (Throwable ignored) {}
                }
                mAddPref.invoke(addTarget, sw);
                android.util.Log.i("IcsMediaConfig", "Attached VP9/AV1 toggle (checked=" + checked + ")");
            }
            // 6) YouTube Background Playback toggle (default ON; keeps YouTube playing on Home, screen off, or tab switch!)
            {
                Object sw = switchCls.getConstructor(Context.class).newInstance(ctx);
                boolean checked = isYtBgPlayEnabled();
                mSetKey.invoke(sw, "ics_yt_bg_play");
                mSetTitle.invoke(sw, isJa ? "YouTube バックグラウンド再生" : "YouTube Background Playback");
                mSetSummary.invoke(sw, isJa
                    ? "ON: ホーム・画面オフ・他タブ切替時も YouTube の再生を継続 / OFF: 通常動作（即時反映）"
                    : "ON: Keep YouTube playing in background, screen off, or other tabs / OFF: Default (instant)");
                mSetEnabled.invoke(sw, Boolean.TRUE);
                mSetChecked.invoke(sw, Boolean.valueOf(checked));
                if (fOrder != null) { try { fOrder.setInt(sw, 1003); } catch (Throwable ignored) {} }
                if (fListener != null && listenerCls != null) {
                    try {
                        Object proxy = Proxy.newProxyInstance(cl, new Class<?>[] { listenerCls }, new InvocationHandler() {
                            @Override
                            public Object invoke(Object p, Method m, Object[] args) {
                                if (args != null && args.length >= 2 && args[1] instanceof Boolean) {
                                    onYtBgPlayToggleChanged(ctx, ((Boolean) args[1]).booleanValue());
                                }
                                return Boolean.TRUE;
                            }
                        });
                        fListener.set(sw, proxy);
                    } catch (Throwable ignored) {}
                }
                mAddPref.invoke(addTarget, sw);
                android.util.Log.i("IcsMediaConfig", "Attached YouTube Background Playback toggle (checked=" + checked + ")");
            }
            // 7) UserScript (Mini Extensions) Manager row
            {
                final Object usPref = prefCls.getConstructor(Context.class, android.util.AttributeSet.class).newInstance(ctx, null);
                final Method fSetSummary = mSetSummary;
                final boolean fIsJa = isJa;
                mSetKey.invoke(usPref, "ics_userscripts");
                mSetTitle.invoke(usPref, isJa ? "UserScript（簡易拡張機能）" : "UserScripts (Mini Extensions)");
                mSetSummary.invoke(usPref, IcsUserScripts.getSummaryText(ctx, isJa));
                mSetEnabled.invoke(usPref, Boolean.TRUE);
                if (fOrder != null) { try { fOrder.setInt(usPref, 1004); } catch (Throwable ignored) {} }
                if (fClickListener != null && clickListenerCls != null) {
                    try {
                        Object proxy = Proxy.newProxyInstance(cl, new Class<?>[] { clickListenerCls }, new InvocationHandler() {
                            @Override
                            public Object invoke(Object p, Method m, Object[] args) {
                                IcsUserScripts.showManagerDialog(ctx, new Runnable() {
                                    @Override
                                    public void run() {
                                        try { fSetSummary.invoke(usPref, IcsUserScripts.getSummaryText(ctx, fIsJa)); } catch (Throwable ignored) {}
                                    }
                                });
                                return Boolean.TRUE;
                            }
                        });
                        fClickListener.set(usPref, proxy);
                    } catch (Throwable ignored) {}
                }
                mAddPref.invoke(addTarget, usPref);
                android.util.Log.i("IcsMediaConfig", "Attached UserScripts manager row");
            }
            // 8) Bookmark HTML Import / Export row
            {
                Object bmPref = prefCls.getConstructor(Context.class, android.util.AttributeSet.class).newInstance(ctx, null);
                mSetKey.invoke(bmPref, "ics_bookmark_html_io");
                mSetTitle.invoke(bmPref, isJa ? "ブックマーク HTML インポート / エクスポート" : "Bookmark HTML Import / Export");
                mSetSummary.invoke(bmPref, isJa
                    ? "PC 版 Chrome 等の bookmarks.html から一括読み込み・書き出し（即時反映）"
                    : "Import or export standard bookmarks.html directly (no Google account needed)");
                mSetEnabled.invoke(bmPref, Boolean.TRUE);
                if (fOrder != null) { try { fOrder.setInt(bmPref, 1005); } catch (Throwable ignored) {} }
                if (fClickListener != null && clickListenerCls != null) {
                    try {
                        Object proxy = Proxy.newProxyInstance(cl, new Class<?>[] { clickListenerCls }, new InvocationHandler() {
                            @Override
                            public Object invoke(Object p, Method m, Object[] args) {
                                IcsBookmarkIO.showDialog(ctx, cl);
                                return Boolean.TRUE;
                            }
                        });
                        fClickListener.set(bmPref, proxy);
                    } catch (Throwable ignored) {}
                }
                mAddPref.invoke(addTarget, bmPref);
                android.util.Log.i("IcsMediaConfig", "Attached Bookmark HTML Import/Export row");
            }
        } catch (Throwable t) {
            android.util.Log.w("IcsMediaConfig", "attachSettingsToggle failed", t);
        }
    }

    public static boolean isYtBgPlayEnabled() {
        try {
            if (sAppContext == null) return true;
            return sAppContext.getSharedPreferences(PREFS_NAME, 0).getBoolean("ics_yt_bg_play_enabled", true);
        } catch (Throwable ignored) {
            return true;
        }
    }

    public static void setYtBgPlayEnabled(Context ctx, boolean enabled) {
        try {
            Context c = ctx != null ? ctx.getApplicationContext() : sAppContext;
            if (c != null) {
                c.getSharedPreferences(PREFS_NAME, 0).edit().putBoolean("ics_yt_bg_play_enabled", enabled).commit();
            }
        } catch (Throwable ignored) {}
    }

    public static void onYtBgPlayToggleChanged(Context ctx, boolean newVal) {
        setYtBgPlayEnabled(ctx, newVal);
        if (!newVal) {
            synchronized (sYtStateLock) {
                sYtBgHiddenMap.clear();
            }
            updateYtBgWakeLock(false);
        }
        boolean isJa = Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
        String msg = isJa
            ? (newVal ? "YouTube バックグラウンド再生を ON にしました"
                      : "YouTube バックグラウンド再生を OFF にしました")
            : (newVal ? "YouTube Background Playback enabled"
                      : "YouTube Background Playback disabled");
        try { Toast.makeText(ctx, msg, Toast.LENGTH_SHORT).show(); } catch (Throwable ignored) {}
    }

    // --- YouTube Background Playback runtime controller (WebContents visibility + safe javascript: shield + screen-off WakeLock) ---
    private static volatile boolean sWcReflectInit = false;
    private static Method sWcIsDestroyed, sWcGetVisUrl, sWcGetNav, sNavLoadUrl, sGurlGetHost, sGurlGetSpec;
    private static java.lang.reflect.Constructor<?> sLoadUrlCtor;
    private static final Object sYtStateLock = new Object();
    private static final java.util.WeakHashMap<Object, String> sYtInjectedMap = new java.util.WeakHashMap<Object, String>();
    private static final java.util.WeakHashMap<Object, Boolean> sYtPlayingMap = new java.util.WeakHashMap<Object, Boolean>();
    private static final java.util.WeakHashMap<Object, Boolean> sYtBgHiddenMap = new java.util.WeakHashMap<Object, Boolean>();
    private static android.os.PowerManager.WakeLock sYtBgWakeLock;
    private static android.os.Handler sYtMainHandler;
    private static final Runnable sYtReleaseWlRunnable = new Runnable() {
        @Override
        public void run() {
            updateYtBgWakeLock(false);
        }
    };
    private static final String YT_BG_JS_ENABLE =
        "javascript:void((function(){"
        + "window.__icsYtBgOn=true;"
        + "if(window.__icsYtBgInit)return;"
        + "window.__icsYtBgInit=true;"
        + "try{"
        + "var hd=Object.getOwnPropertyDescriptor(Document.prototype,'hidden');"
        + "var vd=Object.getOwnPropertyDescriptor(Document.prototype,'visibilityState');"
        + "var gH=function(){if(window.__icsYtBgOn)return false;if(hd&&hd.get)return hd.get.call(this);return false;};"
        + "var gV=function(){if(window.__icsYtBgOn)return 'visible';if(vd&&vd.get)return vd.get.call(this);return 'visible';};"
        + "Object.defineProperty(document,'hidden',{get:gH,configurable:true});"
        + "Object.defineProperty(document,'webkitHidden',{get:gH,configurable:true});"
        + "Object.defineProperty(document,'visibilityState',{get:gV,configurable:true});"
        + "Object.defineProperty(document,'webkitVisibilityState',{get:gV,configurable:true});"
        + "var hf=Document.prototype.hasFocus;"
        + "Document.prototype.hasFocus=function(){if(window.__icsYtBgOn)return true;if(hf)return hf.call(this);return true;};"
        + "}catch(e){}"
        + "var blk=function(e){if(window.__icsYtBgOn){e.stopImmediatePropagation();}};"
        + "var evs=['visibilitychange','webkitvisibilitychange','pagehide','freeze','blur'];"
        + "for(var i=0;i<evs.length;i++){"
        + "window.addEventListener(evs[i],blk,true);"
        + "document.addEventListener(evs[i],blk,true);"
        + "}"
        + "})())";
    private static final String YT_BG_JS_DISABLE = "javascript:void(window.__icsYtBgOn=false)";

    private static void initWcReflect(Object wc) {
        if (sWcReflectInit || wc == null) return;
        try {
            Class<?> wcCls = wc.getClass();
            ClassLoader cl = wcCls.getClassLoader();
            sWcIsDestroyed = wcCls.getMethod("isDestroyed");
            sWcGetVisUrl = wcCls.getMethod("w");
            sWcGetNav = wcCls.getMethod("n");
            Class<?> gurlCls = sWcGetVisUrl.getReturnType();
            sGurlGetHost = gurlCls.getMethod("e");
            sGurlGetSpec = gurlCls.getMethod("j");
            Class<?> loadUrlCls = Class.forName("org.chromium.content_public.browser.LoadUrlParams", false, cl);
            sLoadUrlCtor = loadUrlCls.getConstructor(String.class, int.class);
            Class<?> navCls = Class.forName("org.chromium.content.browser.framehost.NavigationControllerImpl", false, cl);
            sNavLoadUrl = navCls.getMethod("h", loadUrlCls);
        } catch (Throwable t) {
            android.util.Log.w("IcsMediaConfig", "initWcReflect partial", t);
        }
        sWcReflectInit = true;
    }

    private static boolean isYoutubeHost(String host) {
        if (host == null || host.length() == 0) return false;
        String h = host.toLowerCase(Locale.US);
        return h.equals("youtube.com") || h.endsWith(".youtube.com")
            || h.equals("youtu.be") || h.equals("youtube-nocookie.com") || h.endsWith(".youtube-nocookie.com");
    }

    private static String getYoutubeSpec(Object wc) {
        if (wc == null) return null;
        initWcReflect(wc);
        if (sWcIsDestroyed == null || sWcGetVisUrl == null || sGurlGetHost == null) return null;
        try {
            if (Boolean.TRUE.equals(sWcIsDestroyed.invoke(wc))) return null;
            Object gurl = sWcGetVisUrl.invoke(wc);
            if (gurl == null) return null;
            String host = (String) sGurlGetHost.invoke(gurl);
            if (!isYoutubeHost(host)) return null;
            String spec = (sGurlGetSpec != null) ? (String) sGurlGetSpec.invoke(gurl) : host;
            return spec != null ? spec : host;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static void evalYoutubeBgScript(Object wc, String spec, boolean enable) {
        if (wc == null || sWcGetNav == null || sNavLoadUrl == null || sLoadUrlCtor == null) return;
        String key = (enable ? "1:" : "0:") + (spec != null ? spec : "");
        synchronized (sYtStateLock) {
            String prev = sYtInjectedMap.get(wc);
            if (key.equals(prev)) return;
            if (!enable && (prev == null || !prev.startsWith("1:"))) return;
            sYtInjectedMap.put(wc, key);
        }
        try {
            Object nav = sWcGetNav.invoke(wc);
            if (nav == null) return;
            // Transition type 2 = PAGE_TRANSITION_AUTO_BOOKMARK (safe production javascript: execution, zero CHECK crash!)
            Object params = sLoadUrlCtor.newInstance(enable ? YT_BG_JS_ENABLE : YT_BG_JS_DISABLE, Integer.valueOf(2));
            sNavLoadUrl.invoke(nav, params);
        } catch (Throwable t) {
            android.util.Log.w("IcsMediaConfig", "evalYoutubeBgScript failed", t);
        }
    }

    private static void updateYtBgWakeLock(boolean delayedRelease) {
        try {
            boolean needLock = false;
            if (isYtBgPlayEnabled()) {
                synchronized (sYtStateLock) {
                    for (java.util.Map.Entry<Object, Boolean> e : sYtBgHiddenMap.entrySet()) {
                        Object wc = e.getKey();
                        if (wc != null && Boolean.TRUE.equals(e.getValue()) && Boolean.TRUE.equals(sYtPlayingMap.get(wc))) {
                            if (getYoutubeSpec(wc) != null) {
                                needLock = true;
                                break;
                            }
                        }
                    }
                }
            }
            if (sYtMainHandler == null) {
                sYtMainHandler = new android.os.Handler(android.os.Looper.getMainLooper());
            }
            sYtMainHandler.removeCallbacks(sYtReleaseWlRunnable);
            if (needLock) {
                if (sYtBgWakeLock == null && sAppContext != null) {
                    android.os.PowerManager pm = (android.os.PowerManager) sAppContext.getSystemService(Context.POWER_SERVICE);
                    if (pm != null) {
                        sYtBgWakeLock = pm.newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK, "ChromeIcs:YtBgPlay");
                        sYtBgWakeLock.setReferenceCounted(false);
                    }
                }
                if (sYtBgWakeLock != null && !sYtBgWakeLock.isHeld()) {
                    sYtBgWakeLock.acquire(4L * 60L * 60L * 1000L);
                    android.util.Log.i("IcsMediaConfig", "Acquired PARTIAL_WAKE_LOCK for YouTube background playback");
                }
            } else if (sYtBgWakeLock != null && sYtBgWakeLock.isHeld()) {
                if (delayedRelease) {
                    sYtMainHandler.postDelayed(sYtReleaseWlRunnable, 6000L);
                } else {
                    sYtBgWakeLock.release();
                    android.util.Log.i("IcsMediaConfig", "Released PARTIAL_WAKE_LOCK for YouTube background playback");
                }
            }
        } catch (Throwable t) {
            android.util.Log.w("IcsMediaConfig", "updateYtBgWakeLock failed", t);
        }
    }

    public static String getWebContentsUrlSpec(Object wc) {
        if (wc == null) return null;
        initWcReflect(wc);
        if (sWcIsDestroyed == null || sWcGetVisUrl == null || sGurlGetSpec == null) return null;
        try {
            if (Boolean.TRUE.equals(sWcIsDestroyed.invoke(wc))) return null;
            Object gurl = sWcGetVisUrl.invoke(wc);
            if (gurl == null) return null;
            return (String) sGurlGetSpec.invoke(gurl);
        } catch (Throwable ignored) {
            return null;
        }
    }

    public static void evalJavaScriptUrl(Object wc, String jsUrl) {
        if (wc == null || jsUrl == null) return;
        initWcReflect(wc);
        if (sWcGetNav == null || sNavLoadUrl == null || sLoadUrlCtor == null) return;
        try {
            if (sWcIsDestroyed != null && Boolean.TRUE.equals(sWcIsDestroyed.invoke(wc))) return;
            Object nav = sWcGetNav.invoke(wc);
            if (nav == null) return;
            Object params = sLoadUrlCtor.newInstance(jsUrl, Integer.valueOf(2));
            sNavLoadUrl.invoke(nav, params);
        } catch (Throwable t) {
            android.util.Log.w("IcsMediaConfig", "evalJavaScriptUrl failed", t);
        }
    }

    public static void onWebContentsYoutubeReady(java.lang.ref.WeakReference<?> wcRef) {
        if (wcRef == null) return;
        Object wc = wcRef.get();
        if (wc == null) return;
        if (isYtBgPlayEnabled()) {
            String spec = getYoutubeSpec(wc);
            if (spec != null) {
                evalYoutubeBgScript(wc, spec, true);
            }
        }
        IcsUserScripts.onDocumentLoaded(wc);
    }

    public static void onWebContentsMediaState(java.lang.ref.WeakReference<?> wcRef, boolean playing) {
        if (wcRef == null) return;
        Object wc = wcRef.get();
        if (wc == null) return;
        String spec = getYoutubeSpec(wc);
        if (playing) {
            if (spec != null) {
                synchronized (sYtStateLock) {
                    sYtPlayingMap.put(wc, Boolean.TRUE);
                }
                if (isYtBgPlayEnabled()) {
                    evalYoutubeBgScript(wc, spec, true);
                    updateYtBgWakeLock(false);
                }
            }
        } else {
            boolean wasTracked;
            synchronized (sYtStateLock) {
                wasTracked = (sYtPlayingMap.remove(wc) != null);
            }
            if (wasTracked) {
                updateYtBgWakeLock(true);
            }
        }
    }

    public static void onWebContentsDestroyed(java.lang.ref.WeakReference<?> wcRef) {
        if (wcRef == null) return;
        Object wc = wcRef.get();
        if (wc == null) return;
        boolean changed;
        synchronized (sYtStateLock) {
            sYtInjectedMap.remove(wc);
            boolean a = (sYtPlayingMap.remove(wc) != null);
            boolean b = (sYtBgHiddenMap.remove(wc) != null);
            changed = a || b;
        }
        if (changed) {
            updateYtBgWakeLock(false);
        }
    }

    /**
     * Hooked in WebContentsImpl.O1(int visibility):
     *   0 = HIDDEN, 1 = OCCLUDED, 2 = VISIBLE.
     * Returns true to keep Chromium's native WebContents VISIBLE when YouTube background playback is ON!
     */
    public static boolean onWebContentsVisibility(Object wc, int visibility) {
        if (wc == null) return false;
        String spec = getYoutubeSpec(wc);
        if (spec == null) {
            boolean removed;
            synchronized (sYtStateLock) {
                removed = (sYtBgHiddenMap.remove(wc) != null);
            }
            if (removed) updateYtBgWakeLock(false);
            return false;
        }
        boolean en = isYtBgPlayEnabled();
        if (en && visibility != 2) {
            synchronized (sYtStateLock) {
                sYtBgHiddenMap.put(wc, Boolean.TRUE);
            }
            evalYoutubeBgScript(wc, spec, true);
            updateYtBgWakeLock(false);
            android.util.Log.i("IcsMediaConfig", "Keeping YouTube WebContents visible for background playback (reqVis=" + visibility + ")");
            return true;
        }
        if (visibility == 2) {
            boolean removed;
            synchronized (sYtStateLock) {
                removed = (sYtBgHiddenMap.remove(wc) != null);
            }
            if (removed) updateYtBgWakeLock(false);
        }
        if (!en) {
            synchronized (sYtStateLock) {
                sYtBgHiddenMap.remove(wc);
            }
            evalYoutubeBgScript(wc, spec, false);
            updateYtBgWakeLock(false);
        }
        return false;
    }

    public static boolean isVp9Av1Enabled() {
        try {
            if (sAppContext == null) return false;
            return sAppContext.getSharedPreferences(PREFS_NAME, 0).getBoolean("ics_vp9_av1_enabled", false);
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static void setVp9Av1Enabled(Context ctx, boolean enabled) {
        try {
            Context c = ctx != null ? ctx.getApplicationContext() : sAppContext;
            if (c != null) {
                c.getSharedPreferences(PREFS_NAME, 0).edit().putBoolean("ics_vp9_av1_enabled", enabled).commit();
                java.io.File f = new java.io.File(c.getFilesDir(), "ics_vp9_av1_on");
                if (enabled) {
                    if (!f.exists()) f.createNewFile();
                } else {
                    if (f.exists()) f.delete();
                }
            }
        } catch (Throwable ignored) {}
    }

    public static void onVp9Av1ToggleChanged(Context ctx, boolean newVal) {
        setVp9Av1Enabled(ctx, newVal);
        boolean isJa = Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
        String msg = isJa
            ? (newVal ? "VP9 / AV1 を ON にしました（Chrome 再起動で反映）"
                      : "VP9 / AV1 を OFF にしました（H.264 優先・Chrome 再起動で反映）")
            : (newVal ? "VP9 / AV1 enabled (restart Chrome to apply)"
                      : "VP9 / AV1 disabled (H.264 priority; restart Chrome to apply)");
        try { Toast.makeText(ctx, msg, Toast.LENGTH_LONG).show(); } catch (Throwable ignored) {}
    }

    public static boolean isCpuVideo40Enabled() {
        try {
            if (sAppContext == null) return false;
            return sAppContext.getSharedPreferences(PREFS_NAME, 0).getBoolean("ics_cpu_video_40", false);
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static void setCpuVideo40Enabled(Context ctx, boolean enabled) {
        try {
            Context c = ctx != null ? ctx.getApplicationContext() : sAppContext;
            if (c != null) {
                c.getSharedPreferences(PREFS_NAME, 0).edit().putBoolean("ics_cpu_video_40", enabled).commit();
            }
        } catch (Throwable ignored) {}
    }

    public static void onCpuVideo40ToggleChanged(Context ctx, boolean newVal) {
        setCpuVideo40Enabled(ctx, newVal);
        boolean isJa = Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
        String msg = isJa
            ? (newVal ? "Android 4.0 向け CPU 動画処理モードを ON にしました（Chrome 再起動で反映）"
                      : "Android 4.0 向け CPU 動画処理モードを OFF にしました（Chrome 再起動で反映）")
            : (newVal ? "Android 4.0 CPU Video Mode enabled (restart Chrome to apply)"
                      : "Android 4.0 CPU Video Mode disabled (restart Chrome to apply)");
        try { Toast.makeText(ctx, msg, Toast.LENGTH_LONG).show(); } catch (Throwable ignored) {}
    }

    private static void showCpuVideo40ConfirmDialog(final Context ctx, final Object sw, final Method setCheckedMethod) {
        boolean isJa = Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
        try {
            new android.app.AlertDialog.Builder(ctx)
                .setTitle(isJa ? "動作負荷の注意" : "Performance Warning")
                .setMessage(isJa
                    ? "この設定をオンにすると、CPU で動画処理を行うため動作が重くなる可能性があります。有効にしますか？"
                    : "Enabling CPU video mode may make playback and browsing slower. Do you want to enable it?")
                .setPositiveButton(isJa ? "オンにする" : "Enable", new android.content.DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(android.content.DialogInterface d, int w) {
                        try { setCheckedMethod.invoke(sw, Boolean.TRUE); } catch (Throwable ignored) {}
                        onCpuVideo40ToggleChanged(ctx, true);
                    }
                })
                .setNegativeButton(isJa ? "キャンセル" : "Cancel", null)
                .show();
        } catch (Throwable ignored) {}
    }

    public static boolean isDiscoverEnabled() {
        boolean defVal = !isUltraLowRam();
        try {
            if (sAppContext == null) return defVal;
            return sAppContext.getSharedPreferences(PREFS_NAME, 0).getBoolean("ics_discover_enabled", defVal);
        } catch (Throwable ignored) {
            return defVal;
        }
    }

    public static void setDiscoverEnabled(Context ctx, boolean enabled) {
        try {
            Context c = ctx != null ? ctx.getApplicationContext() : sAppContext;
            if (c != null) {
                c.getSharedPreferences(PREFS_NAME, 0).edit().putBoolean("ics_discover_enabled", enabled).commit();
            }
        } catch (Throwable ignored) {}
    }

    public static void onDiscoverToggleChanged(Context ctx, boolean newVal) {
        setDiscoverEnabled(ctx, newVal);
        boolean isJa = Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
        String msg = isJa
            ? (newVal ? "Discover フィードを ON にしました（Chrome 再起動で反映）"
                      : "Discover フィードを OFF にしました（Chrome 再起動で反映）")
            : (newVal ? "Discover feed enabled (restart Chrome to apply)"
                      : "Discover feed disabled (restart Chrome to apply)");
        try { Toast.makeText(ctx, msg, Toast.LENGTH_LONG).show(); } catch (Throwable ignored) {}
    }

    public static void onToggleChanged(Context ctx, boolean newVal) {
        setHwVideoCodecEnabled(ctx, newVal);
        boolean isJa = Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
        String msg = isJa
            ? (newVal ? "HW 動画デコード/エンコードを ON にしました（Chrome 再起動で反映）"
                      : "HW 動画デコード/エンコードを OFF にしました（Chrome 再起動で反映）")
            : (newVal ? "HW Video Codec enabled (restart Chrome to apply)"
                      : "HW Video Codec disabled (restart Chrome to apply)");
        try { Toast.makeText(ctx, msg, Toast.LENGTH_LONG).show(); } catch (Throwable ignored) {}
    }

    public static void onRender720pToggleChanged(Context ctx, boolean newVal) {
        setRender720pPrefEnabled(ctx, newVal);
        boolean isJa = Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
        String msg = isJa
            ? (newVal ? "軽量 720p 描画モードを ON にしました（Chrome 再起動で反映）"
                      : "本来の解像度での描画に切り替えました（Chrome 再起動で反映）")
            : (newVal ? "Lightweight 720p rendering enabled (restart Chrome to apply)"
                      : "Native resolution rendering enabled (restart Chrome to apply)");
        try { Toast.makeText(ctx, msg, Toast.LENGTH_LONG).show(); } catch (Throwable ignored) {}
    }
}
""")

# =========================================================================
# 5b. IcsScaledSurfaceView (keeps full-screen View bounds while SurfaceHolder.setFixedSize renders at 720p!)
# =========================================================================
add("j$/media/IcsScaledSurfaceView.java", """
package j$.media;
import android.content.Context;
import android.view.SurfaceView;

public class IcsScaledSurfaceView extends SurfaceView {
    public IcsScaledSurfaceView(Context context) {
        super(context);
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        if (IcsMediaConfig.isRenderScaleActive()) {
            setMeasuredDimension(
                getDefaultSize(0, widthMeasureSpec),
                getDefaultSize(0, heightMeasureSpec)
            );
        } else {
            super.onMeasure(widthMeasureSpec, heightMeasureSpec);
        }
    }
}
""")

# =========================================================================
# 5c. IcsUserScripts (Tampermonkey-style UserScript / Mini-Extension Manager & Safe Engine)
# =========================================================================
add("j$/media/IcsUserScripts.java", r"""
package j$.media;

import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.graphics.Typeface;
import android.os.Environment;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.CheckBox;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONObject;

public final class IcsUserScripts {
    private static final String TAG = "IcsUserScripts";
    private static final String STORE_FILE = "ics_userscripts_v1.json";

    public static final class ScriptEntry {
        public String id;
        public String name;
        public String match;
        public String code;
        public boolean enabled;
        public boolean builtin;
    }

    private static final Object sLock = new Object();
    private static boolean sLoaded = false;
    private static volatile boolean sHasEnabled = false;
    private static final ArrayList<ScriptEntry> sScripts = new ArrayList<ScriptEntry>();

    private static boolean isJa() {
        return Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
    }

    private static void addBuiltinPresets(List<ScriptEntry> out) {
        boolean ja = isJa();
        {
            ScriptEntry e = new ScriptEntry();
            e.id = "builtin_dark";
            e.name = ja ? "強制ダークモード" : "Force Dark Mode";
            e.match = "*";
            e.enabled = false;
            e.builtin = true;
            e.code =
                "if(!document.getElementById('__ics_us_dark')){"
                + "var s=document.createElement('style');"
                + "s.id='__ics_us_dark';"
                + "s.textContent='html{background:#fff!important;filter:invert(92%) hue-rotate(180deg)!important;min-height:100%}img,video,picture,canvas,svg,iframe{filter:invert(100%) hue-rotate(180deg)!important}';"
                + "(document.head||document.documentElement).appendChild(s);"
                + "document.documentElement.setAttribute('data-ics-dark','1');"
                + "}";
            out.add(e);
        }
        {
            ScriptEntry e = new ScriptEntry();
            e.id = "builtin_copy";
            e.name = ja ? "コピー・選択・右クリック制限を解除" : "Unlock Copy & Text Selection";
            e.match = "*";
            e.enabled = false;
            e.builtin = true;
            e.code =
                "if(!document.getElementById('__ics_us_copy')){"
                + "var s=document.createElement('style');"
                + "s.id='__ics_us_copy';"
                + "s.textContent='*{-webkit-user-select:text!important;user-select:text!important;-webkit-touch-callout:default!important}';"
                + "(document.head||document.documentElement).appendChild(s);"
                + "var evs=['copy','cut','selectstart','contextmenu','dragstart'];"
                + "for(var i=0;i<evs.length;i++){document.addEventListener(evs[i],function(ev){ev.stopPropagation();},true);}"
                + "}";
            out.add(e);
        }
        {
            ScriptEntry e = new ScriptEntry();
            e.id = "builtin_speed";
            e.name = ja ? "動画再生速度ボタン (0.75x〜2x)" : "Video Speed Button (0.75x-2x)";
            e.match = "*";
            e.enabled = false;
            e.builtin = true;
            e.code =
                "if(!document.getElementById('__ics_us_spd')){"
                + "var rates=[1,1.25,1.5,2,0.75],idx=0;"
                + "var mk=function(){"
                + "if(document.getElementById('__ics_us_spd')||!document.getElementsByTagName('video').length)return;"
                + "var b=document.createElement('div');"
                + "b.id='__ics_us_spd';"
                + "b.textContent='1x';"
                + "b.style.cssText='position:fixed;right:10px;bottom:76px;z-index:2147483647;background:rgba(0,0,0,0.72);color:#fff;font:bold 13px sans-serif;padding:6px 10px;border-radius:16px;border:1px solid rgba(255,255,255,0.35)';"
                + "b.onclick=function(){idx=(idx+1)%rates.length;var r=rates[idx];b.textContent=r+'x';var vs=document.getElementsByTagName('video');for(var j=0;j<vs.length;j++){try{vs[j].playbackRate=r;}catch(x){}}};"
                + "document.body&&document.body.appendChild(b);"
                + "};"
                + "mk();setInterval(mk,2500);"
                + "}";
            out.add(e);
        }
        {
            ScriptEntry e = new ScriptEntry();
            e.id = "builtin_adhide";
            e.name = ja ? "簡易広告・ポップアップ非表示" : "Basic Ad & Overlay Hider";
            e.match = "*";
            e.enabled = false;
            e.builtin = true;
            e.code =
                "if(!document.getElementById('__ics_us_ad')){"
                + "var s=document.createElement('style');"
                + "s.id='__ics_us_ad';"
                + "s.textContent='ins.adsbygoogle,[id^=\"google_ads\"],[id^=\"div-gpt-ad\"],.ytp-ad-overlay-container,.ytp-ad-text-overlay,ytm-promoted-sparkles-web-renderer,ytm-companion-ad-renderer,ytm-ad-slot-renderer{display:none!important}';"
                + "(document.head||document.documentElement).appendChild(s);"
                + "if(/(^|\\.)youtube\\.com$/i.test(location.hostname)){setInterval(function(){var sk=document.querySelector('.ytp-ad-skip-button,.ytp-ad-skip-button-modern,.ytp-skip-ad-button');if(sk)try{sk.click();}catch(x){}},1000);}"
                + "}";
            out.add(e);
        }
    }

    private static File getStoreFile(Context ctx) {
        Context c = (ctx != null) ? ctx.getApplicationContext() : IcsMediaConfig.getAppContext();
        if (c == null) return null;
        return new File(c.getFilesDir(), STORE_FILE);
    }

    private static void recomputeHasEnabledLocked() {
        boolean any = false;
        for (int i = 0; i < sScripts.size(); i++) {
            if (sScripts.get(i).enabled) { any = true; break; }
        }
        sHasEnabled = any;
    }

    private static void ensureLoaded(Context ctx) {
        if (sLoaded) return;
        synchronized (sLock) {
            if (sLoaded) return;
            sScripts.clear();
            File f = getStoreFile(ctx);
            boolean loadedFromDisk = false;
            if (f != null && f.exists() && f.length() > 0) {
                try {
                    String raw = readTextFile(f, 2 * 1024 * 1024);
                    JSONArray arr = new JSONArray(raw);
                    for (int i = 0; i < arr.length(); i++) {
                        JSONObject o = arr.optJSONObject(i);
                        if (o == null) continue;
                        ScriptEntry e = new ScriptEntry();
                        e.id = o.optString("id", "us_" + i);
                        e.name = o.optString("name", "Script");
                        e.match = o.optString("match", "*");
                        e.code = o.optString("code", "");
                        e.enabled = o.optBoolean("enabled", false);
                        e.builtin = o.optBoolean("builtin", false);
                        if (e.code.length() > 0) sScripts.add(e);
                    }
                    loadedFromDisk = !sScripts.isEmpty();
                } catch (Throwable t) {
                    Log.w(TAG, "Failed to load userscripts", t);
                }
            }
            if (!loadedFromDisk) {
                addBuiltinPresets(sScripts);
            }
            recomputeHasEnabledLocked();
            sLoaded = true;
        }
    }

    private static void saveLocked(Context ctx) {
        recomputeHasEnabledLocked();
        File f = getStoreFile(ctx);
        if (f == null) return;
        try {
            JSONArray arr = new JSONArray();
            for (int i = 0; i < sScripts.size(); i++) {
                ScriptEntry e = sScripts.get(i);
                JSONObject o = new JSONObject();
                o.put("id", e.id);
                o.put("name", e.name);
                o.put("match", e.match);
                o.put("code", e.code);
                o.put("enabled", e.enabled);
                o.put("builtin", e.builtin);
                arr.put(o);
            }
            byte[] data = arr.toString().getBytes("UTF-8");
            FileOutputStream fos = new FileOutputStream(f);
            try { fos.write(data); fos.flush(); } finally { fos.close(); }
        } catch (Throwable t) {
            Log.w(TAG, "Failed to save userscripts", t);
        }
    }

    public static String getSummaryText(Context ctx, boolean ja) {
        ensureLoaded(ctx);
        int total, on = 0;
        synchronized (sLock) {
            total = sScripts.size();
            for (int i = 0; i < total; i++) {
                if (sScripts.get(i).enabled) on++;
            }
        }
        return ja
            ? ("有効: " + on + "件 / 合計 " + total + "件（タップしてスクリプト管理・.user.js 追加）")
            : ("Active: " + on + " / " + total + " scripts (tap to manage or import .user.js)");
    }

    private static boolean matchSinglePattern(String pat, String url) {
        if (pat == null) return false;
        String p = pat.trim();
        if (p.length() == 0) return false;
        if ("*".equals(p) || "<all_urls>".equals(p) || "*://*/*".equals(p)) return true;
        String lUrl = url.toLowerCase(Locale.US);
        String lPat = p.toLowerCase(Locale.US);
        if (lPat.indexOf('*') < 0 && lPat.indexOf("://") < 0) {
            return lUrl.indexOf(lPat) >= 0;
        }
        StringBuilder rx = new StringBuilder();
        rx.append('^');
        for (int i = 0; i < lPat.length(); i++) {
            char c = lPat.charAt(i);
            if (c == '*') {
                rx.append(".*");
            } else if ("\\.[]{}()+-?^$|".indexOf(c) >= 0) {
                rx.append('\\').append(c);
            } else {
                rx.append(c);
            }
        }
        rx.append('$');
        try {
            return Pattern.compile(rx.toString()).matcher(lUrl).matches();
        } catch (Throwable ignored) {
            return lUrl.indexOf(lPat.replace("*", "")) >= 0;
        }
    }

    private static boolean matchesUrl(String matchSpec, String url) {
        if (url == null) return false;
        if (!url.startsWith("http://") && !url.startsWith("https://")) return false;
        if (matchSpec == null || matchSpec.trim().length() == 0) return true;
        String[] parts = matchSpec.split("[,\\r\\n]+");
        for (int i = 0; i < parts.length; i++) {
            if (matchSinglePattern(parts[i], url)) return true;
        }
        return false;
    }

    private static String encodeJsForUrl(String js) {
        try {
            byte[] bytes = js.getBytes("UTF-8");
            StringBuilder sb = new StringBuilder(bytes.length + 64);
            final char[] hex = "0123456789ABCDEF".toCharArray();
            for (int i = 0; i < bytes.length; i++) {
                int b = bytes[i] & 0xFF;
                if (b == '%' || b == '#' || b == '?' || b == '\r' || b == '\n' || b == '\t' || b < 0x20 || b > 0x7E) {
                    if (b == '\r') {
                        sb.append(' ');
                    } else {
                        sb.append('%').append(hex[(b >> 4) & 0xF]).append(hex[b & 0xF]);
                    }
                } else {
                    sb.append((char) b);
                }
            }
            return sb.toString();
        } catch (Throwable ignored) {
            return js.replace("%", "%25").replace("#", "%23").replace("?", "%3F").replace("\r", " ").replace("\n", "%0A");
        }
    }

    public static void onDocumentLoaded(Object wc) {
        if (wc == null) return;
        ensureLoaded(IcsMediaConfig.getAppContext());
        if (!sHasEnabled) return;
        String url = IcsMediaConfig.getWebContentsUrlSpec(wc);
        if (url == null || (!url.startsWith("http://") && !url.startsWith("https://"))) return;

        ArrayList<ScriptEntry> matched = null;
        synchronized (sLock) {
            for (int i = 0; i < sScripts.size(); i++) {
                ScriptEntry e = sScripts.get(i);
                if (e.enabled && e.code != null && e.code.length() > 0 && matchesUrl(e.match, url)) {
                    if (matched == null) matched = new ArrayList<ScriptEntry>();
                    matched.add(e);
                }
            }
        }
        if (matched == null || matched.isEmpty()) return;

        StringBuilder js = new StringBuilder();
        js.append("void((function(){if(!window.__icsUsRun)window.__icsUsRun={};");
        for (int i = 0; i < matched.size(); i++) {
            ScriptEntry e = matched.get(i);
            String safeId = e.id.replace("'", "").replace("\"", "").replace("\\\\", "");
            js.append("if(!window.__icsUsRun['").append(safeId).append("']){window.__icsUsRun['").append(safeId).append("']=1;try{");
            js.append(e.code);
            js.append("\n}catch(e){console.warn('IcsUserScript:',e);}}");
        }
        js.append("})())");

        String jsUrl = "javascript:" + encodeJsForUrl(js.toString());
        Log.i(TAG, "Injecting " + matched.size() + " UserScript(s) into " + url);
        IcsMediaConfig.evalJavaScriptUrl(wc, jsUrl);
    }

    private static String readTextFile(File f, int maxBytes) throws Exception {
        FileInputStream fis = new FileInputStream(f);
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        try {
            byte[] buf = new byte[8192];
            int total = 0, n;
            while ((n = fis.read(buf)) > 0) {
                total += n;
                if (total > maxBytes) break;
                bos.write(buf, 0, n);
            }
        } finally {
            fis.close();
        }
        String s = new String(bos.toByteArray(), "UTF-8");
        if (s.length() > 0 && s.charAt(0) == '\uFEFF') s = s.substring(1);
        return s;
    }

    private static ScriptEntry parseUserJsText(String filename, String content) {
        ScriptEntry e = new ScriptEntry();
        e.id = "custom_" + System.currentTimeMillis();
        e.name = filename;
        e.enabled = true;
        e.builtin = false;
        e.code = content;
        StringBuilder matches = new StringBuilder();
        String[] lines = content.split("\\r?\\n");
        boolean inMeta = false;
        for (int i = 0; i < lines.length && i < 80; i++) {
            String l = lines[i].trim();
            if (l.indexOf("==UserScript==") >= 0) { inMeta = true; continue; }
            if (l.indexOf("==/UserScript==") >= 0) break;
            if (!inMeta) continue;
            if (l.startsWith("//")) {
                String rest = l.substring(2).trim();
                String[] kv = rest.split("\\s+", 2);
                if (kv.length == 2) {
                    String k = kv[0].trim();
                    String v = kv[1].trim();
                    if ("@name".equals(k) && v.length() > 0) {
                        e.name = v;
                    } else if (("@match".equals(k) || "@include".equals(k)) && v.length() > 0) {
                        if (matches.length() > 0) matches.append(',');
                        matches.append(v);
                    }
                }
            }
        }
        e.match = (matches.length() > 0) ? matches.toString() : "*";
        return e;
    }

    private static List<File> findUserJsFiles(Context ctx) {
        ArrayList<File> out = new ArrayList<File>();
        HashSet<String> seen = new HashSet<String>();
        ArrayList<File> dirs = new ArrayList<File>();
        try { dirs.add(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)); } catch (Throwable ignored) {}
        try {
            File ext = Environment.getExternalStorageDirectory();
            if (ext != null) {
                dirs.add(new File(ext, "Download"));
                dirs.add(new File(ext, "Downloads"));
                dirs.add(ext);
            }
        } catch (Throwable ignored) {}
        dirs.add(new File("/sdcard/Download"));
        dirs.add(new File("/sdcard"));
        try {
            File appExt = ctx.getExternalFilesDir(null);
            if (appExt != null) dirs.add(appExt);
        } catch (Throwable ignored) {}

        for (int i = 0; i < dirs.size(); i++) {
            File d = dirs.get(i);
            if (d == null || !d.isDirectory()) continue;
            File[] files = d.listFiles();
            if (files == null) continue;
            for (int j = 0; j < files.length; j++) {
                File f = files[j];
                if (f == null || !f.isFile()) continue;
                String n = f.getName().toLowerCase(Locale.US);
                if (n.endsWith(".user.js") || n.endsWith(".js")) {
                    String key;
                    try { key = f.getCanonicalPath(); } catch (Throwable ignored) { key = f.getAbsolutePath(); }
                    if (seen.add(key)) out.add(f);
                }
            }
        }
        return out;
    }

    public static void showManagerDialog(final Context ctx, final Runnable onChanged) {
        if (ctx == null) return;
        ensureLoaded(ctx);
        requestStoragePermIfNeeded(ctx);
        final boolean ja = isJa();
        float d = ctx.getResources().getDisplayMetrics().density;
        int pad = (int) (14f * d);

        ScrollView scroll = new ScrollView(ctx);
        LinearLayout listLayout = new LinearLayout(ctx);
        listLayout.setOrientation(LinearLayout.VERTICAL);
        listLayout.setPadding(pad, (int) (6f * d), pad, (int) (6f * d));

        final ArrayList<ScriptEntry> snapshot;
        synchronized (sLock) {
            snapshot = new ArrayList<ScriptEntry>(sScripts);
        }

        final AlertDialog[] dlgRef = new AlertDialog[1];

        for (int i = 0; i < snapshot.size(); i++) {
            final ScriptEntry entry = snapshot.get(i);
            LinearLayout row = new LinearLayout(ctx);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(0, (int) (6f * d), 0, (int) (6f * d));

            CheckBox cb = new CheckBox(ctx);
            cb.setChecked(entry.enabled);
            cb.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
                @Override
                public void onCheckedChanged(CompoundButton buttonView, boolean isChecked) {
                    synchronized (sLock) {
                        entry.enabled = isChecked;
                        saveLocked(ctx);
                    }
                    if (onChanged != null) onChanged.run();
                }
            });
            row.addView(cb);

            LinearLayout textCol = new LinearLayout(ctx);
            textCol.setOrientation(LinearLayout.VERTICAL);
            textCol.setPadding((int) (6f * d), 0, 0, 0);
            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            textCol.setLayoutParams(tlp);

            TextView tvTitle = new TextView(ctx);
            tvTitle.setText(entry.name);
            tvTitle.setTextSize(15f);
            textCol.addView(tvTitle);

            TextView tvSub = new TextView(ctx);
            tvSub.setText((entry.builtin ? (ja ? "[内蔵] " : "[Built-in] ") : (ja ? "[カスタム] " : "[Custom] ")) + "URL: " + entry.match);
            tvSub.setTextSize(12f);
            tvSub.setTextColor(0xFF777777);
            textCol.addView(tvSub);

            textCol.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    if (dlgRef[0] != null) dlgRef[0].dismiss();
                    showEditDialog(ctx, entry, onChanged);
                }
            });
            row.addView(textCol);
            listLayout.addView(row);
        }

        scroll.addView(listLayout);

        AlertDialog.Builder b = new AlertDialog.Builder(ctx);
        b.setTitle(ja ? "UserScript（簡易拡張機能）" : "UserScripts (Mini Extensions)");
        b.setView(scroll);
        b.setPositiveButton(ja ? "＋ 新規追加" : "+ Add", new DialogInterface.OnClickListener() {
            @Override
            public void onClick(DialogInterface dialog, int which) {
                showEditDialog(ctx, null, onChanged);
            }
        });
        b.setNeutralButton(ja ? ".user.js 読込" : "Import", new DialogInterface.OnClickListener() {
            @Override
            public void onClick(DialogInterface dialog, int which) {
                showImportFileDialog(ctx, onChanged);
            }
        });
        b.setNegativeButton(ja ? "閉じる" : "Close", null);
        dlgRef[0] = b.show();
    }

    private static void showEditDialog(final Context ctx, final ScriptEntry existing, final Runnable onChanged) {
        final boolean ja = isJa();
        float d = ctx.getResources().getDisplayMetrics().density;
        int pad = (int) (14f * d);

        ScrollView sv = new ScrollView(ctx);
        LinearLayout ll = new LinearLayout(ctx);
        ll.setOrientation(LinearLayout.VERTICAL);
        ll.setPadding(pad, pad, pad, pad);

        TextView l1 = new TextView(ctx);
        l1.setText(ja ? "スクリプト名" : "Script Name");
        ll.addView(l1);
        final EditText etName = new EditText(ctx);
        etName.setSingleLine(true);
        etName.setHint(ja ? "例: 広告非表示" : "e.g. Custom Tweaks");
        if (existing != null) etName.setText(existing.name);
        ll.addView(etName);

        TextView l2 = new TextView(ctx);
        l2.setText(ja ? "対象 URL パターン（* で全サイト、カンマ区切り可）" : "Match URL Pattern (* for all sites, comma-separated)");
        ll.addView(l2);
        final EditText etMatch = new EditText(ctx);
        etMatch.setSingleLine(true);
        etMatch.setHint("*  or  *youtube.com*,*example.com*");
        etMatch.setText(existing != null ? existing.match : "*");
        ll.addView(etMatch);

        TextView l3 = new TextView(ctx);
        l3.setText(ja ? "JavaScript コード" : "JavaScript Code");
        ll.addView(l3);
        final EditText etCode = new EditText(ctx);
        etCode.setTypeface(Typeface.MONOSPACE);
        etCode.setTextSize(12.5f);
        etCode.setMinLines(6);
        etCode.setGravity(Gravity.TOP | Gravity.LEFT);
        etCode.setHint("document.body.style.background='#111';");
        if (existing != null) etCode.setText(existing.code);
        ll.addView(etCode);

        sv.addView(ll);

        AlertDialog.Builder b = new AlertDialog.Builder(ctx);
        b.setTitle(existing == null ? (ja ? "新規 UserScript 追加" : "Add UserScript") : (ja ? "UserScript 編集" : "Edit UserScript"));
        b.setView(sv);
        b.setPositiveButton(ja ? "保存" : "Save", new DialogInterface.OnClickListener() {
            @Override
            public void onClick(DialogInterface dialog, int which) {
                String nm = etName.getText().toString().trim();
                String mt = etMatch.getText().toString().trim();
                String cd = etCode.getText().toString().trim();
                if (cd.length() == 0) {
                    Toast.makeText(ctx, ja ? "JavaScript コードを入力してください" : "Please enter JavaScript code", Toast.LENGTH_SHORT).show();
                    return;
                }
                if (nm.length() == 0) nm = ja ? "カスタムスクリプト" : "Custom Script";
                if (mt.length() == 0) mt = "*";
                synchronized (sLock) {
                    if (existing != null) {
                        existing.name = nm;
                        existing.match = mt;
                        existing.code = cd;
                    } else {
                        ScriptEntry ne = new ScriptEntry();
                        ne.id = "custom_" + System.currentTimeMillis();
                        ne.name = nm;
                        ne.match = mt;
                        ne.code = cd;
                        ne.enabled = true;
                        ne.builtin = false;
                        sScripts.add(ne);
                    }
                    saveLocked(ctx);
                }
                if (onChanged != null) onChanged.run();
                Toast.makeText(ctx, ja ? "保存しました（次のページ読込から反映）" : "Saved (applies on next page load)", Toast.LENGTH_SHORT).show();
                showManagerDialog(ctx, onChanged);
            }
        });
        if (existing != null && !existing.builtin) {
            b.setNeutralButton(ja ? "削除" : "Delete", new DialogInterface.OnClickListener() {
                @Override
                public void onClick(DialogInterface dialog, int which) {
                    synchronized (sLock) {
                        sScripts.remove(existing);
                        saveLocked(ctx);
                    }
                    if (onChanged != null) onChanged.run();
                    Toast.makeText(ctx, ja ? "削除しました" : "Deleted", Toast.LENGTH_SHORT).show();
                    showManagerDialog(ctx, onChanged);
                }
            });
        }
        b.setNegativeButton(ja ? "キャンセル" : "Cancel", new DialogInterface.OnClickListener() {
            @Override
            public void onClick(DialogInterface dialog, int which) {
                showManagerDialog(ctx, onChanged);
            }
        });
        b.show();
    }

    private static void requestStoragePermIfNeeded(Context ctx) {
        if (ctx == null || android.os.Build.VERSION.SDK_INT < 23) return;
        try {
            java.lang.reflect.Method mCheck = Context.class.getMethod("checkSelfPermission", String.class);
            int r1 = ((Integer) mCheck.invoke(ctx, "android.permission.READ_EXTERNAL_STORAGE")).intValue();
            int r2 = ((Integer) mCheck.invoke(ctx, "android.permission.WRITE_EXTERNAL_STORAGE")).intValue();
            if (r1 != 0 || r2 != 0) {
                Context act = ctx;
                while (act instanceof android.content.ContextWrapper && !(act instanceof android.app.Activity)) {
                    act = ((android.content.ContextWrapper) act).getBaseContext();
                }
                if (act instanceof android.app.Activity) {
                    java.lang.reflect.Method mReq = android.app.Activity.class.getMethod("requestPermissions", String[].class, int.class);
                    mReq.invoke(act, new String[] { "android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE" }, Integer.valueOf(0x4943));
                }
            }
        } catch (Throwable ignored) {}
    }

    private static void showImportFileDialog(final Context ctx, final Runnable onChanged) {
        requestStoragePermIfNeeded(ctx);
        final boolean ja = isJa();
        final List<File> found = findUserJsFiles(ctx);
        String[] items = new String[found.size() + 1];
        for (int i = 0; i < found.size(); i++) {
            items[i] = found.get(i).getName() + " (" + found.get(i).getParent() + ")";
        }
        items[found.size()] = ja ? "ファイルパスを直接入力..." : "Enter file path manually...";

        new AlertDialog.Builder(ctx)
            .setTitle(ja ? ".user.js ファイルを選択" : "Select .user.js File")
            .setItems(items, new DialogInterface.OnClickListener() {
                @Override
                public void onClick(DialogInterface dialog, int which) {
                    if (which < found.size()) {
                        importUserJsFile(ctx, found.get(which), onChanged);
                    } else {
                        final EditText et = new EditText(ctx);
                        et.setSingleLine(true);
                        et.setText("/sdcard/Download/");
                        new AlertDialog.Builder(ctx)
                            .setTitle(ja ? ".user.js のパスを入力" : "Enter .user.js Path")
                            .setView(et)
                            .setPositiveButton(ja ? "読み込む" : "Import", new DialogInterface.OnClickListener() {
                                @Override
                                public void onClick(DialogInterface d2, int w2) {
                                    importUserJsFile(ctx, new File(et.getText().toString().trim()), onChanged);
                                }
                            })
                            .setNegativeButton(ja ? "キャンセル" : "Cancel", null)
                            .show();
                    }
                }
            })
            .setNegativeButton(ja ? "戻る" : "Back", new DialogInterface.OnClickListener() {
                @Override
                public void onClick(DialogInterface dialog, int which) {
                    showManagerDialog(ctx, onChanged);
                }
            })
            .show();
    }

    private static void importUserJsFile(Context ctx, File f, Runnable onChanged) {
        boolean ja = isJa();
        if (f == null || !f.isFile()) {
            Toast.makeText(ctx, ja ? "ファイルが見つかりません: " + (f != null ? f.getPath() : "") : "File not found", Toast.LENGTH_LONG).show();
            return;
        }
        try {
            String raw = readTextFile(f, 512 * 1024);
            ScriptEntry ne = parseUserJsText(f.getName(), raw);
            synchronized (sLock) {
                sScripts.add(ne);
                saveLocked(ctx);
            }
            if (onChanged != null) onChanged.run();
            Toast.makeText(ctx, (ja ? "追加しました: " : "Imported: ") + ne.name, Toast.LENGTH_LONG).show();
            showManagerDialog(ctx, onChanged);
        } catch (Throwable t) {
            Toast.makeText(ctx, (ja ? "読み込み失敗: " : "Import failed: ") + t.getMessage(), Toast.LENGTH_LONG).show();
        }
    }
}
""")

# =========================================================================
# 5d. IcsBookmarkIO (Live Netscape bookmarks.html Import & Export directly via Chrome BookmarkModel!)
# =========================================================================
add("j$/media/IcsBookmarkIO.java", r"""
package j$.media;

import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.os.Environment;
import android.util.Log;
import android.widget.EditText;
import android.widget.Toast;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class IcsBookmarkIO {
    private static final String TAG = "IcsBookmarkIO";

    private static final class ParsedNode {
        final boolean isFolder;
        final String title;
        final String url;
        final ArrayList<ParsedNode> children;
        ParsedNode(String folderTitle) {
            isFolder = true; title = folderTitle; url = null; children = new ArrayList<ParsedNode>();
        }
        ParsedNode(String bmTitle, String bmUrl) {
            isFolder = false; title = bmTitle; url = bmUrl; children = null;
        }
    }

    private static boolean isJa() {
        return Locale.getDefault() != null && "ja".equals(Locale.getDefault().getLanguage());
    }

    private static boolean isWrapperFolderName(String name) {
        if (name == null) return true;
        String n = name.trim().toLowerCase(Locale.US);
        return n.length() == 0
            || n.equals("bookmarks") || n.equals("bookmarks bar") || n.equals("bookmarks toolbar")
            || n.equals("bookmarks menu") || n.equals("other bookmarks") || n.equals("mobile bookmarks")
            || n.equals("favorites") || n.equals("favorites bar")
            || n.equals("ブックマーク") || n.equals("ブックマーク バー") || n.equals("ブックマークバー")
            || n.equals("その他のブックマーク") || n.equals("モバイルのブックマーク") || n.equals("お気に入り");
    }

    private static String unescapeHtml(String s) {
        if (s == null || s.indexOf('&') < 0) return s == null ? "" : s;
        StringBuilder out = new StringBuilder(s.length());
        int len = s.length();
        for (int i = 0; i < len; i++) {
            char c = s.charAt(i);
            if (c == '&') {
                int semi = s.indexOf(';', i + 1);
                if (semi > i && semi - i <= 10) {
                    String ent = s.substring(i + 1, semi);
                    if ("amp".equals(ent)) { out.append('&'); i = semi; continue; }
                    if ("lt".equals(ent)) { out.append('<'); i = semi; continue; }
                    if ("gt".equals(ent)) { out.append('>'); i = semi; continue; }
                    if ("quot".equals(ent)) { out.append('"'); i = semi; continue; }
                    if ("apos".equals(ent) || "#39".equals(ent)) { out.append('\''); i = semi; continue; }
                    if ("nbsp".equals(ent)) { out.append(' '); i = semi; continue; }
                    if (ent.startsWith("#x") || ent.startsWith("#X")) {
                        try { out.append((char) Integer.parseInt(ent.substring(2), 16)); i = semi; continue; } catch (Throwable ignored) {}
                    } else if (ent.startsWith("#")) {
                        try { out.append((char) Integer.parseInt(ent.substring(1), 10)); i = semi; continue; } catch (Throwable ignored) {}
                    }
                }
            }
            out.append(c);
        }
        return out.toString();
    }

    private static String escapeHtml(String s) {
        if (s == null) return "";
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;");
    }

    private static ParsedNode parseNetscapeHtml(String html) {
        ParsedNode root = new ParsedNode("");
        ArrayList<ParsedNode> stack = new ArrayList<ParsedNode>();
        stack.add(root);
        String pendingFolder = null;

        // Matches <DL...>, </DL>, <H3...>title</H3>, or <A ... HREF="...">title</A>
        Pattern tok = Pattern.compile(
            "(?is)<(/?dl)\\b[^>]*>|<h3\\b[^>]*>(.*?)</h3\\s*>|<a\\b([^>]*)>(.*?)</a\\s*>"
        );
        Pattern hrefPat = Pattern.compile("(?is)\\bhref\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)'|([^\\s>]+))");
        Matcher m = tok.matcher(html);
        while (m.find()) {
            String dlTag = m.group(1);
            String h3Text = m.group(2);
            String aAttrs = m.group(3);
            String aText = m.group(4);
            if (dlTag != null) {
                if (dlTag.charAt(0) == '/') {
                    if (stack.size() > 1) stack.remove(stack.size() - 1);
                    pendingFolder = null;
                } else {
                    if (pendingFolder != null) {
                        if (stack.size() <= 2 && isWrapperFolderName(pendingFolder)) {
                            // Flatten top-level standard Chrome/Firefox wrapper folders into target root
                            stack.add(stack.get(stack.size() - 1));
                        } else {
                            ParsedNode folder = new ParsedNode(pendingFolder);
                            stack.get(stack.size() - 1).children.add(folder);
                            stack.add(folder);
                        }
                        pendingFolder = null;
                    } else {
                        stack.add(stack.get(stack.size() - 1));
                    }
                }
            } else if (h3Text != null) {
                pendingFolder = unescapeHtml(h3Text.replaceAll("<[^>]+>", "")).trim();
            } else if (aAttrs != null) {
                pendingFolder = null;
                Matcher hm = hrefPat.matcher(aAttrs);
                if (hm.find()) {
                    String rawUrl = hm.group(1);
                    if (rawUrl == null) rawUrl = hm.group(2);
                    if (rawUrl == null) rawUrl = hm.group(3);
                    String url = unescapeHtml(rawUrl).trim();
                    String lUrl = url.toLowerCase(Locale.US);
                    if (lUrl.startsWith("http://") || lUrl.startsWith("https://") || lUrl.startsWith("ftp://") || lUrl.startsWith("javascript:")) {
                        String title = unescapeHtml(aText != null ? aText.replaceAll("<[^>]+>", "") : "").replaceAll("\\s+", " ").trim();
                        if (title.length() == 0) title = url;
                        stack.get(stack.size() - 1).children.add(new ParsedNode(title, url));
                    }
                }
            }
        }
        return root;
    }

    private static List<File> findHtmlFiles(Context ctx) {
        ArrayList<File> out = new ArrayList<File>();
        HashSet<String> seen = new HashSet<String>();
        ArrayList<File> dirs = new ArrayList<File>();
        try { dirs.add(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)); } catch (Throwable ignored) {}
        try {
            File ext = Environment.getExternalStorageDirectory();
            if (ext != null) {
                dirs.add(new File(ext, "Download"));
                dirs.add(new File(ext, "Downloads"));
                dirs.add(new File(ext, "Documents"));
                dirs.add(ext);
            }
        } catch (Throwable ignored) {}
        dirs.add(new File("/sdcard/Download"));
        dirs.add(new File("/sdcard"));
        try {
            File appExt = ctx.getExternalFilesDir(null);
            if (appExt != null) dirs.add(appExt);
        } catch (Throwable ignored) {}
        try {
            File filesDir = ctx.getFilesDir();
            if (filesDir != null) dirs.add(filesDir);
        } catch (Throwable ignored) {}

        for (int i = 0; i < dirs.size(); i++) {
            File d = dirs.get(i);
            if (d == null || !d.isDirectory()) continue;
            File[] files = d.listFiles();
            if (files == null) continue;
            for (int j = 0; j < files.length; j++) {
                File f = files[j];
                if (f == null || !f.isFile()) continue;
                String n = f.getName().toLowerCase(Locale.US);
                if (n.endsWith(".html") || n.endsWith(".htm")) {
                    String key;
                    try { key = f.getCanonicalPath(); } catch (Throwable ignored) { key = f.getAbsolutePath(); }
                    if (seen.add(key)) out.add(f);
                }
            }
        }
        Collections.sort(out, new Comparator<File>() {
            @Override
            public int compare(File a, File b) {
                boolean ab = a.getName().toLowerCase(Locale.US).indexOf("bookmark") >= 0;
                boolean bb = b.getName().toLowerCase(Locale.US).indexOf("bookmark") >= 0;
                if (ab != bb) return ab ? -1 : 1;
                long diff = b.lastModified() - a.lastModified();
                return diff < 0 ? -1 : (diff > 0 ? 1 : 0);
            }
        });
        return out;
    }

    private static void requestStoragePermIfNeeded(Context ctx) {
        if (ctx == null || android.os.Build.VERSION.SDK_INT < 23) return;
        try {
            Method mCheck = Context.class.getMethod("checkSelfPermission", String.class);
            int r1 = ((Integer) mCheck.invoke(ctx, "android.permission.READ_EXTERNAL_STORAGE")).intValue();
            int r2 = ((Integer) mCheck.invoke(ctx, "android.permission.WRITE_EXTERNAL_STORAGE")).intValue();
            if (r1 != 0 || r2 != 0) {
                Context act = ctx;
                while (act instanceof android.content.ContextWrapper && !(act instanceof android.app.Activity)) {
                    act = ((android.content.ContextWrapper) act).getBaseContext();
                }
                if (act instanceof android.app.Activity) {
                    Method mReq = android.app.Activity.class.getMethod("requestPermissions", String[].class, int.class);
                    mReq.invoke(act, new String[] { "android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE" }, Integer.valueOf(0x4944));
                }
            }
        } catch (Throwable ignored) {}
    }

    public static void showDialog(final Context ctx, final ClassLoader cl) {
        if (ctx == null || cl == null) return;
        requestStoragePermIfNeeded(ctx);
        final boolean ja = isJa();
        String[] opts = new String[] {
            ja ? "HTML からインポート (bookmarks.html)" : "Import from HTML (bookmarks.html)",
            ja ? "HTML へエクスポート (バックアップ保存)" : "Export to HTML (Backup)"
        };
        new AlertDialog.Builder(ctx)
            .setTitle(ja ? "ブックマーク HTML インポート / エクスポート" : "Bookmark HTML Import / Export")
            .setItems(opts, new DialogInterface.OnClickListener() {
                @Override
                public void onClick(DialogInterface dialog, int which) {
                    if (which == 0) {
                        showImportPicker(ctx, cl);
                    } else {
                        exportBookmarksLive(ctx, cl);
                    }
                }
            })
            .setNegativeButton(ja ? "閉じる" : "Close", null)
            .show();
    }

    private static void showImportPicker(final Context ctx, final ClassLoader cl) {
        final boolean ja = isJa();
        final List<File> found = findHtmlFiles(ctx);
        String[] items = new String[found.size() + 1];
        for (int i = 0; i < found.size(); i++) {
            items[i] = found.get(i).getName() + " (" + found.get(i).getParent() + ")";
        }
        items[found.size()] = ja ? "ファイルパスを直接入力..." : "Enter file path manually...";

        new AlertDialog.Builder(ctx)
            .setTitle(ja ? "読み込む bookmarks.html を選択" : "Select bookmarks.html to Import")
            .setItems(items, new DialogInterface.OnClickListener() {
                @Override
                public void onClick(DialogInterface dialog, int which) {
                    if (which < found.size()) {
                        importBookmarksLive(ctx, cl, found.get(which));
                    } else {
                        final EditText et = new EditText(ctx);
                        et.setSingleLine(true);
                        et.setText("/sdcard/Download/bookmarks.html");
                        new AlertDialog.Builder(ctx)
                            .setTitle(ja ? "bookmarks.html のパスを入力" : "Enter bookmarks.html Path")
                            .setView(et)
                            .setPositiveButton(ja ? "インポート" : "Import", new DialogInterface.OnClickListener() {
                                @Override
                                public void onClick(DialogInterface d2, int w2) {
                                    importBookmarksLive(ctx, cl, new File(et.getText().toString().trim()));
                                }
                            })
                            .setNegativeButton(ja ? "キャンセル" : "Cancel", null)
                            .show();
                    }
                }
            })
            .setNegativeButton(ja ? "キャンセル" : "Cancel", null)
            .show();
    }

    private static String readUtf8(File f) throws Exception {
        FileInputStream fis = new FileInputStream(f);
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        try {
            byte[] buf = new byte[16384];
            int total = 0, n;
            while ((n = fis.read(buf)) > 0) {
                total += n;
                if (total > 8 * 1024 * 1024) break;
                bos.write(buf, 0, n);
            }
        } finally {
            fis.close();
        }
        String s = new String(bos.toByteArray(), "UTF-8");
        if (s.length() > 0 && s.charAt(0) == '\uFEFF') s = s.substring(1);
        return s;
    }

    public static void importBookmarksLive(final Context ctx, final ClassLoader cl, final File htmlFile) {
        final boolean ja = isJa();
        if (htmlFile == null || !htmlFile.isFile()) {
            Toast.makeText(ctx, (ja ? "ファイルが見つかりません: " : "File not found: ") + (htmlFile != null ? htmlFile.getPath() : ""), Toast.LENGTH_LONG).show();
            return;
        }
        final ParsedNode parsed;
        try {
            String raw = readUtf8(htmlFile);
            parsed = parseNetscapeHtml(raw);
            if (parsed.children.isEmpty()) {
                Toast.makeText(ctx, ja ? "HTML 内に有効なブックマークが見つかりませんでした" : "No valid bookmarks found in HTML file", Toast.LENGTH_LONG).show();
                return;
            }
        } catch (Throwable t) {
            Log.w(TAG, "HTML parse failed", t);
            Toast.makeText(ctx, (ja ? "HTML 読み込みエラー: " : "HTML read error: ") + t.getMessage(), Toast.LENGTH_LONG).show();
            return;
        }

        try {
            Class<?> pmCls = cl.loadClass("org.chromium.chrome.browser.profiles.ProfileManager");
            Class<?> profCls = cl.loadClass("org.chromium.chrome.browser.profiles.Profile");
            Class<?> bmCls = cl.loadClass("org.chromium.chrome.browser.bookmarks.BookmarkModel");
            Class<?> bbCls = cl.loadClass("org.chromium.chrome.browser.bookmarks.BookmarkBridge");
            final Class<?> bmIdCls = cl.loadClass("org.chromium.components.bookmarks.BookmarkId");
            final Class<?> bmItemCls = cl.loadClass("org.chromium.components.bookmarks.BookmarkItem");
            final Class<?> gurlCls = cl.loadClass("org.chromium.url.GURL");
            final Class<?> jnCls = cl.loadClass("J.N");

            Object profile = pmCls.getMethod("b").invoke(null);
            if (profile == null) {
                Toast.makeText(ctx, ja ? "Chrome メイン画面を開いてから実行してください" : "Please open a Chrome tab first", Toast.LENGTH_LONG).show();
                return;
            }
            final Object model = bmCls.getMethod("q", profCls).invoke(null, profile);
            if (model == null) return;

            final Method mFinishLoad = bbCls.getMethod("d", Runnable.class);
            final Method mGetDefault = bbCls.getMethod("g");
            final Method mGetMobile = bbCls.getMethod("i");
            final Method mGetOther = bbCls.getMethod("h");
            final Method mGetChildren = bbCls.getMethod("f", bmIdCls);
            final Method mGetItem = bbCls.getMethod("e", bmIdCls);
            final Field fNativePtr = bbCls.getField("c");
            final Field fItemTitle = bmItemCls.getField("a");
            final Field fItemUrl = bmItemCls.getField("b");
            final Field fItemIsFolder = bmItemCls.getField("d");
            final Constructor<?> gurlCtor = gurlCls.getConstructor(String.class);
            final Field fGurlValid = gurlCls.getField("b");
            final Method mGurlSpec = gurlCls.getMethod("j");
            final Method mAddFolder = jnCls.getMethod("OIJOO", int.class, int.class, long.class, Object.class, Object.class);
            final Method mAddBookmark = jnCls.getMethod("OIJOOO", int.class, int.class, long.class, Object.class, Object.class, Object.class);

            mFinishLoad.invoke(model, new Runnable() {
                @Override
                public void run() {
                    try {
                        long nativePtr = fNativePtr.getLong(model);
                        if (nativePtr == 0L) return;
                        Object targetRoot = mGetDefault.invoke(model);
                        if (targetRoot == null) targetRoot = mGetMobile.invoke(model);
                        if (targetRoot == null) targetRoot = mGetOther.invoke(model);
                        if (targetRoot == null) {
                            Toast.makeText(ctx, ja ? "ブックマークフォルダ取得に失敗しました" : "Could not locate bookmark folder", Toast.LENGTH_LONG).show();
                            return;
                        }
                        int[] stats = new int[3]; // [0]=addedBookmarks, [1]=addedFolders, [2]=skippedDuplicates
                        insertNodesRecursive(
                            parsed, targetRoot, model, nativePtr,
                            mGetChildren, mGetItem, fItemTitle, fItemUrl, fItemIsFolder,
                            gurlCtor, fGurlValid, mGurlSpec, mAddFolder, mAddBookmark, stats, 0
                        );
                        String msg = ja
                            ? ("インポート完了\n・ブックマーク追加: " + stats[0] + " 件\n・フォルダ作成: " + stats[1] + " 件\n・重複スキップ: " + stats[2] + " 件")
                            : ("Import complete\n- Bookmarks added: " + stats[0] + "\n- Folders created: " + stats[1] + "\n- Duplicates skipped: " + stats[2]);
                        Log.i(TAG, "Imported HTML bookmarks: added=" + stats[0] + " folders=" + stats[1] + " skipped=" + stats[2]);
                        try {
                            new AlertDialog.Builder(ctx)
                                .setTitle(ja ? "ブックマーク インポート完了" : "Bookmarks Imported")
                                .setMessage(msg)
                                .setPositiveButton("OK", null)
                                .show();
                        } catch (Throwable ignored) {
                            Toast.makeText(ctx, msg.replace("\n", " / "), Toast.LENGTH_LONG).show();
                        }
                    } catch (Throwable t) {
                        Log.w(TAG, "Live bookmark import failed", t);
                        Toast.makeText(ctx, (ja ? "インポート失敗: " : "Import failed: ") + t.getMessage(), Toast.LENGTH_LONG).show();
                    }
                }
            });
        } catch (Throwable t) {
            Log.w(TAG, "BookmarkModel init failed", t);
            Toast.makeText(ctx, (ja ? "ブックマーク読込エラー: " : "Bookmark error: ") + t.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private static void insertNodesRecursive(
            ParsedNode folderNode, Object parentBmId, Object model, long nativePtr,
            Method mGetChildren, Method mGetItem, Field fItemTitle, Field fItemUrl, Field fItemIsFolder,
            Constructor<?> gurlCtor, Field fGurlValid, Method mGurlSpec,
            Method mAddFolder, Method mAddBookmark, int[] stats, int depth) throws Exception {
        if (depth > 16 || folderNode == null || folderNode.children == null || parentBmId == null) return;

        // Snapshot existing children of this folder for deduplication & subfolder reuse
        HashSet<String> existingUrls = new HashSet<String>();
        HashMap<String, Object> existingFolders = new HashMap<String, Object>();
        int childCount = 0;
        try {
            List<?> childIds = (List<?>) mGetChildren.invoke(model, parentBmId);
            if (childIds != null) {
                childCount = childIds.size();
                for (int i = 0; i < childIds.size(); i++) {
                    Object cid = childIds.get(i);
                    Object item = mGetItem.invoke(model, cid);
                    if (item == null) continue;
                    boolean isF = fItemIsFolder.getBoolean(item);
                    String ttl = (String) fItemTitle.get(item);
                    if (isF) {
                        if (ttl != null) existingFolders.put(ttl, cid);
                    } else {
                        Object g = fItemUrl.get(item);
                        if (g != null) {
                            String sp = (String) mGurlSpec.invoke(g);
                            if (sp != null) existingUrls.add(sp);
                        }
                    }
                }
            }
        } catch (Throwable ignored) {}

        for (int i = 0; i < folderNode.children.size(); i++) {
            ParsedNode n = folderNode.children.get(i);
            if (n.isFolder) {
                String fName = (n.title != null && n.title.length() > 0) ? n.title : "Imported";
                Object subId = existingFolders.get(fName);
                if (subId == null) {
                    subId = mAddFolder.invoke(null, Integer.valueOf(0), Integer.valueOf(childCount), Long.valueOf(nativePtr), parentBmId, fName);
                    if (subId != null) {
                        childCount++;
                        stats[1]++;
                        existingFolders.put(fName, subId);
                    }
                }
                if (subId != null) {
                    insertNodesRecursive(n, subId, model, nativePtr,
                        mGetChildren, mGetItem, fItemTitle, fItemUrl, fItemIsFolder,
                        gurlCtor, fGurlValid, mGurlSpec, mAddFolder, mAddBookmark, stats, depth + 1);
                }
            } else {
                Object gurl = gurlCtor.newInstance(n.url);
                if (!fGurlValid.getBoolean(gurl)) continue;
                String normSpec = (String) mGurlSpec.invoke(gurl);
                if (normSpec != null && existingUrls.contains(normSpec)) {
                    stats[2]++;
                    continue;
                }
                Object bmId = mAddBookmark.invoke(null, Integer.valueOf(0), Integer.valueOf(childCount), Long.valueOf(nativePtr), parentBmId, n.title, gurl);
                if (bmId != null) {
                    childCount++;
                    stats[0]++;
                    if (normSpec != null) existingUrls.add(normSpec);
                }
            }
        }
    }

    public static void exportBookmarksLive(final Context ctx, final ClassLoader cl) {
        final boolean ja = isJa();
        try {
            Class<?> pmCls = cl.loadClass("org.chromium.chrome.browser.profiles.ProfileManager");
            Class<?> profCls = cl.loadClass("org.chromium.chrome.browser.profiles.Profile");
            Class<?> bmCls = cl.loadClass("org.chromium.chrome.browser.bookmarks.BookmarkModel");
            Class<?> bbCls = cl.loadClass("org.chromium.chrome.browser.bookmarks.BookmarkBridge");
            final Class<?> bmIdCls = cl.loadClass("org.chromium.components.bookmarks.BookmarkId");
            final Class<?> bmItemCls = cl.loadClass("org.chromium.components.bookmarks.BookmarkItem");
            final Class<?> gurlCls = cl.loadClass("org.chromium.url.GURL");

            Object profile = pmCls.getMethod("b").invoke(null);
            if (profile == null) {
                Toast.makeText(ctx, ja ? "Chrome メイン画面を開いてから実行してください" : "Please open a Chrome tab first", Toast.LENGTH_LONG).show();
                return;
            }
            final Object model = bmCls.getMethod("q", profCls).invoke(null, profile);
            if (model == null) return;

            final Method mFinishLoad = bbCls.getMethod("d", Runnable.class);
            final Method mGetRoot = bbCls.getMethod("k");
            final Method mGetChildren = bbCls.getMethod("f", bmIdCls);
            final Method mGetItem = bbCls.getMethod("e", bmIdCls);
            final Field fItemTitle = bmItemCls.getField("a");
            final Field fItemUrl = bmItemCls.getField("b");
            final Field fItemIsFolder = bmItemCls.getField("d");
            final Method mGurlSpec = gurlCls.getMethod("j");

            mFinishLoad.invoke(model, new Runnable() {
                @Override
                public void run() {
                    try {
                        Object rootId = mGetRoot.invoke(model);
                        if (rootId == null) return;
                        StringBuilder html = new StringBuilder();
                        html.append("<!DOCTYPE NETSCAPE-Bookmark-file-1>\n");
                        html.append("<META HTTP-EQUIV=\"Content-Type\" CONTENT=\"text/html; charset=UTF-8\">\n");
                        html.append("<TITLE>Bookmarks</TITLE>\n<H1>Bookmarks</H1>\n<DL><p>\n");
                        int[] count = new int[1];
                        exportRecursive(rootId, model, mGetChildren, mGetItem, fItemTitle, fItemUrl, fItemIsFolder, mGurlSpec, html, "    ", count, 0);
                        html.append("</DL><p>\n");

                        File outFile = pickWritableExportFile(ctx);
                        FileOutputStream fos = new FileOutputStream(outFile);
                        try {
                            fos.write(html.toString().getBytes("UTF-8"));
                            fos.flush();
                        } finally {
                            fos.close();
                        }
                        String msg = ja
                            ? ("エクスポート完了 (" + count[0] + " 件)\n保存先: " + outFile.getAbsolutePath())
                            : ("Exported " + count[0] + " bookmarks\nSaved to: " + outFile.getAbsolutePath());
                        Log.i(TAG, "Exported " + count[0] + " bookmarks to " + outFile.getAbsolutePath());
                        try {
                            new AlertDialog.Builder(ctx)
                                .setTitle(ja ? "ブックマーク エクスポート完了" : "Bookmarks Exported")
                                .setMessage(msg)
                                .setPositiveButton("OK", null)
                                .show();
                        } catch (Throwable ignored) {
                            Toast.makeText(ctx, msg.replace("\n", " "), Toast.LENGTH_LONG).show();
                        }
                    } catch (Throwable t) {
                        Log.w(TAG, "Bookmark export failed", t);
                        Toast.makeText(ctx, (ja ? "エクスポート失敗: " : "Export failed: ") + t.getMessage(), Toast.LENGTH_LONG).show();
                    }
                }
            });
        } catch (Throwable t) {
            Toast.makeText(ctx, (ja ? "エラー: " : "Error: ") + t.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private static File pickWritableExportFile(Context ctx) {
        File[] cands = new File[] {
            new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "chrome_bookmarks.html"),
            new File("/sdcard/Download/chrome_bookmarks.html"),
            ctx.getExternalFilesDir(null) != null ? new File(ctx.getExternalFilesDir(null), "chrome_bookmarks.html") : null,
            new File(ctx.getFilesDir(), "chrome_bookmarks.html")
        };
        for (int i = 0; i < cands.length; i++) {
            File f = cands[i];
            if (f == null) continue;
            try {
                File p = f.getParentFile();
                if (p != null && !p.exists()) p.mkdirs();
                if (p != null && p.isDirectory() && p.canWrite()) return f;
            } catch (Throwable ignored) {}
        }
        return new File(ctx.getFilesDir(), "chrome_bookmarks.html");
    }

    private static void exportRecursive(
            Object folderId, Object model, Method mGetChildren, Method mGetItem,
            Field fItemTitle, Field fItemUrl, Field fItemIsFolder, Method mGurlSpec,
            StringBuilder out, String indent, int[] count, int depth) throws Exception {
        if (depth > 16 || folderId == null) return;
        List<?> childIds = (List<?>) mGetChildren.invoke(model, folderId);
        if (childIds == null) return;
        for (int i = 0; i < childIds.size(); i++) {
            Object cid = childIds.get(i);
            Object item = mGetItem.invoke(model, cid);
            if (item == null) continue;
            boolean isF = fItemIsFolder.getBoolean(item);
            String title = (String) fItemTitle.get(item);
            if (isF) {
                List<?> sub = (List<?>) mGetChildren.invoke(model, cid);
                if (sub == null || sub.isEmpty()) continue;
                out.append(indent).append("<DT><H3>").append(escapeHtml(title)).append("</H3>\n");
                out.append(indent).append("<DL><p>\n");
                exportRecursive(cid, model, mGetChildren, mGetItem, fItemTitle, fItemUrl, fItemIsFolder, mGurlSpec, out, indent + "    ", count, depth + 1);
                out.append(indent).append("</DL><p>\n");
            } else {
                Object g = fItemUrl.get(item);
                if (g == null) continue;
                String spec = (String) mGurlSpec.invoke(g);
                if (spec == null || spec.length() == 0) continue;
                out.append(indent).append("<DT><A HREF=\"").append(escapeHtml(spec)).append("\">").append(escapeHtml(title)).append("</A>\n");
                count[0]++;
            }
        }
    }
}
""")

# =========================================================================
# 6. Dual-Mode j$.media.MediaCodec / MediaFormat / MediaCodecInfo / MediaCodecList / MediaCrypto
#    (Returns 0 codecs on Android 4.0 API 14-15 -> clean SW fallback;
#     Delegates to real android.media.* via reflection on Android 4.1+ when toggle is ON!)
# =========================================================================
add("j$/media/MediaCryptoException.java", """
package j$.media;
public final class MediaCryptoException extends Exception {
    public MediaCryptoException(String detailMessage) { super(detailMessage); }
}
""")

add("j$/media/MediaCrypto.java", """
package j$.media;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.UUID;
public final class MediaCrypto {
    private static volatile boolean sReflInit;
    private static Constructor<?> sCtor;
    private static Method sIsSupp, sReqSec, sRel;
    private static void ensureRefl() {
        if (sReflInit) return;
        synchronized (MediaCrypto.class) {
            if (sReflInit) return;
            try {
                Class<?> c = Class.forName("android.media.MediaCrypto");
                sCtor = c.getConstructor(UUID.class, byte[].class);
                sIsSupp = c.getMethod("isCryptoSchemeSupported", UUID.class);
                sReqSec = c.getMethod("requiresSecureDecoderComponent", String.class);
                sRel = c.getMethod("release");
            } catch (Throwable ignored) {}
            sReflInit = true;
        }
    }
    public final Object mReal;
    public MediaCrypto(UUID uuid, byte[] initData) throws MediaCryptoException {
        Object r = null;
        if (IcsMediaConfig.isHwVideoCodecEnabled()) {
            ensureRefl();
            try {
                r = sCtor.newInstance(uuid, initData);
            } catch (Throwable t) {
                throw new MediaCryptoException(t.toString());
            }
        } else {
            throw new MediaCryptoException("MediaCrypto unavailable");
        }
        mReal = r;
    }
    public static boolean isCryptoSchemeSupported(UUID uuid) {
        if (!IcsMediaConfig.isHwVideoCodecEnabled()) return false;
        ensureRefl();
        if (sIsSupp == null) return false;
        try { return ((Boolean) sIsSupp.invoke(null, uuid)).booleanValue(); } catch (Throwable t) { return false; }
    }
    public boolean requiresSecureDecoderComponent(String mime) {
        if (mReal == null || sReqSec == null) return false;
        try { return ((Boolean) sReqSec.invoke(mReal, mime)).booleanValue(); } catch (Throwable t) { return false; }
    }
    public void setMediaDrmSession(byte[] sessionId) {}
    public void release() {
        if (mReal != null && sRel != null) {
            try { sRel.invoke(mReal); } catch (Throwable ignored) {}
        }
    }
}
""")

add("j$/media/MediaFormat.java", """
package j$.media;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.util.HashMap;
import java.util.Map;
public final class MediaFormat {
    public static final String KEY_MIME = "mime";
    public static final String KEY_WIDTH = "width";
    public static final String KEY_HEIGHT = "height";
    public static final String KEY_MAX_WIDTH = "max-width";
    public static final String KEY_MAX_HEIGHT = "max-height";
    public static final String KEY_MAX_INPUT_SIZE = "max-input-size";
    public static final String KEY_BIT_RATE = "bitrate";
    public static final String KEY_COLOR_FORMAT = "color-format";
    public static final String KEY_FRAME_RATE = "frame-rate";
    public static final String KEY_I_FRAME_INTERVAL = "i-frame-interval";
    public static final String KEY_SAMPLE_RATE = "sample-rate";
    public static final String KEY_CHANNEL_COUNT = "channel-count";
    public static final String KEY_IS_ADTS = "is-adts";
    public static final String KEY_DURATION = "durationUs";

    private static volatile boolean sReflInit;
    private static Class<?> sCls;
    private static Method sCreateVideo, sCreateAudio, sContains, sGetInt, sGetLong, sGetFloat, sGetStr, sGetBuf;
    private static Method sSetInt, sSetLong, sSetFloat, sSetStr, sSetBuf;
    private static void ensureRefl() {
        if (sReflInit) return;
        synchronized (MediaFormat.class) {
            if (sReflInit) return;
            if (IcsMediaConfig.isApi16Plus()) {
                try {
                    sCls = Class.forName("android.media.MediaFormat");
                    sCreateVideo = sCls.getMethod("createVideoFormat", String.class, int.class, int.class);
                    sCreateAudio = sCls.getMethod("createAudioFormat", String.class, int.class, int.class);
                    sContains = sCls.getMethod("containsKey", String.class);
                    sGetInt = sCls.getMethod("getInteger", String.class);
                    sGetLong = sCls.getMethod("getLong", String.class);
                    sGetFloat = sCls.getMethod("getFloat", String.class);
                    sGetStr = sCls.getMethod("getString", String.class);
                    sGetBuf = sCls.getMethod("getByteBuffer", String.class);
                    sSetInt = sCls.getMethod("setInteger", String.class, int.class);
                    sSetLong = sCls.getMethod("setLong", String.class, long.class);
                    sSetFloat = sCls.getMethod("setFloat", String.class, float.class);
                    sSetStr = sCls.getMethod("setString", String.class, String.class);
                    sSetBuf = sCls.getMethod("setByteBuffer", String.class, ByteBuffer.class);
                } catch (Throwable ignored) {}
            }
            sReflInit = true;
        }
    }

    public final Object mReal;
    private final Map<String, Object> mMap = new HashMap<String, Object>();

    public MediaFormat() {
        Object r = null;
        ensureRefl();
        if (sCls != null) {
            try { r = sCls.newInstance(); } catch (Throwable ignored) {}
        }
        mReal = r;
    }
    public MediaFormat(Object real) { ensureRefl(); mReal = real; }
    public static MediaFormat createVideoFormat(String mime, int width, int height) {
        ensureRefl();
        if (sCreateVideo != null) {
            try { return new MediaFormat(sCreateVideo.invoke(null, mime, Integer.valueOf(width), Integer.valueOf(height))); } catch (Throwable ignored) {}
        }
        MediaFormat f = new MediaFormat();
        f.setString(KEY_MIME, mime); f.setInteger(KEY_WIDTH, width); f.setInteger(KEY_HEIGHT, height);
        return f;
    }
    public static MediaFormat createAudioFormat(String mime, int sampleRate, int channelCount) {
        ensureRefl();
        if (sCreateAudio != null) {
            try { return new MediaFormat(sCreateAudio.invoke(null, mime, Integer.valueOf(sampleRate), Integer.valueOf(channelCount))); } catch (Throwable ignored) {}
        }
        MediaFormat f = new MediaFormat();
        f.setString(KEY_MIME, mime); f.setInteger(KEY_SAMPLE_RATE, sampleRate); f.setInteger(KEY_CHANNEL_COUNT, channelCount);
        return f;
    }
    public boolean containsKey(String name) {
        if (mReal != null && sContains != null) {
            try { return ((Boolean) sContains.invoke(mReal, name)).booleanValue(); } catch (Throwable ignored) {}
        }
        return mMap.containsKey(name);
    }
    public int getInteger(String name) {
        if (mReal != null && sGetInt != null) {
            try { return ((Integer) sGetInt.invoke(mReal, name)).intValue(); } catch (Throwable ignored) {}
        }
        Object v = mMap.get(name); return v instanceof Number ? ((Number) v).intValue() : 0;
    }
    public long getLong(String name) {
        if (mReal != null && sGetLong != null) {
            try { return ((Long) sGetLong.invoke(mReal, name)).longValue(); } catch (Throwable ignored) {}
        }
        Object v = mMap.get(name); return v instanceof Number ? ((Number) v).longValue() : 0L;
    }
    public float getFloat(String name) {
        if (mReal != null && sGetFloat != null) {
            try { return ((Float) sGetFloat.invoke(mReal, name)).floatValue(); } catch (Throwable ignored) {}
        }
        Object v = mMap.get(name); return v instanceof Number ? ((Number) v).floatValue() : 0f;
    }
    public String getString(String name) {
        if (mReal != null && sGetStr != null) {
            try { return (String) sGetStr.invoke(mReal, name); } catch (Throwable ignored) {}
        }
        Object v = mMap.get(name); return v instanceof String ? (String) v : null;
    }
    public ByteBuffer getByteBuffer(String name) {
        if (mReal != null && sGetBuf != null) {
            try { return (ByteBuffer) sGetBuf.invoke(mReal, name); } catch (Throwable ignored) {}
        }
        Object v = mMap.get(name); return v instanceof ByteBuffer ? (ByteBuffer) v : null;
    }
    public void setInteger(String name, int value) {
        mMap.put(name, Integer.valueOf(value));
        if (mReal != null && sSetInt != null) {
            try { sSetInt.invoke(mReal, name, Integer.valueOf(value)); } catch (Throwable ignored) {}
        }
    }
    public void setLong(String name, long value) {
        mMap.put(name, Long.valueOf(value));
        if (mReal != null && sSetLong != null) {
            try { sSetLong.invoke(mReal, name, Long.valueOf(value)); } catch (Throwable ignored) {}
        }
    }
    public void setFloat(String name, float value) {
        mMap.put(name, Float.valueOf(value));
        if (mReal != null && sSetFloat != null) {
            try { sSetFloat.invoke(mReal, name, Float.valueOf(value)); } catch (Throwable ignored) {}
        }
    }
    public void setString(String name, String value) {
        mMap.put(name, value);
        if (mReal != null && sSetStr != null) {
            try { sSetStr.invoke(mReal, name, value); } catch (Throwable ignored) {}
        }
    }
    public void setByteBuffer(String name, ByteBuffer bytes) {
        mMap.put(name, bytes);
        if (mReal != null && sSetBuf != null) {
            try { sSetBuf.invoke(mReal, name, bytes); } catch (Throwable ignored) {}
        }
    }
    public void removeKey(String name) { mMap.remove(name); }
    @Override public String toString() { return mReal != null ? mReal.toString() : mMap.toString(); }
}
""")

add("j$/media/MediaCodecInfo.java", """
package j$.media;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
public final class MediaCodecInfo {
    private static volatile boolean sReflInit;
    private static Method sGetName, sIsEncoder, sGetTypes, sGetCaps, sIsFeatSupp;
    private static Field sColorFormats, sProfileLevels, sCplProfile, sCplLevel;
    private static void ensureRefl() {
        if (sReflInit) return;
        synchronized (MediaCodecInfo.class) {
            if (sReflInit) return;
            try {
                Class<?> mci = Class.forName("android.media.MediaCodecInfo");
                sGetName = mci.getMethod("getName");
                sIsEncoder = mci.getMethod("isEncoder");
                sGetTypes = mci.getMethod("getSupportedTypes");
                sGetCaps = mci.getMethod("getCapabilitiesForType", String.class);
                Class<?> cc = Class.forName("android.media.MediaCodecInfo$CodecCapabilities");
                sColorFormats = cc.getField("colorFormats");
                sProfileLevels = cc.getField("profileLevels");
                try { sIsFeatSupp = cc.getMethod("isFeatureSupported", String.class); } catch (Throwable ignored) {}
                Class<?> cpl = Class.forName("android.media.MediaCodecInfo$CodecProfileLevel");
                sCplProfile = cpl.getField("profile");
                sCplLevel = cpl.getField("level");
            } catch (Throwable ignored) {}
            sReflInit = true;
        }
    }
    public static final class CodecProfileLevel {
        public int profile;
        public int level;
    }
    public static final class CodecCapabilities {
        public int[] colorFormats = new int[0];
        public CodecProfileLevel[] profileLevels = new CodecProfileLevel[0];
        public final Object mReal;
        public CodecCapabilities(Object real) {
            ensureRefl();
            mReal = real;
            if (real != null) {
                try {
                    if (sColorFormats != null) {
                        int[] cf = (int[]) sColorFormats.get(real);
                        if (cf != null) colorFormats = cf;
                    }
                } catch (Throwable ignored) {}
                try {
                    if (sProfileLevels != null && sCplProfile != null && sCplLevel != null) {
                        Object[] pls = (Object[]) sProfileLevels.get(real);
                        if (pls != null) {
                            profileLevels = new CodecProfileLevel[pls.length];
                            for (int i = 0; i < pls.length; i++) {
                                CodecProfileLevel cpl = new CodecProfileLevel();
                                if (pls[i] != null) {
                                    cpl.profile = sCplProfile.getInt(pls[i]);
                                    cpl.level = sCplLevel.getInt(pls[i]);
                                }
                                profileLevels[i] = cpl;
                            }
                        }
                    }
                } catch (Throwable ignored) {}
            }
        }
        public boolean isFeatureSupported(String name) {
            if (mReal != null && sIsFeatSupp != null && name != null) {
                try { return ((Boolean) sIsFeatSupp.invoke(mReal, name)).booleanValue(); } catch (Throwable ignored) {}
            }
            return false;
        }
        public boolean isFeatureRequired(String name) { return false; }
        public VideoCapabilities getVideoCapabilities() { return new VideoCapabilities(); }
        public EncoderCapabilities getEncoderCapabilities() { return new EncoderCapabilities(); }
    }
    public final Object mReal;
    public MediaCodecInfo(Object real) { ensureRefl(); mReal = real; }
    public String getName() {
        if (mReal == null || sGetName == null) return "";
        try {
            String n = (String) sGetName.invoke(mReal);
            return n != null ? n : "";
        } catch (Throwable t) { return ""; }
    }
    public boolean isHardwareAccelerated() {
        String n = getName();
        return n.length() > 0 && !n.startsWith("OMX.google.") && !n.startsWith("c2.android.");
    }
    public boolean isSoftwareOnly() { return !isHardwareAccelerated(); }
    public boolean isAlias() { return false; }
    public boolean isVendor() { return isHardwareAccelerated(); }
    public boolean isEncoder() {
        if (mReal == null || sIsEncoder == null) return false;
        try { return ((Boolean) sIsEncoder.invoke(mReal)).booleanValue(); } catch (Throwable t) { return false; }
    }
    public String[] getSupportedTypes() {
        if (mReal == null || sGetTypes == null) return new String[0];
        try {
            String[] types = (String[]) sGetTypes.invoke(mReal);
            return types != null ? types : new String[0];
        } catch (Throwable t) { return new String[0]; }
    }
    public CodecCapabilities getCapabilitiesForType(String type) {
        if (mReal == null || type == null || sGetCaps == null) return null;
        String[] types = getSupportedTypes();
        boolean match = false;
        for (int i = 0; i < types.length; i++) {
            if (type.equalsIgnoreCase(types[i])) { match = true; break; }
        }
        if (!match) return null;
        try {
            Object caps = sGetCaps.invoke(mReal, type);
            return caps != null ? new CodecCapabilities(caps) : null;
        } catch (Throwable t) { return null; }
    }
}
""")

add("j$/media/MediaCodecList.java", """
package j$.media;
import java.lang.reflect.Method;
public final class MediaCodecList {
    public static final int REGULAR_CODECS = 0;
    public static final int ALL_CODECS = 1;
    private static volatile boolean sReflInit;
    private static Method sGetCount, sGetInfoAt;
    private static void ensureRefl() {
        if (sReflInit) return;
        synchronized (MediaCodecList.class) {
            if (sReflInit) return;
            try {
                Class<?> c = Class.forName("android.media.MediaCodecList");
                sGetCount = c.getMethod("getCodecCount");
                sGetInfoAt = c.getMethod("getCodecInfoAt", int.class);
            } catch (Throwable ignored) {}
            sReflInit = true;
        }
    }
    public MediaCodecList(int kind) {}
    public static int getCodecCount() {
        if (!IcsMediaConfig.isHwVideoCodecEnabled()) return 0;
        ensureRefl();
        if (sGetCount == null) return 0;
        try { return ((Integer) sGetCount.invoke(null)).intValue(); } catch (Throwable t) { return 0; }
    }
    public static MediaCodecInfo getCodecInfoAt(int index) {
        if (!IcsMediaConfig.isHwVideoCodecEnabled()) return null;
        ensureRefl();
        if (sGetInfoAt == null) return null;
        try {
            Object info = sGetInfoAt.invoke(null, Integer.valueOf(index));
            return info != null ? new MediaCodecInfo(info) : null;
        } catch (Throwable t) { return null; }
    }
    public MediaCodecInfo[] getCodecInfos() {
        int n = getCodecCount();
        MediaCodecInfo[] out = new MediaCodecInfo[n];
        for (int i = 0; i < n; i++) out[i] = getCodecInfoAt(i);
        return out;
    }
}
""")

add("j$/media/MediaCodec.java", """
package j$.media;
import android.os.Bundle;
import android.view.Surface;
import java.io.IOException;
import java.nio.ByteBuffer;
public final class MediaCodec {
    public static final int BUFFER_FLAG_SYNC_FRAME = 1;
    public static final int BUFFER_FLAG_CODEC_CONFIG = 2;
    public static final int BUFFER_FLAG_END_OF_STREAM = 4;
    public static final int CONFIGURE_FLAG_ENCODE = 1;
    public static final int CRYPTO_MODE_UNENCRYPTED = 0;
    public static final int CRYPTO_MODE_AES_CTR = 1;
    public static final int INFO_TRY_AGAIN_LATER = -1;
    public static final int INFO_OUTPUT_FORMAT_CHANGED = -2;
    public static final int INFO_OUTPUT_BUFFERS_CHANGED = -3;

    public static final class BufferInfo {
        public int offset;
        public int size;
        public long presentationTimeUs;
        public int flags;
        public void set(int newOffset, int newSize, long newTimeUs, int newFlags) {
            offset = newOffset; size = newSize; presentationTimeUs = newTimeUs; flags = newFlags;
        }
    }
    public static final class CryptoInfo {
        public int numSubSamples;
        public int[] numBytesOfClearData;
        public int[] numBytesOfEncryptedData;
        public byte[] key;
        public byte[] iv;
        public int mode;
        public void set(int n, int[] clear, int[] enc, byte[] k, byte[] v, int m) {
            numSubSamples = n; numBytesOfClearData = clear; numBytesOfEncryptedData = enc; key = k; iv = v; mode = m;
        }
    }
    public static final class CryptoException extends RuntimeException {
        private final int mErrorCode;
        public CryptoException(int errorCode, String detailMessage) { super(detailMessage); mErrorCode = errorCode; }
        public int getErrorCode() { return mErrorCode; }
    }

    public final Object mReal;
    private final Object mRealBufInfo;
    private final String mHintName;
    private final String mHintMime;
    private final boolean mHintEncoder;
    private MediaCodecInfo mCachedInfo;
    private static volatile boolean sReflInit;
    private static Class<?> sMcCls, sMfCls, sMcrCls, sBiCls;
    private static java.lang.reflect.Method sCreateDec, sCreateEnc, sCreateByName, sConfigure, sStart, sStop, sFlush, sRelease;
    private static java.lang.reflect.Method sCreateInSurf, sSignalEos, sGetInBufs, sGetOutBufs, sDeqIn, sQIn, sDeqOut, sGetOutFmt, sRelOut, sSetParams, sSetScale;
    private static java.lang.reflect.Method sGetName, sGetCodecInfo;
    private static java.lang.reflect.Field sBiOff, sBiSz, sBiPts, sBiFlg;

    private static void ensureRefl() {
        if (sReflInit) return;
        synchronized (MediaCodec.class) {
            if (sReflInit) return;
            try {
                sMcCls = Class.forName("android.media.MediaCodec");
                sMfCls = Class.forName("android.media.MediaFormat");
                sMcrCls = Class.forName("android.media.MediaCrypto");
                sBiCls = Class.forName("android.media.MediaCodec$BufferInfo");
                sCreateDec = sMcCls.getMethod("createDecoderByType", String.class);
                sCreateEnc = sMcCls.getMethod("createEncoderByType", String.class);
                sCreateByName = sMcCls.getMethod("createByCodecName", String.class);
                sConfigure = sMcCls.getMethod("configure", sMfCls, Surface.class, sMcrCls, int.class);
                sStart = sMcCls.getMethod("start");
                sStop = sMcCls.getMethod("stop");
                sFlush = sMcCls.getMethod("flush");
                sRelease = sMcCls.getMethod("release");
                sGetInBufs = sMcCls.getMethod("getInputBuffers");
                sGetOutBufs = sMcCls.getMethod("getOutputBuffers");
                sDeqIn = sMcCls.getMethod("dequeueInputBuffer", long.class);
                sQIn = sMcCls.getMethod("queueInputBuffer", int.class, int.class, int.class, long.class, int.class);
                sDeqOut = sMcCls.getMethod("dequeueOutputBuffer", sBiCls, long.class);
                sGetOutFmt = sMcCls.getMethod("getOutputFormat");
                sRelOut = sMcCls.getMethod("releaseOutputBuffer", int.class, boolean.class);
                sSetScale = sMcCls.getMethod("setVideoScalingMode", int.class);
                sBiOff = sBiCls.getField("offset");
                sBiSz = sBiCls.getField("size");
                sBiPts = sBiCls.getField("presentationTimeUs");
                sBiFlg = sBiCls.getField("flags");
                try { sCreateInSurf = sMcCls.getMethod("createInputSurface"); } catch (Throwable ignored) {}
                try { sSignalEos = sMcCls.getMethod("signalEndOfInputStream"); } catch (Throwable ignored) {}
                try { sSetParams = sMcCls.getMethod("setParameters", Bundle.class); } catch (Throwable ignored) {}
                try { sGetName = sMcCls.getMethod("getName"); } catch (Throwable ignored) {}
                try { sGetCodecInfo = sMcCls.getMethod("getCodecInfo"); } catch (Throwable ignored) {}
            } catch (Throwable ignored) {}
            sReflInit = true;
        }
    }

    private MediaCodec(Object real, String hintName, String hintMime, boolean hintEncoder) {
        mReal = real;
        mHintName = hintName;
        mHintMime = hintMime;
        mHintEncoder = hintEncoder;
        Object rbi = null;
        if (real != null && sBiCls != null) {
            try { rbi = sBiCls.newInstance(); } catch (Throwable ignored) {}
        }
        mRealBufInfo = rbi;
    }

    public static MediaCodec createDecoderByType(String type) throws IOException {
        if (!IcsMediaConfig.isHwVideoCodecEnabled()) throw new IOException("HW codec disabled");
        ensureRefl();
        try {
            Object r = sCreateDec.invoke(null, type);
            return new MediaCodec(r, null, type, false);
        } catch (Throwable t) { throw new IOException(t.toString()); }
    }
    public static MediaCodec createEncoderByType(String type) throws IOException {
        if (!IcsMediaConfig.isHwVideoCodecEnabled()) throw new IOException("HW codec disabled");
        ensureRefl();
        try {
            Object r = sCreateEnc.invoke(null, type);
            return new MediaCodec(r, null, type, true);
        } catch (Throwable t) { throw new IOException(t.toString()); }
    }
    public static MediaCodec createByCodecName(String name) throws IOException {
        if (!IcsMediaConfig.isHwVideoCodecEnabled()) throw new IOException("HW codec disabled");
        ensureRefl();
        try {
            Object r = sCreateByName.invoke(null, name);
            return new MediaCodec(r, name, null, false);
        } catch (Throwable t) { throw new IOException(t.toString()); }
    }
    public void configure(MediaFormat format, Surface surface, MediaCrypto crypto, int flags) {
        if (mReal == null || sConfigure == null) return;
        try {
            sConfigure.invoke(mReal, format != null ? format.mReal : null, surface, crypto != null ? crypto.mReal : null, Integer.valueOf(flags));
        } catch (Throwable t) { throw new RuntimeException(t); }
    }
    public void start() {
        if (mReal == null || sStart == null) return;
        try { sStart.invoke(mReal); } catch (Throwable t) { throw new RuntimeException(t); }
    }
    public void stop() {
        if (mReal == null || sStop == null) return;
        try { sStop.invoke(mReal); } catch (Throwable ignored) {}
    }
    public void flush() {
        if (mReal == null || sFlush == null) return;
        try { sFlush.invoke(mReal); } catch (Throwable ignored) {}
    }
    public void setMediaDrmSession(byte[] sessionId) {}
    public void release() {
        if (mReal == null || sRelease == null) return;
        try { sRelease.invoke(mReal); } catch (Throwable ignored) {}
    }
    public Surface createInputSurface() {
        if (mReal == null || sCreateInSurf == null) return null;
        try { return (Surface) sCreateInSurf.invoke(mReal); } catch (Throwable t) { return null; }
    }
    public void signalEndOfInputStream() {
        if (mReal == null || sSignalEos == null) return;
        try { sSignalEos.invoke(mReal); } catch (Throwable ignored) {}
    }
    public ByteBuffer[] getInputBuffers() {
        if (mReal == null || sGetInBufs == null) return new ByteBuffer[0];
        try { return (ByteBuffer[]) sGetInBufs.invoke(mReal); } catch (Throwable t) { return new ByteBuffer[0]; }
    }
    public ByteBuffer[] getOutputBuffers() {
        if (mReal == null || sGetOutBufs == null) return new ByteBuffer[0];
        try { return (ByteBuffer[]) sGetOutBufs.invoke(mReal); } catch (Throwable t) { return new ByteBuffer[0]; }
    }
    public int dequeueInputBuffer(long timeoutUs) {
        if (mReal == null || sDeqIn == null) return INFO_TRY_AGAIN_LATER;
        try { return ((Integer) sDeqIn.invoke(mReal, Long.valueOf(timeoutUs))).intValue(); } catch (Throwable t) { return INFO_TRY_AGAIN_LATER; }
    }
    public void queueInputBuffer(int index, int offset, int size, long ptsUs, int flags) {
        if (mReal == null || sQIn == null) return;
        try { sQIn.invoke(mReal, Integer.valueOf(index), Integer.valueOf(offset), Integer.valueOf(size), Long.valueOf(ptsUs), Integer.valueOf(flags)); } catch (Throwable ignored) {}
    }
    public void queueSecureInputBuffer(int index, int offset, CryptoInfo info, long ptsUs, int flags) {
        queueInputBuffer(index, offset, 0, ptsUs, flags);
    }
    public int dequeueOutputBuffer(BufferInfo info, long timeoutUs) {
        if (mReal == null || sDeqOut == null || mRealBufInfo == null) return INFO_TRY_AGAIN_LATER;
        try {
            int res = ((Integer) sDeqOut.invoke(mReal, mRealBufInfo, Long.valueOf(timeoutUs))).intValue();
            if (info != null && res >= 0) {
                info.offset = sBiOff.getInt(mRealBufInfo);
                info.size = sBiSz.getInt(mRealBufInfo);
                info.presentationTimeUs = sBiPts.getLong(mRealBufInfo);
                info.flags = sBiFlg.getInt(mRealBufInfo);
            }
            return res;
        } catch (Throwable t) { return INFO_TRY_AGAIN_LATER; }
    }
    public MediaFormat getOutputFormat() {
        if (mReal == null || sGetOutFmt == null) return new MediaFormat();
        try {
            Object rf = sGetOutFmt.invoke(mReal);
            return new MediaFormat(rf);
        } catch (Throwable t) { return new MediaFormat(); }
    }
    public void releaseOutputBuffer(int index, boolean render) {
        if (mReal == null || sRelOut == null) return;
        try { sRelOut.invoke(mReal, Integer.valueOf(index), Boolean.valueOf(render)); } catch (Throwable ignored) {}
    }
    public void setParameters(Bundle params) {
        if (mReal == null || sSetParams == null) return;
        try { sSetParams.invoke(mReal, params); } catch (Throwable ignored) {}
    }
    public String getName() {
        if (mReal != null && sGetName != null) {
            try {
                String n = (String) sGetName.invoke(mReal);
                if (n != null && n.length() > 0) return n;
            } catch (Throwable ignored) {}
        }
        if (mHintName != null && mHintName.length() > 0) return mHintName;
        MediaCodecInfo info = getCodecInfo();
        return info != null ? info.getName() : "";
    }
    public MediaCodecInfo getCodecInfo() {
        if (mCachedInfo != null) return mCachedInfo;
        if (mReal != null && sGetCodecInfo != null) {
            try {
                Object ri = sGetCodecInfo.invoke(mReal);
                if (ri != null) {
                    mCachedInfo = new MediaCodecInfo(ri);
                    return mCachedInfo;
                }
            } catch (Throwable ignored) {}
        }
        // API 16-17 fallback: match codec in MediaCodecList by name or mime so MediaCodecUtil never throws!
        int cnt = MediaCodecList.getCodecCount();
        for (int i = 0; i < cnt; i++) {
            MediaCodecInfo info = MediaCodecList.getCodecInfoAt(i);
            if (info == null) continue;
            if (mHintName != null && mHintName.equalsIgnoreCase(info.getName())) {
                mCachedInfo = info;
                return info;
            }
            if (mHintName == null && mHintMime != null && info.isEncoder() == mHintEncoder) {
                String[] types = info.getSupportedTypes();
                for (int j = 0; j < types.length; j++) {
                    if (mHintMime.equalsIgnoreCase(types[j])) {
                        mCachedInfo = info;
                        return info;
                    }
                }
            }
        }
        return new MediaCodecInfo(null);
    }
    public void detachOutputSurface() {}
    public void setVideoScalingMode(int mode) {
        if (mReal == null || sSetScale == null) return;
        try { sSetScale.invoke(mReal, Integer.valueOf(mode)); } catch (Throwable ignored) {}
    }
}
""")

# =========================================================================
# 7. Remaining API 16-19 Compat/Stub Classes (so Dalvik verifier NEVER fails on ICS!)
# =========================================================================
stub_classes = {
    "j$/animation/AnimatorPauseListener.java": "package j$.animation; import android.animation.Animator; public interface AnimatorPauseListener { void onAnimationPause(Animator a); void onAnimationResume(Animator a); }",
    "j$/animation/RectEvaluator.java": "package j$.animation; import android.animation.TypeEvaluator; import android.graphics.Rect; public class RectEvaluator implements TypeEvaluator<Rect> { private Rect mRect; public RectEvaluator() {} public RectEvaluator(Rect r) { mRect = r; } @Override public Rect evaluate(float f, Rect s, Rect e) { int l=s.left+(int)((e.left-s.left)*f), t=s.top+(int)((e.top-s.top)*f), r=s.right+(int)((e.right-s.right)*f), b=s.bottom+(int)((e.bottom-s.bottom)*f); if (mRect==null) return new Rect(l,t,r,b); mRect.set(l,t,r,b); return mRect; } }",
    "j$/animation/TimeAnimator.java": (
        "package j$.animation; "
        "import android.animation.ValueAnimator; "
        "import android.os.SystemClock; "
        "public class TimeAnimator extends ValueAnimator { "
        "public interface TimeListener { void onTimeUpdate(TimeAnimator a, long totalTime, long deltaTime); } "
        "private TimeListener mListener; private long mStartTime = -1L; private long mPrevTime = -1L; "
        "public TimeAnimator() { "
        "setFloatValues(0f, 1f); setRepeatCount(ValueAnimator.INFINITE); setDuration(1000L); "
        "addUpdateListener(new AnimatorUpdateListener() { "
        "@Override public void onAnimationUpdate(ValueAnimator anim) { "
        "TimeListener l = mListener; if (l == null) return; "
        "long now = SystemClock.uptimeMillis(); "
        "if (mStartTime < 0L) mStartTime = now; "
        "long total = now - mStartTime; "
        "long delta = mPrevTime < 0L ? 0L : (now - mPrevTime); "
        "mPrevTime = now; "
        "l.onTimeUpdate(TimeAnimator.this, total, delta); "
        "} }); } "
        "@Override public void start() { mStartTime = -1L; mPrevTime = -1L; super.start(); } "
        "public void setTimeListener(TimeListener l) { mListener = l; } }"
    ),
    "j$/Java8Compat.java": "package j$; public final class Java8Compat { public static <K, V> void forEach(java.util.Map<K, V> m, j$.util.function.BiConsumer<? super K, ? super V> a) { J8Compat.forEach(m, a); } }",
    "j$/app/ActivityOptions.java": "package j$.app; import android.content.Context; import android.graphics.Bitmap; import android.graphics.Rect; import android.os.Bundle; import android.view.View; public class ActivityOptions { public static ActivityOptions makeCustomAnimation(Context c, int e, int x) { return new ActivityOptions(); } public static ActivityOptions makeScaleUpAnimation(View s, int x, int y, int w, int h) { return new ActivityOptions(); } public static ActivityOptions makeThumbnailScaleUpAnimation(View s, Bitmap b, int x, int y) { return new ActivityOptions(); } public ActivityOptions setLaunchDisplayId(int id) { return this; } public ActivityOptions setLaunchBounds(Rect r) { return this; } public ActivityOptions setPendingIntentBackgroundActivityStartMode(int m) { return this; } public ActivityOptions setPendingIntentCreatorBackgroundActivityStartMode(int m) { return this; } public ActivityOptions setShareIdentityEnabled(boolean b) { return this; } public ActivityOptions setAllowPassThroughOnTouchOutside(boolean b) { return this; } public Bundle toBundle() { return new Bundle(); } }",
    "j$/app/AppOpsManager.java": "package j$.app; public class AppOpsManager { public static final int MODE_ALLOWED = 0; public static final int MODE_IGNORED = 1; public static final int MODE_ERRORED = 2; public int checkOpNoThrow(String op, int uid, String pkg) { return MODE_ALLOWED; } public int noteOpNoThrow(String op, int uid, String pkg) { return MODE_ALLOWED; } public void checkPackage(int uid, String pkg) {} }",
    "j$/app/NotificationAction.java": "package j$.app; import android.app.PendingIntent; import android.os.Bundle; public class NotificationAction { public int icon; public CharSequence title; public PendingIntent actionIntent; public Bundle mExtras = new Bundle(); public NotificationAction(int i, CharSequence t, PendingIntent p) { icon=i; title=t; actionIntent=p; } public Bundle getExtras() { return mExtras; } }",
    "j$/app/NotificationStyle.java": "package j$.app; import android.app.Notification; public abstract class NotificationStyle { public void setBuilder(Notification.Builder b) {} public Notification build() { return new Notification(); } }",
    "j$/app/NotificationBigTextStyle.java": "package j$.app; public class NotificationBigTextStyle extends NotificationStyle { public NotificationBigTextStyle() {} public NotificationBigTextStyle(android.app.Notification.Builder b) {} public NotificationBigTextStyle setBigContentTitle(CharSequence t) { return this; } public NotificationBigTextStyle setSummaryText(CharSequence t) { return this; } public NotificationBigTextStyle bigText(CharSequence t) { return this; } }",
    "j$/app/NotificationBigPictureStyle.java": "package j$.app; import android.graphics.Bitmap; public class NotificationBigPictureStyle extends NotificationStyle { public NotificationBigPictureStyle() {} public NotificationBigPictureStyle(android.app.Notification.Builder b) {} public NotificationBigPictureStyle setBigContentTitle(CharSequence t) { return this; } public NotificationBigPictureStyle setSummaryText(CharSequence t) { return this; } public NotificationBigPictureStyle bigPicture(Bitmap b) { return this; } public NotificationBigPictureStyle bigPicture(j$.graphics.drawable.Icon i) { return this; } public NotificationBigPictureStyle bigLargeIcon(Bitmap b) { return this; } public NotificationBigPictureStyle setContentDescription(CharSequence c) { return this; } public NotificationBigPictureStyle showBigPictureWhenCollapsed(boolean s) { return this; } }",
    "j$/bluetooth/BluetoothManager.java": "package j$.bluetooth; import android.bluetooth.BluetoothAdapter; public final class BluetoothManager { public BluetoothAdapter getAdapter() { return BluetoothAdapter.getDefaultAdapter(); } }",
    "j$/bluetooth/BluetoothGatt.java": "package j$.bluetooth; import java.util.Collections; import java.util.List; public final class BluetoothGatt { public void close() {} public void disconnect() {} public boolean discoverServices() { return false; } public List<BluetoothGattService> getServices() { return Collections.emptyList(); } public boolean setCharacteristicNotification(BluetoothGattCharacteristic c, boolean e) { return false; } public boolean requestMtu(int m) { return false; } public boolean readCharacteristic(BluetoothGattCharacteristic c) { return false; } public boolean writeCharacteristic(BluetoothGattCharacteristic c) { return false; } public boolean readDescriptor(BluetoothGattDescriptor d) { return false; } public boolean writeDescriptor(BluetoothGattDescriptor d) { return false; } }",
    "j$/bluetooth/BluetoothGattCallback.java": "package j$.bluetooth; public abstract class BluetoothGattCallback {}",
    "j$/bluetooth/BluetoothGattService.java": "package j$.bluetooth; import java.util.Collections; import java.util.List; import java.util.UUID; public class BluetoothGattService { public UUID getUuid() { return UUID.randomUUID(); } public int getInstanceId() { return 0; } public List<BluetoothGattCharacteristic> getCharacteristics() { return Collections.emptyList(); } }",
    "j$/bluetooth/BluetoothGattCharacteristic.java": "package j$.bluetooth; import java.util.Collections; import java.util.List; import java.util.UUID; public class BluetoothGattCharacteristic { public UUID getUuid() { return UUID.randomUUID(); } public byte[] getValue() { return new byte[0]; } public boolean setValue(byte[] v) { return false; } public void setWriteType(int t) {} public int getProperties() { return 0; } public int getInstanceId() { return 0; } public List<BluetoothGattDescriptor> getDescriptors() { return Collections.emptyList(); } }",
    "j$/bluetooth/BluetoothGattDescriptor.java": "package j$.bluetooth; import java.util.UUID; public class BluetoothGattDescriptor { public UUID getUuid() { return UUID.randomUUID(); } public byte[] getValue() { return new byte[0]; } public boolean setValue(byte[] v) { return false; } }",
    "j$/graphics/PathOp.java": "package j$.graphics; public enum PathOp { DIFFERENCE, INTERSECT, UNION, XOR, REVERSE_DIFFERENCE }",
    "j$/hardware/input/InputManager.java": "package j$.hardware.input; import android.os.Handler; import android.view.InputDevice; public final class InputManager { public interface InputDeviceListener { void onInputDeviceAdded(int id); void onInputDeviceRemoved(int id); void onInputDeviceChanged(int id); } public int[] getInputDeviceIds() { return InputDevice.getDeviceIds(); } public InputDevice getInputDevice(int id) { return InputDevice.getDevice(id); } public void registerInputDeviceListener(InputDeviceListener l, Handler h) {} public void unregisterInputDeviceListener(InputDeviceListener l) {} }",
    "j$/media/AudioTimestamp.java": "package j$.media; public final class AudioTimestamp { public long framePosition; public long nanoTime; }",
    "j$/media/MediaDrmException.java": "package j$.media; public class MediaDrmException extends Exception { public MediaDrmException(String m) { super(m); } }",
    "j$/media/DeniedByServerException.java": "package j$.media; public final class DeniedByServerException extends MediaDrmException { public DeniedByServerException(String m) { super(m); } }",
    "j$/media/NotProvisionedException.java": "package j$.media; public final class NotProvisionedException extends MediaDrmException { public NotProvisionedException(String m) { super(m); } }",
    "j$/media/ResourceBusyException.java": "package j$.media; public final class ResourceBusyException extends MediaDrmException { public ResourceBusyException(String m) { super(m); } }",
    "j$/media/UnsupportedSchemeException.java": "package j$.media; public final class UnsupportedSchemeException extends MediaDrmException { public UnsupportedSchemeException(String m) { super(m); } }",
    "j$/media/MediaDrm.java": "package j$.media; import java.util.HashMap; import java.util.UUID; public final class MediaDrm { public interface OnEventListener { void onEvent(MediaDrm md, byte[] sid, int ev, int extra, byte[] data); } public static final class KeyRequest { public byte[] getData() { return new byte[0]; } public String getDefaultUrl() { return \"\"; } public int getRequestType() { return 0; } } public static final class ProvisionRequest { public byte[] getData() { return new byte[0]; } public String getDefaultUrl() { return \"\"; } } public MediaDrm(UUID u) throws UnsupportedSchemeException { throw new UnsupportedSchemeException(\"ICS\"); } public static boolean isCryptoSchemeSupported(UUID u) { return false; } public static boolean isCryptoSchemeSupported(UUID u, String m) { return false; } public void setOnEventListener(OnEventListener l) {} public byte[] openSession() throws NotProvisionedException, ResourceBusyException { return new byte[0]; } public void closeSession(byte[] sid) {} public KeyRequest getKeyRequest(byte[] scope, byte[] init, String mime, int kt, HashMap<String, String> opt) throws NotProvisionedException { return new KeyRequest(); } public byte[] provideKeyResponse(byte[] scope, byte[] resp) throws NotProvisionedException, DeniedByServerException { return new byte[0]; } public void restoreKeys(byte[] sid, byte[] ksid) {} public ProvisionRequest getProvisionRequest() { return new ProvisionRequest(); } public void provideProvisionResponse(byte[] resp) throws DeniedByServerException {} public String getPropertyString(String k) { return \"\"; } public void setPropertyString(String k, String v) {} public byte[] getPropertyByteArray(String k) { return new byte[0]; } public void setPropertyByteArray(String k, byte[] v) {} public boolean requiresSecureDecoder(String m, int l) { return false; } public HashMap<String, String> queryKeyStatus(byte[] sid) { return new HashMap<String, String>(); } public int getSecurityLevel(byte[] sid) { return 0; } public void release() {} }",
    "j$/media/MediaExtractor.java": "package j$.media; import java.io.FileDescriptor; import java.io.IOException; public final class MediaExtractor { public void setDataSource(FileDescriptor fd) throws IOException {} public void setDataSource(FileDescriptor fd, long off, long len) throws IOException {} public int getTrackCount() { return 0; } public MediaFormat getTrackFormat(int i) { return new MediaFormat(); } public void release() {} }",
    "j$/media/Image.java": "package j$.media; import java.nio.ByteBuffer; public abstract class Image { public static abstract class Plane { public abstract int getRowStride(); public abstract int getPixelStride(); public abstract ByteBuffer getBuffer(); } public abstract int getFormat(); public abstract int getWidth(); public abstract int getHeight(); public abstract long getTimestamp(); public abstract Plane[] getPlanes(); public abstract void close(); }",
    "j$/media/ImageReader.java": "package j$.media; import android.os.Handler; import android.view.Surface; public class ImageReader { public interface OnImageAvailableListener { void onImageAvailable(ImageReader r); } private int mW, mH; public static ImageReader newInstance(int w, int h, int f, int m) { ImageReader r = new ImageReader(); r.mW = w; r.mH = h; return r; } public int getWidth() { return mW; } public int getHeight() { return mH; } public Surface getSurface() { return null; } public Image acquireLatestImage() { return null; } public Image acquireNextImage() { return null; } public void setOnImageAvailableListener(OnImageAvailableListener l, Handler h) {} public void close() {} }",
    "j$/media/MediaRouter.java": "package j$.media; import android.content.Context; import android.view.Display; public class MediaRouter { public static abstract class Callback {} public static abstract class VolumeCallback {} public static class RouteCategory {} public static class RouteInfo { private Object mTag; public int getSupportedTypes() { return 0; } public int getVolume() { return 0; } public int getVolumeMax() { return 0; } public int getVolumeHandling() { return 0; } public int getPlaybackType() { return 0; } public int getPlaybackStream() { return 3; } public boolean isEnabled() { return false; } public boolean isConnecting() { return false; } public CharSequence getName(Context c) { return \"\"; } public CharSequence getDescription() { return \"\"; } public Display getPresentationDisplay() { return null; } public Object getTag() { return mTag; } public void setTag(Object t) { mTag = t; } public void requestSetVolume(int v) {} public void requestUpdateVolume(int d) {} } public static class RouteGroup extends RouteInfo {} public static class UserRouteInfo extends RouteInfo { public void setName(CharSequence n) {} public void setPlaybackType(int t) {} public void setPlaybackStream(int s) {} public void setVolume(int v) {} public void setVolumeMax(int m) {} public void setVolumeHandling(int h) {} public void setDescription(CharSequence d) {} public void setVolumeCallback(VolumeCallback cb) {} } public RouteInfo getDefaultRoute() { return new RouteInfo(); } public RouteInfo getSelectedRoute(int t) { return new RouteInfo(); } public int getRouteCount() { return 0; } public RouteInfo getRouteAt(int i) { return new RouteInfo(); } public void selectRoute(int t, RouteInfo r) {} public RouteCategory createRouteCategory(CharSequence n, boolean g) { return new RouteCategory(); } public UserRouteInfo createUserRoute(RouteCategory c) { return new UserRouteInfo(); } public void addUserRoute(UserRouteInfo r) {} public void removeUserRoute(UserRouteInfo r) {} public void addCallback(int t, Callback c) {} public void addCallback(int t, Callback c, int f) {} public void removeCallback(Callback c) {} }",
    "j$/media/Rating.java": "package j$.media; public final class Rating { public static Rating newUnratedRating(int s) { return new Rating(); } public static Rating newPercentageRating(float p) { return new Rating(); } public static Rating newStarRating(int s, float r) { return new Rating(); } public static Rating newThumbRating(boolean t) { return new Rating(); } public static Rating newHeartRating(boolean h) { return new Rating(); } public int getRatingStyle() { return 0; } public boolean isRated() { return false; } public float getPercentRating() { return -1f; } public float getStarRating() { return -1f; } public boolean isThumbUp() { return false; } public boolean hasHeart() { return false; } }",
    "j$/media/audiofx/AcousticEchoCanceler.java": "package j$.media.audiofx; public class AcousticEchoCanceler { public static boolean isAvailable() { return false; } public static AcousticEchoCanceler create(int id) { return null; } public void release() {} }",
    "j$/nfc/NfcReaderCallback.java": "package j$.nfc; import android.nfc.Tag; public interface NfcReaderCallback { void onTagDiscovered(Tag tag); }",
    "j$/opengl/EGLDisplay.java": "package j$.opengl; public class EGLDisplay {}",
    "j$/opengl/EGLContext.java": "package j$.opengl; public class EGLContext {}",
    "j$/opengl/EGLSurface.java": "package j$.opengl; public class EGLSurface {}",
    "j$/opengl/EGLConfig.java": "package j$.opengl; public class EGLConfig {}",
    "j$/opengl/EGL14.java": "package j$.opengl; public class EGL14 { public static final EGLDisplay EGL_NO_DISPLAY = new EGLDisplay(); public static final EGLContext EGL_NO_CONTEXT = new EGLContext(); public static final EGLSurface EGL_NO_SURFACE = new EGLSurface(); public static EGLDisplay eglGetDisplay(int id) { return EGL_NO_DISPLAY; } public static boolean eglInitialize(EGLDisplay d, int[] maj, int mo, int[] min, int mio) { return false; } public static int eglGetError() { return 0x3000; } public static String eglQueryString(EGLDisplay d, int n) { return \"\"; } public static boolean eglChooseConfig(EGLDisplay d, int[] al, int ao, EGLConfig[] c, int co, int cs, int[] nc, int nco) { return false; } public static EGLContext eglCreateContext(EGLDisplay d, EGLConfig c, EGLContext s, int[] a, int o) { return EGL_NO_CONTEXT; } public static EGLSurface eglCreatePbufferSurface(EGLDisplay d, EGLConfig c, int[] a, int o) { return EGL_NO_SURFACE; } public static boolean eglMakeCurrent(EGLDisplay d, EGLSurface dr, EGLSurface rd, EGLContext c) { return false; } public static boolean eglDestroySurface(EGLDisplay d, EGLSurface s) { return true; } public static boolean eglDestroyContext(EGLDisplay d, EGLContext c) { return true; } public static boolean eglReleaseThread() { return true; } public static boolean eglTerminate(EGLDisplay d) { return true; } }",
    "j$/os/CancellationSignal.java": "package j$.os; public final class CancellationSignal { public interface OnCancelListener { void onCancel(); } private boolean mCanceled; public boolean isCanceled() { return mCanceled; } public void cancel() { mCanceled = true; } public void setOnCancelListener(OnCancelListener l) {} }",
    "j$/os/Trace.java": "package j$.os; public final class Trace { public static void beginSection(String name) {} public static void endSection() {} public static boolean isEnabled() { return false; } public static void setCounter(String name, long v) {} }",
    "j$/os/UserHandle.java": "package j$.os; import android.os.Parcel; import android.os.Parcelable; public final class UserHandle implements Parcelable { public static final UserHandle OWNER = new UserHandle(); public static int getAppId(int uid) { return uid % 100000; } @Override public int describeContents() { return 0; } @Override public void writeToParcel(Parcel p, int f) {} public static final Creator<UserHandle> CREATOR = new Creator<UserHandle>() { public UserHandle createFromParcel(Parcel in) { return OWNER; } public UserHandle[] newArray(int s) { return new UserHandle[s]; } }; }",
    "j$/os/UserManager.java": "package j$.os; import android.os.Bundle; import java.util.Collections; import java.util.List; public class UserManager { public Bundle getApplicationRestrictions(String pkg) { return new Bundle(); } public boolean isUserUnlocked() { return true; } public boolean isUserRunning(UserHandle u) { return true; } public List<UserHandle> getUserProfiles() { return Collections.singletonList(UserHandle.OWNER); } public long getSerialNumberForUser(UserHandle u) { return 0L; } }",
    "j$/print/PageRange.java": "package j$.print; public final class PageRange { public static final PageRange ALL_PAGES = new PageRange(0, Integer.MAX_VALUE); private final int mStart, mEnd; public PageRange(int s, int e) { mStart = s; mEnd = e; } public int getStart() { return mStart; } public int getEnd() { return mEnd; } }",
    "j$/print/PrintAttributes.java": "package j$.print; public final class PrintAttributes { public static final class Margins { public static final Margins NO_MARGINS = new Margins(0,0,0,0); private final int l,t,r,b; public Margins(int l, int t, int r, int b) { this.l=l; this.t=t; this.r=r; this.b=b; } public int getLeftMils() { return l; } public int getTopMils() { return t; } public int getRightMils() { return r; } public int getBottomMils() { return b; } } public static final class MediaSize { public static final MediaSize ISO_A4 = new MediaSize(\"ISO_A4\",\"A4\",8270,11690); private final int w,h; public MediaSize(String id, String l, int w, int h) { this.w=w; this.h=h; } public int getWidthMils() { return w; } public int getHeightMils() { return h; } } public static final class Resolution { private final int h,v; public Resolution(String id, String l, int h, int v) { this.h=h; this.v=v; } public int getHorizontalDpi() { return h; } public int getVerticalDpi() { return v; } } public Margins getMinMargins() { return Margins.NO_MARGINS; } public MediaSize getMediaSize() { return MediaSize.ISO_A4; } public Resolution getResolution() { return new Resolution(\"default\",\"default\",300,300); } }",
    "j$/print/PrintDocumentInfo.java": "package j$.print; public final class PrintDocumentInfo { public static final class Builder { public Builder(String n) {} public Builder setContentType(int t) { return this; } public Builder setPageCount(int c) { return this; } public PrintDocumentInfo build() { return new PrintDocumentInfo(); } } }",
    "j$/print/PrintDocumentAdapter.java": "package j$.print; import android.os.Bundle; import android.os.ParcelFileDescriptor; import j$.os.CancellationSignal; public abstract class PrintDocumentAdapter { public static abstract class LayoutResultCallback { public void onLayoutFinished(PrintDocumentInfo i, boolean c) {} public void onLayoutFailed(CharSequence e) {} public void onLayoutCancelled() {} } public static abstract class WriteResultCallback { public void onWriteFinished(PageRange[] p) {} public void onWriteFailed(CharSequence e) {} public void onWriteCancelled() {} } public void onStart() {} public abstract void onLayout(PrintAttributes o, PrintAttributes n, CancellationSignal c, LayoutResultCallback cb, Bundle e); public abstract void onWrite(PageRange[] p, ParcelFileDescriptor d, CancellationSignal c, WriteResultCallback cb); public void onFinish() {} }",
    "j$/print/PrintJob.java": "package j$.print; public final class PrintJob { public void cancel() {} public boolean isCancelled() { return true; } }",
    "j$/print/PrintManager.java": "package j$.print; public final class PrintManager { public PrintJob print(String name, PrintDocumentAdapter a, PrintAttributes attr) { return new PrintJob(); } }",
    "j$/provider/DocumentsContract.java": "package j$.provider; import android.content.ContentResolver; import android.content.Context; import android.net.Uri; public final class DocumentsContract { public static boolean isDocumentUri(Context c, Uri u) { return false; } public static boolean isTreeUri(Uri u) { return false; } public static boolean deleteDocument(ContentResolver cr, Uri u) { return false; } public static String getDocumentId(Uri u) { return u != null ? u.getLastPathSegment() : null; } }",
    "j$/provider/TelephonySms.java": "package j$.provider; import android.content.Context; public final class TelephonySms { public static final String CONTENT_URI = \"content://sms\"; public static String getDefaultSmsPackage(Context c) { return null; } }",
    "j$/renderscript/ScriptIntrinsicBlur.java": "package j$.renderscript; import android.renderscript.Allocation; import android.renderscript.Element; import android.renderscript.RenderScript; public final class ScriptIntrinsicBlur { public static ScriptIntrinsicBlur create(RenderScript rs, Element e) { return new ScriptIntrinsicBlur(); } public void setRadius(float r) {} public void setInput(Allocation a) {} public void forEach(Allocation a) {} }",
    "j$/service/notification/StatusBarNotification.java": "package j$.service.notification; import android.app.Notification; public class StatusBarNotification { public int getId() { return 0; } public String getTag() { return null; } public Notification getNotification() { return new Notification(); } }",
    "j$/text/TextDirectionHeuristic.java": "package j$.text; public interface TextDirectionHeuristic { boolean isRtl(char[] array, int start, int count); boolean isRtl(CharSequence cs, int start, int count); }",
    "j$/text/TextDirectionHeuristics.java": "package j$.text; public final class TextDirectionHeuristics { private static final TextDirectionHeuristic LTR_IMPL = new TextDirectionHeuristic() { public boolean isRtl(char[] a, int s, int c) { return false; } public boolean isRtl(CharSequence cs, int s, int c) { return false; } }; public static final TextDirectionHeuristic LTR = LTR_IMPL; public static final TextDirectionHeuristic RTL = LTR_IMPL; public static final TextDirectionHeuristic FIRSTSTRONG_LTR = LTR_IMPL; public static final TextDirectionHeuristic FIRSTSTRONG_RTL = LTR_IMPL; public static final TextDirectionHeuristic ANYRTL_LTR = LTR_IMPL; public static final TextDirectionHeuristic LOCALE = LTR_IMPL; }",
    "j$/text/style/LocaleSpan.java": "package j$.text.style; import android.text.TextPaint; import android.text.style.MetricAffectingSpan; import java.util.Locale; public class LocaleSpan extends MetricAffectingSpan { private final Locale mLocale; public LocaleSpan(Locale l) { mLocale = l; } public LocaleSpan(j$.os.LocaleList ll) { mLocale = (ll != null && ll.size() > 0) ? ll.get(0) : Locale.getDefault(); } public Locale getLocale() { return mLocale; } @Override public void updateDrawState(TextPaint ds) {} @Override public void updateMeasureState(TextPaint p) {} }",
    "j$/transition/Transition.java": (
        "package j$.transition;\n"
        "import android.view.View;\n"
        "import android.animation.TimeInterpolator;\n"
        "import java.util.ArrayList;\n"
        "public abstract class Transition implements Cloneable {\n"
        "    public interface TransitionListener {\n"
        "        void onTransitionStart(Transition t);\n"
        "        void onTransitionEnd(Transition t);\n"
        "        void onTransitionCancel(Transition t);\n"
        "        void onTransitionPause(Transition t);\n"
        "        void onTransitionResume(Transition t);\n"
        "    }\n"
        "    private ArrayList<TransitionListener> mListeners;\n"
        "    private long mDuration;\n"
        "    private long mStartDelay;\n"
        "    public Transition addListener(TransitionListener l) {\n"
        "        if (l != null) {\n"
        "            if (mListeners == null) mListeners = new ArrayList<TransitionListener>();\n"
        "            if (!mListeners.contains(l)) mListeners.add(l);\n"
        "        }\n"
        "        return this;\n"
        "    }\n"
        "    public Transition removeListener(TransitionListener l) {\n"
        "        if (l != null && mListeners != null) mListeners.remove(l);\n"
        "        return this;\n"
        "    }\n"
        "    public Transition setDuration(long d) { mDuration = d; return this; }\n"
        "    public long getDuration() { return mDuration; }\n"
        "    public Transition setStartDelay(long d) { mStartDelay = d; return this; }\n"
        "    public long getStartDelay() { return mStartDelay; }\n"
        "    public Transition setInterpolator(TimeInterpolator i) { return this; }\n"
        "    public Transition addTarget(View v) { return this; }\n"
        "    public Transition addTarget(int id) { return this; }\n"
        "    public Transition addTarget(Class<?> c) { return this; }\n"
        "    public Transition addTarget(String n) { return this; }\n"
        "    public Transition removeTarget(View v) { return this; }\n"
        "    public Transition removeTarget(int id) { return this; }\n"
        "    public Transition excludeTarget(View v, boolean e) { return this; }\n"
        "    public Transition excludeTarget(int id, boolean e) { return this; }\n"
        "    public Transition excludeTarget(Class<?> c, boolean e) { return this; }\n"
        "    public Transition excludeChildren(View v, boolean e) { return this; }\n"
        "    public Transition excludeChildren(int id, boolean e) { return this; }\n"
        "    void dispatchStart() {\n"
        "        if (mListeners == null || mListeners.isEmpty()) return;\n"
        "        ArrayList<TransitionListener> copy = new ArrayList<TransitionListener>(mListeners);\n"
        "        for (int i = 0; i < copy.size(); i++) {\n"
        "            try { copy.get(i).onTransitionStart(this); } catch (Throwable ignored) {}\n"
        "        }\n"
        "    }\n"
        "    void dispatchEnd() {\n"
        "        if (mListeners == null || mListeners.isEmpty()) return;\n"
        "        ArrayList<TransitionListener> copy = new ArrayList<TransitionListener>(mListeners);\n"
        "        for (int i = 0; i < copy.size(); i++) {\n"
        "            try { copy.get(i).onTransitionEnd(this); } catch (Throwable ignored) {}\n"
        "        }\n"
        "    }\n"
        "}\n"
    ),
    "j$/transition/TransitionValues.java": "package j$.transition; import android.view.View; import java.util.HashMap; import java.util.Map; public class TransitionValues { public final Map<String, Object> values = new HashMap<String, Object>(); public View view; }",
    "j$/transition/Visibility.java": "package j$.transition; public abstract class Visibility extends Transition {}",
    "j$/transition/Fade.java": "package j$.transition; public class Fade extends Visibility { public Fade() {} public Fade(int m) {} }",
    "j$/transition/ChangeBounds.java": "package j$.transition; public class ChangeBounds extends Transition {}",
    "j$/transition/TransitionSet.java": (
        "package j$.transition;\n"
        "import java.util.ArrayList;\n"
        "public class TransitionSet extends Transition {\n"
        "    public static final int ORDERING_TOGETHER = 0;\n"
        "    public static final int ORDERING_SEQUENTIAL = 1;\n"
        "    private ArrayList<Transition> mTransitions;\n"
        "    public TransitionSet addTransition(Transition t) {\n"
        "        if (t != null) {\n"
        "            if (mTransitions == null) mTransitions = new ArrayList<Transition>();\n"
        "            mTransitions.add(t);\n"
        "        }\n"
        "        return this;\n"
        "    }\n"
        "    public TransitionSet setOrdering(int o) { return this; }\n"
        "    @Override public TransitionSet setDuration(long d) { super.setDuration(d); return this; }\n"
        "    @Override public TransitionSet setStartDelay(long d) { super.setStartDelay(d); return this; }\n"
        "    @Override public TransitionSet setInterpolator(android.animation.TimeInterpolator i) { super.setInterpolator(i); return this; }\n"
        "    @Override public TransitionSet addListener(TransitionListener l) { super.addListener(l); return this; }\n"
        "    @Override public TransitionSet removeListener(TransitionListener l) { super.removeListener(l); return this; }\n"
        "    @Override void dispatchStart() {\n"
        "        super.dispatchStart();\n"
        "        if (mTransitions != null) {\n"
        "            for (int i = 0; i < mTransitions.size(); i++) mTransitions.get(i).dispatchStart();\n"
        "        }\n"
        "    }\n"
        "    @Override void dispatchEnd() {\n"
        "        if (mTransitions != null) {\n"
        "            for (int i = 0; i < mTransitions.size(); i++) mTransitions.get(i).dispatchEnd();\n"
        "        }\n"
        "        super.dispatchEnd();\n"
        "    }\n"
        "}\n"
    ),
    "j$/transition/AutoTransition.java": "package j$.transition; public class AutoTransition extends TransitionSet {}",
    "j$/transition/TransitionManager.java": (
        "package j$.transition;\n"
        "import android.os.Handler;\n"
        "import android.os.Looper;\n"
        "import android.view.ViewGroup;\n"
        "import java.util.WeakHashMap;\n"
        "public class TransitionManager {\n"
        "    private static final Handler sMainHandler = new Handler(Looper.getMainLooper());\n"
        "    private static final WeakHashMap<ViewGroup, PendingRun> sPending = new WeakHashMap<ViewGroup, PendingRun>();\n"
        "    private static final class PendingRun implements Runnable {\n"
        "        final ViewGroup root;\n"
        "        final Transition transition;\n"
        "        volatile boolean cancelled;\n"
        "        PendingRun(ViewGroup r, Transition t) { root = r; transition = t; }\n"
        "        @Override public void run() {\n"
        "            if (cancelled) return;\n"
        "            synchronized (sPending) {\n"
        "                if (cancelled || sPending.get(root) != this) return;\n"
        "                sPending.remove(root);\n"
        "            }\n"
        "            transition.dispatchStart();\n"
        "            if (!cancelled) transition.dispatchEnd();\n"
        "        }\n"
        "    }\n"
        "    public static void beginDelayedTransition(ViewGroup root) {\n"
        "        beginDelayedTransition(root, null);\n"
        "    }\n"
        "    public static void beginDelayedTransition(ViewGroup root, Transition t) {\n"
        "        if (root == null) return;\n"
        "        endTransitions(root);\n"
        "        if (t == null) return;\n"
        "        PendingRun pr = new PendingRun(root, t);\n"
        "        synchronized (sPending) {\n"
        "            sPending.put(root, pr);\n"
        "        }\n"
        "        sMainHandler.post(pr);\n"
        "    }\n"
        "    public static void endTransitions(ViewGroup root) {\n"
        "        if (root == null) return;\n"
        "        PendingRun prev;\n"
        "        synchronized (sPending) {\n"
        "            prev = sPending.remove(root);\n"
        "        }\n"
        "        if (prev != null) {\n"
        "            prev.cancelled = true;\n"
        "            sMainHandler.removeCallbacks(prev);\n"
        "        }\n"
        "    }\n"
        "}\n"
    ),
    "j$/view/ActionProviderVisibilityListener.java": "package j$.view; public interface ActionProviderVisibilityListener { void onActionProviderVisibilityChanged(boolean isVisible); }",
    "j$/view/ViewOverlay.java": "package j$.view; import android.graphics.drawable.Drawable; public class ViewOverlay { public void add(Drawable d) {} public void remove(Drawable d) {} public void clear() {} }",
    "j$/view/ViewGroupOverlay.java": "package j$.view; import android.view.View; public class ViewGroupOverlay extends ViewOverlay { public void add(View v) {} public void remove(View v) {} }",
    "j$/view/OnDrawListener.java": "package j$.view; public interface OnDrawListener { void onDraw(); }",
    "j$/view/OnWindowFocusChangeListener.java": "package j$.view; public interface OnWindowFocusChangeListener { void onWindowFocusChanged(boolean hasFocus); }",
    "j$/view/WindowId.java": "package j$.view; public class WindowId {}",
    "j$/view/accessibility/TouchExplorationStateChangeListener.java": "package j$.view.accessibility; public interface TouchExplorationStateChangeListener { void onTouchExplorationStateChanged(boolean enabled); }",
    "j$/view/accessibility/AccessibilityNodeProvider.java": "package j$.view.accessibility; import android.os.Bundle; import android.view.accessibility.AccessibilityNodeInfo; import java.util.List; public abstract class AccessibilityNodeProvider { public AccessibilityNodeInfo createAccessibilityNodeInfo(int id) { return null; } public boolean performAction(int id, int act, Bundle args) { return false; } public List<AccessibilityNodeInfo> findAccessibilityNodeInfosByText(String t, int id) { return null; } public AccessibilityNodeInfo findFocus(int focus) { return null; } }",
    "j$/view/accessibility/CollectionInfo.java": "package j$.view.accessibility; public final class CollectionInfo { private final int r, c; private final boolean h; private CollectionInfo(int r, int c, boolean h) { this.r=r; this.c=c; this.h=h; } public static CollectionInfo obtain(int r, int c, boolean h) { return new CollectionInfo(r,c,h); } public static CollectionInfo obtain(int r, int c, boolean h, int m) { return new CollectionInfo(r,c,h); } public int getRowCount() { return r; } public int getColumnCount() { return c; } public boolean isHierarchical() { return h; } }",
    "j$/view/accessibility/CollectionItemInfo.java": "package j$.view.accessibility; public final class CollectionItemInfo { private final int ri, rs, ci, cs; private final boolean h; private CollectionItemInfo(int ri, int rs, int ci, int cs, boolean h) { this.ri=ri; this.rs=rs; this.ci=ci; this.cs=cs; this.h=h; } public static CollectionItemInfo obtain(int ri, int rs, int ci, int cs, boolean h) { return new CollectionItemInfo(ri,rs,ci,cs,h); } public static CollectionItemInfo obtain(int ri, int rs, int ci, int cs, boolean h, boolean s) { return new CollectionItemInfo(ri,rs,ci,cs,h); } public int getRowIndex() { return ri; } public int getRowSpan() { return rs; } public int getColumnIndex() { return ci; } public int getColumnSpan() { return cs; } public boolean isHeading() { return h; } }",
    "j$/view/accessibility/RangeInfo.java": "package j$.view.accessibility; public final class RangeInfo { private final float mn, mx, cur; private RangeInfo(float mn, float mx, float cur) { this.mn=mn; this.mx=mx; this.cur=cur; } public static RangeInfo obtain(int t, float min, float max, float cur) { return new RangeInfo(min,max,cur); } public float getMin() { return mn; } public float getMax() { return mx; } public float getCurrent() { return cur; } }",
    "j$/view/accessibility/CaptioningManager.java": "package j$.view.accessibility; import java.util.Locale; public class CaptioningManager { public static final class CaptionStyle { public int foregroundColor; public int backgroundColor; public int edgeType; public int edgeColor; public int windowColor; public android.graphics.Typeface getTypeface() { return null; } public boolean hasForegroundColor() { return false; } public boolean hasBackgroundColor() { return false; } public boolean hasEdgeType() { return false; } public boolean hasEdgeColor() { return false; } public boolean hasWindowColor() { return false; } } public static abstract class CaptioningChangeListener { public void onEnabledChanged(boolean e) {} public void onUserStyleChanged(CaptionStyle s) {} public void onLocaleChanged(Locale l) {} public void onFontScaleChanged(float f) {} } public boolean isEnabled() { return false; } public float getFontScale() { return 1.0f; } public Locale getLocale() { return Locale.getDefault(); } public CaptionStyle getUserStyle() { return new CaptionStyle(); } public void addCaptioningChangeListener(CaptioningChangeListener l) {} public void removeCaptioningChangeListener(CaptioningChangeListener l) {} }",
    "j$/view/textservice/SentenceSuggestionsInfo.java": "package j$.view.textservice; import android.view.textservice.SuggestionsInfo; public final class SentenceSuggestionsInfo { public int getSuggestionsCount() { return 0; } public SuggestionsInfo getSuggestionsInfoAt(int i) { return null; } public int getOffsetAt(int i) { return 0; } public int getLengthAt(int i) { return 0; } }",
    "j$/webkit/JavascriptInterface.java": "package j$.webkit; import java.lang.annotation.*; @Retention(RetentionPolicy.RUNTIME) @Target({ElementType.METHOD}) public @interface JavascriptInterface {}",
    "j$/webkit/WebViewFindListener.java": "package j$.webkit; public interface WebViewFindListener { void onFindResultReceived(int active, int count, boolean done); }",
    "j$/widget/AutoCompleteOnDismissListener.java": "package j$.widget; public interface AutoCompleteOnDismissListener { void onDismiss(); }",
}
for rel, code in stub_classes.items():
    add(rel, code)

# =========================================================================
# 8. j$.AndroidIcsCompat — ALL 293 missing API 16-19 methods & 6 missing fields!
# =========================================================================
add("j$/AndroidIcsCompat.java", """
package j$;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.animation.*;
import android.app.*;
import android.app.admin.DevicePolicyManager;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.bluetooth.BluetoothDevice;
import android.content.*;
import android.content.pm.*;
import android.content.res.Configuration;
import android.database.Cursor;
import android.database.sqlite.SQLiteClosable;
import android.database.sqlite.SQLiteDatabase;
import android.graphics.*;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.location.Location;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.net.ConnectivityManager;
import android.net.Uri;
import android.nfc.*;
import android.os.*;
import android.text.TextUtils;
import android.util.DisplayMetrics;
import android.view.*;
import android.view.accessibility.*;
import android.view.textservice.SpellCheckerSession;
import android.view.textservice.TextInfo;
import android.webkit.WebSettings;
import android.widget.*;
import java.io.File;
import java.io.FileNotFoundException;
import java.net.InetSocketAddress;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONArray;
import org.json.JSONObject;

public final class AndroidIcsCompat {
    private static final AtomicInteger sNextViewId = new AtomicInteger(100000);
    private AndroidIcsCompat() {}

    // --- Java 7 / stdlib ---
    public static int boolCompare(boolean x, boolean y) { return (x == y) ? 0 : (x ? 1 : -1); }
    public static boolean isSurrogate(char ch) { return ch >= '\\uD800' && ch <= '\\uDFFF'; }
    public static int intCompare(int x, int y) { return (x < y) ? -1 : ((x == y) ? 0 : 1); }
    public static int longCompare(long x, long y) { return (x < y) ? -1 : ((x == y) ? 0 : 1); }
    public static String lineSeparator() { return "\\n"; }
    public static Throwable[] getSuppressed(Throwable t) { return new Throwable[0]; }
    public static String getHostString(InetSocketAddress addr) {
        if (addr == null) return "";
        String h = addr.getHostName();
        return h != null ? h : "";
    }
    public static <T> Iterator<T> emptyIterator() { return Collections.<T>emptyList().iterator(); }
    public static JSONArray newJSONArray(Object array) { return new JSONArray(); }
    public static Object jsonArrayRemove(JSONArray a, int idx) {
        if (a == null || idx < 0 || idx >= a.length()) return null;
        return a.opt(idx);
    }
    public static Object jsonObjectWrap(Object o) { return o == null ? JSONObject.NULL : o; }

    // --- Missing API 16-19 fields ---
    public static int getLastTrimLevel(ActivityManager.RunningAppProcessInfo info) { return 0; }
    public static Bundle getNotificationExtras(Notification n) { return new Bundle(); }
    public static String getParentActivityName(ActivityInfo ai) { return null; }
    public static int[] getRequestedPermissionsFlags(PackageInfo pi) { return null; }
    public static int getDensityDpi(Configuration c) {
        try {
            DisplayMetrics dm = android.content.res.Resources.getSystem().getDisplayMetrics();
            if (dm != null && dm.densityDpi > 0) return dm.densityDpi;
        } catch (Throwable ignored) {}
        return DisplayMetrics.DENSITY_DEFAULT;
    }
    public static WebSettings.LayoutAlgorithm getTextAutosizing() { return WebSettings.LayoutAlgorithm.NORMAL; }

    // --- AccessibilityServiceInfo / Animation ---
    public static int getCapabilities(AccessibilityServiceInfo i) { return 0; }
    public static void addPauseListener(Animator a, j$.animation.AnimatorPauseListener l) {}
    public static boolean isPaused(Animator a) { return false; }
    public static void pause(Animator a) {}
    public static void resume(Animator a) {}
    public static void enableTransitionType(LayoutTransition lt, int type) {}
    public static void setAutoCancel(ObjectAnimator oa, boolean cancel) {}

    // --- Activity / ActivityManager / Keyguard / Notification / PendingIntent / DPM / AppWidget ---
    public static void finishAffinity(Activity a) { if (a != null) a.finish(); }
    public static Intent getParentActivityIntent(Activity a) { return null; }
    public static boolean isDestroyed(Activity a) { return a == null || a.isFinishing(); }
    public static boolean navigateUpTo(Activity a, Intent i) { if (a != null) a.finish(); return true; }
    public static void reportFullyDrawn(Activity a) {}
    public static boolean shouldUpRecreateTask(Activity a, Intent i) { return false; }
    public static void startActivity(Activity a, Intent i, Bundle b) { if (a != null) a.startActivity(i); }
    public static void startActivityForResult(Activity a, Intent i, int r, Bundle b) { if (a != null) a.startActivityForResult(i, r); }
    public static void startIntentSender(Activity a, IntentSender s, Intent f, int fm, int fv, int e, Bundle b) throws IntentSender.SendIntentException {
        if (a != null) a.startIntentSender(s, f, fm, fv, e);
    }
    public static void startIntentSenderForResult(Activity a, IntentSender s, int r, Intent f, int fm, int fv, int e, Bundle b) throws IntentSender.SendIntentException {
        if (a != null) a.startIntentSenderForResult(s, r, f, fm, fv, e);
    }
    public static boolean clearApplicationUserData(ActivityManager am) { return false; }
    public static void getMyMemoryState(ActivityManager.RunningAppProcessInfo out) {
        if (out != null) out.importance = ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND;
    }
    private static Boolean sIsLowRam;
    public static boolean isLowRamDevice(ActivityManager am) {
        // Activate Chrome's built-in low-RAM mode on Android 4.0-4.4 and <= 2GB Android 5.0-6.0 devices!
        Boolean cached = sIsLowRam;
        if (cached != null) return cached.booleanValue();
        boolean low = (Build.VERSION.SDK_INT <= 19);
        if (!low) {
            java.io.BufferedReader br = null;
            try {
                br = new java.io.BufferedReader(new java.io.FileReader("/proc/meminfo"), 512);
                String line;
                while ((line = br.readLine()) != null) {
                    if (line.startsWith("MemTotal:")) {
                        long kb = 0L;
                        boolean seenDigit = false;
                        for (int i = 9; i < line.length(); i++) {
                            char c = line.charAt(i);
                            if (c >= '0' && c <= '9') {
                                kb = kb * 10L + (c - '0');
                                seenDigit = true;
                            } else if (seenDigit) {
                                break;
                            }
                        }
                        if (seenDigit) {
                            low = (kb <= 2200000L);
                        }
                        break;
                    }
                }
            } catch (Throwable ignored) {
                low = true;
            } finally {
                if (br != null) try { br.close(); } catch (Throwable ignored) {}
            }
        }
        sIsLowRam = Boolean.valueOf(low);
        return low;
    }
    public static void startActivity(Context c, Intent i, Bundle b) {
        if (c == null) return;
        // Unwrap Application (NR5 overrides startActivity(Intent) -> startActivity(Intent, Bundle)!)
        if (c instanceof Application) {
            Context base = ((Application) c).getBaseContext();
            if (base != null) {
                base.startActivity(i);
                return;
            }
        }
        c.startActivity(i);
    }
    public static void startActivities(Context c, Intent[] intents, Bundle b) { if (c != null) c.startActivities(intents); }
    public static void startIntentSender(Context c, IntentSender s, Intent f, int fm, int fv, int e, Bundle b) throws IntentSender.SendIntentException {
        if (c != null) c.startIntentSender(s, f, fm, fv, e);
    }
    public static boolean isKeyguardLocked(KeyguardManager km) { return km != null && km.inKeyguardRestrictedInputMode(); }
    private static volatile boolean sKmSecInit;
    private static java.lang.reflect.Method sKmIsSec;
    public static boolean isKeyguardSecure(KeyguardManager km) {
        if (km != null && Build.VERSION.SDK_INT >= 16) {
            if (!sKmSecInit) {
                try { sKmIsSec = KeyguardManager.class.getMethod("isKeyguardSecure"); } catch (Throwable ignored) {}
                sKmSecInit = true;
            }
            if (sKmIsSec != null) try { return Boolean.TRUE.equals(sKmIsSec.invoke(km)); } catch (Throwable ignored) {}
        }
        return false;
    }
    private static volatile boolean sNbReflectInit;
    private static java.lang.reflect.Method sNbAddAct, sNbBuild, sNbSetPrio, sNbSetShowWhen, sNbSetSubText;
    private static void initNbReflect() {
        if (sNbReflectInit) return;
        if (Build.VERSION.SDK_INT >= 16) {
            try { sNbAddAct = Notification.Builder.class.getMethod("addAction", int.class, CharSequence.class, PendingIntent.class); } catch (Throwable ignored) {}
            try { sNbBuild = Notification.Builder.class.getMethod("build"); } catch (Throwable ignored) {}
            try { sNbSetPrio = Notification.Builder.class.getMethod("setPriority", int.class); } catch (Throwable ignored) {}
            try { sNbSetSubText = Notification.Builder.class.getMethod("setSubText", CharSequence.class); } catch (Throwable ignored) {}
        }
        if (Build.VERSION.SDK_INT >= 17) {
            try { sNbSetShowWhen = Notification.Builder.class.getMethod("setShowWhen", boolean.class); } catch (Throwable ignored) {}
        }
        sNbReflectInit = true;
    }
    public static Notification.Builder addAction(Notification.Builder b, int icon, CharSequence title, PendingIntent pi) {
        if (b != null && Build.VERSION.SDK_INT >= 16) {
            initNbReflect();
            if (sNbAddAct != null) try { sNbAddAct.invoke(b, Integer.valueOf(icon), title, pi); } catch (Throwable ignored) {}
        }
        return b;
    }
    @SuppressWarnings("deprecation")
    public static Notification build(Notification.Builder b) {
        if (b == null) return new Notification();
        if (Build.VERSION.SDK_INT >= 16) {
            initNbReflect();
            if (sNbBuild != null) try { return (Notification) sNbBuild.invoke(b); } catch (Throwable ignored) {}
        }
        return b.getNotification();
    }
    public static Notification.Builder setExtras(Notification.Builder b, Bundle e) { return b; }
    public static Notification.Builder setPriority(Notification.Builder b, int p) {
        if (b != null && Build.VERSION.SDK_INT >= 16) {
            initNbReflect();
            if (sNbSetPrio != null) try { sNbSetPrio.invoke(b, Integer.valueOf(p)); } catch (Throwable ignored) {}
        }
        return b;
    }
    public static Notification.Builder setShowWhen(Notification.Builder b, boolean s) {
        if (b != null && Build.VERSION.SDK_INT >= 17) {
            initNbReflect();
            if (sNbSetShowWhen != null) try { sNbSetShowWhen.invoke(b, Boolean.valueOf(s)); } catch (Throwable ignored) {}
        }
        return b;
    }
    public static Notification.Builder setStyle(Notification.Builder b, j$.app.NotificationStyle s) { return b; }
    public static Notification.Builder setSubText(Notification.Builder b, CharSequence t) {
        if (b != null && Build.VERSION.SDK_INT >= 16) {
            initNbReflect();
            if (sNbSetSubText != null) try { sNbSetSubText.invoke(b, t); } catch (Throwable ignored) {}
        }
        return b;
    }
    public static Notification.Builder setUsesChronometer(Notification.Builder b, boolean u) { return b; }
    private static int fixPendingIntentReq(int req) {
        if (Build.VERSION.SDK_INT < 23) {
            // Mix Process.myUid() into requestCode on API < 23 so Android 4.0-4.4
            // ActivityManagerService.mIntentSenderRecords (keyed by packageName+req+intent, NOT uid!)
            // never returns a stale PendingIntentRecord from a previous installation's UID
            // (which causes SecurityException: Permission Denial ... not exported from uid X on widget tap!).
            return req ^ (android.os.Process.myUid() * 31);
        }
        return req;
    }
    private static int fixPendingIntentFlags(int flags) {
        if (Build.VERSION.SDK_INT < 23) {
            // Strip API 23+ FLAG_IMMUTABLE (0x04000000) and API 31+ FLAG_MUTABLE (0x02000000).
            flags &= ~0x06000000;
        }
        return flags;
    }
    public static PendingIntent getActivity(Context c, int req, Intent i, int flags) {
        return PendingIntent.getActivity(c, fixPendingIntentReq(req), i, fixPendingIntentFlags(flags));
    }
    public static PendingIntent getActivity(Context c, int req, Intent i, int flags, Bundle b) {
        int r = fixPendingIntentReq(req);
        int f = fixPendingIntentFlags(flags);
        if (Build.VERSION.SDK_INT >= 16 && b != null) {
            try {
                java.lang.reflect.Method m = PendingIntent.class.getMethod(
                        "getActivity", Context.class, int.class, Intent.class, int.class, Bundle.class);
                return (PendingIntent) m.invoke(null, c, Integer.valueOf(r), i, Integer.valueOf(f), b);
            } catch (Throwable ignored) {}
        }
        return PendingIntent.getActivity(c, r, i, f);
    }
    public static PendingIntent getBroadcast(Context c, int req, Intent i, int flags) {
        return PendingIntent.getBroadcast(c, fixPendingIntentReq(req), i, fixPendingIntentFlags(flags));
    }
    public static PendingIntent getService(Context c, int req, Intent i, int flags) {
        return PendingIntent.getService(c, fixPendingIntentReq(req), i, fixPendingIntentFlags(flags));
    }
    public static String getCreatorPackage(PendingIntent pi) { return pi != null ? pi.getTargetPackage() : null; }
    public static boolean isDeviceOwnerApp(DevicePolicyManager dpm, String pkg) { return false; }
    private static volatile boolean sAwmOptsInit;
    private static java.lang.reflect.Method sAwmGetOpts;
    public static Bundle getAppWidgetOptions(AppWidgetManager m, int id) {
        Bundle b = null;
        if (m != null && Build.VERSION.SDK_INT >= 16) {
            if (!sAwmOptsInit) {
                try {
                    sAwmGetOpts = AppWidgetManager.class.getMethod("getAppWidgetOptions", int.class);
                } catch (Throwable ignored) {}
                sAwmOptsInit = true;
            }
            if (sAwmGetOpts != null) {
                try { b = (Bundle) sAwmGetOpts.invoke(m, Integer.valueOf(id)); } catch (Throwable ignored) {}
            }
        }
        if (b == null) b = new Bundle();
        if (b.getInt("appWidgetMinWidth", 0) <= 0 && b.getInt("appWidgetMaxWidth", 0) <= 0) {
            b.putInt("appWidgetMinWidth", 260);
            b.putInt("appWidgetMaxWidth", 320);
            b.putInt("appWidgetMinHeight", 60);
            b.putInt("appWidgetMaxHeight", 110);
        }
        return b;
    }
    public static void onAppWidgetOptionsChanged(AppWidgetProvider p, Context c, AppWidgetManager m, int id, Bundle o) {}

    public static void windowAddFlags(Window w, int flags) {
        if (w == null) return;
        if (Build.VERSION.SDK_INT < 21) {
            // 0x80000000 = FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS (API 21+), repurposed by HTC/LG/CM11 4.4 ROMs
            // as FLAG_PREVENT_POWER_KEY -> throws SecurityException (android.permission.PREVENT_POWER_KEY)!
            flags &= ~0x80000000;
            if (Build.VERSION.SDK_INT < 19) {
                flags &= ~(0x04000000 | 0x08000000);
            }
            if (flags == 0) return;
        }
        try { w.addFlags(flags); } catch (SecurityException ignored) {}
    }
    public static void windowSetFlags(Window w, int flags, int mask) {
        if (w == null) return;
        if (Build.VERSION.SDK_INT < 21) {
            flags &= ~0x80000000;
            mask  &= ~0x80000000;
            if (Build.VERSION.SDK_INT < 19) {
                flags &= ~(0x04000000 | 0x08000000);
                mask  &= ~(0x04000000 | 0x08000000);
            }
            if (mask == 0) return;
        }
        try { w.setFlags(flags, mask); } catch (SecurityException ignored) {}
    }
    public static void windowClearFlags(Window w, int flags) {
        if (w == null) return;
        if (Build.VERSION.SDK_INT < 21) {
            flags &= ~0x80000000;
            if (Build.VERSION.SDK_INT < 19) {
                flags &= ~(0x04000000 | 0x08000000);
            }
            if (flags == 0) return;
        }
        try { w.clearFlags(flags); } catch (SecurityException ignored) {}
    }
    public static int getType(BluetoothDevice d) { return 0; }

    // --- Content / ClipData / Context / Intent / Configuration / SQLite ---
    public static CharSequence coerceToStyledText(ClipData.Item item, Context ctx) { return item != null ? item.coerceToText(ctx) : ""; }
    public static String getHtmlText(ClipData.Item item) { return null; }
    public static ClipData newHtmlText(CharSequence label, CharSequence text, String html) { return ClipData.newPlainText(label, text); }
    public static Bundle call(ContentProviderClient c, String m, String a, Bundle e) { return null; }
    public static Cursor query(ContentProviderClient c, Uri u, String[] p, String s, String[] sa, String so, j$.os.CancellationSignal cs) throws RemoteException {
        return c != null ? c.query(u, p, s, sa, so) : null;
    }
    public static ContentProviderClient acquireUnstableContentProviderClient(ContentResolver cr, Uri u) {
        return cr != null ? cr.acquireContentProviderClient(u) : null;
    }
    public static ParcelFileDescriptor openFileDescriptor(ContentResolver cr, Uri u, String mode, j$.os.CancellationSignal cs) throws FileNotFoundException {
        return cr != null ? cr.openFileDescriptor(u, mode) : null;
    }
    private static volatile boolean sApi16ContentInit;
    private static java.lang.reflect.Method sCrTakePerm, sCtxExtCacheDirs, sCtxExtFilesDirs, sIntentGetClip, sIntentSetClip, sDbSetFk;
    private static void initApi16ContentReflect() {
        if (sApi16ContentInit) return;
        if (Build.VERSION.SDK_INT >= 16) {
            try { sIntentGetClip = Intent.class.getMethod("getClipData"); } catch (Throwable ignored) {}
            try { sIntentSetClip = Intent.class.getMethod("setClipData", ClipData.class); } catch (Throwable ignored) {}
            try { sDbSetFk = SQLiteDatabase.class.getMethod("setForeignKeyConstraintsEnabled", boolean.class); } catch (Throwable ignored) {}
        }
        if (Build.VERSION.SDK_INT >= 19) {
            try { sCrTakePerm = ContentResolver.class.getMethod("takePersistableUriPermission", Uri.class, int.class); } catch (Throwable ignored) {}
            try { sCtxExtCacheDirs = Context.class.getMethod("getExternalCacheDirs"); } catch (Throwable ignored) {}
            try { sCtxExtFilesDirs = Context.class.getMethod("getExternalFilesDirs", String.class); } catch (Throwable ignored) {}
        }
        sApi16ContentInit = true;
    }
    public static void takePersistableUriPermission(ContentResolver cr, Uri u, int flags) {
        if (cr != null && u != null && Build.VERSION.SDK_INT >= 19) {
            initApi16ContentReflect();
            if (sCrTakePerm != null) try { sCrTakePerm.invoke(cr, u, Integer.valueOf(flags)); } catch (Throwable ignored) {}
        }
    }
    private static volatile boolean sCreateCfgInit;
    private static java.lang.reflect.Method sCreateCfgCtx;
    public static Context createConfigurationContext(Context ctx, Configuration cfg) {
        if (ctx == null) return null;
        if (Build.VERSION.SDK_INT >= 17 && cfg != null) {
            if (!sCreateCfgInit) {
                try { sCreateCfgCtx = Context.class.getMethod("createConfigurationContext", Configuration.class); } catch (Throwable ignored) {}
                sCreateCfgInit = true;
            }
            if (sCreateCfgCtx != null) {
                try { return (Context) sCreateCfgCtx.invoke(ctx, cfg); } catch (Throwable ignored) {}
            }
        }
        Context cur = ctx;
        while (cur instanceof ContextWrapper) {
            Context base = ((ContextWrapper) cur).getBaseContext();
            if (base == null || base == cur) break;
            cur = base;
        }
        return cur;
    }
    public static File[] getExternalCacheDirs(Context ctx) {
        if (ctx != null && Build.VERSION.SDK_INT >= 19) {
            initApi16ContentReflect();
            if (sCtxExtCacheDirs != null) {
                try {
                    File[] res = (File[]) sCtxExtCacheDirs.invoke(ctx);
                    if (res != null) return res;
                } catch (Throwable ignored) {}
            }
        }
        File f = ctx != null ? ctx.getExternalCacheDir() : null;
        return f != null ? new File[]{f} : new File[0];
    }
    public static File[] getExternalFilesDirs(Context ctx, String type) {
        if (ctx != null && Build.VERSION.SDK_INT >= 19) {
            initApi16ContentReflect();
            if (sCtxExtFilesDirs != null) {
                try {
                    File[] res = (File[]) sCtxExtFilesDirs.invoke(ctx, type);
                    if (res != null) return res;
                } catch (Throwable ignored) {}
            }
        }
        File f = ctx != null ? ctx.getExternalFilesDir(type) : null;
        return f != null ? new File[]{f} : new File[0];
    }
    public static ClipData getClipData(Intent i) {
        if (i != null && Build.VERSION.SDK_INT >= 16) {
            initApi16ContentReflect();
            if (sIntentGetClip != null) try { return (ClipData) sIntentGetClip.invoke(i); } catch (Throwable ignored) {}
        }
        return null;
    }
    public static void setClipData(Intent i, ClipData cd) {
        if (i != null && Build.VERSION.SDK_INT >= 16) {
            initApi16ContentReflect();
            if (sIntentSetClip != null) try { sIntentSetClip.invoke(i, cd); } catch (Throwable ignored) {}
        }
    }
    public static String normalizeMimeType(String type) { return type != null ? type.trim().toLowerCase(Locale.US) : null; }
    public static int getLayoutDirection(Configuration c) { return 0; }
    public static void setLocale(Configuration c, Locale l) { if (c != null) c.locale = l; }
    public static void close(SQLiteClosable c) { if (c != null) c.releaseReference(); }
    public static void setForeignKeyConstraintsEnabled(SQLiteDatabase db, boolean enabled) {
        if (db != null && Build.VERSION.SDK_INT >= 16) {
            initApi16ContentReflect();
            if (sDbSetFk != null) try { sDbSetFk.invoke(db, Boolean.valueOf(enabled)); } catch (Throwable ignored) {}
        }
    }

    // --- Graphics / Bitmap / Paint / Path / SurfaceTexture / Drawable ---
    public static Bitmap createBitmap(DisplayMetrics dm, int w, int h, Bitmap.Config cfg) { return Bitmap.createBitmap(w, h, cfg); }
    public static int getAllocationByteCount(Bitmap b) { return b != null ? b.getByteCount() : 0; }
    public static void reconfigure(Bitmap b, int w, int h, Bitmap.Config cfg) {}
    public static void setPremultiplied(Bitmap b, boolean p) {}
    public static Locale getTextLocale(Paint p) { return Locale.getDefault(); }
    public static void setTextLocale(Paint p, Locale l) {}
    public static boolean op(Path p, Path other, j$.graphics.PathOp op) { return false; }
    public static boolean op(Path p, Path p1, Path p2, j$.graphics.PathOp op) { return false; }
    // --- Android 4.0-4.2 GLES20Canvas UnsupportedOperationException guards (fixes TabThumbnailView / Tab Switcher crash!) ---
    public static boolean clipPath(Canvas c, Path p) {
        if (c == null || p == null) return false;
        try { return c.clipPath(p); } catch (UnsupportedOperationException e) {
            RectF r = new RectF(); p.computeBounds(r, true);
            return !r.isEmpty() ? c.clipRect(r) : true;
        }
    }
    public static boolean clipPath(Canvas c, Path p, Region.Op op) {
        if (c == null || p == null) return false;
        try { return c.clipPath(p, op); } catch (UnsupportedOperationException e) {
            if (op == Region.Op.INTERSECT || op == Region.Op.REPLACE) {
                RectF r = new RectF(); p.computeBounds(r, true);
                if (!r.isEmpty()) try { return c.clipRect(r, op); } catch (UnsupportedOperationException ignored) {}
            }
            return true;
        }
    }
    public static boolean clipRect(Canvas c, float l, float t, float r, float b, Region.Op op) {
        if (c == null) return false;
        try { return c.clipRect(l, t, r, b, op); } catch (UnsupportedOperationException e) { return true; }
    }
    public static boolean clipRect(Canvas c, Rect r, Region.Op op) {
        if (c == null || r == null) return false;
        try { return c.clipRect(r, op); } catch (UnsupportedOperationException e) { return true; }
    }
    public static boolean clipRect(Canvas c, RectF r, Region.Op op) {
        if (c == null || r == null) return false;
        try { return c.clipRect(r, op); } catch (UnsupportedOperationException e) { return true; }
    }
    public static void drawPicture(Canvas c, Picture p) {
        if (c != null && p != null) try { c.drawPicture(p); } catch (UnsupportedOperationException ignored) {}
    }
    public static void drawPicture(Canvas c, Picture p, Rect dst) {
        if (c != null && p != null) try { c.drawPicture(p, dst); } catch (UnsupportedOperationException ignored) {}
    }
    public static void drawPicture(Canvas c, Picture p, RectF dst) {
        if (c != null && p != null) try { c.drawPicture(p, dst); } catch (UnsupportedOperationException ignored) {}
    }
    @SuppressWarnings("deprecation")
    public static void drawPosText(Canvas c, String text, float[] pos, Paint paint) {
        if (c != null) try { c.drawPosText(text, pos, paint); } catch (UnsupportedOperationException ignored) {}
    }
    @SuppressWarnings("deprecation")
    public static void drawPosText(Canvas c, char[] text, int index, int count, float[] pos, Paint paint) {
        if (c != null) try { c.drawPosText(text, index, count, pos, paint); } catch (UnsupportedOperationException ignored) {}
    }
    public static void drawTextOnPath(Canvas c, String text, Path path, float hOffset, float vOffset, Paint paint) {
        if (c != null) try { c.drawTextOnPath(text, path, hOffset, vOffset, paint); } catch (UnsupportedOperationException ignored) {}
    }
    public static void drawTextOnPath(Canvas c, char[] text, int index, int count, Path path, float hOffset, float vOffset, Paint paint) {
        if (c != null) try { c.drawTextOnPath(text, index, count, path, hOffset, vOffset, paint); } catch (UnsupportedOperationException ignored) {}
    }
    public static void drawVertices(Canvas c, Canvas.VertexMode mode, int vertexCount, float[] verts, int vertOffset, float[] texs, int texOffset, int[] colors, int colorOffset, short[] indices, int indexOffset, int indexCount, Paint paint) {
        if (c != null) try { c.drawVertices(mode, vertexCount, verts, vertOffset, texs, texOffset, colors, colorOffset, indices, indexOffset, indexCount, paint); } catch (UnsupportedOperationException ignored) {}
    }
    private static volatile boolean sStGlInit;
    private static java.lang.reflect.Method sStAttachGl, sStDetachGl;
    private static void initStGlReflect() {
        if (sStGlInit) return;
        if (Build.VERSION.SDK_INT >= 16) {
            try { sStAttachGl = SurfaceTexture.class.getMethod("attachToGLContext", int.class); } catch (Throwable ignored) {}
            try { sStDetachGl = SurfaceTexture.class.getMethod("detachFromGLContext"); } catch (Throwable ignored) {}
        }
        sStGlInit = true;
    }
    public static void attachToGLContext(SurfaceTexture st, int texName) {
        if (st != null && Build.VERSION.SDK_INT >= 16) {
            initStGlReflect();
            if (sStAttachGl != null) try { sStAttachGl.invoke(st, Integer.valueOf(texName)); } catch (Throwable ignored) {}
        }
    }
    public static void detachFromGLContext(SurfaceTexture st) {
        if (st != null && Build.VERSION.SDK_INT >= 16) {
            initStGlReflect();
            if (sStDetachGl != null) try { sStDetachGl.invoke(st); } catch (Throwable ignored) {}
        }
    }
    public static int getAlpha(Drawable d) { return 255; }
    public static boolean isAutoMirrored(Drawable d) { return false; }
    public static void setAutoMirrored(Drawable d, boolean m) {}
    public static void setColors(GradientDrawable gd, int[] colors) {
        if (gd != null && colors != null && colors.length > 0) gd.setColor(colors[0]);
    }
    public static void initGradientDrawable(GradientDrawable gd) {
        // API 15 bug: GradientDrawable.mFillPaint defaults to Color.BLACK (0xFF000000) instead of transparent
        // until setColor() is called (fixed in API 16). Resetting to 0 fixes solid-black ButtonCompat pills!
        if (gd != null) gd.setColor(0);
    }
    private static float sDensity;
    private static float getDensity() {
        float d = sDensity;
        if (d <= 0f) {
            d = android.content.res.Resources.getSystem().getDisplayMetrics().density;
            if (d <= 0f) d = 1f;
            sDensity = d;
        }
        return d;
    }
    private static float clampPillRadius(float r) {
        // API 15 Skia addRoundRect clamps rx and ry independently when radius >> height/2 (e.g. 100dp),
        // stretching pill buttons into football ovals. Clamping to 28dp keeps 56dp Search pills full semicircles!
        float maxR = 28f * getDensity();
        return r > maxR ? maxR : r;
    }
    public static void setCornerRadius(GradientDrawable gd, float radius) {
        if (gd != null) gd.setCornerRadius(clampPillRadius(radius));
    }
    public static void setCornerRadii(GradientDrawable gd, float[] radii) {
        if (gd == null) return;
        if (radii == null) { gd.setCornerRadii(null); return; }
        float maxR = 28f * getDensity();
        float[] copy = new float[radii.length];
        for (int i = 0; i < radii.length; i++) copy[i] = radii[i] > maxR ? maxR : radii[i];
        gd.setCornerRadii(copy);
    }
    private static final class TranslucentDrawableWrapper extends Drawable implements Drawable.Callback {
        private final Drawable mInner;
        TranslucentDrawableWrapper(Drawable inner) {
            mInner = inner;
            mInner.setCallback(this);
        }
        @Override public void draw(Canvas canvas) {
            if (!canvas.isHardwareAccelerated()) {
                canvas.drawColor(0, android.graphics.PorterDuff.Mode.CLEAR);
            }
            mInner.draw(canvas);
        }
        @Override public void setAlpha(int alpha) { mInner.setAlpha(alpha); }
        @Override public void setColorFilter(ColorFilter cf) { mInner.setColorFilter(cf); }
        @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
        @Override public void setBounds(int l, int t, int r, int b) { super.setBounds(l, t, r, b); mInner.setBounds(l, t, r, b); }
        @Override public void setBounds(Rect bounds) { super.setBounds(bounds); mInner.setBounds(bounds); }
        @Override protected void onBoundsChange(Rect bounds) { mInner.setBounds(bounds); }
        @Override public boolean getPadding(Rect padding) { return mInner.getPadding(padding); }
        @Override public int getIntrinsicWidth() { return mInner.getIntrinsicWidth(); }
        @Override public int getIntrinsicHeight() { return mInner.getIntrinsicHeight(); }
        @Override public int getMinimumWidth() { return mInner.getMinimumWidth(); }
        @Override public int getMinimumHeight() { return mInner.getMinimumHeight(); }
        @Override public boolean isStateful() { return mInner.isStateful(); }
        @Override public boolean setState(int[] stateSet) { return mInner.setState(stateSet); }
        @Override public int[] getState() { return mInner.getState(); }
        @Override public boolean setVisible(boolean visible, boolean restart) {
            return super.setVisible(visible, restart) || mInner.setVisible(visible, restart);
        }
        @Override public void setDither(boolean dither) { mInner.setDither(dither); }
        @Override public void setFilterBitmap(boolean filter) { mInner.setFilterBitmap(filter); }
        @Override public Drawable mutate() { mInner.mutate(); return this; }
        @Override public void invalidateDrawable(Drawable who) { invalidateSelf(); }
        @Override public void scheduleDrawable(Drawable who, Runnable what, long when) { scheduleSelf(what, when); }
        @Override public void unscheduleDrawable(Drawable who, Runnable what) { unscheduleSelf(what); }
    }
    public static void setBackgroundDrawable(PopupWindow pw, Drawable d) {
        if (pw == null) return;
        if (pw instanceof j$.widget.IcsOverlayPopupWindow || Build.VERSION.SDK_INT >= 16) {
            pw.setBackgroundDrawable(d);
            return;
        }
        Drawable src = d != null ? d : new android.graphics.drawable.ColorDrawable(0);
        if (src instanceof TranslucentDrawableWrapper) {
            pw.setBackgroundDrawable(src);
        } else {
            pw.setBackgroundDrawable(new TranslucentDrawableWrapper(src));
        }
    }

    // --- Location / Audio / Connectivity / Uri / NFC ---
    public static long getElapsedRealtimeNanos(Location l) { return SystemClock.elapsedRealtime() * 1000000L; }
    public static boolean isFromMockProvider(Location l) { return false; }
    public static void dispatchMediaKeyEvent(AudioManager am, KeyEvent ev) {}
    private static volatile boolean sAmPropInit;
    private static java.lang.reflect.Method sAmGetProperty;
    public static String getProperty(AudioManager am, String key) {
        if (am != null && key != null && Build.VERSION.SDK_INT >= 17) {
            if (!sAmPropInit) {
                try { sAmGetProperty = AudioManager.class.getMethod("getProperty", String.class); } catch (Throwable ignored) {}
                sAmPropInit = true;
            }
            if (sAmGetProperty != null) {
                try {
                    String v = (String) sAmGetProperty.invoke(am, key);
                    if (v != null && v.length() > 0) return v;
                } catch (Throwable ignored) {}
            }
        }
        if ("android.media.property.OUTPUT_SAMPLE_RATE".equals(key)) return "44100";
        if ("android.media.property.OUTPUT_FRAMES_PER_BUFFER".equals(key)) return "512";
        return null;
    }
    public static boolean getTimestamp(AudioTrack at, j$.media.AudioTimestamp ts) {
        if (at == null || ts == null) return false;
        try {
            ts.framePosition = ((long) at.getPlaybackHeadPosition()) & 0xFFFFFFFFL;
            ts.nanoTime = System.nanoTime();
            return true;
        } catch (Throwable ignored) {
            return false;
        }
    }
    private static volatile boolean sCmMeteredInit;
    private static java.lang.reflect.Method sCmIsMetered;
    public static boolean isActiveNetworkMetered(ConnectivityManager cm) {
        if (cm != null && Build.VERSION.SDK_INT >= 16) {
            if (!sCmMeteredInit) {
                try { sCmIsMetered = ConnectivityManager.class.getMethod("isActiveNetworkMetered"); } catch (Throwable ignored) {}
                sCmMeteredInit = true;
            }
            if (sCmIsMetered != null) try { return Boolean.TRUE.equals(sCmIsMetered.invoke(cm)); } catch (Throwable ignored) {}
        }
        return false;
    }
    public static Uri normalizeScheme(Uri u) { return u; }
    public static NdefMessage newNdefMessage(NdefRecord first, NdefRecord[] rest) {
        NdefRecord[] all = new NdefRecord[1 + (rest != null ? rest.length : 0)];
        all[0] = first;
        if (rest != null) System.arraycopy(rest, 0, all, 1, rest.length);
        return new NdefMessage(all);
    }
    public static Uri toUri(NdefRecord r) { return null; }
    public static void disableReaderMode(NfcAdapter a, Activity act) {}
    public static void enableReaderMode(NfcAdapter a, Activity act, j$.nfc.NfcReaderCallback cb, int flags, Bundle extras) {}

    // --- OS / Bundle / HandlerThread / Looper / PFD / Process / StatFs / SystemClock / Text ---
    private static volatile boolean sOsReflectInit;
    private static java.lang.reflect.Method sBundleGetBinder, sBundlePutBinder;
    private static java.lang.reflect.Method sSfAvailBlocksL, sSfBlockCntL, sSfBlockSzL;
    private static void initOsReflect() {
        if (sOsReflectInit) return;
        try {
            if (Build.VERSION.SDK_INT >= 18) {
                sBundleGetBinder = Bundle.class.getMethod("getBinder", String.class);
                sBundlePutBinder = Bundle.class.getMethod("putBinder", String.class, IBinder.class);
            } else {
                sBundleGetBinder = Bundle.class.getMethod("getIBinder", String.class);
                sBundlePutBinder = Bundle.class.getMethod("putIBinder", String.class, IBinder.class);
            }
        } catch (Throwable ignored) {}
        if (Build.VERSION.SDK_INT >= 18) {
            try { sSfAvailBlocksL = StatFs.class.getMethod("getAvailableBlocksLong"); } catch (Throwable ignored) {}
            try { sSfBlockCntL = StatFs.class.getMethod("getBlockCountLong"); } catch (Throwable ignored) {}
            try { sSfBlockSzL = StatFs.class.getMethod("getBlockSizeLong"); } catch (Throwable ignored) {}
        }
        sOsReflectInit = true;
    }
    public static IBinder getBinder(Bundle b, String key) {
        if (b == null) return null;
        initOsReflect();
        if (sBundleGetBinder != null) try { return (IBinder) sBundleGetBinder.invoke(b, key); } catch (Throwable ignored) {}
        return null;
    }
    public static void putBinder(Bundle b, String key, IBinder binder) {
        if (b == null) return;
        initOsReflect();
        if (sBundlePutBinder != null) try { sBundlePutBinder.invoke(b, key, binder); } catch (Throwable ignored) {}
    }
    public static boolean quitSafely(HandlerThread ht) { return ht != null && ht.quit(); }
    public static void quitSafely(Looper l) { if (l != null) l.quit(); }
    public static boolean canDetectErrors(ParcelFileDescriptor pfd) { return false; }
    public static void checkError(ParcelFileDescriptor pfd) {}
    public static j$.os.UserHandle myUserHandle() { return j$.os.UserHandle.OWNER; }
    @SuppressWarnings("deprecation")
    public static long getAvailableBlocksLong(StatFs sf) {
        if (sf == null) return 0L;
        if (Build.VERSION.SDK_INT >= 18) {
            initOsReflect();
            if (sSfAvailBlocksL != null) try { return ((Long) sSfAvailBlocksL.invoke(sf)).longValue(); } catch (Throwable ignored) {}
        }
        return ((long) sf.getAvailableBlocks()) & 0xFFFFFFFFL;
    }
    @SuppressWarnings("deprecation")
    public static long getBlockCountLong(StatFs sf) {
        if (sf == null) return 0L;
        if (Build.VERSION.SDK_INT >= 18) {
            initOsReflect();
            if (sSfBlockCntL != null) try { return ((Long) sSfBlockCntL.invoke(sf)).longValue(); } catch (Throwable ignored) {}
        }
        return ((long) sf.getBlockCount()) & 0xFFFFFFFFL;
    }
    @SuppressWarnings("deprecation")
    public static long getBlockSizeLong(StatFs sf) {
        if (sf == null) return 4096L;
        if (Build.VERSION.SDK_INT >= 18) {
            initOsReflect();
            if (sSfBlockSzL != null) try { return ((Long) sSfBlockSzL.invoke(sf)).longValue(); } catch (Throwable ignored) {}
        }
        return ((long) sf.getBlockSize()) & 0xFFFFFFFFL;
    }
    public static long getAvailableBytes(StatFs sf) { return getAvailableBlocksLong(sf) * getBlockSizeLong(sf); }
    public static long getTotalBytes(StatFs sf) { return getBlockCountLong(sf) * getBlockSizeLong(sf); }
    public static long elapsedRealtimeNanos() { return SystemClock.elapsedRealtime() * 1000000L; }
    public static int getLayoutDirectionFromLocale(Locale l) { return 0; }
    public static String getBestDateTimePattern(Locale l, String skeleton) { return skeleton != null ? skeleton : "yyyy-MM-dd"; }

    // --- View / Display / Gravity / InputDevice / ViewGroup / ViewTreeObserver / Window ---
    public static boolean isVisible(ActionProvider ap) { return true; }
    public static View onCreateActionView(ActionProvider ap, MenuItem item) { return ap != null ? ap.onCreateActionView() : null; }
    public static boolean overridesItemVisibility(ActionProvider ap) { return false; }
    public static void setVisibilityListener(ActionProvider ap, j$.view.ActionProviderVisibilityListener l) {}
    private static volatile boolean sViewApi16Init;
    private static java.lang.reflect.Method sCtwOverrideCfg, sDispRealMetrics, sDispRealSize;
    private static java.lang.reflect.Method sViewMinH, sViewMinW, sViewPostInvAnim, sViewPostAnim, sViewPostAnimDel;
    private static java.lang.reflect.Method sRvSetPad, sTvLineSpExtra, sTvLineSpMult, sTvMaxLines, sTvMinLines;
    private static void initViewApi16Reflect() {
        if (sViewApi16Init) return;
        if (Build.VERSION.SDK_INT >= 16) {
            try { sViewMinH = View.class.getMethod("getMinimumHeight"); } catch (Throwable ignored) {}
            try { sViewMinW = View.class.getMethod("getMinimumWidth"); } catch (Throwable ignored) {}
            try { sViewPostInvAnim = View.class.getMethod("postInvalidateOnAnimation"); } catch (Throwable ignored) {}
            try { sViewPostAnim = View.class.getMethod("postOnAnimation", Runnable.class); } catch (Throwable ignored) {}
            try { sViewPostAnimDel = View.class.getMethod("postOnAnimationDelayed", Runnable.class, long.class); } catch (Throwable ignored) {}
            try { sRvSetPad = RemoteViews.class.getMethod("setViewPadding", int.class, int.class, int.class, int.class, int.class); } catch (Throwable ignored) {}
            try { sTvLineSpExtra = TextView.class.getMethod("getLineSpacingExtra"); } catch (Throwable ignored) {}
            try { sTvLineSpMult = TextView.class.getMethod("getLineSpacingMultiplier"); } catch (Throwable ignored) {}
            try { sTvMaxLines = TextView.class.getMethod("getMaxLines"); } catch (Throwable ignored) {}
            try { sTvMinLines = TextView.class.getMethod("getMinLines"); } catch (Throwable ignored) {}
        }
        if (Build.VERSION.SDK_INT >= 17) {
            try { sCtwOverrideCfg = ContextThemeWrapper.class.getMethod("applyOverrideConfiguration", Configuration.class); } catch (Throwable ignored) {}
            try { sDispRealMetrics = Display.class.getMethod("getRealMetrics", DisplayMetrics.class); } catch (Throwable ignored) {}
            try { sDispRealSize = Display.class.getMethod("getRealSize", Point.class); } catch (Throwable ignored) {}
        }
        sViewApi16Init = true;
    }
    public static void applyOverrideConfiguration(ContextThemeWrapper ctw, Configuration cfg) {
        if (ctw != null && cfg != null && Build.VERSION.SDK_INT >= 17) {
            initViewApi16Reflect();
            if (sCtwOverrideCfg != null) try { sCtwOverrideCfg.invoke(ctw, cfg); } catch (Throwable ignored) {}
        }
    }
    public static int getFlags(Display d) { return 0; }
    public static String getName(Display d) { return "Built-in Screen"; }
    public static void getRealMetrics(Display d, DisplayMetrics dm) {
        if (d == null || dm == null) return;
        if (Build.VERSION.SDK_INT >= 17) {
            initViewApi16Reflect();
            if (sDispRealMetrics != null) {
                try { sDispRealMetrics.invoke(d, dm); return; } catch (Throwable ignored) {}
            }
        }
        d.getMetrics(dm);
    }
    public static void getRealSize(Display d, Point p) {
        if (d == null || p == null) return;
        if (Build.VERSION.SDK_INT >= 17) {
            initViewApi16Reflect();
            if (sDispRealSize != null) {
                try { sDispRealSize.invoke(d, p); return; } catch (Throwable ignored) {}
            }
        }
        d.getSize(p);
    }
    public static void apply(int g, int w, int h, Rect container, Rect outRect, int layoutDir) {
        Gravity.apply(g & ~0x00800000, w, h, container, outRect);
    }
    public static float getResolution(InputDevice.MotionRange r) { return 0f; }
    public static int getProductId(InputDevice d) { return 0; }
    public static int getVendorId(InputDevice d) { return 0; }
    public static boolean[] hasKeys(InputDevice d, int[] keys) { return new boolean[keys != null ? keys.length : 0]; }
    public static boolean isVirtual(InputDevice d) { return false; }
    public static boolean isFromSource(InputEvent e, int source) { return e != null && ((e.getSource() & source) == source); }
    public static j$.view.accessibility.AccessibilityNodeProvider getAccessibilityNodeProvider(View.AccessibilityDelegate d, View v) { return null; }
    public static j$.view.accessibility.AccessibilityNodeProvider getAccessibilityNodeProvider(View v) { return null; }
    public static boolean performAccessibilityAction(View.AccessibilityDelegate d, View v, int a, Bundle b) { return false; }
    public static boolean performAccessibilityAction(View v, int a, Bundle b) { return false; }
    public static void announceForAccessibility(View v, CharSequence t) {}
    public static void cancelPendingInputEvents(View v) {}
    public static int generateViewId() { return sNextViewId.incrementAndGet(); }
    public static int getAccessibilityLiveRegion(View v) { return 0; }
    public static float getCameraDistance(View v) { return 1280f; }
    public static Rect getClipBounds(View v) { return null; }
    public static Display getDisplay(View v) {
        if (v == null || v.getContext() == null) return null;
        WindowManager wm = (WindowManager) v.getContext().getSystemService(Context.WINDOW_SERVICE);
        return wm != null ? wm.getDefaultDisplay() : null;
    }
    public static boolean getFitsSystemWindows(View v) { return false; }
    public static int getImportantForAccessibility(View v) { return 0; }
    public static int getLayoutDirection(View v) { return 0; }
    public static int getMinimumHeight(View v) {
        if (v != null && Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sViewMinH != null) try { return ((Integer) sViewMinH.invoke(v)).intValue(); } catch (Throwable ignored) {}
        }
        return 0;
    }
    public static int getMinimumWidth(View v) {
        if (v != null && Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sViewMinW != null) try { return ((Integer) sViewMinW.invoke(v)).intValue(); } catch (Throwable ignored) {}
        }
        return 0;
    }
    public static j$.view.ViewOverlay getOverlay(View v) { return new j$.view.ViewOverlay(); }
    public static j$.view.ViewGroupOverlay getOverlay(ViewGroup vg) { return new j$.view.ViewGroupOverlay(); }
    public static int getPaddingEnd(View v) { return v != null ? v.getPaddingRight() : 0; }
    public static int getPaddingStart(View v) { return v != null ? v.getPaddingLeft() : 0; }
    public static ViewParent getParentForAccessibility(View v) { return v != null ? v.getParent() : null; }
    public static int getTextAlignment(View v) { return 0; }
    public static int getTextDirection(View v) { return 0; }
    public static j$.view.WindowId getWindowId(View v) { return new j$.view.WindowId(); }
    public static int getWindowSystemUiVisibility(View v) { return v != null ? v.getSystemUiVisibility() : 0; }
    public static boolean hasOverlappingRendering(View v) { return true; }
    public static boolean hasTransientState(View v) { return false; }
    public static boolean isAttachedToWindow(View v) { return v != null && v.getWindowToken() != null; }
    public static boolean isInLayout(View v) { return false; }
    public static boolean isLaidOut(View v) { return v != null && (v.getWidth() > 0 || v.getHeight() > 0); }
    public static boolean isPaddingRelative(View v) { return false; }
    public static void postInvalidateOnAnimation(View v) {
        if (v == null) return;
        if (Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sViewPostInvAnim != null) { try { sViewPostInvAnim.invoke(v); return; } catch (Throwable ignored) {} }
        }
        v.postInvalidate();
    }
    public static void postOnAnimation(View v, Runnable r) {
        if (v == null) return;
        if (Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sViewPostAnim != null) { try { sViewPostAnim.invoke(v, r); return; } catch (Throwable ignored) {} }
        }
        v.postDelayed(r, 16L);
    }
    public static void postOnAnimationDelayed(View v, Runnable r, long d) {
        if (v == null) return;
        if (Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sViewPostAnimDel != null) { try { sViewPostAnimDel.invoke(v, r, Long.valueOf(d)); return; } catch (Throwable ignored) {} }
        }
        v.postDelayed(r, d);
    }
    public static void requestFitSystemWindows(View v) {}
    public static void setAccessibilityLiveRegion(View v, int m) {}
    @SuppressWarnings("deprecation")
    public static void setBackground(View v, Drawable d) { if (v != null) v.setBackgroundDrawable(d); }
    public static void setClipBounds(View v, Rect r) {}
    public static void setHasTransientState(View v, boolean b) {}
    public static void setImportantForAccessibility(View v, int m) {}
    public static void setLabelFor(View v, int id) {}
    public static void setLayoutDirection(View v, int d) {}
    public static void setPaddingRelative(View v, int s, int t, int e, int b) { if (v != null) v.setPadding(s, t, e, b); }
    public static void setTextAlignment(View v, int a) {}
    public static void setTextDirection(View v, int d) {}
    public static int getLayoutDirection(ViewGroup.MarginLayoutParams lp) { return 0; }
    public static int getMarginEnd(ViewGroup.MarginLayoutParams lp) { return lp != null ? lp.rightMargin : 0; }
    public static int getMarginStart(ViewGroup.MarginLayoutParams lp) { return lp != null ? lp.leftMargin : 0; }
    public static void resolveLayoutDirection(ViewGroup.MarginLayoutParams lp, int d) {}
    public static void setMarginEnd(ViewGroup.MarginLayoutParams lp, int e) { if (lp != null) lp.rightMargin = e; }
    public static void setMarginStart(ViewGroup.MarginLayoutParams lp, int s) { if (lp != null) lp.leftMargin = s; }
    public static boolean getClipChildren(ViewGroup vg) { return true; }
    public static int getLayoutMode(ViewGroup vg) { return 0; }
    public static void notifySubtreeAccessibilityStateChanged(ViewParent vp, View c, View s, int t) {}
    public static void onRtlPropertiesChanged(ViewGroup vg, int d) {}
    public static void onWindowSystemUiVisibilityChanged(ViewGroup vg, int v) {}
    public static ViewPropertyAnimator setUpdateListener(ViewPropertyAnimator a, ValueAnimator.AnimatorUpdateListener l) { return a; }
    public static ViewPropertyAnimator withEndAction(final ViewPropertyAnimator a, final Runnable r) {
        if (a != null && r != null) {
            a.setListener(new AnimatorListenerAdapter() {
                private boolean mDone;
                @Override public void onAnimationCancel(Animator anim) {
                    mDone = true;
                    a.setListener(null);
                }
                @Override public void onAnimationEnd(Animator anim) {
                    if (!mDone) {
                        mDone = true;
                        a.setListener(null);
                        r.run();
                    }
                }
            });
        }
        return a;
    }
    public static ViewPropertyAnimator withStartAction(final ViewPropertyAnimator a, final Runnable r) {
        if (a != null && r != null) {
            a.setListener(new AnimatorListenerAdapter() {
                private boolean mStarted;
                @Override public void onAnimationStart(Animator anim) {
                    if (!mStarted) {
                        mStarted = true;
                        a.setListener(null);
                        r.run();
                    }
                }
                @Override public void onAnimationCancel(Animator anim) {
                    mStarted = true;
                    a.setListener(null);
                }
            });
        }
        return a;
    }
    public static void setLayoutInflater(ViewStub vs, LayoutInflater li) {}
    public static void addOnDrawListener(ViewTreeObserver vto, j$.view.OnDrawListener l) {}
    public static void removeOnDrawListener(ViewTreeObserver vto, j$.view.OnDrawListener l) {}
    public static void addOnWindowFocusChangeListener(ViewTreeObserver vto, j$.view.OnWindowFocusChangeListener l) {}
    public static void removeOnWindowFocusChangeListener(ViewTreeObserver vto, j$.view.OnWindowFocusChangeListener l) {}
    @SuppressWarnings("deprecation")
    public static void removeOnGlobalLayoutListener(ViewTreeObserver vto, ViewTreeObserver.OnGlobalLayoutListener l) {
        if (vto != null) vto.removeGlobalOnLayoutListener(l);
    }
    public static void setLocalFocus(Window w, boolean hasFocus, boolean inTouchMode) {}

    // --- AccessibilityEvent / AccessibilityManager / AccessibilityNodeInfo / AccessibilityRecord ---
    public static int getContentChangeTypes(AccessibilityEvent e) { return 0; }
    public static void setAction(AccessibilityEvent e, int a) {}
    public static void setContentChangeTypes(AccessibilityEvent e, int t) {}
    public static void setMovementGranularity(AccessibilityEvent e, int g) {}
    public static boolean addTouchExplorationStateChangeListener(AccessibilityManager am, j$.view.accessibility.TouchExplorationStateChangeListener l) { return false; }
    public static boolean removeTouchExplorationStateChangeListener(AccessibilityManager am, j$.view.accessibility.TouchExplorationStateChangeListener l) { return false; }
    public static void addChild(AccessibilityNodeInfo n, View r, int id) { if (n != null && r != null) n.addChild(r); }
    public static boolean canOpenPopup(AccessibilityNodeInfo n) { return false; }
    public static j$.view.accessibility.CollectionInfo getCollectionInfo(AccessibilityNodeInfo n) { return null; }
    public static j$.view.accessibility.CollectionItemInfo getCollectionItemInfo(AccessibilityNodeInfo n) { return null; }
    public static Bundle getExtras(AccessibilityNodeInfo n) { return new Bundle(); }
    public static int getInputType(AccessibilityNodeInfo n) { return 0; }
    public static int getLiveRegion(AccessibilityNodeInfo n) { return 0; }
    public static int getMovementGranularities(AccessibilityNodeInfo n) { return 0; }
    public static j$.view.accessibility.RangeInfo getRangeInfo(AccessibilityNodeInfo n) { return null; }
    public static int getTextSelectionEnd(AccessibilityNodeInfo n) { return -1; }
    public static int getTextSelectionStart(AccessibilityNodeInfo n) { return -1; }
    public static String getViewIdResourceName(AccessibilityNodeInfo n) { return null; }
    public static boolean isContentInvalid(AccessibilityNodeInfo n) { return false; }
    public static boolean isDismissable(AccessibilityNodeInfo n) { return false; }
    public static boolean isEditable(AccessibilityNodeInfo n) { return false; }
    public static boolean isMultiLine(AccessibilityNodeInfo n) { return false; }
    public static boolean isVisibleToUser(AccessibilityNodeInfo n) { return true; }
    public static AccessibilityNodeInfo obtain(View r, int id) { return AccessibilityNodeInfo.obtain(r); }
    public static boolean performAction(AccessibilityNodeInfo n, int a, Bundle args) { return n != null && n.performAction(a); }
    public static void setAccessibilityFocused(AccessibilityNodeInfo n, boolean b) {}
    public static void setCanOpenPopup(AccessibilityNodeInfo n, boolean b) {}
    public static void setCollectionInfo(AccessibilityNodeInfo n, j$.view.accessibility.CollectionInfo i) {}
    public static void setCollectionItemInfo(AccessibilityNodeInfo n, j$.view.accessibility.CollectionItemInfo i) {}
    public static void setContentInvalid(AccessibilityNodeInfo n, boolean b) {}
    public static void setDismissable(AccessibilityNodeInfo n, boolean b) {}
    public static void setEditable(AccessibilityNodeInfo n, boolean b) {}
    public static void setInputType(AccessibilityNodeInfo n, int t) {}
    public static void setLabelFor(AccessibilityNodeInfo n, View v) {}
    public static void setLabeledBy(AccessibilityNodeInfo n, View v) {}
    public static void setLiveRegion(AccessibilityNodeInfo n, int m) {}
    public static void setMovementGranularities(AccessibilityNodeInfo n, int g) {}
    public static void setMultiLine(AccessibilityNodeInfo n, boolean b) {}
    public static void setParent(AccessibilityNodeInfo n, View r, int id) { if (n != null && r != null) n.setParent(r); }
    public static void setRangeInfo(AccessibilityNodeInfo n, j$.view.accessibility.RangeInfo i) {}
    public static void setSource(AccessibilityNodeInfo n, View r, int id) { if (n != null && r != null) n.setSource(r); }
    public static void setTextSelection(AccessibilityNodeInfo n, int s, int e) {}
    public static void setViewIdResourceName(AccessibilityNodeInfo n, String s) {}
    public static void setVisibleToUser(AccessibilityNodeInfo n, boolean b) {}
    public static void setSource(AccessibilityRecord rec, View r, int id) { if (rec != null && r != null) rec.setSource(r); }
    public static void getSentenceSuggestions(SpellCheckerSession s, TextInfo[] ti, int l) {}

    // --- Widgets (AbsListView, AutoCompleteTextView, CheckedTextView, ImageView, LinearLayout, PopupMenu, PopupWindow, RelativeLayout, RemoteViews, Spinner, TextView) ---
    public static boolean canScrollList(AbsListView lv, int dir) { return lv != null && lv.getChildCount() > 0; }
    public static void scrollListBy(AbsListView lv, int y) { if (lv != null) lv.smoothScrollBy(y, 0); }
    public static void setOnDismissListener(AutoCompleteTextView v, j$.widget.AutoCompleteOnDismissListener l) {}
    public static void setText(AutoCompleteTextView v, CharSequence t, boolean filter) { if (v != null) v.setText(t); }
    public static Drawable getCheckMarkDrawable(CheckedTextView v) { return null; }
    public static int getMaxHeight(ImageView v) { return Integer.MAX_VALUE; }
    public static int getMaxWidth(ImageView v) { return Integer.MAX_VALUE; }
    @SuppressWarnings("deprecation")
    public static void setImageAlpha(ImageView v, int alpha) { if (v != null) v.setAlpha(alpha); }
    public static LinearLayout.LayoutParams newLinearLayoutParams(LinearLayout.LayoutParams src) {
        if (src == null) return new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(src.width, src.height, src.weight);
        lp.gravity = src.gravity;
        lp.setMargins(src.leftMargin, src.topMargin, src.rightMargin, src.bottomMargin);
        return lp;
    }
    public static PopupMenu newPopupMenu(Context c, View anchor, int gravity) { return new PopupMenu(c, anchor); }
    private static volatile boolean sShowDrop4Init;
    private static java.lang.reflect.Method sShowDrop4;
    public static void showAsDropDown(PopupWindow pw, View anchor, int xoff, int yoff, int gravity) {
        if (pw == null) return;
        if (pw instanceof j$.widget.IcsOverlayPopupWindow) {
            ((j$.widget.IcsOverlayPopupWindow) pw).showAsDropDown(anchor, xoff, yoff, gravity);
            return;
        }
        if (Build.VERSION.SDK_INT >= 19) {
            if (!sShowDrop4Init) {
                try {
                    sShowDrop4 = PopupWindow.class.getMethod("showAsDropDown", View.class, int.class, int.class, int.class);
                } catch (Throwable ignored) {}
                sShowDrop4Init = true;
            }
            if (sShowDrop4 != null) {
                try {
                    sShowDrop4.invoke(pw, anchor, Integer.valueOf(xoff), Integer.valueOf(yoff), Integer.valueOf(gravity));
                    return;
                } catch (Throwable ignored) {}
            }
        }
        pw.showAsDropDown(anchor, xoff, yoff);
    }
    public static void removeRule(RelativeLayout.LayoutParams lp, int verb) { if (lp != null) lp.addRule(verb, 0); }
    private static volatile boolean sRvDualInit;
    private static java.lang.reflect.Constructor<RemoteViews> sRvDualCtor;
    public static RemoteViews newRemoteViews(RemoteViews land, RemoteViews port) {
        if (Build.VERSION.SDK_INT >= 16 && land != null && port != null) {
            if (!sRvDualInit) {
                try {
                    sRvDualCtor = RemoteViews.class.getConstructor(RemoteViews.class, RemoteViews.class);
                } catch (Throwable ignored) {}
                sRvDualInit = true;
            }
            if (sRvDualCtor != null) {
                try { return sRvDualCtor.newInstance(land, port); } catch (Throwable ignored) {}
            }
        }
        return port != null ? port : land;
    }
    public static void setViewPadding(RemoteViews rv, int id, int l, int t, int r, int b) {
        if (rv != null && Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sRvSetPad != null) try { sRvSetPad.invoke(rv, Integer.valueOf(id), Integer.valueOf(l), Integer.valueOf(t), Integer.valueOf(r), Integer.valueOf(b)); } catch (Throwable ignored) {}
        }
    }
    public static int getDropDownHorizontalOffset(Spinner s) { return 0; }
    public static int getDropDownVerticalOffset(Spinner s) { return 0; }
    public static int getDropDownWidth(Spinner s) { return ViewGroup.LayoutParams.WRAP_CONTENT; }
    public static Drawable getPopupBackground(Spinner s) { return null; }
    public static void setDropDownHorizontalOffset(Spinner s, int px) {}
    public static void setDropDownVerticalOffset(Spinner s, int px) {}
    public static void setDropDownWidth(Spinner s, int px) {}
    public static void setPopupBackgroundDrawable(Spinner s, Drawable d) {}
    public static Drawable[] getCompoundDrawablesRelative(TextView tv) { return tv != null ? tv.getCompoundDrawables() : new Drawable[4]; }
    public static int getHighlightColor(TextView tv) { return 0x6633B5E5; }
    public static boolean getIncludeFontPadding(TextView tv) { return true; }
    public static float getLineSpacingExtra(TextView tv) {
        if (tv != null && Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sTvLineSpExtra != null) try { return ((Float) sTvLineSpExtra.invoke(tv)).floatValue(); } catch (Throwable ignored) {}
        }
        return 0f;
    }
    public static float getLineSpacingMultiplier(TextView tv) {
        if (tv != null && Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sTvLineSpMult != null) try { return ((Float) sTvLineSpMult.invoke(tv)).floatValue(); } catch (Throwable ignored) {}
        }
        return 1f;
    }
    public static int getMaxLines(TextView tv) {
        if (tv != null && Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sTvMaxLines != null) try { return ((Integer) sTvMaxLines.invoke(tv)).intValue(); } catch (Throwable ignored) {}
        }
        return Integer.MAX_VALUE;
    }
    public static int getMinHeight(TextView tv) { return 0; }
    public static int getMinLines(TextView tv) {
        if (tv != null && Build.VERSION.SDK_INT >= 16) {
            initViewApi16Reflect();
            if (sTvMinLines != null) try { return ((Integer) sTvMinLines.invoke(tv)).intValue(); } catch (Throwable ignored) {}
        }
        return 0;
    }
    public static int getMinWidth(TextView tv) { return 0; }
    public static void setCompoundDrawablesRelative(TextView tv, Drawable s, Drawable t, Drawable e, Drawable b) {
        if (tv != null) tv.setCompoundDrawables(s, t, e, b);
    }
    public static void setCompoundDrawablesRelativeWithIntrinsicBounds(TextView tv, int s, int t, int e, int b) {
        if (tv != null) tv.setCompoundDrawablesWithIntrinsicBounds(s, t, e, b);
    }
    public static void setCompoundDrawablesRelativeWithIntrinsicBounds(TextView tv, Drawable s, Drawable t, Drawable e, Drawable b) {
        if (tv != null) tv.setCompoundDrawablesWithIntrinsicBounds(s, t, e, b);
    }
    public static void setTextLocale(TextView tv, Locale l) {}

    // --- Process name via /proc/self/cmdline (cached; ActivityThread.currentProcessName was added in API 18!) ---
    private static volatile String sProcName;
    public static String getProcessName() {
        String cached = sProcName;
        if (cached != null) return cached;
        java.io.FileInputStream fis = null;
        try {
            fis = new java.io.FileInputStream("/proc/self/cmdline");
            byte[] buf = new byte[256];
            int n = fis.read(buf);
            if (n > 0) {
                int len = 0;
                while (len < n && buf[len] != 0) len++;
                if (len > 0) {
                    cached = new String(buf, 0, len, "UTF-8").trim();
                    sProcName = cached;
                    return cached;
                }
            }
        } catch (Throwable ignored) {
        } finally {
            if (fis != null) try { fis.close(); } catch (Throwable ignored) {}
        }
        return "com.androidics.chrome";
    }

    // --- Large-stack background Looper & Thread for ICS Dalvik (default 12KB stack causes Litho/Rx StackOverflowError!) ---
    public static Looper createBigStackLooper(final String name, final int priority) {
        final Looper[] holder = new Looper[1];
        Thread t = new Thread(null, new Runnable() {
            @Override public void run() {
                try { android.os.Process.setThreadPriority(priority); } catch (Throwable ignored) {}
                Looper.prepare();
                synchronized (holder) {
                    holder[0] = Looper.myLooper();
                    holder.notifyAll();
                }
                Looper.loop();
            }
        }, name != null ? name : "IcsBigStackLooper", 262144L);
        t.start();
        synchronized (holder) {
            while (holder[0] == null) {
                try { holder.wait(); } catch (InterruptedException ignored) {}
            }
        }
        return holder[0];
    }

    public static Thread newBigStackThread(Runnable r, String name) {
        return new Thread(null, r, name != null ? name : "IcsBigStackWorker", 262144L);
    }

    private static volatile java.util.concurrent.ExecutorService sBigStackExecutor;
    public static void runFutureTaskOnBigStack(final java.util.concurrent.FutureTask<?> task) {
        if (task == null) return;
        // Android 5.0+ ART already has a 1MB main-thread stack; only offload on Dalvik (API < 21)!
        if (Build.VERSION.SDK_INT < 21 && Looper.myLooper() == Looper.getMainLooper()) {
            if (sBigStackExecutor == null) {
                synchronized (AndroidIcsCompat.class) {
                    if (sBigStackExecutor == null) {
                        sBigStackExecutor = java.util.concurrent.Executors.newSingleThreadExecutor(new java.util.concurrent.ThreadFactory() {
                            @Override public Thread newThread(Runnable r) {
                                Thread t = new Thread(null, r, "IcsLithoBigStack", 262144L);
                                t.setDaemon(true);
                                return t;
                            }
                        });
                    }
                }
            }
            try {
                sBigStackExecutor.submit(task).get();
                return;
            } catch (Throwable ignored) {}
        }
        task.run();
    }

    // --- API 21 Locale.Builder replacement for LocaleUtils.getDefaultLocaleListString ---
    public static Locale replaceLocaleLanguage(Locale loc, String newLang) {
        if (loc == null) return new Locale(newLang != null ? newLang : "en");
        return new Locale(newLang != null ? newLang : loc.getLanguage(), loc.getCountry(), loc.getVariant());
    }

    // --- API 26 android.icu.text.ListFormatter replacement ---
    public static String formatList(java.util.Collection<?> items) {
        if (items == null || items.isEmpty()) return "";
        StringBuilder sb = new StringBuilder();
        int i = 0;
        for (Object o : items) {
            if (i > 0) sb.append(", ");
            sb.append(o != null ? o.toString() : "");
            i++;
        }
        return sb.toString();
    }

    // --- Fix Hub pane switcher pill (res/mTU.xml shape without <solid> fails PorterDuff.Mode.SRC on API 15 -> solid black!) ---
    public static void setHubPillBgColor(View view, int color) {
        if (view == null) return;
        Drawable bg = view.getBackground();
        if (bg instanceof GradientDrawable) {
            GradientDrawable gd = (GradientDrawable) bg.mutate();
            gd.setColor(color);
            gd.setColorFilter(null);
            view.invalidate();
        } else if (bg != null) {
            bg.mutate().setColorFilter(new android.graphics.PorterDuffColorFilter(color, android.graphics.PorterDuff.Mode.SRC_IN));
            view.invalidate();
        }
    }

    // --- Material 3 Settings Containment UI (rounded grouped cards, clean section headers, no Holo cyan box!) ---
    private static final int TAG_SETTINGS_CARD_STATE = 0x7f1f5e77;
    private static final int TAG_SETTINGS_ORIG_PAD   = 0x7f1f5e78;

    private static boolean isNightMode(Context ctx) {
        if (ctx == null || ctx.getResources() == null) return false;
        return (ctx.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    public static void ensureSettingsBg(android.app.Activity activity) {
        if (activity == null) return;
        boolean isNight = isNightMode(activity);
        int bgColor = isNight ? 0xFF131314 : 0xFFF0F4F9;
        android.view.Window w = activity.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(bgColor));
            View decor = w.getDecorView();
            if (decor != null) decor.setBackgroundColor(bgColor);
        }
        View content = activity.findViewById(android.R.id.content);
        if (content != null) {
            content.setBackgroundColor(bgColor);
            // Eliminate Android 4.0-4.4 Holo cyan/gray windowContentOverlay shadow across the top of Settings!
            if (content instanceof android.widget.FrameLayout) {
                try { ((android.widget.FrameLayout) content).setForeground(null); } catch (Throwable ignored) {}
            }
            if (content instanceof ViewGroup && ((ViewGroup) content).getChildCount() > 0) {
                View root = ((ViewGroup) content).getChildAt(0);
                if (root != null) {
                    root.setBackgroundColor(bgColor);
                    styleSettingsChromeBars(root, bgColor);
                }
            }
        }
    }

    private static void styleSettingsChromeBars(View root, int bgColor) {
        if (!(root instanceof ViewGroup)) return;
        ViewGroup vg = (ViewGroup) root;
        for (int i = 0; i < vg.getChildCount(); i++) {
            View ch = vg.getChildAt(i);
            if (ch == null) continue;
            String cn = ch.getClass().getName();
            if (cn.contains("AppBarLayout") || cn.contains("Toolbar")) {
                ch.setBackgroundColor(bgColor);
                styleSettingsChromeBars(ch, bgColor);
            }
        }
    }

    public static void styleSettingsRecyclerView(View rv) {
        if (rv == null) return;
        boolean isNight = isNightMode(rv.getContext());
        int bgColor = isNight ? 0xFF131314 : 0xFFF0F4F9;
        float d = rv.getResources().getDisplayMetrics().density;
        rv.setBackgroundColor(bgColor);
        if (rv.getParent() instanceof View) {
            ((View) rv.getParent()).setBackgroundColor(bgColor);
        }
        rv.setPadding(rv.getPaddingLeft(), Math.max(rv.getPaddingTop(), (int) (4f * d)),
                      rv.getPaddingRight(), Math.max(rv.getPaddingBottom(), (int) (24f * d)));
        if (rv instanceof ViewGroup) {
            ((ViewGroup) rv).setClipToPadding(false);
        }
        if (Build.VERSION.SDK_INT < 21) {
            // Kill Android 4.0-4.4 neon Holo-blue overscroll edge glow on Material 3 settings canvas
            rv.setOverScrollMode(View.OVER_SCROLL_NEVER);
        }
    }

    private static boolean isSettingsCategoryPref(Object pref) {
        if (pref == null) return false;
        Class<?> c = pref.getClass();
        while (c != null) {
            String n = c.getName();
            if ("androidx.preference.PreferenceCategory".equals(n)) return true;
            if ("androidx.preference.Preference".equals(n)) break;
            c = c.getSuperclass();
        }
        return false;
    }

    private static boolean isSettingsCardPref(Object pref) {
        if (pref == null) return false;
        Class<?> c = pref.getClass();
        while (c != null) {
            String n = c.getName();
            if ("androidx.preference.PreferenceCategory".equals(n)) return false;
            if (n.contains("TextMessagePreference") ||
                n.contains("LearnMorePreference") ||
                n.contains("ButtonPreference") ||
                n.contains("DividerPreference") ||
                n.contains("IllustrationPreference") ||
                n.contains("PromoCard") ||
                n.contains("CardPreference") ||
                n.contains("ExpandablePreferenceGroup")) {
                return false;
            }
            if ("androidx.preference.Preference".equals(n)) break;
            c = c.getSuperclass();
        }
        return true;
    }

    private static Drawable createSettingsCardDrawable(float topR, float botR, float d, boolean isNight) {
        int fillNormal  = isNight ? 0xFF1F2023 : 0xFFFFFFFF;
        int fillPressed = isNight ? 0xFF2D3138 : 0xFFE6EEF9;
        int strokeColor = isNight ? 0xFF2E3035 : 0xFFE1E6EE;
        int strokePx = Math.max(1, (int) (0.75f * d));
        float[] radii = new float[] { topR, topR, topR, topR, botR, botR, botR, botR };

        GradientDrawable normal = new GradientDrawable();
        normal.setShape(GradientDrawable.RECTANGLE);
        normal.setColor(fillNormal);
        normal.setCornerRadii(radii);
        normal.setStroke(strokePx, strokeColor);

        GradientDrawable pressed = new GradientDrawable();
        pressed.setShape(GradientDrawable.RECTANGLE);
        pressed.setColor(fillPressed);
        pressed.setCornerRadii(radii);
        pressed.setStroke(strokePx, strokeColor);

        android.graphics.drawable.StateListDrawable sld = new android.graphics.drawable.StateListDrawable();
        sld.addState(new int[] { android.R.attr.state_pressed }, pressed);
        sld.addState(new int[0], normal);
        return sld;
    }

    private static boolean isGrayscaleColor(int argb) {
        int r = (argb >> 16) & 0xFF;
        int g = (argb >> 8) & 0xFF;
        int b = argb & 0xFF;
        return Math.abs(r - g) <= 22 && Math.abs(g - b) <= 22 && Math.abs(r - b) <= 22;
    }

    public static void styleSettingsPreferenceRow(View view, int pos, java.util.List<?> list) {
        if (view == null || list == null || pos < 0 || pos >= list.size()) return;
        try {
            Object pref = list.get(pos);
            boolean isCat = isSettingsCategoryPref(pref);
            boolean isCard = !isCat && isSettingsCardPref(pref);
            boolean prevCard = pos > 0 && isSettingsCardPref(list.get(pos - 1));
            boolean nextCard = (pos + 1 < list.size()) && isSettingsCardPref(list.get(pos + 1));
            boolean isNight = isNightMode(view.getContext());
            boolean enabled = view.isEnabled();
            float d = view.getResources().getDisplayMetrics().density;

            int[] origPad = (int[]) view.getTag(TAG_SETTINGS_ORIG_PAD);
            if (origPad == null) {
                origPad = new int[] {
                    view.getPaddingLeft(), view.getPaddingTop(),
                    view.getPaddingRight(), view.getPaddingBottom()
                };
                view.setTag(TAG_SETTINGS_ORIG_PAD, origPad);
            }

            int stateKey = (isCard ? 0x100 : 0) | (isCat ? 0x200 : 0) |
                           (prevCard ? 1 : 0) | (nextCard ? 2 : 0) |
                           (isNight ? 4 : 0) | (enabled ? 8 : 0);

            Object cachedTag = view.getTag(TAG_SETTINGS_CARD_STATE);
            Object[] cache = (cachedTag instanceof Object[]) ? (Object[]) cachedTag : null;

            if (isCard) {
                Drawable cardBg;
                if (cache != null && ((Integer) cache[0]).intValue() == stateKey && cache[1] instanceof Drawable) {
                    cardBg = (Drawable) cache[1];
                } else {
                    float bigR = 18f * d;
                    float smallR = 4f * d;
                    float topR = prevCard ? smallR : bigR;
                    float botR = nextCard ? smallR : bigR;
                    cardBg = createSettingsCardDrawable(topR, botR, d, isNight);
                    view.setTag(TAG_SETTINGS_CARD_STATE, new Object[] { Integer.valueOf(stateKey), cardBg });
                }
                if (view.getBackground() != cardBg) {
                    view.setBackgroundDrawable(cardBg);
                }
                int pl = Math.max(origPad[0], (int) (16f * d));
                int pt = Math.max(origPad[1], (int) (11f * d));
                int pr = Math.max(origPad[2], (int) (16f * d));
                int pb = Math.max(origPad[3], (int) (11f * d));
                view.setPadding(pl, pt, pr, pb);
                view.setMinimumHeight((int) (52f * d));

                View titleV = view.findViewById(android.R.id.title);
                if (titleV instanceof TextView) {
                    TextView tv = (TextView) titleV;
                    if (tv.getTextSize() / d < 14.5f) {
                        tv.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, 15.5f);
                    }
                    int curCol = tv.getCurrentTextColor();
                    if (isGrayscaleColor(curCol)) {
                        int want = enabled ? (isNight ? 0xFFE3E3E3 : 0xFF1F1F1F) : 0xFF8E918F;
                        tv.setTextColor(want);
                    }
                }
                View sumV = view.findViewById(android.R.id.summary);
                if (sumV instanceof TextView) {
                    TextView sv = (TextView) sumV;
                    if (sv.getTextSize() / d < 12.5f) {
                        sv.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, 13f);
                    }
                    int curCol = sv.getCurrentTextColor();
                    if (isGrayscaleColor(curCol)) {
                        int want = enabled ? (isNight ? 0xFFC4C7C5 : 0xFF444746) : 0xFF8E918F;
                        sv.setTextColor(want);
                    }
                    sv.setLineSpacing(1.5f * d, 1.0f);
                }
            } else if (isCat) {
                view.setTag(TAG_SETTINGS_CARD_STATE, new Object[] { Integer.valueOf(stateKey), null });
                if (view.getBackground() != null) {
                    view.setBackgroundDrawable(null);
                }
                // Collapse reserved 56dp icon_frame in PreferenceCategory so headers align cleanly with cards!
                View iconFrame1 = view.findViewById(0x7f0105c8);
                if (iconFrame1 != null) iconFrame1.setVisibility(View.GONE);
                View iconFrame2 = view.findViewById(0x0102003e);
                if (iconFrame2 != null) iconFrame2.setVisibility(View.GONE);
                view.setPadding((int) (24f * d), (int) (10f * d), (int) (24f * d), (int) (4f * d));
                view.setMinimumHeight(0);
                View titleV = view.findViewById(android.R.id.title);
                if (titleV instanceof TextView) {
                    TextView tv = (TextView) titleV;
                    tv.setTransformationMethod(null);
                    tv.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, 13.5f);
                    tv.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
                    tv.setTextColor(isNight ? 0xFFA8C7FA : 0xFF0B57D0);
                    tv.setPadding(0, 0, 0, 0);
                    if (tv.getParent() instanceof View && tv.getParent() != view) {
                        View tp = (View) tv.getParent();
                        tp.setPadding(0, 0, 0, 0);
                    }
                }
            } else {
                if (cache != null) {
                    view.setTag(TAG_SETTINGS_CARD_STATE, null);
                    view.setBackgroundDrawable(null);
                    view.setPadding(origPad[0], origPad[1], origPad[2], origPad[3]);
                }
            }
        } catch (Throwable ignored) {}
    }

    public static void getSettingsItemOffsets(Rect outRect, View view, int pos, java.util.List<?> list) {
        if (outRect == null || view == null || list == null || pos < 0 || pos >= list.size()) return;
        try {
            styleSettingsPreferenceRow(view, pos, list);
            Object pref = list.get(pos);
            boolean isCat = isSettingsCategoryPref(pref);
            boolean isCard = !isCat && isSettingsCardPref(pref);
            float d = view.getResources().getDisplayMetrics().density;
            if (isCard) {
                boolean prevCard = pos > 0 && isSettingsCardPref(list.get(pos - 1));
                boolean nextCard = (pos + 1 < list.size()) && isSettingsCardPref(list.get(pos + 1));
                int side = (int) (14f * d);
                outRect.left = side;
                outRect.right = side;
                outRect.top = prevCard ? Math.max(2, (int) (2.5f * d)) : (int) (4f * d);
                outRect.bottom = nextCard ? 0 : (int) (6f * d);
            } else if (isCat) {
                outRect.left = 0;
                outRect.right = 0;
                outRect.top = (pos == 0) ? (int) (2f * d) : (int) (12f * d);
                outRect.bottom = (int) (2f * d);
            } else {
                int m = (int) (6f * d);
                outRect.left = m;
                outRect.right = m;
                outRect.top = (int) (4f * d);
                outRect.bottom = (int) (4f * d);
            }
        } catch (Throwable ignored) {}
    }

    // --- Legacy Camera API fallback for VideoCaptureFactory on Android 4.0-4.4 (API < 21 has no camera2!) ---
    @SuppressWarnings("deprecation")
    public static int getLegacyNumberOfCameras() {
        try {
            return android.hardware.Camera.getNumberOfCameras();
        } catch (Throwable t) {
            return 0;
        }
    }

    // --- Stock Chrome 138 Material 3 16dp-rounded floating card with soft translucent drop shadow for 3-dot AppMenu ---
    public static void styleAppMenuContainer(View container) {
        if (container == null) return;
        float d = container.getResources().getDisplayMetrics().density;
        boolean isNight = (container.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
        int bgColor = isNight ? 0xFF28292C : 0xFFFFFFFF;
        int rimColor = isNight ? 0x33FFFFFF : 0x1A000000;
        float r = 16f * d;
        int sh = Math.max(2, (int) (5f * d));
        int shTop = Math.max(1, (int) (2f * d));
        int strokePx = Math.max(1, (int) (0.75f * d));

        GradientDrawable s1 = new GradientDrawable();
        s1.setShape(GradientDrawable.RECTANGLE);
        s1.setColor(0x07000000);
        s1.setCornerRadius(r + 3f * d);

        GradientDrawable s2 = new GradientDrawable();
        s2.setShape(GradientDrawable.RECTANGLE);
        s2.setColor(0x0C000000);
        s2.setCornerRadius(r + 2f * d);

        GradientDrawable s3 = new GradientDrawable();
        s3.setShape(GradientDrawable.RECTANGLE);
        s3.setColor(0x13000000);
        s3.setCornerRadius(r + 1f * d);

        GradientDrawable card = new GradientDrawable();
        card.setShape(GradientDrawable.RECTANGLE);
        card.setColor(bgColor);
        card.setStroke(strokePx, rimColor);
        card.setCornerRadius(r);

        android.graphics.drawable.LayerDrawable ld = new android.graphics.drawable.LayerDrawable(
            new Drawable[] { s1, s2, s3, card }
        );
        int i1 = Math.max(1, (int) (1f * d));
        int i2 = Math.max(2, (int) (2.5f * d));
        int i3 = Math.max(3, (int) (4f * d));
        ld.setLayerInset(0, 0, i1, 0, 0);
        ld.setLayerInset(1, i1, i1, i1, i1);
        ld.setLayerInset(2, i2, shTop, i2, i2);
        ld.setLayerInset(3, sh, shTop, sh, sh);

        container.setBackgroundDrawable(ld);
        int padV = (int) (4f * d);
        container.setPadding(sh + strokePx, shTop + padV, sh + strokePx, sh + padV);
        if (container instanceof ViewGroup) {
            ViewGroup vg = (ViewGroup) container;
            for (int i = 0; i < vg.getChildCount(); i++) {
                View ch = vg.getChildAt(i);
                if (ch instanceof android.widget.ListView) {
                    android.widget.ListView lv = (android.widget.ListView) ch;
                    lv.setBackgroundDrawable(null);
                    lv.setCacheColorHint(0);
                    lv.setFadingEdgeLength(0);
                    lv.setVerticalScrollBarEnabled(false);
                }
            }
        }
    }

    // --- Scale rasterized 2x mdpi vector (e.g. Tab Group 3-dot icon) to crisp 20dp inside 48dp scaleType=CENTER button ---
    private static java.lang.ref.WeakReference<android.graphics.Bitmap> sTabGroupSrcRef;
    private static android.graphics.Bitmap sTabGroupScaledBmp;
    private static int sTabGroupScaledSz;
    public static void setTabGroupActionDrawable(android.widget.ImageView iv, Drawable dr) {
        if (iv == null) return;
        try {
            if (dr instanceof android.graphics.drawable.BitmapDrawable) {
                android.graphics.Bitmap bmp = ((android.graphics.drawable.BitmapDrawable) dr).getBitmap();
                if (bmp != null) {
                    int sz = Math.max(16, (int) (20f * iv.getResources().getDisplayMetrics().density + 0.5f));
                    if (bmp.getWidth() > sz || bmp.getHeight() > sz || dr.getIntrinsicWidth() > sz) {
                        android.graphics.Bitmap scaled = null;
                        synchronized (AndroidIcsCompat.class) {
                            if (sTabGroupSrcRef != null && sTabGroupSrcRef.get() == bmp && sTabGroupScaledSz == sz
                                    && sTabGroupScaledBmp != null && !sTabGroupScaledBmp.isRecycled()) {
                                scaled = sTabGroupScaledBmp;
                            } else {
                                scaled = android.graphics.Bitmap.createScaledBitmap(bmp, sz, sz, true);
                                sTabGroupSrcRef = new java.lang.ref.WeakReference<android.graphics.Bitmap>(bmp);
                                sTabGroupScaledBmp = scaled;
                                sTabGroupScaledSz = sz;
                            }
                        }
                        iv.setImageBitmap(scaled);
                        return;
                    }
                }
            }
        } catch (Throwable ignored) {}
        iv.setImageDrawable(dr);
    }

    // --- Resolve ConstraintLayout$LayoutParams start/end constraints on Android 4.0-4.1 (API < 17) ---
    // ViewGroup.resolveLayoutDirection() was added in API 17; without this, ConstraintLayout leaves all
    // layout_constraintStart_*/End_* unresolved (-1) and stacks children at x=0 (e.g. "Inactive tabs (4)" card)!
    private static Class<?> sClLpClass;
    private static java.lang.reflect.Method sClResolveMethod;
    public static void resolveChildrenLayoutDirection(ViewGroup vg) {
        if (vg == null || android.os.Build.VERSION.SDK_INT >= 17) return;
        int n = vg.getChildCount();
        for (int i = 0; i < n; i++) {
            View ch = vg.getChildAt(i);
            if (ch == null) continue;
            ViewGroup.LayoutParams lp = ch.getLayoutParams();
            if (lp == null) continue;
            try {
                Class<?> c = lp.getClass();
                java.lang.reflect.Method m = (c == sClLpClass) ? sClResolveMethod : null;
                if (m == null) {
                    m = c.getMethod("resolveLayoutDirection", int.class);
                    sClLpClass = c;
                    sClResolveMethod = m;
                }
                m.invoke(lp, 0);
            } catch (Throwable ignored) {}
        }
    }

    // --- Real ViewOutlineProvider + setClipToOutline rounded corners on Android 4.0 (API 15) ---
    private static final class OutlineState {
        j$.view.ViewOutlineProvider provider;
        boolean clip;
        boolean layoutListenerAttached;
        boolean preDrawAttached;
        int lastW = -1, lastH = -1, lastMask = -1;
        float lastRadius = -1f;
        Drawable lastBg;
    }
    private static final java.util.WeakHashMap<View, OutlineState> sOutlines = new java.util.WeakHashMap<View, OutlineState>();

    private static OutlineState getOrCreateOutlineState(View v) {
        synchronized (sOutlines) {
            OutlineState st = sOutlines.get(v);
            if (st == null) {
                st = new OutlineState();
                sOutlines.put(v, st);
            }
            return st;
        }
    }

    private static void ensureOutlineListeners(View v, final OutlineState st) {
        if (!st.layoutListenerAttached) {
            st.layoutListenerAttached = true;
            v.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
                @Override public void onLayoutChange(View view, int l, int t, int r, int b, int ol, int ot, int orr, int ob) {
                    if (st.clip && st.provider != null) applyRoundedOutline(view, st);
                }
            });
        }
        if (!st.preDrawAttached && v.getBackground() instanceof android.graphics.drawable.ColorDrawable) {
            final android.view.ViewTreeObserver vto = v.getViewTreeObserver();
            if (vto != null && vto.isAlive()) {
                st.preDrawAttached = true;
                final java.lang.ref.WeakReference<View> viewRef = new java.lang.ref.WeakReference<View>(v);
                vto.addOnPreDrawListener(new android.view.ViewTreeObserver.OnPreDrawListener() {
                    @Override public boolean onPreDraw() {
                        View vw = viewRef.get();
                        boolean remove = (vw == null || !st.clip || st.provider == null);
                        if (!remove) {
                            if (vw.getBackground() instanceof android.graphics.drawable.ColorDrawable) {
                                applyRoundedOutline(vw, st);
                            }
                            if (!(vw.getBackground() instanceof android.graphics.drawable.ColorDrawable) || vw.getWindowToken() == null) {
                                remove = true;
                            }
                        }
                        if (remove) {
                            st.preDrawAttached = false;
                            android.view.ViewTreeObserver cur = (vw != null) ? vw.getViewTreeObserver() : vto;
                            if (cur != null && cur.isAlive()) {
                                cur.removeOnPreDrawListener(this);
                            } else if (vto.isAlive()) {
                                vto.removeOnPreDrawListener(this);
                            }
                        }
                        return true;
                    }
                });
            }
        }
    }

    public static boolean getClipToOutline(View v) {
        if (v == null) return false;
        synchronized (sOutlines) {
            OutlineState st = sOutlines.get(v);
            return st != null && st.clip;
        }
    }

    public static j$.view.ViewOutlineProvider getOutlineProvider(View v) {
        if (v == null) return j$.view.ViewOutlineProvider.BACKGROUND;
        synchronized (sOutlines) {
            OutlineState st = sOutlines.get(v);
            return (st != null && st.provider != null) ? st.provider : j$.view.ViewOutlineProvider.BACKGROUND;
        }
    }

    public static void setOutlineProvider(View v, j$.view.ViewOutlineProvider p) {
        if (v == null) return;
        OutlineState st = getOrCreateOutlineState(v);
        st.provider = p;
        if (st.clip && p != null) {
            applyRoundedOutline(v, st);
            ensureOutlineListeners(v, st);
        }
    }

    public static void setClipToOutline(View v, boolean clip) {
        if (v == null) return;
        OutlineState st = getOrCreateOutlineState(v);
        st.clip = clip;
        if (clip && st.provider != null) {
            applyRoundedOutline(v, st);
            ensureOutlineListeners(v, st);
        }
    }

    public static void invalidateOutline(View v) {
        if (v == null) return;
        OutlineState st;
        synchronized (sOutlines) { st = sOutlines.get(v); }
        if (st != null && st.clip && st.provider != null) applyRoundedOutline(v, st);
    }

    private static void applyRoundedOutline(View v, OutlineState st) {
        try {
            j$.graphics.Outline out = new j$.graphics.Outline();
            st.provider.getOutline(v, out);
            if (!out.mHasRoundRect || out.mRadius <= 0f) return;
            float r = clampPillRadius(out.mRadius);
            int w = v.getWidth();
            int h = v.getHeight();
            boolean roundL = (out.mLeft >= 0);
            boolean roundT = (out.mTop >= 0);
            boolean roundR = (w <= 0 || out.mRight <= w);
            boolean roundB = (h <= 0 || out.mBottom <= h);
            int mask = (roundL ? 1 : 0) | (roundT ? 2 : 0) | (roundR ? 4 : 0) | (roundB ? 8 : 0);
            Drawable bg = v.getBackground();
            if (bg == st.lastBg && w == st.lastW && h == st.lastH && mask == st.lastMask && r == st.lastRadius) {
                return;
            }
            float tl = (roundL && roundT) ? r : 0f;
            float tr = (roundR && roundT) ? r : 0f;
            float br = (roundR && roundB) ? r : 0f;
            float bl = (roundL && roundB) ? r : 0f;
            float[] radii = new float[] { tl, tl, tr, tr, br, br, bl, bl };
            if (bg instanceof android.graphics.drawable.ColorDrawable) {
                int color = ((android.graphics.drawable.ColorDrawable) bg).getColor();
                GradientDrawable gd = new GradientDrawable();
                gd.setShape(GradientDrawable.RECTANGLE);
                gd.setColor(color);
                gd.setCornerRadii(radii);
                v.setBackgroundDrawable(gd);
                st.lastBg = gd;
            } else if (bg instanceof GradientDrawable) {
                Drawable m = bg.mutate();
                ((GradientDrawable) m).setCornerRadii(radii);
                st.lastBg = m;
            } else {
                st.lastBg = bg;
            }
            st.lastW = w; st.lastH = h; st.lastMask = mask; st.lastRadius = r;
        } catch (Throwable ignored) {}
    }

    // --- Enable native Skia clipPath on small rounded views (e.g. TabThumbnailView) on Android 4.0-4.2 ---
    public static void enableSoftwareClipPath(View v) {
        if (v != null && android.os.Build.VERSION.SDK_INT < 18) {
            try { v.setLayerType(View.LAYER_TYPE_SOFTWARE, null); } catch (Throwable ignored) {}
        }
    }

    // --- API 24/26 Animator helpers for QJ6 / Vc1 / b54 / Mf3 / Cf3 ---
    public static long getTotalDuration(android.animation.Animator a) {
        if (a == null) return 0L;
        long d = a.getDuration();
        if (d < 0L) return -1L;
        return a.getStartDelay() + d;
    }
    public static long getCurrentPlayTime(android.animation.AnimatorSet set) {
        if (set == null) return 0L;
        try {
            java.util.ArrayList<android.animation.Animator> kids = set.getChildAnimations();
            if (kids != null) {
                for (int i = 0; i < kids.size(); i++) {
                    android.animation.Animator c = kids.get(i);
                    if (c instanceof android.animation.ValueAnimator) {
                        return ((android.animation.ValueAnimator) c).getCurrentPlayTime();
                    }
                }
            }
        } catch (Throwable ignored) {}
        return 0L;
    }
    public static void reverseAnimatorSet(android.animation.AnimatorSet set) {
        if (set == null) return;
        try {
            java.util.ArrayList<android.animation.Animator> kids = set.getChildAnimations();
            if (kids != null) {
                for (int i = 0; i < kids.size(); i++) {
                    android.animation.Animator c = kids.get(i);
                    if (c instanceof android.animation.ValueAnimator) {
                        ((android.animation.ValueAnimator) c).reverse();
                    }
                }
            }
        } catch (Throwable ignored) {}
    }
    public static void onAnimationStart2(android.animation.Animator.AnimatorListener l, android.animation.Animator a, boolean isReverse) {
        if (l != null) l.onAnimationStart(a);
    }
    public static void onAnimationEnd2(android.animation.Animator.AnimatorListener l, android.animation.Animator a, boolean isReverse) {
        if (l != null) l.onAnimationEnd(a);
    }
    public static void setCurrentPlayTime(android.animation.AnimatorSet set, long playTime) {
        if (set == null) return;
        try {
            java.util.ArrayList<android.animation.Animator> kids = set.getChildAnimations();
            if (kids != null) {
                for (int i = 0; i < kids.size(); i++) {
                    android.animation.Animator c = kids.get(i);
                    if (c instanceof android.animation.ValueAnimator) {
                        ((android.animation.ValueAnimator) c).setCurrentPlayTime(playTime);
                    }
                }
            }
        } catch (Throwable ignored) {}
    }

    // --- API 16-26 crash-prevention compat helpers (Downloads, Android 7.0, Clipboard, Accessibility, UI) ---
    private static volatile boolean sSpinnerReflectInit;
    private static Class<?> sThemedSpinnerCls;
    private static java.lang.reflect.Method sSpinnerGetTheme, sSpinnerSetTheme;
    public static void applySpinnerAdapterTheme(android.widget.SpinnerAdapter adapter, android.content.res.Resources.Theme theme) {
        if (adapter == null || theme == null || android.os.Build.VERSION.SDK_INT < 23) return;
        try {
            if (!sSpinnerReflectInit) {
                try {
                    sThemedSpinnerCls = Class.forName("android.widget.ThemedSpinnerAdapter");
                    sSpinnerGetTheme = sThemedSpinnerCls.getMethod("getDropDownViewTheme");
                    sSpinnerSetTheme = sThemedSpinnerCls.getMethod("setDropDownViewTheme", android.content.res.Resources.Theme.class);
                } catch (Throwable ignored) {}
                sSpinnerReflectInit = true;
            }
            if (sThemedSpinnerCls != null && sThemedSpinnerCls.isInstance(adapter) && sSpinnerGetTheme != null && sSpinnerSetTheme != null) {
                Object cur = sSpinnerGetTheme.invoke(adapter);
                if (!j$.util.Objects.equals(cur, theme)) {
                    sSpinnerSetTheme.invoke(adapter, theme);
                }
            }
        } catch (Throwable ignored) {}
    }

    private static volatile boolean sPopupMaxHInit;
    private static java.lang.reflect.Method sPopupMaxH3;
    public static int getMaxAvailableHeight(PopupWindow pw, View anchor, int yOffset, boolean ignoreBottomDecorations) {
        if (pw == null || anchor == null) return 0;
        if (android.os.Build.VERSION.SDK_INT >= 24) {
            if (!sPopupMaxHInit) {
                try {
                    sPopupMaxH3 = PopupWindow.class.getMethod("getMaxAvailableHeight", View.class, int.class, boolean.class);
                } catch (Throwable ignored) {}
                sPopupMaxHInit = true;
            }
            if (sPopupMaxH3 != null) {
                try { return ((Integer) sPopupMaxH3.invoke(pw, anchor, Integer.valueOf(yOffset), Boolean.valueOf(ignoreBottomDecorations))).intValue(); }
                catch (Throwable ignored) {}
            }
        }
        return pw.getMaxAvailableHeight(anchor, yOffset);
    }

    private static volatile boolean sPiFgInit;
    private static java.lang.reflect.Method sPiGetFgSvc;
    public static PendingIntent getForegroundService(Context ctx, int req, Intent intent, int flags) {
        if (ctx == null) return null;
        if (android.os.Build.VERSION.SDK_INT >= 26) {
            if (!sPiFgInit) {
                try {
                    sPiGetFgSvc = PendingIntent.class.getMethod("getForegroundService", Context.class, int.class, Intent.class, int.class);
                } catch (Throwable ignored) {}
                sPiFgInit = true;
            }
            if (sPiGetFgSvc != null) {
                try { return (PendingIntent) sPiGetFgSvc.invoke(null, ctx, Integer.valueOf(req), intent, Integer.valueOf(flags)); }
                catch (Throwable ignored) {}
            }
        }
        return getService(ctx, req, intent, flags);
    }

    private static volatile boolean sClipTsInit;
    private static java.lang.reflect.Method sClipGetTs;
    public static long getClipTimestamp(ClipDescription cd) {
        if (cd == null) return 0L;
        if (android.os.Build.VERSION.SDK_INT >= 26) {
            if (!sClipTsInit) {
                try { sClipGetTs = ClipDescription.class.getMethod("getTimestamp"); } catch (Throwable ignored) {}
                sClipTsInit = true;
            }
            if (sClipGetTs != null) {
                try { return ((Long) sClipGetTs.invoke(cd)).longValue(); } catch (Throwable ignored) {}
            }
        }
        return 0L;
    }
    public static void setClipExtras(ClipDescription cd, j$.os.PersistableBundle pb) {}
    public static void addClipItem(ClipData cd, ContentResolver cr, ClipData.Item item) {
        if (cd != null && item != null) cd.addItem(item);
    }

    private static final ThreadLocal<java.util.Random> sThreadRandom = new ThreadLocal<java.util.Random>() {
        @Override protected java.util.Random initialValue() { return new java.util.Random(); }
    };
    public static java.util.Random currentRandom() {
        return sThreadRandom.get();
    }

    public static void onDescendantInvalidated(ViewParent vp, View child, View target) {
        if (vp instanceof View) {
            ((View) vp).invalidate();
        }
    }

    private static volatile boolean sGdColorsInit;
    private static java.lang.reflect.Method sGdGetColors;
    public static int[] getColors(android.graphics.drawable.GradientDrawable gd) {
        if (gd == null) return null;
        if (android.os.Build.VERSION.SDK_INT >= 24) {
            if (!sGdColorsInit) {
                try { sGdGetColors = android.graphics.drawable.GradientDrawable.class.getMethod("getColors"); } catch (Throwable ignored) {}
                sGdColorsInit = true;
            }
            if (sGdGetColors != null) {
                try { return (int[]) sGdGetColors.invoke(gd); } catch (Throwable ignored) {}
            }
        }
        return null;
    }

    public static void removeFlags(Intent intent, int flags) {
        if (intent != null) {
            intent.setFlags(intent.getFlags() & ~flags);
        }
    }

    public static float[] approximatePath(Path path, float acceptableError) {
        if (path == null) return new float[] { 0f, 0f, 0f, 1f, 1f, 1f };
        try {
            android.graphics.PathMeasure pm = new android.graphics.PathMeasure(path, false);
            float total = pm.getLength();
            if (total <= 0f) return new float[] { 0f, 0f, 0f, 1f, 1f, 1f };
            int steps = 32;
            float[] out = new float[(steps + 1) * 3];
            float[] pos = new float[2];
            for (int i = 0; i <= steps; i++) {
                float frac = (float) i / (float) steps;
                pm.getPosTan(total * frac, pos, null);
                out[i * 3] = frac;
                out[i * 3 + 1] = pos[0];
                out[i * 3 + 2] = pos[1];
            }
            return out;
        } catch (Throwable ignored) {
            return new float[] { 0f, 0f, 0f, 1f, 1f, 1f };
        }
    }

    public static void seekTo(android.media.MediaPlayer mp, long msec, int mode) {
        if (mp != null) mp.seekTo((int) msec);
    }

    public static android.media.ExifInterface newExifInterface(java.io.FileDescriptor fd) throws java.io.IOException {
        if (android.os.Build.VERSION.SDK_INT >= 24 && fd != null) {
            try {
                java.lang.reflect.Constructor<android.media.ExifInterface> c =
                    android.media.ExifInterface.class.getConstructor(java.io.FileDescriptor.class);
                return c.newInstance(fd);
            } catch (java.lang.reflect.InvocationTargetException ite) {
                if (ite.getCause() instanceof java.io.IOException) throw (java.io.IOException) ite.getCause();
            } catch (Throwable ignored) {}
        }
        throw new java.io.IOException("ExifInterface(FileDescriptor) requires API 24");
    }

    public static j$.text.TextDirectionHeuristic getTextDirectionHeuristic(TextView tv) {
        return j$.text.TextDirectionHeuristics.FIRSTSTRONG_LTR;
    }

    public static android.text.BoringLayout.Metrics isBoring(
            CharSequence text, android.text.TextPaint paint,
            j$.text.TextDirectionHeuristic textDir, boolean fallbackLineSpacing,
            android.text.BoringLayout.Metrics metrics) {
        return android.text.BoringLayout.isBoring(text, paint, metrics);
    }

    public static j$.bluetooth.BluetoothGatt connectGatt(
            android.bluetooth.BluetoothDevice dev, Context ctx, boolean autoConnect,
            j$.bluetooth.BluetoothGattCallback cb, int transport) {
        return null;
    }

    public static void setAvailableExtraData(android.view.accessibility.AccessibilityNodeInfo n, List<String> data) {}
    public static void setDrawingOrder(android.view.accessibility.AccessibilityNodeInfo n, int order) {}
    public static void setImportantForAccessibility(android.view.accessibility.AccessibilityNodeInfo n, boolean imp) {}
    public static boolean isImportantForAccessibility(android.view.accessibility.AccessibilityNodeInfo n) { return true; }
    public static CharSequence getHintText(android.view.accessibility.AccessibilityNodeInfo n) { return null; }
    public static boolean isShowingHintText(android.view.accessibility.AccessibilityNodeInfo n) { return false; }

    public static boolean enterPictureInPictureMode(Activity a, Object params) { return false; }
    public static void setPictureInPictureParams(Activity a, Object params) {}
    public static Object requestDragAndDropPermissions(Activity a, android.view.DragEvent ev) { return null; }

    public static boolean hasBearingAccuracy(android.location.Location loc) { return false; }
    public static float getBearingAccuracyDegrees(android.location.Location loc) { return 0f; }
    public static boolean hasSpeedAccuracy(android.location.Location loc) { return false; }
    public static float getSpeedAccuracyMetersPerSecond(android.location.Location loc) { return 0f; }
    public static boolean hasVerticalAccuracy(android.location.Location loc) { return false; }
    public static float getVerticalAccuracyMeters(android.location.Location loc) { return 0f; }

    public static void closeConnection(android.view.inputmethod.InputConnectionWrapper icw) {}
    public static boolean commitContent(android.view.inputmethod.InputConnectionWrapper icw, Object info, int flags, Bundle opts) { return false; }
    public static void onPointerCaptureChanged(android.view.Window.Callback cb, boolean hasCapture) {}
    public static void onProvideKeyboardShortcuts(android.view.Window.Callback cb, List<?> data, android.view.Menu menu, int deviceId) {}

    // --- API 24-25 field access guards (EditorInfo.contentMimeTypes, ApplicationInfo.deviceProtectedDataDir, FeatureInfo.version) ---
    private static volatile boolean sApi24FieldsInit;
    private static java.lang.reflect.Field sEiMimeTypes, sAiDevProtDir, sFiVersion;
    private static void initApi24FieldsReflect() {
        if (sApi24FieldsInit) return;
        if (Build.VERSION.SDK_INT >= 24) {
            try { sAiDevProtDir = ApplicationInfo.class.getField("deviceProtectedDataDir"); } catch (Throwable ignored) {}
            try { sFiVersion = android.content.pm.FeatureInfo.class.getField("version"); } catch (Throwable ignored) {}
        }
        if (Build.VERSION.SDK_INT >= 25) {
            try { sEiMimeTypes = android.view.inputmethod.EditorInfo.class.getField("contentMimeTypes"); } catch (Throwable ignored) {}
        }
        sApi24FieldsInit = true;
    }
    public static void setEditorContentMimeTypes(android.view.inputmethod.EditorInfo ei, String[] mimes) {
        if (ei != null && Build.VERSION.SDK_INT >= 25) {
            initApi24FieldsReflect();
            if (sEiMimeTypes != null) try { sEiMimeTypes.set(ei, mimes); } catch (Throwable ignored) {}
        }
    }
    public static String getDeviceProtectedDataDir(ApplicationInfo ai) {
        if (ai == null) return null;
        if (Build.VERSION.SDK_INT >= 24) {
            initApi24FieldsReflect();
            if (sAiDevProtDir != null) {
                try {
                    String s = (String) sAiDevProtDir.get(ai);
                    if (s != null) return s;
                } catch (Throwable ignored) {}
            }
        }
        return ai.dataDir;
    }
    public static int getFeatureInfoVersion(android.content.pm.FeatureInfo fi) {
        if (fi != null && Build.VERSION.SDK_INT >= 24) {
            initApi24FieldsReflect();
            if (sFiVersion != null) try { return sFiVersion.getInt(fi); } catch (Throwable ignored) {}
        }
        return 0;
    }
}
""")

# 8b. In-Activity DecorView Overlay PopupWindow for Android 4.0 (eliminates SurfaceFlinger black corners on 3-dot Menu & IPH tooltips!)
add("j$/widget/IcsOverlayPopupWindow.java", """
package j$.widget;

import android.content.Context;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewParent;
import android.widget.FrameLayout;
import android.widget.PopupWindow;

public class IcsOverlayPopupWindow extends PopupWindow {
    private final Context mCtx;
    private View mContent;
    private Drawable mBg;
    private int mW = ViewGroup.LayoutParams.WRAP_CONTENT;
    private int mH = ViewGroup.LayoutParams.WRAP_CONTENT;
    private boolean mFocus;
    private boolean mOutsideTouch;
    private boolean mClippingEnabled = true;
    private View.OnTouchListener mTouchInterceptor;
    private OnDismissListener mDismissListener;
    private boolean mShowing;
    private boolean mUsingSuper;
    private ViewGroup mDecorHost;
    private OverlayRoot mOverlayRoot;
    private FrameLayout mCardHost;

    public IcsOverlayPopupWindow(Context ctx) {
        super(ctx);
        mCtx = ctx;
    }

    @Override public void setContentView(View contentView) {
        mContent = contentView;
        super.setContentView(contentView);
    }
    @Override public View getContentView() { return mContent; }

    @Override public void setBackgroundDrawable(Drawable background) {
        mBg = background;
        super.setBackgroundDrawable(background);
        if (mCardHost != null) mCardHost.setBackgroundDrawable(background);
    }
    @Override public Drawable getBackground() { return mBg; }

    @Override public void setWidth(int width) { mW = width; super.setWidth(width); }
    @Override public int getWidth() { return mW; }
    @Override public void setHeight(int height) { mH = height; super.setHeight(height); }
    @Override public int getHeight() { return mH; }

    @Override public void setFocusable(boolean focusable) { mFocus = focusable; super.setFocusable(focusable); }
    @Override public boolean isFocusable() { return mFocus; }
    @Override public void setOutsideTouchable(boolean touchable) { mOutsideTouch = touchable; super.setOutsideTouchable(touchable); }
    @Override public boolean isOutsideTouchable() { return mOutsideTouch; }

    @Override public void setClippingEnabled(boolean enabled) {
        mClippingEnabled = enabled;
        super.setClippingEnabled(enabled);
    }
    @Override public boolean isClippingEnabled() { return mClippingEnabled; }

    @Override public void setTouchInterceptor(View.OnTouchListener l) { mTouchInterceptor = l; super.setTouchInterceptor(l); }
    @Override public void setOnDismissListener(OnDismissListener onDismissListener) {
        mDismissListener = onDismissListener;
        super.setOnDismissListener(onDismissListener);
    }

    @Override public boolean isShowing() {
        return mUsingSuper ? super.isShowing() : mShowing;
    }

    private Rect getVisibleHostRect(ViewGroup host, int[] hostLoc) {
        host.getLocationOnScreen(hostLoc);
        int hostW = host.getWidth();
        int hostH = host.getHeight();
        if (hostW <= 0 || hostH <= 0) {
            android.util.DisplayMetrics dm = mCtx.getResources().getDisplayMetrics();
            if (hostW <= 0) hostW = dm.widthPixels;
            if (hostH <= 0) hostH = dm.heightPixels;
        }
        Rect vis = new Rect();
        host.getWindowVisibleDisplayFrame(vis);
        int vl = 0, vt = 0, vr = hostW, vb = hostH;
        if (vis.right > vis.left && vis.bottom > vis.top) {
            vl = Math.max(0, vis.left - hostLoc[0]);
            vt = Math.max(0, vis.top - hostLoc[1]);
            vr = Math.min(hostW, vis.right - hostLoc[0]);
            vb = Math.min(hostH, vis.bottom - hostLoc[1]);
            if (vr <= vl) { vl = 0; vr = hostW; }
            if (vb <= vt) { vt = 0; vb = hostH; }
        }
        return new Rect(vl, vt, vr, vb);
    }

    private int measureCardDim(View card, int specSize, int availW, int availH, boolean isWidth) {
        int avail = isWidth ? availW : availH;
        if (specSize > 0) return mClippingEnabled ? Math.min(specSize, avail) : specSize;
        if (specSize == ViewGroup.LayoutParams.MATCH_PARENT) return avail;
        if (card == null) return 0;
        int wSpec = (mW > 0)
            ? View.MeasureSpec.makeMeasureSpec(mClippingEnabled ? Math.min(mW, availW) : mW, View.MeasureSpec.EXACTLY)
            : View.MeasureSpec.makeMeasureSpec(availW, View.MeasureSpec.AT_MOST);
        int hSpec = (mH > 0)
            ? View.MeasureSpec.makeMeasureSpec(mClippingEnabled ? Math.min(mH, availH) : mH, View.MeasureSpec.EXACTLY)
            : View.MeasureSpec.makeMeasureSpec(availH, View.MeasureSpec.AT_MOST);
        try {
            card.measure(wSpec, hSpec);
            int m = isWidth ? card.getMeasuredWidth() : card.getMeasuredHeight();
            return mClippingEnabled ? Math.min(m, avail) : m;
        } catch (Throwable ignored) {
            return 0;
        }
    }

    private int clampPos(int pos, int size, int minEdge, int maxEdge) {
        if (!mClippingEnabled) return pos;
        if (pos + size > maxEdge) pos = maxEdge - size;
        if (pos < minEdge) pos = minEdge;
        return pos;
    }

    private final class OverlayRoot extends FrameLayout {
        OverlayRoot(Context c) {
            super(c);
        }
        @Override protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
            if (mClippingEnabled && mCardHost != null && mDecorHost != null) {
                int[] loc = new int[2];
                Rect vis = getVisibleHostRect(mDecorHost, loc);
                int availW = Math.max(1, vis.width());
                int availH = Math.max(1, vis.height());
                FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) mCardHost.getLayoutParams();
                if (lp != null) {
                    if (lp.width > availW) lp.width = availW;
                    if (lp.height > availH) lp.height = availH;
                }
            }
            super.onMeasure(widthMeasureSpec, heightMeasureSpec);
        }
        @Override protected void onLayout(boolean changed, int left, int top, int right, int bottom) {
            super.onLayout(changed, left, top, right, bottom);
            if (mClippingEnabled && mCardHost != null && mDecorHost != null) {
                int[] loc = new int[2];
                Rect vis = getVisibleHostRect(mDecorHost, loc);
                int cw = mCardHost.getMeasuredWidth();
                int ch = mCardHost.getMeasuredHeight();
                if (cw > 0 && ch > 0) {
                    int cl = clampPos(mCardHost.getLeft(), cw, vis.left, vis.right);
                    int ct = clampPos(mCardHost.getTop(), ch, vis.top, vis.bottom);
                    if (cl != mCardHost.getLeft() || ct != mCardHost.getTop()) {
                        mCardHost.layout(cl, ct, cl + cw, ct + ch);
                    }
                }
            }
        }
        @Override public boolean dispatchTouchEvent(MotionEvent ev) {
            if (mCardHost != null) {
                float x = ev.getX();
                float y = ev.getY();
                boolean inside = x >= mCardHost.getLeft() && x <= mCardHost.getRight()
                              && y >= mCardHost.getTop()  && y <= mCardHost.getBottom();
                if (mTouchInterceptor != null) {
                    MotionEvent localEv = MotionEvent.obtain(ev);
                    localEv.offsetLocation(-mCardHost.getLeft(), -mCardHost.getTop());
                    boolean handled = false;
                    try { handled = mTouchInterceptor.onTouch(mCardHost, localEv); } catch (Throwable ignored) {}
                    localEv.recycle();
                    if (handled) return true;
                }
                if (inside) {
                    return super.dispatchTouchEvent(ev);
                }
                if (ev.getAction() == MotionEvent.ACTION_DOWN) {
                    if (mFocus || mOutsideTouch) {
                        dismiss();
                    }
                }
                return mFocus;
            }
            return super.dispatchTouchEvent(ev);
        }
        @Override public boolean dispatchKeyEvent(KeyEvent event) {
            if (event.getKeyCode() == KeyEvent.KEYCODE_BACK) {
                if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) {
                    return true;
                }
                if (event.getAction() == KeyEvent.ACTION_UP) {
                    dismiss();
                    return true;
                }
            }
            return super.dispatchKeyEvent(event);
        }
    }

    @Override public void showAsDropDown(View anchor) {
        showAsDropDown(anchor, 0, 0, Gravity.TOP | Gravity.START);
    }

    @Override public void showAsDropDown(View anchor, int xoff, int yoff) {
        showAsDropDown(anchor, xoff, yoff, Gravity.TOP | Gravity.START);
    }

    public void showAsDropDown(View anchor, int xoff, int yoff, int gravity) {
        if (anchor == null) return;
        int[] aLoc = new int[2];
        anchor.getLocationOnScreen(aLoc);
        View root = anchor.getRootView();
        int screenX = aLoc[0] + xoff;
        int screenY = aLoc[1] + anchor.getHeight() + yoff;
        if (root instanceof FrameLayout) {
            ViewGroup host = (ViewGroup) root;
            int[] hostLoc = new int[2];
            Rect vis = getVisibleHostRect(host, hostLoc);
            int availW = Math.max(1, vis.width());
            int availH = Math.max(1, vis.height());
            int effW = (mW > 0) ? Math.min(mW, availW) : measureCardDim(mContent, mW, availW, availH, true);
            int effH = (mH > 0) ? Math.min(mH, availH) : measureCardDim(mContent, mH, availW, availH, false);
            int hGrav = Gravity.getAbsoluteGravity(gravity, j$.AndroidIcsCompat.getLayoutDirection(anchor)) & Gravity.HORIZONTAL_GRAVITY_MASK;
            if (hGrav == Gravity.RIGHT) {
                screenX = aLoc[0] + anchor.getWidth() - effW + xoff;
            }
            int localBelow = (aLoc[1] + anchor.getHeight() + yoff) - hostLoc[1];
            int spaceBelow = vis.bottom - (aLoc[1] + anchor.getHeight() - hostLoc[1]);
            int spaceAbove = (aLoc[1] - hostLoc[1]) - vis.top;
            if (mClippingEnabled && localBelow + effH > vis.bottom && spaceAbove > spaceBelow) {
                // Flip cleanly above bottom-anchored buttons (bottom toolbar / nav controls)
                screenY = aLoc[1] - effH + yoff;
            }
        }
        showAtLocation(anchor, Gravity.NO_GRAVITY, screenX, screenY);
    }

    @Override public void showAtLocation(View parent, int gravity, int x, int y) {
        if (mShowing || mUsingSuper) dismiss();
        if (parent == null || mContent == null) return;
        View root = parent.getRootView();
        if (!(root instanceof FrameLayout)) {
            mUsingSuper = true;
            super.showAtLocation(parent, gravity, x, y);
            return;
        }
        mUsingSuper = false;
        ViewGroup host = (ViewGroup) root;
        int[] hostLoc = new int[2];
        Rect vis = getVisibleHostRect(host, hostLoc);
        int availW = Math.max(1, vis.width());
        int availH = Math.max(1, vis.height());

        ViewParent oldP = mContent.getParent();
        if (oldP instanceof ViewGroup) {
            ((ViewGroup) oldP).removeView(mContent);
        }

        mOverlayRoot = new OverlayRoot(mCtx);
        mOverlayRoot.setClipChildren(false);
        mOverlayRoot.setClipToPadding(false);

        mCardHost = new FrameLayout(mCtx);
        if (mBg != null) {
            mCardHost.setBackgroundDrawable(mBg);
        }
        int cw = (mW == ViewGroup.LayoutParams.WRAP_CONTENT) ? ViewGroup.LayoutParams.WRAP_CONTENT : ViewGroup.LayoutParams.MATCH_PARENT;
        int ch = (mH == ViewGroup.LayoutParams.WRAP_CONTENT) ? ViewGroup.LayoutParams.WRAP_CONTENT : ViewGroup.LayoutParams.MATCH_PARENT;
        mCardHost.addView(mContent, new FrameLayout.LayoutParams(cw, ch));

        int effW = measureCardDim(mCardHost, mW, availW, availH, true);
        int effH = measureCardDim(mCardHost, mH, availW, availH, false);

        int absGrav = Gravity.getAbsoluteGravity(gravity, j$.AndroidIcsCompat.getLayoutDirection(host));
        int hGrav = absGrav & Gravity.HORIZONTAL_GRAVITY_MASK;
        int vGrav = absGrav & Gravity.VERTICAL_GRAVITY_MASK;

        int localX;
        if (hGrav == Gravity.RIGHT) {
            localX = vis.right - effW - x;
        } else if (hGrav == Gravity.CENTER_HORIZONTAL) {
            localX = vis.left + (availW - effW) / 2 + x;
        } else {
            localX = x - hostLoc[0];
        }

        int localY;
        if (vGrav == Gravity.BOTTOM) {
            localY = vis.bottom - effH - y;
        } else if (vGrav == Gravity.CENTER_VERTICAL) {
            localY = vis.top + (availH - effH) / 2 + y;
        } else {
            localY = y - hostLoc[1];
        }

        localX = clampPos(localX, effW, vis.left, vis.right);
        localY = clampPos(localY, effH, vis.top, vis.bottom);

        int lpW = (mW > 0 && mClippingEnabled) ? Math.min(mW, availW) : mW;
        int lpH = (mH > 0 && mClippingEnabled) ? Math.min(mH, availH) : mH;
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(lpW, lpH);
        lp.gravity = Gravity.TOP | Gravity.LEFT;
        lp.leftMargin = localX;
        lp.topMargin = localY;
        mOverlayRoot.addView(mCardHost, lp);

        host.addView(mOverlayRoot, new FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        mDecorHost = host;
        mShowing = true;
        if (mFocus) {
            mOverlayRoot.setFocusable(true);
            mOverlayRoot.setFocusableInTouchMode(true);
            mOverlayRoot.requestFocus();
        }
    }

    @Override public void update(int width, int height) {
        if (mUsingSuper) { super.update(width, height); return; }
        if (!mShowing || mCardHost == null || mDecorHost == null) return;
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) mCardHost.getLayoutParams();
        if (lp == null) return;
        int[] hostLoc = new int[2];
        Rect vis = getVisibleHostRect(mDecorHost, hostLoc);
        int availW = Math.max(1, vis.width());
        int availH = Math.max(1, vis.height());
        // In PopupWindow.update(), -1 means "keep existing dimension unchanged" (NOT MATCH_PARENT!).
        if (width >= 0 || width == ViewGroup.LayoutParams.WRAP_CONTENT) {
            mW = width;
            lp.width = (width > 0 && mClippingEnabled) ? Math.min(width, availW) : width;
        }
        if (height >= 0 || height == ViewGroup.LayoutParams.WRAP_CONTENT) {
            mH = height;
            lp.height = (height > 0 && mClippingEnabled) ? Math.min(height, availH) : height;
        }
        int effW = measureCardDim(mCardHost, mW, availW, availH, true);
        int effH = measureCardDim(mCardHost, mH, availW, availH, false);
        lp.leftMargin = clampPos(lp.leftMargin, effW, vis.left, vis.right);
        lp.topMargin = clampPos(lp.topMargin, effH, vis.top, vis.bottom);
        mCardHost.setLayoutParams(lp);
        mCardHost.requestLayout();
    }

    @Override public void update(int x, int y, int width, int height, boolean force) {
        if (mUsingSuper) { super.update(x, y, width, height, force); return; }
        if (!mShowing || mCardHost == null || mDecorHost == null) return;
        int[] hostLoc = new int[2];
        Rect vis = getVisibleHostRect(mDecorHost, hostLoc);
        int availW = Math.max(1, vis.width());
        int availH = Math.max(1, vis.height());
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) mCardHost.getLayoutParams();
        if (lp == null) return;
        // In PopupWindow.update(), -1 means "keep existing dimension unchanged" (NOT MATCH_PARENT!).
        if (width >= 0 || width == ViewGroup.LayoutParams.WRAP_CONTENT) {
            mW = width;
            lp.width = (width > 0 && mClippingEnabled) ? Math.min(width, availW) : width;
        }
        if (height >= 0 || height == ViewGroup.LayoutParams.WRAP_CONTENT) {
            mH = height;
            lp.height = (height > 0 && mClippingEnabled) ? Math.min(height, availH) : height;
        }
        int effW = measureCardDim(mCardHost, mW, availW, availH, true);
        int effH = measureCardDim(mCardHost, mH, availW, availH, false);
        lp.leftMargin = clampPos(x - hostLoc[0], effW, vis.left, vis.right);
        lp.topMargin = clampPos(y - hostLoc[1], effH, vis.top, vis.bottom);
        mCardHost.setLayoutParams(lp);
        mCardHost.requestLayout();
    }

    @Override public void update(int x, int y, int width, int height) {
        update(x, y, width, height, false);
    }

    @Override public void dismiss() {
        if (mUsingSuper) {
            mUsingSuper = false;
            try { super.dismiss(); } catch (Throwable ignored) {}
            return;
        }
        if (!mShowing) return;
        mShowing = false;
        try {
            if (mCardHost != null && mContent != null) {
                mCardHost.removeView(mContent);
            }
            if (mDecorHost != null && mOverlayRoot != null) {
                mDecorHost.removeView(mOverlayRoot);
            }
        } catch (Throwable ignored) {}
        mOverlayRoot = null;
        mCardHost = null;
        mDecorHost = null;
        if (mDismissListener != null) {
            try { mDismissListener.onDismiss(); } catch (Throwable ignored) {}
        }
    }
}
""")

# 8c. Low-Memory Streaming MultiDexCompat (32 KB buffer instead of 24+ MB ByteArrayOutputStream spike!)
#     Prevents Dalvik OutOfMemoryError on launch on 768 MB - 1 GB ICS/JB devices (Galaxy S2 LTE, GT-S7562i)!
add("j$/MultiDexCompat.java", """
package j$;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.os.Build;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.RandomAccessFile;
import java.lang.reflect.Array;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.zip.CRC32;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipOutputStream;

public final class MultiDexCompat {
    private static final String TAG = "ChromeKKMultiDex";
    private static volatile boolean sInstalled = false;

    public static synchronized void install(Context context) {
        if (sInstalled || context == null) return;
        sInstalled = true;

        // Preload ICS/KitKat native compatibility shims before libmonochrome.so is ever loaded
        try { System.loadLibrary("aaudio"); } catch (Throwable t) { Log.w(TAG, "preload aaudio: " + t); }
        try { System.loadLibrary("mediandk"); } catch (Throwable t) { Log.w(TAG, "preload mediandk: " + t); }
        try { System.loadLibrary("OpenKKES"); } catch (Throwable t) { Log.w(TAG, "preload OpenKKES: " + t); }
        try { System.loadLibrary("EG_"); } catch (Throwable t) { Log.w(TAG, "preload EG_: " + t); }

        if (Build.VERSION.SDK_INT >= 21) return;

        try {
            ApplicationInfo appInfo = context.getApplicationInfo();
            if (appInfo == null || appInfo.sourceDir == null) return;
            File sourceApk = new File(appInfo.sourceDir);
            File dexDir = new File(appInfo.dataDir, "kk_multidex");
            File optDir = new File(dexDir, "odex");
            dexDir.mkdirs();
            optDir.mkdirs();

            File lockFile = new File(dexDir, "install.lock");
            RandomAccessFile raf = new RandomAccessFile(lockFile, "rw");
            FileChannel ch = raf.getChannel();
            FileLock lock = ch.lock();
            List<File> secondaryZips = new ArrayList<File>();
            try {
                String stamp = sourceApk.length() + "_" + sourceApk.lastModified();
                File stampFile = new File(dexDir, "stamp.txt");
                boolean valid = false;
                if (stampFile.exists()) {
                    try {
                        byte[] sb = new byte[128];
                        FileInputStream fis = new FileInputStream(stampFile);
                        int n = fis.read(sb);
                        fis.close();
                        if (n > 0 && stamp.equals(new String(sb, 0, n, "UTF-8").trim())) {
                            valid = true;
                        }
                    } catch (Throwable ignored) {}
                }

                if (!valid) {
                    // Clean stale dexopt files before re-extracting/dexopting on APK upgrade
                    File[] staleOdex = optDir.listFiles();
                    if (staleOdex != null) {
                        for (File sf : staleOdex) { try { sf.delete(); } catch (Throwable ignored) {} }
                    }
                }

                ZipFile apkZip = new ZipFile(sourceApk);
                try {
                    byte[] copyBuf = new byte[32768];
                    for (int idx = 2; idx <= 20; idx++) {
                        String entryName = "classes" + idx + ".dex";
                        ZipEntry ze = apkZip.getEntry(entryName);
                        if (ze == null) break;
                        File outZip = new File(dexDir, "classes" + idx + ".zip");
                        if (!valid || !outZip.exists() || outZip.length() < 64) {
                            extractDexToStoredZip(apkZip, ze, outZip, copyBuf);
                        }
                        secondaryZips.add(outZip);
                    }
                } finally {
                    apkZip.close();
                }

                // Hold FileLock across installSecondaryDexes() so concurrent Browser/GPU/Renderer processes
                // on first boot/upgrade serialize dexopt cleanly instead of corrupting each other's odex!
                if (!secondaryZips.isEmpty()) {
                    installSecondaryDexes(context.getClassLoader(), optDir, secondaryZips);
                    Log.i(TAG, "Installed " + secondaryZips.size() + " secondary DEX archives on API " + Build.VERSION.SDK_INT);
                }

                if (!valid) {
                    FileOutputStream fos = new FileOutputStream(stampFile);
                    fos.write(stamp.getBytes("UTF-8"));
                    fos.close();
                }
            } finally {
                try { lock.release(); } catch (Throwable ignored) {}
                try { ch.close(); } catch (Throwable ignored) {}
                try { raf.close(); } catch (Throwable ignored) {}
            }
        } catch (Throwable t) {
            Log.e(TAG, "MultiDex installation failed!", t);
            throw new RuntimeException("MultiDexCompat failed: " + t.getMessage(), t);
        }
    }

    private static void extractDexToStoredZip(ZipFile apkZip, ZipEntry ze, File outZip, byte[] buf) throws IOException {
        File tmp = new File(outZip.getParentFile(), outZip.getName() + ".tmp." + android.os.Process.myPid());
        long size = ze.getSize();
        long crcVal = ze.getCrc();
        // Streaming Pass 1 (only if ZipEntry lacks size or CRC32): uses 32 KB heap instead of 24+ MB!
        if (size <= 0L || crcVal < 0L) {
            CRC32 crc = new CRC32();
            long total = 0L;
            InputStream is1 = new BufferedInputStream(apkZip.getInputStream(ze), 32768);
            try {
                int r;
                while ((r = is1.read(buf)) != -1) {
                    crc.update(buf, 0, r);
                    total += r;
                }
            } finally {
                is1.close();
            }
            size = total;
            crcVal = crc.getValue();
        }

        // Streaming Pass 2: stream straight from APK entry into STORED zip entry using the 32 KB buffer!
        boolean ok = false;
        try {
            ZipOutputStream zos = new ZipOutputStream(new BufferedOutputStream(new FileOutputStream(tmp), 32768));
            try {
                ZipEntry entry = new ZipEntry("classes.dex");
                entry.setMethod(ZipEntry.STORED);
                entry.setSize(size);
                entry.setCompressedSize(size);
                entry.setCrc(crcVal);
                zos.putNextEntry(entry);
                InputStream is2 = new BufferedInputStream(apkZip.getInputStream(ze), 32768);
                try {
                    int r;
                    while ((r = is2.read(buf)) != -1) {
                        zos.write(buf, 0, r);
                    }
                } finally {
                    is2.close();
                }
                zos.closeEntry();
            } finally {
                zos.close();
            }
            if (outZip.exists()) outZip.delete();
            if (!tmp.renameTo(outZip)) {
                throw new IOException("Failed to rename " + tmp + " -> " + outZip);
            }
            ok = true;
        } finally {
            if (!ok && tmp.exists()) {
                tmp.delete();
            }
        }
    }

    private static void installSecondaryDexes(ClassLoader loader, File optDir, List<File> files) throws Exception {
        Field pathListField = findField(loader, "pathList");
        Object dexPathList = pathListField.get(loader);
        ArrayList<IOException> suppressed = new ArrayList<IOException>();
        Object[] extraElements;
        try {
            Method makeDexElements = findMethod(dexPathList, "makeDexElements", ArrayList.class, File.class, ArrayList.class);
            extraElements = (Object[]) makeDexElements.invoke(dexPathList, new ArrayList<File>(files), optDir, suppressed);
        } catch (NoSuchMethodException nsme) {
            Method makeDexElements = findMethod(dexPathList, "makeDexElements", ArrayList.class, File.class);
            extraElements = (Object[]) makeDexElements.invoke(dexPathList, new ArrayList<File>(files), optDir);
        }
        expandFieldArray(dexPathList, "dexElements", extraElements);
        if (!suppressed.isEmpty()) {
            for (IOException e : suppressed) Log.w(TAG, "Suppressed dex opt warning", e);
        }
    }

    private static Field findField(Object instance, String name) throws NoSuchFieldException {
        for (Class<?> clazz = instance.getClass(); clazz != null; clazz = clazz.getSuperclass()) {
            try {
                Field f = clazz.getDeclaredField(name);
                f.setAccessible(true);
                return f;
            } catch (NoSuchFieldException ignored) {}
        }
        throw new NoSuchFieldException(name);
    }

    private static Method findMethod(Object instance, String name, Class<?>... params) throws NoSuchMethodException {
        for (Class<?> clazz = instance.getClass(); clazz != null; clazz = clazz.getSuperclass()) {
            try {
                Method m = clazz.getDeclaredMethod(name, params);
                m.setAccessible(true);
                return m;
            } catch (NoSuchMethodException ignored) {}
        }
        throw new NoSuchMethodException(name + Arrays.toString(params));
    }

    private static void expandFieldArray(Object instance, String fieldName, Object[] extra) throws Exception {
        Field f = findField(instance, fieldName);
        Object[] orig = (Object[]) f.get(instance);
        Object[] combined = (Object[]) Array.newInstance(orig.getClass().getComponentType(), orig.length + extra.length);
        System.arraycopy(orig, 0, combined, 0, orig.length);
        System.arraycopy(extra, 0, combined, orig.length, extra.length);
        f.set(instance, combined);
    }
}
""")

# 9. Compile ALL icscompat Java sources strictly against android-15.jar!
java_files = []
for dp, _, fns in os.walk(SRC_DIR):
    for fn in fns:
        if fn.endswith(".java"):
            java_files.append(os.path.join(dp, fn))
print(f"Total icscompat Java files to compile against android-15: {len(java_files)}")

argfile = os.path.join(PROJ, "icscompat_sources.txt")
open(argfile, "w", encoding="utf-8").write("\n".join(java_files))

res = subprocess.run([
    JAVAC, "-source", "7", "-target", "7",
    "-bootclasspath", ANDROID_15,
    "-encoding", "UTF-8",
    "-d", CLS_DIR,
    f"@{argfile}"
], capture_output=True, text=True, encoding="cp932", errors="replace")
if res.returncode != 0:
    print("JAVAC ERRORS:\n", res.stderr[:6000])
    raise SystemExit(1)
print("javac -bootclasspath android-15.jar SUCCEEDED with 0 errors!")

dex_path = os.path.join(PROJ, "icscompat.dex")
subprocess.run([JAVA, "-Xmx1024m", "-jar", DX, "--dex", "--core-library", f"--output={dex_path}", CLS_DIR], check=True)

tmp_apk = os.path.join(PROJ, "icscompat.apk")
with zipfile.ZipFile(tmp_apk, "w") as z:
    z.write(dex_path, "classes.dex")
subprocess.run([JAVA, "-Xmx1024m", "-jar", APKTOOL, "d", "-f", "-r", tmp_apk, "-o", SMALI_DIR], check=True)
print(f"=== icscompat COMPILED (DEX 035, {os.path.getsize(dex_path):,} bytes) & DISASSEMBLED CLEANLY! ===")
