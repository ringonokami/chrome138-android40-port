#!/usr/bin/env python3
"""
Build Chrome 138 for Android 4.0 Ice Cream Sandwich (API 14/15, x86 & ARMv7):
  1. Clones KitKat-transformed smali from chrome138-kk-port/smali_orig(_arm) into smali_ics(_arm).
  2. Rewrites all 125 missing API 16-19 classes, 293 methods, and 6 fields -> j$.* / j$.AndroidIcsCompat.
  3. Injects IcsMediaConfig.init() and Chrome Settings HW Video Codec (Android 4.1+) toggle.
  4. Syncs icscompat_smali/smali/j$ (compiled strictly against android-15.jar).
  5. Patches the 2 MediaCrypto JNI signature strings in libmonochrome.so (zero offset shift).
  6. Assembles DEX 035, repackages with ICS native shims & converted API 15 resources,
     patches chrome://version/ credit, zipaligns & signs (--min-sdk-version 14).
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor

t0 = time.time()
ABI = "armeabi-v7a" if ("--arm" in sys.argv or "--abi=armeabi-v7a" in sys.argv) else "x86"
QUICK = "--quick" in sys.argv

PROJ = r"."
KK_PROJ = r"../chrome138-kk-port"
ORIG_APK = (
    r"input\com.android.chrome_138.0.7204.179-720417920_minAPI26_maxAPI28(armeabi-v7a)(nodpi)_apkmirror.com.apk"
    if ABI == "armeabi-v7a"
    else r"input\com.android.chrome_138.0.7204.180-720418026_minAPI26_maxAPI28(x86)(nodpi)_apkmirror.com.apk"
)

JAVA = r"java"
BT = r"<ANDROID_SDK>/build-tools/28.0.3"
APKTOOL = r"tools/apktool.jar"
KEYSTORE = r"debug_sha1.keystore"

KK_SMALI = os.path.join(KK_PROJ, "smali_orig_arm" if ABI == "armeabi-v7a" else "smali_orig")
SMALI_ROOT = os.path.join(PROJ, "smali_ics_arm" if ABI == "armeabi-v7a" else "smali_ics")
LIB_OUT = os.path.join(PROJ, "lib_out_arm" if ABI == "armeabi-v7a" else "lib_out")
RES_OUT = os.path.join(PROJ, "res_out_arm" if ABI == "armeabi-v7a" else "res_out")
FINAL_APK = os.path.join(PROJ, "chrome_138_android40_arm.apk" if ABI == "armeabi-v7a" else "chrome_138_android40_x86.apk")
SUBDIRS = ["smali", "smali_classes5", "smali_classes6"]

# =========================================================================
# 1. Complete API 16-19 Type Rewrite Map (all 125 missing classes!)
# =========================================================================
ICS_TYPE_MAP = {
    "Landroid/animation/Animator$AnimatorPauseListener;": "Lj$/animation/AnimatorPauseListener;",
    "Landroid/animation/RectEvaluator;": "Lj$/animation/RectEvaluator;",
    "Landroid/animation/TimeAnimator$TimeListener;": "Lj$/animation/TimeAnimator$TimeListener;",
    "Landroid/animation/TimeAnimator;": "Lj$/animation/TimeAnimator;",
    "Landroid/app/ActivityOptions;": "Lj$/app/ActivityOptions;",
    "Landroid/app/AppOpsManager;": "Lj$/app/AppOpsManager;",
    "Landroid/app/Notification$Action;": "Lj$/app/NotificationAction;",
    "Landroid/app/Notification$BigPictureStyle;": "Lj$/app/NotificationBigPictureStyle;",
    "Landroid/app/Notification$BigTextStyle;": "Lj$/app/NotificationBigTextStyle;",
    "Landroid/app/Notification$Style;": "Lj$/app/NotificationStyle;",
    "Landroid/bluetooth/BluetoothGatt;": "Lj$/bluetooth/BluetoothGatt;",
    "Landroid/bluetooth/BluetoothGattCallback;": "Lj$/bluetooth/BluetoothGattCallback;",
    "Landroid/bluetooth/BluetoothGattCharacteristic;": "Lj$/bluetooth/BluetoothGattCharacteristic;",
    "Landroid/bluetooth/BluetoothGattDescriptor;": "Lj$/bluetooth/BluetoothGattDescriptor;",
    "Landroid/bluetooth/BluetoothGattService;": "Lj$/bluetooth/BluetoothGattService;",
    "Landroid/bluetooth/BluetoothManager;": "Lj$/bluetooth/BluetoothManager;",
    "Landroid/graphics/Path$Op;": "Lj$/graphics/PathOp;",
    "Landroid/hardware/display/DisplayManager$DisplayListener;": "Lj$/hardware/display/DisplayManager$DisplayListener;",
    "Landroid/hardware/display/DisplayManager;": "Lj$/hardware/display/DisplayManager;",
    "Landroid/hardware/input/InputManager$InputDeviceListener;": "Lj$/hardware/input/InputManager$InputDeviceListener;",
    "Landroid/hardware/input/InputManager;": "Lj$/hardware/input/InputManager;",
    "Landroid/media/AudioTimestamp;": "Lj$/media/AudioTimestamp;",
    "Landroid/media/DeniedByServerException;": "Lj$/media/DeniedByServerException;",
    "Landroid/media/Image$Plane;": "Lj$/media/Image$Plane;",
    "Landroid/media/Image;": "Lj$/media/Image;",
    "Landroid/media/ImageReader$OnImageAvailableListener;": "Lj$/media/ImageReader$OnImageAvailableListener;",
    "Landroid/media/ImageReader;": "Lj$/media/ImageReader;",
    "Landroid/media/MediaCodec$BufferInfo;": "Lj$/media/MediaCodec$BufferInfo;",
    "Landroid/media/MediaCodec$CryptoException;": "Lj$/media/MediaCodec$CryptoException;",
    "Landroid/media/MediaCodec$CryptoInfo;": "Lj$/media/MediaCodec$CryptoInfo;",
    "Landroid/media/MediaCodec;": "Lj$/media/MediaCodec;",
    "Landroid/media/MediaCodecInfo$CodecCapabilities;": "Lj$/media/MediaCodecInfo$CodecCapabilities;",
    "Landroid/media/MediaCodecInfo$CodecProfileLevel;": "Lj$/media/MediaCodecInfo$CodecProfileLevel;",
    "Landroid/media/MediaCodecInfo;": "Lj$/media/MediaCodecInfo;",
    "Landroid/media/MediaCodecList;": "Lj$/media/MediaCodecList;",
    "Landroid/media/MediaCrypto;": "Lj$/media/MediaCrypto;",
    "Landroid/media/MediaCryptoException;": "Lj$/media/MediaCryptoException;",
    "Landroid/media/MediaDrm$KeyRequest;": "Lj$/media/MediaDrm$KeyRequest;",
    "Landroid/media/MediaDrm$OnEventListener;": "Lj$/media/MediaDrm$OnEventListener;",
    "Landroid/media/MediaDrm$ProvisionRequest;": "Lj$/media/MediaDrm$ProvisionRequest;",
    "Landroid/media/MediaDrm;": "Lj$/media/MediaDrm;",
    "Landroid/media/MediaDrmException;": "Lj$/media/MediaDrmException;",
    "Landroid/media/MediaExtractor;": "Lj$/media/MediaExtractor;",
    "Landroid/media/MediaFormat;": "Lj$/media/MediaFormat;",
    "Landroid/media/MediaRouter$Callback;": "Lj$/media/MediaRouter$Callback;",
    "Landroid/media/MediaRouter$RouteCategory;": "Lj$/media/MediaRouter$RouteCategory;",
    "Landroid/media/MediaRouter$RouteGroup;": "Lj$/media/MediaRouter$RouteGroup;",
    "Landroid/media/MediaRouter$RouteInfo;": "Lj$/media/MediaRouter$RouteInfo;",
    "Landroid/media/MediaRouter$UserRouteInfo;": "Lj$/media/MediaRouter$UserRouteInfo;",
    "Landroid/media/MediaRouter$VolumeCallback;": "Lj$/media/MediaRouter$VolumeCallback;",
    "Landroid/media/MediaRouter;": "Lj$/media/MediaRouter;",
    "Landroid/media/NotProvisionedException;": "Lj$/media/NotProvisionedException;",
    "Landroid/media/Rating;": "Lj$/media/Rating;",
    "Landroid/media/ResourceBusyException;": "Lj$/media/ResourceBusyException;",
    "Landroid/media/UnsupportedSchemeException;": "Lj$/media/UnsupportedSchemeException;",
    "Landroid/media/audiofx/AcousticEchoCanceler;": "Lj$/media/audiofx/AcousticEchoCanceler;",
    "Landroid/net/http/X509TrustManagerExtensions;": "Lj$/net/http/X509TrustManagerExtensions;",
    "Landroid/nfc/NfcAdapter$ReaderCallback;": "Lj$/nfc/NfcReaderCallback;",
    "Landroid/opengl/EGL14;": "Lj$/opengl/EGL14;",
    "Landroid/opengl/EGLConfig;": "Lj$/opengl/EGLConfig;",
    "Landroid/opengl/EGLContext;": "Lj$/opengl/EGLContext;",
    "Landroid/opengl/EGLDisplay;": "Lj$/opengl/EGLDisplay;",
    "Landroid/opengl/EGLSurface;": "Lj$/opengl/EGLSurface;",
    "Landroid/os/CancellationSignal$OnCancelListener;": "Lj$/os/CancellationSignal$OnCancelListener;",
    "Landroid/os/CancellationSignal;": "Lj$/os/CancellationSignal;",
    "Landroid/os/Trace;": "Lj$/os/Trace;",
    "Landroid/os/UserHandle;": "Lj$/os/UserHandle;",
    "Landroid/os/UserManager;": "Lj$/os/UserManager;",
    "Landroid/print/PageRange;": "Lj$/print/PageRange;",
    "Landroid/print/PrintAttributes$Margins;": "Lj$/print/PrintAttributes$Margins;",
    "Landroid/print/PrintAttributes$MediaSize;": "Lj$/print/PrintAttributes$MediaSize;",
    "Landroid/print/PrintAttributes$Resolution;": "Lj$/print/PrintAttributes$Resolution;",
    "Landroid/print/PrintAttributes;": "Lj$/print/PrintAttributes;",
    "Landroid/print/PrintDocumentAdapter$LayoutResultCallback;": "Lj$/print/PrintDocumentAdapter$LayoutResultCallback;",
    "Landroid/print/PrintDocumentAdapter$WriteResultCallback;": "Lj$/print/PrintDocumentAdapter$WriteResultCallback;",
    "Landroid/print/PrintDocumentAdapter;": "Lj$/print/PrintDocumentAdapter;",
    "Landroid/print/PrintDocumentInfo$Builder;": "Lj$/print/PrintDocumentInfo$Builder;",
    "Landroid/print/PrintDocumentInfo;": "Lj$/print/PrintDocumentInfo;",
    "Landroid/print/PrintJob;": "Lj$/print/PrintJob;",
    "Landroid/print/PrintManager;": "Lj$/print/PrintManager;",
    "Landroid/provider/DocumentsContract;": "Lj$/provider/DocumentsContract;",
    "Landroid/provider/Settings$Global;": "Lj$/provider/SettingsGlobal;",
    "Landroid/provider/Telephony$Sms;": "Lj$/provider/TelephonySms;",
    "Landroid/renderscript/ScriptIntrinsicBlur;": "Lj$/renderscript/ScriptIntrinsicBlur;",
    "Landroid/service/notification/StatusBarNotification;": "Lj$/service/notification/StatusBarNotification;",
    "Landroid/text/TextDirectionHeuristic;": "Lj$/text/TextDirectionHeuristic;",
    "Landroid/text/TextDirectionHeuristics;": "Lj$/text/TextDirectionHeuristics;",
    "Landroid/text/style/LocaleSpan;": "Lj$/text/style/LocaleSpan;",
    "Landroid/transition/AutoTransition;": "Lj$/transition/AutoTransition;",
    "Landroid/transition/ChangeBounds;": "Lj$/transition/ChangeBounds;",
    "Landroid/transition/Fade;": "Lj$/transition/Fade;",
    "Landroid/transition/Transition$TransitionListener;": "Lj$/transition/Transition$TransitionListener;",
    "Landroid/transition/Transition;": "Lj$/transition/Transition;",
    "Landroid/transition/TransitionManager;": "Lj$/transition/TransitionManager;",
    "Landroid/transition/TransitionSet;": "Lj$/transition/TransitionSet;",
    "Landroid/transition/TransitionValues;": "Lj$/transition/TransitionValues;",
    "Landroid/transition/Visibility;": "Lj$/transition/Visibility;",
    "Landroid/util/ArrayMap;": "Lj$/util/ArrayMap;",
    "Landroid/util/AtomicFile;": "Lj$/util/AtomicFile;",
    "Landroid/util/LongSparseArray;": "Lj$/util/LongSparseArray;",
    "Landroid/util/SparseLongArray;": "Lj$/util/SparseLongArray;",
    "Landroid/view/ActionProvider$VisibilityListener;": "Lj$/view/ActionProviderVisibilityListener;",
    "Landroid/view/Choreographer$FrameCallback;": "Lj$/view/Choreographer$FrameCallback;",
    "Landroid/view/Choreographer;": "Lj$/view/Choreographer;",
    "Landroid/view/ViewGroupOverlay;": "Lj$/view/ViewGroupOverlay;",
    "Landroid/view/ViewOverlay;": "Lj$/view/ViewOverlay;",
    "Landroid/view/ViewTreeObserver$OnDrawListener;": "Lj$/view/OnDrawListener;",
    "Landroid/view/ViewTreeObserver$OnWindowFocusChangeListener;": "Lj$/view/OnWindowFocusChangeListener;",
    "Landroid/view/WindowId;": "Lj$/view/WindowId;",
    "Landroid/view/accessibility/AccessibilityManager$TouchExplorationStateChangeListener;": "Lj$/view/accessibility/TouchExplorationStateChangeListener;",
    "Landroid/view/accessibility/AccessibilityNodeInfo$CollectionInfo;": "Lj$/view/accessibility/CollectionInfo;",
    "Landroid/view/accessibility/AccessibilityNodeInfo$CollectionItemInfo;": "Lj$/view/accessibility/CollectionItemInfo;",
    "Landroid/view/accessibility/AccessibilityNodeInfo$RangeInfo;": "Lj$/view/accessibility/RangeInfo;",
    "Landroid/view/accessibility/AccessibilityNodeProvider;": "Lj$/view/accessibility/AccessibilityNodeProvider;",
    "Landroid/view/accessibility/CaptioningManager$CaptionStyle;": "Lj$/view/accessibility/CaptioningManager$CaptionStyle;",
    "Landroid/view/accessibility/CaptioningManager$CaptioningChangeListener;": "Lj$/view/accessibility/CaptioningManager$CaptioningChangeListener;",
    "Landroid/view/accessibility/CaptioningManager;": "Lj$/view/accessibility/CaptioningManager;",
    "Landroid/view/textservice/SentenceSuggestionsInfo;": "Lj$/view/textservice/SentenceSuggestionsInfo;",
    "Landroid/webkit/JavascriptInterface;": "Lj$/webkit/JavascriptInterface;",
    "Landroid/webkit/WebView$FindListener;": "Lj$/webkit/WebViewFindListener;",
    "Landroid/widget/AutoCompleteTextView$OnDismissListener;": "Lj$/widget/AutoCompleteOnDismissListener;",
    "Ljava/lang/AutoCloseable;": "Lj$/lang/AutoCloseable;",
    "Ljava/lang/ReflectiveOperationException;": "Lj$/lang/ReflectiveOperationException;",
    "Ljava/nio/charset/StandardCharsets;": "Lj$/nio/charset/StandardCharsets;",
    "Ljava/util/Objects;": "Lj$/util/Objects;",
}
ICS_TYPE_RE = re.compile("|".join(re.escape(k) for k in sorted(ICS_TYPE_MAP.keys(), key=len, reverse=True)))

# =========================================================================
# 2. API 16-19 Method Rewrite Map -> Lj$/AndroidIcsCompat;
#    (Applied AFTER ICS_TYPE_MAP, so parameter types already use j$/...!)
# =========================================================================
ICS_METHOD_MAP = {
    # Java 7 / stdlib
    ("Ljava/lang/Boolean;", "compare(ZZ)I"): "boolCompare(ZZ)I",
    ("Ljava/lang/Character;", "isSurrogate(C)Z"): "isSurrogate(C)Z",
    ("Ljava/lang/Integer;", "compare(II)I"): "intCompare(II)I",
    ("Ljava/lang/Long;", "compare(JJ)I"): "longCompare(JJ)I",
    ("Ljava/lang/System;", "lineSeparator()Ljava/lang/String;"): "lineSeparator()Ljava/lang/String;",
    ("Ljava/lang/Throwable;", "getSuppressed()[Ljava/lang/Throwable;"): "getSuppressed(Ljava/lang/Throwable;)[Ljava/lang/Throwable;",
    ("Ljava/net/InetSocketAddress;", "getHostString()Ljava/lang/String;"): "getHostString(Ljava/net/InetSocketAddress;)Ljava/lang/String;",
    ("Ljava/util/Collections;", "emptyIterator()Ljava/util/Iterator;"): "emptyIterator()Ljava/util/Iterator;",
    ("Lorg/json/JSONArray;", "remove(I)Ljava/lang/Object;"): "jsonArrayRemove(Lorg/json/JSONArray;I)Ljava/lang/Object;",
    ("Lorg/json/JSONObject;", "wrap(Ljava/lang/Object;)Ljava/lang/Object;"): "jsonObjectWrap(Ljava/lang/Object;)Ljava/lang/Object;",

    # AccessibilityServiceInfo / Animation
    ("Landroid/accessibilityservice/AccessibilityServiceInfo;", "getCapabilities()I"): "getCapabilities(Landroid/accessibilityservice/AccessibilityServiceInfo;)I",
    ("Landroid/animation/Animator;", "addPauseListener(Lj$/animation/AnimatorPauseListener;)V"): "addPauseListener(Landroid/animation/Animator;Lj$/animation/AnimatorPauseListener;)V",
    ("Landroid/animation/Animator;", "isPaused()Z"): "isPaused(Landroid/animation/Animator;)Z",
    ("Landroid/animation/Animator;", "pause()V"): "pause(Landroid/animation/Animator;)V",
    ("Landroid/animation/Animator;", "resume()V"): "resume(Landroid/animation/Animator;)V",
    ("Landroid/animation/AnimatorSet;", "pause()V"): "pause(Landroid/animation/Animator;)V",
    ("Landroid/animation/ValueAnimator;", "pause()V"): "pause(Landroid/animation/Animator;)V",
    ("Landroid/animation/ValueAnimator;", "resume()V"): "resume(Landroid/animation/Animator;)V",
    ("Landroid/animation/LayoutTransition;", "enableTransitionType(I)V"): "enableTransitionType(Landroid/animation/LayoutTransition;I)V",
    ("Landroid/animation/ObjectAnimator;", "setAutoCancel(Z)V"): "setAutoCancel(Landroid/animation/ObjectAnimator;Z)V",

    # Activity / ActivityManager / Keyguard / Notification / PendingIntent / DPM / AppWidget / Bluetooth
    ("Landroid/app/Activity;", "finishAffinity()V"): "finishAffinity(Landroid/app/Activity;)V",
    ("Landroid/app/Activity;", "getParentActivityIntent()Landroid/content/Intent;"): "getParentActivityIntent(Landroid/app/Activity;)Landroid/content/Intent;",
    ("Landroid/app/Activity;", "isDestroyed()Z"): "isDestroyed(Landroid/app/Activity;)Z",
    ("Landroid/app/Activity;", "navigateUpTo(Landroid/content/Intent;)Z"): "navigateUpTo(Landroid/app/Activity;Landroid/content/Intent;)Z",
    ("Landroid/app/Activity;", "reportFullyDrawn()V"): "reportFullyDrawn(Landroid/app/Activity;)V",
    ("Landroid/app/Activity;", "shouldUpRecreateTask(Landroid/content/Intent;)Z"): "shouldUpRecreateTask(Landroid/app/Activity;Landroid/content/Intent;)Z",
    ("Landroid/app/Activity;", "startActivity(Landroid/content/Intent;Landroid/os/Bundle;)V"): "startActivity(Landroid/app/Activity;Landroid/content/Intent;Landroid/os/Bundle;)V",
    ("Landroid/app/Activity;", "startActivityForResult(Landroid/content/Intent;ILandroid/os/Bundle;)V"): "startActivityForResult(Landroid/app/Activity;Landroid/content/Intent;ILandroid/os/Bundle;)V",
    ("Landroid/app/Activity;", "startIntentSender(Landroid/content/IntentSender;Landroid/content/Intent;IIILandroid/os/Bundle;)V"): "startIntentSender(Landroid/app/Activity;Landroid/content/IntentSender;Landroid/content/Intent;IIILandroid/os/Bundle;)V",
    ("Landroid/app/Activity;", "startIntentSenderForResult(Landroid/content/IntentSender;ILandroid/content/Intent;IIILandroid/os/Bundle;)V"): "startIntentSenderForResult(Landroid/app/Activity;Landroid/content/IntentSender;ILandroid/content/Intent;IIILandroid/os/Bundle;)V",
    ("Landroid/app/ActivityManager;", "clearApplicationUserData()Z"): "clearApplicationUserData(Landroid/app/ActivityManager;)Z",
    ("Landroid/app/ActivityManager;", "getMyMemoryState(Landroid/app/ActivityManager$RunningAppProcessInfo;)V"): "getMyMemoryState(Landroid/app/ActivityManager$RunningAppProcessInfo;)V",
    ("Landroid/app/ActivityManager;", "isLowRamDevice()Z"): "isLowRamDevice(Landroid/app/ActivityManager;)Z",
    ("Landroid/app/Application;", "startActivity(Landroid/content/Intent;Landroid/os/Bundle;)V"): "startActivity(Landroid/content/Context;Landroid/content/Intent;Landroid/os/Bundle;)V",
    ("Landroid/app/KeyguardManager;", "isKeyguardLocked()Z"): "isKeyguardLocked(Landroid/app/KeyguardManager;)Z",
    ("Landroid/app/KeyguardManager;", "isKeyguardSecure()Z"): "isKeyguardSecure(Landroid/app/KeyguardManager;)Z",
    ("Landroid/app/Notification$Builder;", "addAction(ILjava/lang/CharSequence;Landroid/app/PendingIntent;)Landroid/app/Notification$Builder;"): "addAction(Landroid/app/Notification$Builder;ILjava/lang/CharSequence;Landroid/app/PendingIntent;)Landroid/app/Notification$Builder;",
    ("Landroid/app/Notification$Builder;", "build()Landroid/app/Notification;"): "build(Landroid/app/Notification$Builder;)Landroid/app/Notification;",
    ("Landroid/app/Notification$Builder;", "setExtras(Landroid/os/Bundle;)Landroid/app/Notification$Builder;"): "setExtras(Landroid/app/Notification$Builder;Landroid/os/Bundle;)Landroid/app/Notification$Builder;",
    ("Landroid/app/Notification$Builder;", "setPriority(I)Landroid/app/Notification$Builder;"): "setPriority(Landroid/app/Notification$Builder;I)Landroid/app/Notification$Builder;",
    ("Landroid/app/Notification$Builder;", "setShowWhen(Z)Landroid/app/Notification$Builder;"): "setShowWhen(Landroid/app/Notification$Builder;Z)Landroid/app/Notification$Builder;",
    ("Landroid/app/Notification$Builder;", "setStyle(Lj$/app/NotificationStyle;)Landroid/app/Notification$Builder;"): "setStyle(Landroid/app/Notification$Builder;Lj$/app/NotificationStyle;)Landroid/app/Notification$Builder;",
    ("Landroid/app/Notification$Builder;", "setSubText(Ljava/lang/CharSequence;)Landroid/app/Notification$Builder;"): "setSubText(Landroid/app/Notification$Builder;Ljava/lang/CharSequence;)Landroid/app/Notification$Builder;",
    ("Landroid/app/Notification$Builder;", "setUsesChronometer(Z)Landroid/app/Notification$Builder;"): "setUsesChronometer(Landroid/app/Notification$Builder;Z)Landroid/app/Notification$Builder;",
    ("Landroid/app/PendingIntent;", "getActivity(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;"): "getActivity(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;",
    ("Landroid/app/PendingIntent;", "getActivity(Landroid/content/Context;ILandroid/content/Intent;ILandroid/os/Bundle;)Landroid/app/PendingIntent;"): "getActivity(Landroid/content/Context;ILandroid/content/Intent;ILandroid/os/Bundle;)Landroid/app/PendingIntent;",
    ("Landroid/app/PendingIntent;", "getBroadcast(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;"): "getBroadcast(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;",
    ("Landroid/app/PendingIntent;", "getService(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;"): "getService(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;",
    ("Landroid/app/PendingIntent;", "getCreatorPackage()Ljava/lang/String;"): "getCreatorPackage(Landroid/app/PendingIntent;)Ljava/lang/String;",
    ("Landroid/app/admin/DevicePolicyManager;", "isDeviceOwnerApp(Ljava/lang/String;)Z"): "isDeviceOwnerApp(Landroid/app/admin/DevicePolicyManager;Ljava/lang/String;)Z",
    ("Landroid/appwidget/AppWidgetManager;", "getAppWidgetOptions(I)Landroid/os/Bundle;"): "getAppWidgetOptions(Landroid/appwidget/AppWidgetManager;I)Landroid/os/Bundle;",
    ("Landroid/appwidget/AppWidgetProvider;", "onAppWidgetOptionsChanged(Landroid/content/Context;Landroid/appwidget/AppWidgetManager;ILandroid/os/Bundle;)V"): "onAppWidgetOptionsChanged(Landroid/appwidget/AppWidgetProvider;Landroid/content/Context;Landroid/appwidget/AppWidgetManager;ILandroid/os/Bundle;)V",
    ("Landroid/bluetooth/BluetoothDevice;", "getType()I"): "getType(Landroid/bluetooth/BluetoothDevice;)I",

    # Content / Context / Intent / Configuration / SQLite
    ("Landroid/content/ClipData$Item;", "coerceToStyledText(Landroid/content/Context;)Ljava/lang/CharSequence;"): "coerceToStyledText(Landroid/content/ClipData$Item;Landroid/content/Context;)Ljava/lang/CharSequence;",
    ("Landroid/content/ClipData$Item;", "getHtmlText()Ljava/lang/String;"): "getHtmlText(Landroid/content/ClipData$Item;)Ljava/lang/String;",
    ("Landroid/content/ClipData;", "newHtmlText(Ljava/lang/CharSequence;Ljava/lang/CharSequence;Ljava/lang/String;)Landroid/content/ClipData;"): "newHtmlText(Ljava/lang/CharSequence;Ljava/lang/CharSequence;Ljava/lang/String;)Landroid/content/ClipData;",
    ("Landroid/content/ContentProviderClient;", "call(Ljava/lang/String;Ljava/lang/String;Landroid/os/Bundle;)Landroid/os/Bundle;"): "call(Landroid/content/ContentProviderClient;Ljava/lang/String;Ljava/lang/String;Landroid/os/Bundle;)Landroid/os/Bundle;",
    ("Landroid/content/ContentProviderClient;", "query(Landroid/net/Uri;[Ljava/lang/String;Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;Lj$/os/CancellationSignal;)Landroid/database/Cursor;"): "query(Landroid/content/ContentProviderClient;Landroid/net/Uri;[Ljava/lang/String;Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;Lj$/os/CancellationSignal;)Landroid/database/Cursor;",
    ("Landroid/content/ContentResolver;", "acquireUnstableContentProviderClient(Landroid/net/Uri;)Landroid/content/ContentProviderClient;"): "acquireUnstableContentProviderClient(Landroid/content/ContentResolver;Landroid/net/Uri;)Landroid/content/ContentProviderClient;",
    ("Landroid/content/ContentResolver;", "openFileDescriptor(Landroid/net/Uri;Ljava/lang/String;Lj$/os/CancellationSignal;)Landroid/os/ParcelFileDescriptor;"): "openFileDescriptor(Landroid/content/ContentResolver;Landroid/net/Uri;Ljava/lang/String;Lj$/os/CancellationSignal;)Landroid/os/ParcelFileDescriptor;",
    ("Landroid/content/ContentResolver;", "takePersistableUriPermission(Landroid/net/Uri;I)V"): "takePersistableUriPermission(Landroid/content/ContentResolver;Landroid/net/Uri;I)V",
    ("Landroid/content/Context;", "createConfigurationContext(Landroid/content/res/Configuration;)Landroid/content/Context;"): "createConfigurationContext(Landroid/content/Context;Landroid/content/res/Configuration;)Landroid/content/Context;",
    ("Landroid/content/Context;", "getExternalCacheDirs()[Ljava/io/File;"): "getExternalCacheDirs(Landroid/content/Context;)[Ljava/io/File;",
    ("Landroid/content/Context;", "getExternalFilesDirs(Ljava/lang/String;)[Ljava/io/File;"): "getExternalFilesDirs(Landroid/content/Context;Ljava/lang/String;)[Ljava/io/File;",
    ("Landroid/content/Context;", "startActivities([Landroid/content/Intent;Landroid/os/Bundle;)V"): "startActivities(Landroid/content/Context;[Landroid/content/Intent;Landroid/os/Bundle;)V",
    ("Landroid/content/Context;", "startActivity(Landroid/content/Intent;Landroid/os/Bundle;)V"): "startActivity(Landroid/content/Context;Landroid/content/Intent;Landroid/os/Bundle;)V",
    ("Landroid/content/Context;", "startIntentSender(Landroid/content/IntentSender;Landroid/content/Intent;IIILandroid/os/Bundle;)V"): "startIntentSender(Landroid/content/Context;Landroid/content/IntentSender;Landroid/content/Intent;IIILandroid/os/Bundle;)V",
    ("Landroid/content/Intent;", "getClipData()Landroid/content/ClipData;"): "getClipData(Landroid/content/Intent;)Landroid/content/ClipData;",
    ("Landroid/content/Intent;", "normalizeMimeType(Ljava/lang/String;)Ljava/lang/String;"): "normalizeMimeType(Ljava/lang/String;)Ljava/lang/String;",
    ("Landroid/content/Intent;", "setClipData(Landroid/content/ClipData;)V"): "setClipData(Landroid/content/Intent;Landroid/content/ClipData;)V",
    ("Landroid/content/res/Configuration;", "getLayoutDirection()I"): "getLayoutDirection(Landroid/content/res/Configuration;)I",
    ("Landroid/content/res/Configuration;", "setLocale(Ljava/util/Locale;)V"): "setLocale(Landroid/content/res/Configuration;Ljava/util/Locale;)V",
    ("Landroid/database/sqlite/SQLiteClosable;", "close()V"): "close(Landroid/database/sqlite/SQLiteClosable;)V",
    ("Landroid/database/sqlite/SQLiteDatabase;", "setForeignKeyConstraintsEnabled(Z)V"): "setForeignKeyConstraintsEnabled(Landroid/database/sqlite/SQLiteDatabase;Z)V",

    # Graphics / Drawable
    ("Landroid/graphics/Bitmap;", "createBitmap(Landroid/util/DisplayMetrics;IILandroid/graphics/Bitmap$Config;)Landroid/graphics/Bitmap;"): "createBitmap(Landroid/util/DisplayMetrics;IILandroid/graphics/Bitmap$Config;)Landroid/graphics/Bitmap;",
    ("Landroid/graphics/Bitmap;", "getAllocationByteCount()I"): "getAllocationByteCount(Landroid/graphics/Bitmap;)I",
    ("Landroid/graphics/Bitmap;", "reconfigure(IILandroid/graphics/Bitmap$Config;)V"): "reconfigure(Landroid/graphics/Bitmap;IILandroid/graphics/Bitmap$Config;)V",
    ("Landroid/graphics/Bitmap;", "setPremultiplied(Z)V"): "setPremultiplied(Landroid/graphics/Bitmap;Z)V",
    ("Landroid/graphics/Paint;", "getTextLocale()Ljava/util/Locale;"): "getTextLocale(Landroid/graphics/Paint;)Ljava/util/Locale;",
    ("Landroid/graphics/Paint;", "setTextLocale(Ljava/util/Locale;)V"): "setTextLocale(Landroid/graphics/Paint;Ljava/util/Locale;)V",
    ("Landroid/graphics/Path;", "op(Landroid/graphics/Path;Lj$/graphics/PathOp;)Z"): "op(Landroid/graphics/Path;Landroid/graphics/Path;Lj$/graphics/PathOp;)Z",
    ("Landroid/graphics/Path;", "op(Landroid/graphics/Path;Landroid/graphics/Path;Lj$/graphics/PathOp;)Z"): "op(Landroid/graphics/Path;Landroid/graphics/Path;Landroid/graphics/Path;Lj$/graphics/PathOp;)Z",
    ("Landroid/graphics/SurfaceTexture;", "attachToGLContext(I)V"): "attachToGLContext(Landroid/graphics/SurfaceTexture;I)V",
    ("Landroid/graphics/SurfaceTexture;", "detachFromGLContext()V"): "detachFromGLContext(Landroid/graphics/SurfaceTexture;)V",
    ("Landroid/graphics/drawable/Drawable;", "getAlpha()I"): "getAlpha(Landroid/graphics/drawable/Drawable;)I",
    ("Landroid/graphics/drawable/Drawable;", "isAutoMirrored()Z"): "isAutoMirrored(Landroid/graphics/drawable/Drawable;)Z",
    ("Landroid/graphics/drawable/Drawable;", "setAutoMirrored(Z)V"): "setAutoMirrored(Landroid/graphics/drawable/Drawable;Z)V",
    ("Landroid/graphics/drawable/GradientDrawable;", "setColors([I)V"): "setColors(Landroid/graphics/drawable/GradientDrawable;[I)V",

    # Location / Audio / Connectivity / Uri / NFC / OS / Text
    ("Landroid/location/Location;", "getElapsedRealtimeNanos()J"): "getElapsedRealtimeNanos(Landroid/location/Location;)J",
    ("Landroid/location/Location;", "isFromMockProvider()Z"): "isFromMockProvider(Landroid/location/Location;)Z",
    ("Landroid/media/AudioManager;", "dispatchMediaKeyEvent(Landroid/view/KeyEvent;)V"): "dispatchMediaKeyEvent(Landroid/media/AudioManager;Landroid/view/KeyEvent;)V",
    ("Landroid/media/AudioManager;", "getProperty(Ljava/lang/String;)Ljava/lang/String;"): "getProperty(Landroid/media/AudioManager;Ljava/lang/String;)Ljava/lang/String;",
    ("Landroid/media/AudioTrack;", "getTimestamp(Lj$/media/AudioTimestamp;)Z"): "getTimestamp(Landroid/media/AudioTrack;Lj$/media/AudioTimestamp;)Z",
    ("Landroid/net/ConnectivityManager;", "isActiveNetworkMetered()Z"): "isActiveNetworkMetered(Landroid/net/ConnectivityManager;)Z",
    ("Landroid/net/Uri;", "normalizeScheme()Landroid/net/Uri;"): "normalizeScheme(Landroid/net/Uri;)Landroid/net/Uri;",
    ("Landroid/nfc/NdefRecord;", "toUri()Landroid/net/Uri;"): "toUri(Landroid/nfc/NdefRecord;)Landroid/net/Uri;",
    ("Landroid/nfc/NfcAdapter;", "disableReaderMode(Landroid/app/Activity;)V"): "disableReaderMode(Landroid/nfc/NfcAdapter;Landroid/app/Activity;)V",
    ("Landroid/nfc/NfcAdapter;", "enableReaderMode(Landroid/app/Activity;Lj$/nfc/NfcReaderCallback;ILandroid/os/Bundle;)V"): "enableReaderMode(Landroid/nfc/NfcAdapter;Landroid/app/Activity;Lj$/nfc/NfcReaderCallback;ILandroid/os/Bundle;)V",
    ("Landroid/os/Bundle;", "getBinder(Ljava/lang/String;)Landroid/os/IBinder;"): "getBinder(Landroid/os/Bundle;Ljava/lang/String;)Landroid/os/IBinder;",
    ("Landroid/os/Bundle;", "putBinder(Ljava/lang/String;Landroid/os/IBinder;)V"): "putBinder(Landroid/os/Bundle;Ljava/lang/String;Landroid/os/IBinder;)V",
    ("Landroid/os/HandlerThread;", "quitSafely()Z"): "quitSafely(Landroid/os/HandlerThread;)Z",
    ("Landroid/os/Looper;", "quitSafely()V"): "quitSafely(Landroid/os/Looper;)V",
    ("Landroid/os/ParcelFileDescriptor;", "canDetectErrors()Z"): "canDetectErrors(Landroid/os/ParcelFileDescriptor;)Z",
    ("Landroid/os/ParcelFileDescriptor;", "checkError()V"): "checkError(Landroid/os/ParcelFileDescriptor;)V",
    ("Landroid/os/Process;", "myUserHandle()Lj$/os/UserHandle;"): "myUserHandle()Lj$/os/UserHandle;",
    ("Landroid/os/StatFs;", "getAvailableBlocksLong()J"): "getAvailableBlocksLong(Landroid/os/StatFs;)J",
    ("Landroid/os/StatFs;", "getAvailableBytes()J"): "getAvailableBytes(Landroid/os/StatFs;)J",
    ("Landroid/os/StatFs;", "getBlockCountLong()J"): "getBlockCountLong(Landroid/os/StatFs;)J",
    ("Landroid/os/StatFs;", "getBlockSizeLong()J"): "getBlockSizeLong(Landroid/os/StatFs;)J",
    ("Landroid/os/StatFs;", "getTotalBytes()J"): "getTotalBytes(Landroid/os/StatFs;)J",
    ("Landroid/os/SystemClock;", "elapsedRealtimeNanos()J"): "elapsedRealtimeNanos()J",
    ("Landroid/text/TextUtils;", "getLayoutDirectionFromLocale(Ljava/util/Locale;)I"): "getLayoutDirectionFromLocale(Ljava/util/Locale;)I",
    ("Landroid/text/format/DateFormat;", "getBestDateTimePattern(Ljava/util/Locale;Ljava/lang/String;)Ljava/lang/String;"): "getBestDateTimePattern(Ljava/util/Locale;Ljava/lang/String;)Ljava/lang/String;",

    # View / Display / Gravity / InputDevice / ViewGroup / ViewTreeObserver / Window
    ("Landroid/view/ActionProvider;", "isVisible()Z"): "isVisible(Landroid/view/ActionProvider;)Z",
    ("Landroid/view/ActionProvider;", "onCreateActionView(Landroid/view/MenuItem;)Landroid/view/View;"): "onCreateActionView(Landroid/view/ActionProvider;Landroid/view/MenuItem;)Landroid/view/View;",
    ("Landroid/view/ActionProvider;", "overridesItemVisibility()Z"): "overridesItemVisibility(Landroid/view/ActionProvider;)Z",
    ("Landroid/view/ActionProvider;", "setVisibilityListener(Lj$/view/ActionProviderVisibilityListener;)V"): "setVisibilityListener(Landroid/view/ActionProvider;Lj$/view/ActionProviderVisibilityListener;)V",
    ("Landroid/view/ContextThemeWrapper;", "applyOverrideConfiguration(Landroid/content/res/Configuration;)V"): "applyOverrideConfiguration(Landroid/view/ContextThemeWrapper;Landroid/content/res/Configuration;)V",
    ("Landroid/view/Display;", "getFlags()I"): "getFlags(Landroid/view/Display;)I",
    ("Landroid/view/Display;", "getName()Ljava/lang/String;"): "getName(Landroid/view/Display;)Ljava/lang/String;",
    ("Landroid/view/Display;", "getRealMetrics(Landroid/util/DisplayMetrics;)V"): "getRealMetrics(Landroid/view/Display;Landroid/util/DisplayMetrics;)V",
    ("Landroid/view/Display;", "getRealSize(Landroid/graphics/Point;)V"): "getRealSize(Landroid/view/Display;Landroid/graphics/Point;)V",
    ("Landroid/view/Gravity;", "apply(IIILandroid/graphics/Rect;Landroid/graphics/Rect;I)V"): "apply(IIILandroid/graphics/Rect;Landroid/graphics/Rect;I)V",
    ("Landroid/view/InputDevice$MotionRange;", "getResolution()F"): "getResolution(Landroid/view/InputDevice$MotionRange;)F",
    ("Landroid/view/InputDevice;", "getProductId()I"): "getProductId(Landroid/view/InputDevice;)I",
    ("Landroid/view/InputDevice;", "getVendorId()I"): "getVendorId(Landroid/view/InputDevice;)I",
    ("Landroid/view/InputDevice;", "hasKeys([I)[Z"): "hasKeys(Landroid/view/InputDevice;[I)[Z",
    ("Landroid/view/InputDevice;", "isVirtual()Z"): "isVirtual(Landroid/view/InputDevice;)Z",
    ("Landroid/view/InputEvent;", "isFromSource(I)Z"): "isFromSource(Landroid/view/InputEvent;I)Z",
    ("Landroid/view/View$AccessibilityDelegate;", "getAccessibilityNodeProvider(Landroid/view/View;)Lj$/view/accessibility/AccessibilityNodeProvider;"): "getAccessibilityNodeProvider(Landroid/view/View$AccessibilityDelegate;Landroid/view/View;)Lj$/view/accessibility/AccessibilityNodeProvider;",
    ("Landroid/view/View$AccessibilityDelegate;", "performAccessibilityAction(Landroid/view/View;ILandroid/os/Bundle;)Z"): "performAccessibilityAction(Landroid/view/View$AccessibilityDelegate;Landroid/view/View;ILandroid/os/Bundle;)Z",
    ("Landroid/view/View;", "announceForAccessibility(Ljava/lang/CharSequence;)V"): "announceForAccessibility(Landroid/view/View;Ljava/lang/CharSequence;)V",
    ("Landroid/view/View;", "cancelPendingInputEvents()V"): "cancelPendingInputEvents(Landroid/view/View;)V",
    ("Landroid/view/View;", "generateViewId()I"): "generateViewId()I",
    ("Landroid/view/View;", "getAccessibilityLiveRegion()I"): "getAccessibilityLiveRegion(Landroid/view/View;)I",
    ("Landroid/view/View;", "getCameraDistance()F"): "getCameraDistance(Landroid/view/View;)F",
    ("Landroid/view/View;", "getClipBounds()Landroid/graphics/Rect;"): "getClipBounds(Landroid/view/View;)Landroid/graphics/Rect;",
    ("Landroid/view/View;", "getDisplay()Landroid/view/Display;"): "getDisplay(Landroid/view/View;)Landroid/view/Display;",
    ("Landroid/view/View;", "getFitsSystemWindows()Z"): "getFitsSystemWindows(Landroid/view/View;)Z",
    ("Landroid/view/View;", "getImportantForAccessibility()I"): "getImportantForAccessibility(Landroid/view/View;)I",
    ("Landroid/view/View;", "getLayoutDirection()I"): "getLayoutDirection(Landroid/view/View;)I",
    ("Landroid/view/View;", "getMinimumHeight()I"): "getMinimumHeight(Landroid/view/View;)I",
    ("Landroid/view/View;", "getMinimumWidth()I"): "getMinimumWidth(Landroid/view/View;)I",
    ("Landroid/view/View;", "getOverlay()Lj$/view/ViewOverlay;"): "getOverlay(Landroid/view/View;)Lj$/view/ViewOverlay;",
    ("Landroid/view/View;", "getPaddingEnd()I"): "getPaddingEnd(Landroid/view/View;)I",
    ("Landroid/view/View;", "getPaddingStart()I"): "getPaddingStart(Landroid/view/View;)I",
    ("Landroid/view/View;", "getParentForAccessibility()Landroid/view/ViewParent;"): "getParentForAccessibility(Landroid/view/View;)Landroid/view/ViewParent;",
    ("Landroid/view/View;", "getTextAlignment()I"): "getTextAlignment(Landroid/view/View;)I",
    ("Landroid/view/View;", "getTextDirection()I"): "getTextDirection(Landroid/view/View;)I",
    ("Landroid/view/View;", "getWindowId()Lj$/view/WindowId;"): "getWindowId(Landroid/view/View;)Lj$/view/WindowId;",
    ("Landroid/view/View;", "getWindowSystemUiVisibility()I"): "getWindowSystemUiVisibility(Landroid/view/View;)I",
    ("Landroid/view/View;", "hasOverlappingRendering()Z"): "hasOverlappingRendering(Landroid/view/View;)Z",
    ("Landroid/view/View;", "hasTransientState()Z"): "hasTransientState(Landroid/view/View;)Z",
    ("Landroid/view/View;", "isAttachedToWindow()Z"): "isAttachedToWindow(Landroid/view/View;)Z",
    ("Landroid/view/View;", "isInLayout()Z"): "isInLayout(Landroid/view/View;)Z",
    ("Landroid/view/View;", "isLaidOut()Z"): "isLaidOut(Landroid/view/View;)Z",
    ("Landroid/view/View;", "isPaddingRelative()Z"): "isPaddingRelative(Landroid/view/View;)Z",
    ("Landroid/view/View;", "performAccessibilityAction(ILandroid/os/Bundle;)Z"): "performAccessibilityAction(Landroid/view/View;ILandroid/os/Bundle;)Z",
    ("Landroid/view/View;", "postInvalidateOnAnimation()V"): "postInvalidateOnAnimation(Landroid/view/View;)V",
    ("Landroid/view/View;", "postOnAnimation(Ljava/lang/Runnable;)V"): "postOnAnimation(Landroid/view/View;Ljava/lang/Runnable;)V",
    ("Landroid/view/View;", "postOnAnimationDelayed(Ljava/lang/Runnable;J)V"): "postOnAnimationDelayed(Landroid/view/View;Ljava/lang/Runnable;J)V",
    ("Landroid/view/View;", "requestFitSystemWindows()V"): "requestFitSystemWindows(Landroid/view/View;)V",
    ("Landroid/view/View;", "setAccessibilityLiveRegion(I)V"): "setAccessibilityLiveRegion(Landroid/view/View;I)V",
    ("Landroid/view/View;", "setBackground(Landroid/graphics/drawable/Drawable;)V"): "setBackground(Landroid/view/View;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/view/View;", "setClipBounds(Landroid/graphics/Rect;)V"): "setClipBounds(Landroid/view/View;Landroid/graphics/Rect;)V",
    ("Landroid/view/View;", "setHasTransientState(Z)V"): "setHasTransientState(Landroid/view/View;Z)V",
    ("Landroid/view/View;", "setImportantForAccessibility(I)V"): "setImportantForAccessibility(Landroid/view/View;I)V",
    ("Landroid/view/View;", "setLabelFor(I)V"): "setLabelFor(Landroid/view/View;I)V",
    ("Landroid/view/View;", "setLayoutDirection(I)V"): "setLayoutDirection(Landroid/view/View;I)V",
    ("Landroid/view/View;", "setPaddingRelative(IIII)V"): "setPaddingRelative(Landroid/view/View;IIII)V",
    ("Landroid/view/View;", "setTextAlignment(I)V"): "setTextAlignment(Landroid/view/View;I)V",
    ("Landroid/view/View;", "setTextDirection(I)V"): "setTextDirection(Landroid/view/View;I)V",
    ("Landroid/view/ViewGroup$MarginLayoutParams;", "getLayoutDirection()I"): "getLayoutDirection(Landroid/view/ViewGroup$MarginLayoutParams;)I",
    ("Landroid/view/ViewGroup$MarginLayoutParams;", "getMarginEnd()I"): "getMarginEnd(Landroid/view/ViewGroup$MarginLayoutParams;)I",
    ("Landroid/view/ViewGroup$MarginLayoutParams;", "getMarginStart()I"): "getMarginStart(Landroid/view/ViewGroup$MarginLayoutParams;)I",
    ("Landroid/view/ViewGroup$MarginLayoutParams;", "resolveLayoutDirection(I)V"): "resolveLayoutDirection(Landroid/view/ViewGroup$MarginLayoutParams;I)V",
    ("Landroid/view/ViewGroup$MarginLayoutParams;", "setMarginEnd(I)V"): "setMarginEnd(Landroid/view/ViewGroup$MarginLayoutParams;I)V",
    ("Landroid/view/ViewGroup$MarginLayoutParams;", "setMarginStart(I)V"): "setMarginStart(Landroid/view/ViewGroup$MarginLayoutParams;I)V",
    ("Landroid/view/ViewGroup;", "getClipChildren()Z"): "getClipChildren(Landroid/view/ViewGroup;)Z",
    ("Landroid/view/ViewGroup;", "getLayoutMode()I"): "getLayoutMode(Landroid/view/ViewGroup;)I",
    ("Landroid/view/ViewGroup;", "getOverlay()Lj$/view/ViewGroupOverlay;"): "getOverlay(Landroid/view/ViewGroup;)Lj$/view/ViewGroupOverlay;",
    ("Landroid/view/ViewGroup;", "hasOverlappingRendering()Z"): "hasOverlappingRendering(Landroid/view/View;)Z",
    ("Landroid/view/ViewGroup;", "notifySubtreeAccessibilityStateChanged(Landroid/view/View;Landroid/view/View;I)V"): "notifySubtreeAccessibilityStateChanged(Landroid/view/ViewParent;Landroid/view/View;Landroid/view/View;I)V",
    ("Landroid/view/ViewGroup;", "onRtlPropertiesChanged(I)V"): "onRtlPropertiesChanged(Landroid/view/ViewGroup;I)V",
    ("Landroid/view/ViewGroup;", "onWindowSystemUiVisibilityChanged(I)V"): "onWindowSystemUiVisibilityChanged(Landroid/view/ViewGroup;I)V",
    ("Landroid/view/ViewGroup;", "performAccessibilityAction(ILandroid/os/Bundle;)Z"): "performAccessibilityAction(Landroid/view/View;ILandroid/os/Bundle;)Z",
    ("Landroid/view/ViewGroup;", "setLayoutDirection(I)V"): "setLayoutDirection(Landroid/view/View;I)V",
    ("Landroid/view/ViewParent;", "notifySubtreeAccessibilityStateChanged(Landroid/view/View;Landroid/view/View;I)V"): "notifySubtreeAccessibilityStateChanged(Landroid/view/ViewParent;Landroid/view/View;Landroid/view/View;I)V",
    ("Landroid/view/ViewPropertyAnimator;", "setUpdateListener(Landroid/animation/ValueAnimator$AnimatorUpdateListener;)Landroid/view/ViewPropertyAnimator;"): "setUpdateListener(Landroid/view/ViewPropertyAnimator;Landroid/animation/ValueAnimator$AnimatorUpdateListener;)Landroid/view/ViewPropertyAnimator;",
    ("Landroid/view/ViewPropertyAnimator;", "withEndAction(Ljava/lang/Runnable;)Landroid/view/ViewPropertyAnimator;"): "withEndAction(Landroid/view/ViewPropertyAnimator;Ljava/lang/Runnable;)Landroid/view/ViewPropertyAnimator;",
    ("Landroid/view/ViewPropertyAnimator;", "withStartAction(Ljava/lang/Runnable;)Landroid/view/ViewPropertyAnimator;"): "withStartAction(Landroid/view/ViewPropertyAnimator;Ljava/lang/Runnable;)Landroid/view/ViewPropertyAnimator;",
    ("Landroid/view/ViewStub;", "setLayoutInflater(Landroid/view/LayoutInflater;)V"): "setLayoutInflater(Landroid/view/ViewStub;Landroid/view/LayoutInflater;)V",
    ("Landroid/view/ViewTreeObserver;", "addOnDrawListener(Lj$/view/OnDrawListener;)V"): "addOnDrawListener(Landroid/view/ViewTreeObserver;Lj$/view/OnDrawListener;)V",
    ("Landroid/view/ViewTreeObserver;", "addOnWindowFocusChangeListener(Lj$/view/OnWindowFocusChangeListener;)V"): "addOnWindowFocusChangeListener(Landroid/view/ViewTreeObserver;Lj$/view/OnWindowFocusChangeListener;)V",
    ("Landroid/view/ViewTreeObserver;", "removeOnDrawListener(Lj$/view/OnDrawListener;)V"): "removeOnDrawListener(Landroid/view/ViewTreeObserver;Lj$/view/OnDrawListener;)V",
    ("Landroid/view/ViewTreeObserver;", "removeOnGlobalLayoutListener(Landroid/view/ViewTreeObserver$OnGlobalLayoutListener;)V"): "removeOnGlobalLayoutListener(Landroid/view/ViewTreeObserver;Landroid/view/ViewTreeObserver$OnGlobalLayoutListener;)V",
    ("Landroid/view/ViewTreeObserver;", "removeOnWindowFocusChangeListener(Lj$/view/OnWindowFocusChangeListener;)V"): "removeOnWindowFocusChangeListener(Landroid/view/ViewTreeObserver;Lj$/view/OnWindowFocusChangeListener;)V",
    ("Landroid/view/Window;", "setLocalFocus(ZZ)V"): "setLocalFocus(Landroid/view/Window;ZZ)V",
    ("Landroid/view/Window;", "addFlags(I)V"): "windowAddFlags(Landroid/view/Window;I)V",
    ("Landroid/view/Window;", "setFlags(II)V"): "windowSetFlags(Landroid/view/Window;II)V",
    ("Landroid/view/Window;", "clearFlags(I)V"): "windowClearFlags(Landroid/view/Window;I)V",

    # Accessibility
    ("Landroid/view/accessibility/AccessibilityEvent;", "getContentChangeTypes()I"): "getContentChangeTypes(Landroid/view/accessibility/AccessibilityEvent;)I",
    ("Landroid/view/accessibility/AccessibilityEvent;", "setAction(I)V"): "setAction(Landroid/view/accessibility/AccessibilityEvent;I)V",
    ("Landroid/view/accessibility/AccessibilityEvent;", "setContentChangeTypes(I)V"): "setContentChangeTypes(Landroid/view/accessibility/AccessibilityEvent;I)V",
    ("Landroid/view/accessibility/AccessibilityEvent;", "setMovementGranularity(I)V"): "setMovementGranularity(Landroid/view/accessibility/AccessibilityEvent;I)V",
    ("Landroid/view/accessibility/AccessibilityManager;", "addTouchExplorationStateChangeListener(Lj$/view/accessibility/TouchExplorationStateChangeListener;)Z"): "addTouchExplorationStateChangeListener(Landroid/view/accessibility/AccessibilityManager;Lj$/view/accessibility/TouchExplorationStateChangeListener;)Z",
    ("Landroid/view/accessibility/AccessibilityManager;", "removeTouchExplorationStateChangeListener(Lj$/view/accessibility/TouchExplorationStateChangeListener;)Z"): "removeTouchExplorationStateChangeListener(Landroid/view/accessibility/AccessibilityManager;Lj$/view/accessibility/TouchExplorationStateChangeListener;)Z",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "addChild(Landroid/view/View;I)V"): "addChild(Landroid/view/accessibility/AccessibilityNodeInfo;Landroid/view/View;I)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "canOpenPopup()Z"): "canOpenPopup(Landroid/view/accessibility/AccessibilityNodeInfo;)Z",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getCollectionInfo()Lj$/view/accessibility/CollectionInfo;"): "getCollectionInfo(Landroid/view/accessibility/AccessibilityNodeInfo;)Lj$/view/accessibility/CollectionInfo;",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getCollectionItemInfo()Lj$/view/accessibility/CollectionItemInfo;"): "getCollectionItemInfo(Landroid/view/accessibility/AccessibilityNodeInfo;)Lj$/view/accessibility/CollectionItemInfo;",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getExtras()Landroid/os/Bundle;"): "getExtras(Landroid/view/accessibility/AccessibilityNodeInfo;)Landroid/os/Bundle;",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getInputType()I"): "getInputType(Landroid/view/accessibility/AccessibilityNodeInfo;)I",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getLiveRegion()I"): "getLiveRegion(Landroid/view/accessibility/AccessibilityNodeInfo;)I",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getMovementGranularities()I"): "getMovementGranularities(Landroid/view/accessibility/AccessibilityNodeInfo;)I",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getRangeInfo()Lj$/view/accessibility/RangeInfo;"): "getRangeInfo(Landroid/view/accessibility/AccessibilityNodeInfo;)Lj$/view/accessibility/RangeInfo;",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getTextSelectionEnd()I"): "getTextSelectionEnd(Landroid/view/accessibility/AccessibilityNodeInfo;)I",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getTextSelectionStart()I"): "getTextSelectionStart(Landroid/view/accessibility/AccessibilityNodeInfo;)I",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getViewIdResourceName()Ljava/lang/String;"): "getViewIdResourceName(Landroid/view/accessibility/AccessibilityNodeInfo;)Ljava/lang/String;",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "isContentInvalid()Z"): "isContentInvalid(Landroid/view/accessibility/AccessibilityNodeInfo;)Z",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "isDismissable()Z"): "isDismissable(Landroid/view/accessibility/AccessibilityNodeInfo;)Z",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "isEditable()Z"): "isEditable(Landroid/view/accessibility/AccessibilityNodeInfo;)Z",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "isMultiLine()Z"): "isMultiLine(Landroid/view/accessibility/AccessibilityNodeInfo;)Z",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "isVisibleToUser()Z"): "isVisibleToUser(Landroid/view/accessibility/AccessibilityNodeInfo;)Z",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "obtain(Landroid/view/View;I)Landroid/view/accessibility/AccessibilityNodeInfo;"): "obtain(Landroid/view/View;I)Landroid/view/accessibility/AccessibilityNodeInfo;",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "performAction(ILandroid/os/Bundle;)Z"): "performAction(Landroid/view/accessibility/AccessibilityNodeInfo;ILandroid/os/Bundle;)Z",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setAccessibilityFocused(Z)V"): "setAccessibilityFocused(Landroid/view/accessibility/AccessibilityNodeInfo;Z)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setCanOpenPopup(Z)V"): "setCanOpenPopup(Landroid/view/accessibility/AccessibilityNodeInfo;Z)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setCollectionInfo(Lj$/view/accessibility/CollectionInfo;)V"): "setCollectionInfo(Landroid/view/accessibility/AccessibilityNodeInfo;Lj$/view/accessibility/CollectionInfo;)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setCollectionItemInfo(Lj$/view/accessibility/CollectionItemInfo;)V"): "setCollectionItemInfo(Landroid/view/accessibility/AccessibilityNodeInfo;Lj$/view/accessibility/CollectionItemInfo;)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setContentInvalid(Z)V"): "setContentInvalid(Landroid/view/accessibility/AccessibilityNodeInfo;Z)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setDismissable(Z)V"): "setDismissable(Landroid/view/accessibility/AccessibilityNodeInfo;Z)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setEditable(Z)V"): "setEditable(Landroid/view/accessibility/AccessibilityNodeInfo;Z)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setInputType(I)V"): "setInputType(Landroid/view/accessibility/AccessibilityNodeInfo;I)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setLabelFor(Landroid/view/View;)V"): "setLabelFor(Landroid/view/accessibility/AccessibilityNodeInfo;Landroid/view/View;)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setLabeledBy(Landroid/view/View;)V"): "setLabeledBy(Landroid/view/accessibility/AccessibilityNodeInfo;Landroid/view/View;)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setLiveRegion(I)V"): "setLiveRegion(Landroid/view/accessibility/AccessibilityNodeInfo;I)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setMovementGranularities(I)V"): "setMovementGranularities(Landroid/view/accessibility/AccessibilityNodeInfo;I)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setMultiLine(Z)V"): "setMultiLine(Landroid/view/accessibility/AccessibilityNodeInfo;Z)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setParent(Landroid/view/View;I)V"): "setParent(Landroid/view/accessibility/AccessibilityNodeInfo;Landroid/view/View;I)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setRangeInfo(Lj$/view/accessibility/RangeInfo;)V"): "setRangeInfo(Landroid/view/accessibility/AccessibilityNodeInfo;Lj$/view/accessibility/RangeInfo;)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setSource(Landroid/view/View;I)V"): "setSource(Landroid/view/accessibility/AccessibilityNodeInfo;Landroid/view/View;I)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setTextSelection(II)V"): "setTextSelection(Landroid/view/accessibility/AccessibilityNodeInfo;II)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setViewIdResourceName(Ljava/lang/String;)V"): "setViewIdResourceName(Landroid/view/accessibility/AccessibilityNodeInfo;Ljava/lang/String;)V",
    ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setVisibleToUser(Z)V"): "setVisibleToUser(Landroid/view/accessibility/AccessibilityNodeInfo;Z)V",
    ("Landroid/view/accessibility/AccessibilityRecord;", "setSource(Landroid/view/View;I)V"): "setSource(Landroid/view/accessibility/AccessibilityRecord;Landroid/view/View;I)V",
    ("Landroid/view/textservice/SpellCheckerSession;", "getSentenceSuggestions([Landroid/view/textservice/TextInfo;I)V"): "getSentenceSuggestions(Landroid/view/textservice/SpellCheckerSession;[Landroid/view/textservice/TextInfo;I)V",

    # Widgets
    ("Landroid/widget/AbsListView;", "canScrollList(I)Z"): "canScrollList(Landroid/widget/AbsListView;I)Z",
    ("Landroid/widget/AbsListView;", "scrollListBy(I)V"): "scrollListBy(Landroid/widget/AbsListView;I)V",
    ("Landroid/widget/AutoCompleteTextView;", "setCompoundDrawablesRelative(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelative(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/AutoCompleteTextView;", "setOnDismissListener(Lj$/widget/AutoCompleteOnDismissListener;)V"): "setOnDismissListener(Landroid/widget/AutoCompleteTextView;Lj$/widget/AutoCompleteOnDismissListener;)V",
    ("Landroid/widget/AutoCompleteTextView;", "setText(Ljava/lang/CharSequence;Z)V"): "setText(Landroid/widget/AutoCompleteTextView;Ljava/lang/CharSequence;Z)V",
    ("Landroid/widget/CheckBox;", "setCompoundDrawablesRelative(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelative(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/CheckedTextView;", "getCheckMarkDrawable()Landroid/graphics/drawable/Drawable;"): "getCheckMarkDrawable(Landroid/widget/CheckedTextView;)Landroid/graphics/drawable/Drawable;",
    ("Landroid/widget/CheckedTextView;", "setCompoundDrawablesRelative(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelative(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/EditText;", "setBackground(Landroid/graphics/drawable/Drawable;)V"): "setBackground(Landroid/view/View;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/EditText;", "setCompoundDrawablesRelative(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelative(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/FrameLayout;", "getAccessibilityNodeProvider()Lj$/view/accessibility/AccessibilityNodeProvider;"): "getAccessibilityNodeProvider(Landroid/view/View;)Lj$/view/accessibility/AccessibilityNodeProvider;",
    ("Landroid/widget/ImageButton;", "hasOverlappingRendering()Z"): "hasOverlappingRendering(Landroid/view/View;)Z",
    ("Landroid/widget/ImageView;", "getMaxHeight()I"): "getMaxHeight(Landroid/widget/ImageView;)I",
    ("Landroid/widget/ImageView;", "getMaxWidth()I"): "getMaxWidth(Landroid/widget/ImageView;)I",
    ("Landroid/widget/ImageView;", "hasOverlappingRendering()Z"): "hasOverlappingRendering(Landroid/view/View;)Z",
    ("Landroid/widget/ImageView;", "setBackground(Landroid/graphics/drawable/Drawable;)V"): "setBackground(Landroid/view/View;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/ImageView;", "setImageAlpha(I)V"): "setImageAlpha(Landroid/widget/ImageView;I)V",
    ("Landroid/widget/LinearLayout;", "onRtlPropertiesChanged(I)V"): "onRtlPropertiesChanged(Landroid/view/ViewGroup;I)V",
    ("Landroid/widget/LinearLayout;", "setBackground(Landroid/graphics/drawable/Drawable;)V"): "setBackground(Landroid/view/View;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/MultiAutoCompleteTextView;", "setCompoundDrawablesRelative(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelative(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/PopupWindow;", "showAsDropDown(Landroid/view/View;III)V"): "showAsDropDown(Landroid/widget/PopupWindow;Landroid/view/View;III)V",
    ("Landroid/widget/RadioButton;", "setCompoundDrawablesRelative(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelative(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/RelativeLayout$LayoutParams;", "removeRule(I)V"): "removeRule(Landroid/widget/RelativeLayout$LayoutParams;I)V",
    ("Landroid/widget/RemoteViews;", "setViewPadding(IIIII)V"): "setViewPadding(Landroid/widget/RemoteViews;IIIII)V",
    ("Landroid/widget/Spinner;", "getDropDownHorizontalOffset()I"): "getDropDownHorizontalOffset(Landroid/widget/Spinner;)I",
    ("Landroid/widget/Spinner;", "getDropDownVerticalOffset()I"): "getDropDownVerticalOffset(Landroid/widget/Spinner;)I",
    ("Landroid/widget/Spinner;", "getDropDownWidth()I"): "getDropDownWidth(Landroid/widget/Spinner;)I",
    ("Landroid/widget/Spinner;", "getPopupBackground()Landroid/graphics/drawable/Drawable;"): "getPopupBackground(Landroid/widget/Spinner;)Landroid/graphics/drawable/Drawable;",
    ("Landroid/widget/Spinner;", "setDropDownHorizontalOffset(I)V"): "setDropDownHorizontalOffset(Landroid/widget/Spinner;I)V",
    ("Landroid/widget/Spinner;", "setDropDownVerticalOffset(I)V"): "setDropDownVerticalOffset(Landroid/widget/Spinner;I)V",
    ("Landroid/widget/Spinner;", "setDropDownWidth(I)V"): "setDropDownWidth(Landroid/widget/Spinner;I)V",
    ("Landroid/widget/Spinner;", "setPopupBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V"): "setPopupBackgroundDrawable(Landroid/widget/Spinner;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/TextView;", "getCompoundDrawablesRelative()[Landroid/graphics/drawable/Drawable;"): "getCompoundDrawablesRelative(Landroid/widget/TextView;)[Landroid/graphics/drawable/Drawable;",
    ("Landroid/widget/TextView;", "getHighlightColor()I"): "getHighlightColor(Landroid/widget/TextView;)I",
    ("Landroid/widget/TextView;", "getIncludeFontPadding()Z"): "getIncludeFontPadding(Landroid/widget/TextView;)Z",
    ("Landroid/widget/TextView;", "getLineSpacingExtra()F"): "getLineSpacingExtra(Landroid/widget/TextView;)F",
    ("Landroid/widget/TextView;", "getLineSpacingMultiplier()F"): "getLineSpacingMultiplier(Landroid/widget/TextView;)F",
    ("Landroid/widget/TextView;", "getMaxLines()I"): "getMaxLines(Landroid/widget/TextView;)I",
    ("Landroid/widget/TextView;", "getMinHeight()I"): "getMinHeight(Landroid/widget/TextView;)I",
    ("Landroid/widget/TextView;", "getMinLines()I"): "getMinLines(Landroid/widget/TextView;)I",
    ("Landroid/widget/TextView;", "getMinWidth()I"): "getMinWidth(Landroid/widget/TextView;)I",
    ("Landroid/widget/TextView;", "setCompoundDrawablesRelative(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelative(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/TextView;", "setCompoundDrawablesRelativeWithIntrinsicBounds(IIII)V"): "setCompoundDrawablesRelativeWithIntrinsicBounds(Landroid/widget/TextView;IIII)V",
    ("Landroid/widget/TextView;", "setCompoundDrawablesRelativeWithIntrinsicBounds(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelativeWithIntrinsicBounds(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
    ("Landroid/widget/TextView;", "setPaddingRelative(IIII)V"): "setPaddingRelative(Landroid/view/View;IIII)V",
    ("Landroid/widget/TextView;", "setTextLocale(Ljava/util/Locale;)V"): "setTextLocale(Landroid/widget/TextView;Ljava/util/Locale;)V",
    ("Landroid/widget/ToggleButton;", "setCompoundDrawablesRelative(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"): "setCompoundDrawablesRelative(Landroid/widget/TextView;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
}

INVOKE_ANY_RE = re.compile(r"(invoke-(?:virtual|super|direct|static|interface)(?:/range)?)\s+(\{[^}]*\}),\s*(L[^;\s]+;)->([^\s]+)")

ICS_SVC_MARKERS = (
    "Lj$/hardware/display/DisplayManager;",
    "Lj$/hardware/input/InputManager;",
    "Lj$/os/UserManager;",
    "Lj$/app/AppOpsManager;",
    "Lj$/bluetooth/BluetoothManager;",
    "Lj$/print/PrintManager;",
    "Lj$/view/accessibility/CaptioningManager;",
    "Lj$/media/MediaRouter;",
)

def patch_manifest_disable_external_service(manifest_path: str):
    """Flip android:externalService(0x0101050e)=true -> false in binary AXML.
    On Android 7.0+ (API 24+), ActivityManagerService rejects binding any service that has
    isolatedProcess=false AND externalService=true (Catch-22 SecurityException!)."""
    if not os.path.exists(manifest_path):
        return
    b = bytearray(open(manifest_path, "rb").read())
    if len(b) < 8 or struct.unpack_from("<H", b, 0)[0] != 0x0003:
        return
    pos = struct.unpack_from("<H", b, 2)[0]
    ext_idx = -1
    flipped = 0
    while pos + 8 <= len(b):
        ctype, hdr_sz, csize = struct.unpack_from("<HHI", b, pos)
        if csize < 8 or pos + csize > len(b):
            break
        if ctype == 0x0180:  # RES_XML_RESOURCE_MAP_TYPE
            cnt = (csize - hdr_sz) // 4
            for i in range(cnt):
                rid = struct.unpack_from("<I", b, pos + hdr_sz + i * 4)[0]
                if rid == 0x0101050E:  # android:externalService
                    ext_idx = i
                    break
        elif ctype == 0x0102 and ext_idx >= 0:  # RES_XML_START_ELEMENT_TYPE
            # Header (16 bytes: type, hdr_sz, size, line, comment) + ext (ns, name, attrStart, attrSize, attrCount, ...)
            attr_start, attr_size, attr_cnt = struct.unpack_from("<HHH", b, pos + hdr_sz + 8)
            base = pos + hdr_sz + attr_start
            for i in range(attr_cnt):
                ao = base + i * attr_size
                if ao + 20 > pos + csize:
                    break
                name_idx = struct.unpack_from("<I", b, ao + 4)[0]
                vtype = b[ao + 15]
                vdata = struct.unpack_from("<I", b, ao + 16)[0]
                if name_idx == ext_idx and vtype == 0x12 and vdata != 0:
                    struct.pack_into("<I", b, ao + 16, 0)
                    flipped += 1
        pos += csize
    if flipped:
        open(manifest_path, "wb").write(b)
        print(f"  Patched {flipped} android:externalService=true -> false in {os.path.basename(manifest_path)} (Android 7.0+ fix)!")

def patch_resources_pak_version(data: bytes) -> bytes:
    if len(data) < 12 or struct.unpack_from("<I", data, 0)[0] != 5:
        return data
    rcnt, acnt = struct.unpack_from("<HH", data, 8)
    entries_end = 12 + (rcnt + 1) * 6
    aliases_end = entries_end + acnt * 4
    entries = [struct.unpack_from("<HI", data, 12 + i * 6) for i in range(rcnt + 1)]
    if entries[0][1] != aliases_end or entries[rcnt][1] != len(data):
        return data
    credit_row = (
        '\n        <tr id="ics-port-section">\n'
        '          <td class="label">Android 4.0 Port</td>\n'
        '          <td class="version">Ported by @_ringokami (X)</td>\n'
        '        </tr>\n      </table>'
    )
    target_idx = None
    new_blob = None
    for i in range(rcnt):
        rid, s = entries[i]
        e = entries[i + 1][1]
        blob = data[s:e]
        is_gz = blob[:2] == b"\x1f\x8b"
        try:
            raw = gzip.decompress(blob) if is_gz else blob
        except Exception:
            continue
        if b"about:version template page" in raw and b'id="inner"' in raw and b"</table>" in raw:
            txt = raw.decode("utf-8")
            if "ics-port-section" in txt:
                return data
            new_txt = txt.replace("      </table>", credit_row, 1)
            new_raw = new_txt.encode("utf-8")
            new_blob = gzip.compress(new_raw, compresslevel=9, mtime=0) if is_gz else new_raw
            target_idx = i
            print(f"  Patched chrome://version/ in resources.pak (rid={rid}, {len(blob)} -> {len(new_blob)} bytes)")
            break
    if target_idx is None:
        return data
    old_s, old_e = entries[target_idx][1], entries[target_idx + 1][1]
    delta = len(new_blob) - (old_e - old_s)
    out = bytearray(data[:12])
    for i in range(rcnt + 1):
        rid, off = entries[i]
        if i > target_idx:
            off += delta
        out += struct.pack("<HI", rid, off)
    out += data[entries_end:aliases_end]
    out += data[aliases_end:old_s]
    out += new_blob
    out += data[old_e:]
    return bytes(out)

def patch_libmonochrome_mediacrypto(so_path: str):
    """Zero-offset-shift patch of the 2 MediaCrypto JNI method signatures in libmonochrome.so."""
    b = bytearray(open(so_path, "rb").read())
    old_sig1 = b"(Ljava/lang/String;Landroid/media/MediaCrypto;II[B[B[BZZ)Lorg/chromium/media/MediaCodecBridge;\x00"
    new_sig1 = b"(Ljava/lang/String;Lj$/media/MediaCrypto;II[B[B[BZZ)Lorg/chromium/media/MediaCodecBridge;\x00\x00\x00\x00\x00\x00"
    old_sig2 = b"(Ljava/lang/String;ILandroid/media/MediaCrypto;IILandroid/view/Surface;[B[BLorg/chromium/media/HdrMetadata;ZZZLjava/lang/String;I)Lorg/chromium/media/MediaCodecBridge;\x00"
    new_sig2 = b"(Ljava/lang/String;ILj$/media/MediaCrypto;IILandroid/view/Surface;[B[BLorg/chromium/media/HdrMetadata;ZZZLjava/lang/String;I)Lorg/chromium/media/MediaCodecBridge;\x00\x00\x00\x00\x00\x00"
    assert len(old_sig1) == len(new_sig1) and len(old_sig2) == len(new_sig2)
    n = 0
    for o, r in ((old_sig1, new_sig1), (old_sig2, new_sig2)):
        idx = b.find(o)
        if idx >= 0:
            b[idx:idx + len(o)] = r
            n += 1
    # Disable EGL_KHR_surfaceless_context (zero-offset-shift) so Chrome uses a 1x1 PbufferSurfaceEGL
    # instead of eglMakeCurrent(EGL_NO_SURFACE, EGL_NO_SURFACE), which triggers a NULL-deref SIGSEGV
    # in Android 4.1/4.2 libEGL.so (egl_context_t::onMakeCurrent -> String8::setTo(glGetString(GL_EXTENSIONS)))
    # on Adreno 320 (SH-08E) and other JB GLES 2.0 drivers!
    old_egl = b"EGL_KHR_surfaceless_context\x00"
    new_egl = b"EGL_KHR_surfaceless_contex_\x00"
    assert len(old_egl) == len(new_egl)
    egl_n = 0
    idx = b.find(old_egl)
    while idx >= 0:
        b[idx:idx + len(old_egl)] = new_egl
        egl_n += 1
        idx = b.find(old_egl, idx + len(old_egl))
    # Redirect tail-merged "libEGL.so\0" (at +12 of "/system/lib/libEGL.so\0") -> "libEG_.so\0"
    # (exact same 10-byte length -> zero offset shift!) to guard Android 4.0-4.2 libEGL.so against
    # GLES3 context creation and surfaceless eglMakeCurrent NULL-deref SIGSEGV!
    new_libegl = b"/system/lib/libEG_.so\x00"
    libegl_n = 0
    for old_libegl in (b"/system/lib/libEGL.so\x00", b"libEGL_ics.so\x00\x00\x00\x00\x00\x00\x00\x00\x00"):
        assert len(old_libegl) == len(new_libegl)
        idx = b.find(old_libegl)
        while idx >= 0:
            b[idx:idx + len(old_libegl)] = new_libegl
            libegl_n += 1
            idx = b.find(old_libegl, idx + len(old_libegl))
    # On ARMv7: disable video/webm, vp09, av01 so YouTube serves H.264 (hardware MediaCodec +
    # SurfaceTexture -> ZERO pink video on Adreno 320 and much lower CPU usage).
    # On x86: keep video/webm, vp09, av01 intact so Android 4.0 x86 (no MediaCodec) works cleanly.
    codec_n = 0
    codec_pairs = (
        ((b"\x00video/webm\x00", b"\x00video/web_\x00"),
         (b"\x00vp09\x00", b"\x00vp0_\x00"),
         (b"\x00av01\x00", b"\x00av0_\x00"),
         (b"\x00audio/mp_\x00", b"\x00audio/mp4\x00"))
        if ("arm" in so_path.lower()) else
        ((b"\x00video/web_\x00", b"\x00video/webm\x00"),
         (b"\x00vp0_\x00", b"\x00vp09\x00"),
         (b"\x00av0_\x00", b"\x00av01\x00"),
         (b"\x00audio/mp_\x00", b"\x00audio/mp4\x00"))
    )
    for old_c, new_c in codec_pairs:
        idx = b.find(old_c)
        while idx >= 0:
            b[idx:idx + len(old_c)] = new_c
            codec_n += 1
            idx = b.find(old_c, idx + len(old_c))
    if n > 0 or egl_n > 0 or libegl_n > 0 or codec_n > 0:
        open(so_path, "wb").write(b)
    print(f"  Patched {n} MediaCrypto + {egl_n} surfaceless + {libegl_n} libEG_ + {codec_n} H264-prio in {os.path.basename(so_path)}")

def downgrade_dex_header(data: bytes) -> bytes:
    """Downgrade DEX 037/038 header -> DEX 035 with valid SHA-1 & Adler32 for ICS Dalvik."""
    if len(data) < 40 or data[:4] != b"dex\n" or data[4:8] == b"035\x00":
        return data
    b = bytearray(data)
    b[4:8] = b"035\x00"
    b[12:32] = hashlib.sha1(b[32:]).digest()
    struct.pack_into("<I", b, 8, zlib.adler32(b[12:]) & 0xFFFFFFFF)
    return bytes(b)

def transform_smali_file(fp, allow_j=False):
    if not allow_j and "j$" in fp.split(os.sep):
        return 0
    t = open(fp, "r", encoding="utf-8").read()
    nt = t

    # 1. Rewrite all 125 API 16-19 types
    if ICS_TYPE_RE.search(nt):
        nt = ICS_TYPE_RE.sub(lambda m: ICS_TYPE_MAP[m.group(0)], nt)

    # 2. Rewrite all API 16-19 method invocations
    def repl_inv(m):
        op, regs, owner, sig = m.group(1), m.group(2), m.group(3), m.group(4)
        rep = ICS_METHOD_MAP.get((owner, sig))
        if rep is not None:
            new_op = "invoke-static/range" if op.endswith("/range") else "invoke-static"
            return f"{new_op} {regs}, Lj$/AndroidIcsCompat;->{rep}"
        return m.group(0)

    if "invoke-" in nt:
        nt = INVOKE_ANY_RE.sub(repl_inv, nt)

    # 3. Rewrite the 6 missing API 16-19 fields
    if "->lastTrimLevel:I" in nt:
        nt = re.sub(r"iget ([vp]\d+), ([vp]\d+), Landroid/app/ActivityManager\$RunningAppProcessInfo;->lastTrimLevel:I",
                    r"invoke-static {\2}, Lj$/AndroidIcsCompat;->getLastTrimLevel(Landroid/app/ActivityManager$RunningAppProcessInfo;)I\n    move-result \1", nt)
    if "->extras:Landroid/os/Bundle;" in nt:
        nt = re.sub(r"iget-object ([vp]\d+), ([vp]\d+), Landroid/app/Notification;->extras:Landroid/os/Bundle;",
                    r"invoke-static {\2}, Lj$/AndroidIcsCompat;->getNotificationExtras(Landroid/app/Notification;)Landroid/os/Bundle;\n    move-result-object \1", nt)
    if "->parentActivityName:Ljava/lang/String;" in nt:
        nt = re.sub(r"iget-object ([vp]\d+), ([vp]\d+), Landroid/content/pm/ActivityInfo;->parentActivityName:Ljava/lang/String;",
                    r"invoke-static {\2}, Lj$/AndroidIcsCompat;->getParentActivityName(Landroid/content/pm/ActivityInfo;)Ljava/lang/String;\n    move-result-object \1", nt)
    if "->requestedPermissionsFlags:[I" in nt:
        nt = re.sub(r"iget-object ([vp]\d+), ([vp]\d+), Landroid/content/pm/PackageInfo;->requestedPermissionsFlags:\[I",
                    r"invoke-static {\2}, Lj$/AndroidIcsCompat;->getRequestedPermissionsFlags(Landroid/content/pm/PackageInfo;)[I\n    move-result-object \1", nt)
    if "->densityDpi:I" in nt:
        nt = re.sub(r"iget ([vp]\d+), ([vp]\d+), Landroid/content/res/Configuration;->densityDpi:I",
                    r"invoke-static {\2}, Lj$/AndroidIcsCompat;->getDensityDpi(Landroid/content/res/Configuration;)I\n    move-result \1", nt)
        nt = re.sub(r"iput [vp]\d+, [vp]\d+, Landroid/content/res/Configuration;->densityDpi:I", "nop", nt)
    if "->TEXT_AUTOSIZING:Landroid/webkit/WebSettings$LayoutAlgorithm;" in nt:
        nt = re.sub(r"sget-object ([vp]\d+), Landroid/webkit/WebSettings\$LayoutAlgorithm;->TEXT_AUTOSIZING:Landroid/webkit/WebSettings\$LayoutAlgorithm;",
                    r"invoke-static {}, Lj$/AndroidIcsCompat;->getTextAutosizing()Landroid/webkit/WebSettings$LayoutAlgorithm;\n    move-result-object \1", nt)

    # 4. Context/Activity/ContextWrapper.getSystemService(String) -> AndroidMCompat.getSystemService
    #    ONLY in files referencing ICS_SVC_MARKERS AND NEVER inside a getSystemService(String) override
    #    (so Android 4.2-4.4 framework ContextImpl$39 calling outerContext.getSystemService("display")
    #     still gets the real framework DisplayManager while all Chrome/app callers get j$ wrappers!).
    if "->getSystemService(Ljava/lang/String;)Ljava/lang/Object;" in nt:
        if any(mk in nt for mk in ICS_SVC_MARKERS) and "getSystemService(Ljava/lang/String;)Ljava/lang/Object;\n" not in nt:
            nt = re.sub(
                r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*L(?:android/content/Context|android/app/Activity|android/content/ContextWrapper|android/app/Application|android/app/Service|android/view/ContextThemeWrapper);->getSystemService\(Ljava/lang/String;\)Ljava/lang/Object;",
                r"invoke-static\1\2, Lj$/AndroidMCompat;->getSystemService(Landroid/content/Context;Ljava/lang/String;)Ljava/lang/Object;",
                nt,
            )

    if nt != t:
        open(fp, "w", encoding="utf-8").write(nt)
        return 1
    return 0

def main():
    print(f"=== Building Chrome 138 for Android 4.0 ICS (ABI={ABI}, QUICK={QUICK}) ===")
    if not QUICK or not os.path.exists(SMALI_ROOT):
        print(f"  Cloning base KitKat smali from {KK_SMALI} -> {SMALI_ROOT} ...")
        if os.path.exists(SMALI_ROOT):
            shutil.rmtree(SMALI_ROOT)
        shutil.copytree(KK_SMALI, SMALI_ROOT)

        all_smali = []
        for sub in SUBDIRS:
            for dp, _, fns in os.walk(os.path.join(SMALI_ROOT, sub)):
                for fn in fns:
                    if fn.endswith(".smali"):
                        all_smali.append(os.path.join(dp, fn))
        print(f"  Running ICS API 16-19 rewrite pass across {len(all_smali)} smali files...")
        with ThreadPoolExecutor(max_workers=12) as ex:
            changed = sum(ex.map(transform_smali_file, all_smali))
        print(f"  Rewrote {changed} smali files for Android 4.0 ICS in {time.time() - t0:.1f}s!")

    # Sync freshly compiled icscompat_smali/smali/j$ AND preserve+transform KitKat FnaCompat*.smali
    j_dst = os.path.join(SMALI_ROOT, "smali", "j$")
    if os.path.exists(j_dst):
        shutil.rmtree(j_dst)
    shutil.copytree(os.path.join(PROJ, "icscompat_smali", "smali", "j$"), j_dst)
    fna_cnt = 0
    for sub in SUBDIRS:
        kk_j_src = os.path.join(KK_SMALI, sub, "j$")
        sub_j_dst = os.path.join(SMALI_ROOT, sub, "j$")
        if not os.path.exists(kk_j_src):
            continue
        os.makedirs(sub_j_dst, exist_ok=True)
        for fn in os.listdir(kk_j_src):
            if fn.startswith("FnaCompat") and fn.endswith(".smali"):
                dst_fp = os.path.join(sub_j_dst, fn)
                shutil.copy2(os.path.join(kk_j_src, fn), dst_fp)
                transform_smali_file(dst_fp, allow_j=True)
                fna_cnt += 1
    print(f"  Synced icscompat smali + {fna_cnt} FnaCompat smali files across {SUBDIRS}")

    # Inject IcsMediaConfig.init(p1) into SplitMonochromeApplication.attachBaseContext
    app_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "chrome", "browser", "base", "SplitMonochromeApplication.smali")
    app_txt = open(app_smali, "r", encoding="utf-8").read()
    init_call = "invoke-static {p1}, Lj$/media/IcsMediaConfig;->init(Landroid/content/Context;)V"
    if init_call not in app_txt:
        target = "invoke-static {p1}, Lj$/MultiDexCompat;->install(Landroid/content/Context;)V"
        assert target in app_txt
        app_txt = app_txt.replace(target, target + "\n    " + init_call, 1)
        open(app_smali, "w", encoding="utf-8").write(app_txt)
        print("  Injected IcsMediaConfig.init(p1) into SplitMonochromeApplication.attachBaseContext!")

    # Patch ContextUtils.getProcessName() (calls ActivityThread.currentProcessName which is API 18+!)
    for dp, _, fns in os.walk(os.path.join(SMALI_ROOT, "smali")):
        for fn in fns:
            if not fn.endswith(".smali"): continue
            fp = os.path.join(dp, fn)
            t = open(fp, "r", encoding="utf-8").read()
            if '"currentProcessName"' in t and '"android.app.ActivityThread"' in t:
                nt = re.sub(
                    r"(\.method public static [a-zA-Z0-9_]+\(\)Ljava/lang/String;\s+)\.locals \d+[\s\S]*?\"currentProcessName\"[\s\S]*?\.end method",
                    r"\1.locals 1\n    invoke-static {}, Lj$/AndroidIcsCompat;->getProcessName()Ljava/lang/String;\n    move-result-object v0\n    return-object v0\n.end method",
                    t,
                    count=1,
                )
                if nt != t:
                    open(fp, "w", encoding="utf-8").write(nt)
                    print(f"  Patched getProcessName() (API 18 currentProcessName -> /proc/self/cmdline) in {fn}")

    # Patch WindowInsetsCompat.Impl20 (Be7.d): View.getViewRootImpl() is package-private on ICS -> setAccessible(true)
    be7_smali = os.path.join(SMALI_ROOT, "smali", "Be7.smali")
    if os.path.exists(be7_smali):
        be7_txt = open(be7_smali, "r", encoding="utf-8").read()
        target_j = "    sput-object v4, LBe7;->j:Ljava/lang/reflect/Method;"
        repl_j = "    invoke-virtual {v4, v0}, Ljava/lang/reflect/AccessibleObject;->setAccessible(Z)V\n" + target_j
        if repl_j not in be7_txt and target_j in be7_txt:
            open(be7_smali, "w", encoding="utf-8").write(be7_txt.replace(target_j, repl_j, 1))
            print("  Patched Be7.d() (WindowInsetsCompat) setAccessible(true) for ICS!")

    # Patch zY.smali: bindServiceAsUser (API 17+) -> standard Context.bindService(intent, conn, flags)
    zy_smali = os.path.join(SMALI_ROOT, "smali", "zY.smali")
    if os.path.exists(zy_smali):
        zy_txt = open(zy_smali, "r", encoding="utf-8").read()
        if '"bindServiceAsUser"' in zy_txt:
            zy_new = re.sub(
                r"(\.method public static a\(Landroid/content/Context;Landroid/content/Intent;Landroid/content/ServiceConnection;ILandroid/os/Handler;\)Z\s+)\.locals \d+[\s\S]*?\.end method",
                r"\1.locals 1\n    invoke-virtual {p0, p1, p2, p3}, Landroid/content/Context;->bindService(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z\n    move-result v0\n    return v0\n.end method",
                zy_txt,
                count=1,
            )
            if zy_new != zy_txt:
                open(zy_smali, "w", encoding="utf-8").write(zy_new)
                print("  Patched zY.a() bindServiceAsUser -> Context.bindService() for ICS!")

    # Patch He2.smali: Process.class.getDeclaredMethod("isIsolated") (API 16+) -> Boolean.FALSE
    he2_smali = os.path.join(SMALI_ROOT, "smali", "He2.smali")
    if os.path.exists(he2_smali):
        he2_txt = open(he2_smali, "r", encoding="utf-8").read()
        if '"isIsolated"' in he2_txt:
            he2_new = re.sub(
                r'const-string v4, "isIsolated"[\s\S]*?invoke-virtual \{v1, v7, v7\}, Ljava/lang/reflect/Method;->invoke\(Ljava/lang/Object;\[Ljava/lang/Object;\)Ljava/lang/Object;[\s\S]*?move-result-object v1',
                'sget-object v1, Ljava/lang/Boolean;->FALSE:Ljava/lang/Boolean;',
                he2_txt,
                count=1,
            )
            if he2_new != he2_txt:
                open(he2_smali, "w", encoding="utf-8").write(he2_new)
                print("  Patched He2.smali Process.isIsolated() -> Boolean.FALSE for ICS!")

    # Patch ELF phdrs in ALL .so libs (libmonochrome, libelements, libOpenKKES, libaaudio, libmediandk) for Android 4.0 ICS linker:
    #  1) PT_GNU_RELRO -> PT_NULL
    #  2) Merge pure-BSS PT_LOAD (p_filesz == 0, which ICS linker leaves PROT_NONE!) into preceding RW PT_LOAD
    #  3) Set PF_W on trailing RO PT_LOAD after RW PT_LOAD to prevent ICS linker wrprotect sandwich
    for so_name in ("libmonochrome.so", "libelements.so", "libOpenKKES.so", "libEG_.so", "libaaudio.so", "libmediandk.so"):
        mono_path = os.path.join(LIB_OUT, so_name)
        if not os.path.exists(mono_path):
            continue
        with open(mono_path, "r+b") as mf:
            hdr = mf.read(52)
            if hdr[:4] == b"\x7fELF" and hdr[4] == 1:
                e_phoff, = struct.unpack_from("<I", hdr, 28)
                e_phentsize, e_phnum = struct.unpack_from("<HH", hdr, 42)
                phdrs = []
                for i in range(e_phnum):
                    off = e_phoff + i * e_phentsize
                    mf.seek(off)
                    phdrs.append((off, list(struct.unpack("<8I", mf.read(32)))))
                seen_rw = False
                for i, (off, ph) in enumerate(phdrs):
                    if ph[0] == 0x6474e552:  # PT_GNU_RELRO
                        mf.seek(off)
                        mf.write(struct.pack("<I", 0))  # PT_NULL
                        print(f"  Patched PT_GNU_RELRO -> PT_NULL in {os.path.basename(mono_path)} (phdr[{i}])")
                    elif ph[0] == 1:  # PT_LOAD
                        if ph[4] == 0 and ph[5] > 0 and i > 0:
                            # Pure-BSS PT_LOAD (p_filesz == 0): merge into preceding RW PT_LOAD!
                            prev_off, prev_ph = phdrs[i - 1]
                            if prev_ph[0] == 1 and (prev_ph[6] & 2):  # PF_W
                                new_end = (ph[2] + ph[5] + 0xFFF) & ~0xFFF
                                new_memsz = new_end - prev_ph[2]
                                if new_memsz > prev_ph[5]:
                                    prev_ph[5] = new_memsz
                                    mf.seek(prev_off + 20)
                                    mf.write(struct.pack("<I", new_memsz))
                                mf.seek(off)
                                mf.write(struct.pack("<I", 0))  # PT_NULL
                                print(f"  Merged pure-BSS PT_LOAD phdr[{i}] into phdr[{i-1}] (new memsz={new_memsz:#x}) for ICS linker!")
                                continue
                        if ph[6] & 2:
                            seen_rw = True
                        elif seen_rw:
                            # RO PT_LOAD after RW PT_LOAD: ICS linker tracks a single [wrprotect_start, wrprotect_end]
                            # range and would mprotect(.data/.bss, PROT_READ|PROT_EXEC)! Mark PF_W to prevent sandwiching!
                            ph[6] |= 2
                            mf.seek(off + 24)
                            mf.write(struct.pack("<I", ph[6]))
                            print(f"  Set PF_W on trailing RO PT_LOAD phdr[{i}] (vaddr={ph[2]:#x}) to prevent ICS linker wrprotect sandwich!")
                # Android 6.0 Marshmallow Bionic linker off-by-one bug:
                # linker_phdr.cpp checks `p_offset + p_filesz >= file_size_` (should be `>`).
                # Append 16 trailing zero bytes if any PT_LOAD reaches exact EOF!
                mf.seek(0, os.SEEK_END)
                fsz = mf.tell()
                max_load_end = max((ph[1] + ph[4] for _, ph in phdrs if ph[0] == 1), default=0)
                if max_load_end >= fsz:
                    pad = (max_load_end - fsz) + 16
                    mf.write(b"\x00" * pad)
                    print(f"  Padded {os.path.basename(mono_path)} EOF by {pad} bytes ({fsz:#x} -> {fsz+pad:#x}) for Android 6.0 linker!")

    # Patch MediaCrypto JNI signatures in libmonochrome.so (zero offset shift)
    patch_libmonochrome_mediacrypto(os.path.join(LIB_OUT, "libmonochrome.so"))

    # Patch ToolbarPhone.dispatchDraw(): guard null MenuButton BitmapDrawable v0
    tp_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "toolbar", "top", "ToolbarPhone.smali")
    if os.path.exists(tp_smali):
        tp_txt = open(tp_smali, "r", encoding="utf-8").read()
        if ":cond_ics_skip_mbd" not in tp_txt:
            tp_new = re.sub(
                r"(    :goto_0\s+)(    invoke-virtual \{v0, v1\}, Landroid/graphics/drawable/Drawable;->setAlpha\(I\)V[\s\S]{0,80}?invoke-virtual \{v0, p1\}, Landroid/graphics/drawable/Drawable;->draw\(Landroid/graphics/Canvas;\)V)",
                r"\1    if-eqz v0, :cond_ics_skip_mbd\n\2\n    :cond_ics_skip_mbd",
                tp_txt,
                count=1,
            )
            if tp_new != tp_txt:
                open(tp_smali, "w", encoding="utf-8").write(tp_new)
                print("  Patched ToolbarPhone.dispatchDraw() null BitmapDrawable guard for ICS!")

    # Restore Xt4.1.smali (PersistentByteStore) from KK_SMALI so Elements Eko templates work properly
    # now that libelements.so loads cleanly on ICS, with only a safe null-ByteStore guard in d()!
    xt4_smali = os.path.join(SMALI_ROOT, "smali_classes6", "Xt4.1.smali")
    xt4_kk = os.path.join(KK_SMALI, "smali_classes6", "Xt4.1.smali")
    if os.path.exists(xt4_kk):
        shutil.copy2(xt4_kk, xt4_smali)
        transform_smali_file(xt4_smali)
        xt4_txt = open(xt4_smali, "r", encoding="utf-8").read()
        target_bs = "    check-cast v4, Lcom/google/android/libraries/elements/interfaces/ByteStore;"
        if ":cond_ics_has_bs" not in xt4_txt and target_bs in xt4_txt:
            repl_bs = (
                target_bs + "\n"
                "    if-nez v4, :cond_ics_has_bs\n"
                "    monitor-exit v0\n"
                "    const/4 v0, 0x0\n"
                "    return v0\n"
                "    :cond_ics_has_bs"
            )
            open(xt4_smali, "w", encoding="utf-8").write(xt4_txt.replace(target_bs, repl_bs, 1))
            print("  Restored Xt4.1.smali (PersistentByteStore) with null-ByteStore guard for ICS!")

    # Restore clean PackagePaths.smali from KK_SMALI (Crashpad requires a 2-element String[] [classpath, libpath]).
    pp_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "components", "crash", "browser", "PackagePaths.smali")
    pp_kk = os.path.join(KK_SMALI, "smali", "org", "chromium", "components", "crash", "browser", "PackagePaths.smali")
    if os.path.exists(pp_kk):
        shutil.copy2(pp_kk, pp_smali)
        transform_smali_file(pp_smali)

    # Patch DeviceFormFactor.smali: on Android 4.0-4.4 (SDK < 21), use Phone UI (ToolbarPhone) on tablets too.
    # Tablet UI's Compositor TabStripSceneLayer stretches 1.67x in 720p mode and ToolbarTablet's left-side
    # Back/Home buttons clip/double on API 14-19; ToolbarPhone works cleanly in BOTH 720p and native modes!
    dff_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "ui", "base", "DeviceFormFactor.smali")
    if os.path.exists(dff_smali):
        dff_txt = open(dff_smali, "r", encoding="utf-8").read()
        if ":cond_ics_dff_a" not in dff_txt:
            dff_new = dff_txt.replace(
                ".method public static a(Landroid/content/Context;)I\n    .locals 1",
                ".method public static a(Landroid/content/Context;)I\n    .locals 2\n\n"
                "    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n"
                "    const/16 v1, 0x15\n"
                "    if-ge v0, v1, :cond_ics_dff_a\n"
                "    const/4 v0, 0x1\n"
                "    return v0\n"
                "    :cond_ics_dff_a",
                1,
            ).replace(
                ".method public static c(Lorg/chromium/ui/base/WindowAndroid;)Z\n    .locals 2",
                ".method public static c(Lorg/chromium/ui/base/WindowAndroid;)Z\n    .locals 2\n\n"
                "    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n"
                "    const/16 v1, 0x15\n"
                "    if-ge v0, v1, :cond_ics_dff_c\n"
                "    const/4 v0, 0x0\n"
                "    return v0\n"
                "    :cond_ics_dff_c",
                1,
            )
            if dff_new != dff_txt:
                open(dff_smali, "w", encoding="utf-8").write(dff_new)
                print("  Patched DeviceFormFactor (Phone UI on SDK < 21 -> zero tablet tab-strip/home-button glitches)!")

    # Patch Gx.smali (AsyncInitializationActivity): clamp sw600dp -> 599dp on SDK < 21 so Android Resources
    # loads Phone UI (ToolbarPhone) instead of layout-sw600dp (ToolbarTablet) & values-sw600dp (MQ4.a=2)!
    gx_smali = os.path.join(SMALI_ROOT, "smali_classes5", "Gx.smali")
    if os.path.exists(gx_smali):
        gx_txt = open(gx_smali, "r", encoding="utf-8").read()
        if "forcePhoneUiOnPreLollipop" not in gx_txt:
            gx_new = gx_txt.replace(
                ".method public final onCreate(Landroid/os/Bundle;)V\n    .locals 5",
                ".method public final onCreate(Landroid/os/Bundle;)V\n    .locals 5\n\n"
                "    invoke-static {p0}, Lj$/media/IcsMediaConfig;->forcePhoneUiOnPreLollipop(Landroid/content/Context;)V",
                1,
            ).replace(
                ".method public final onConfigurationChanged(Landroid/content/res/Configuration;)V\n    .locals 2",
                ".method public final onConfigurationChanged(Landroid/content/res/Configuration;)V\n    .locals 2\n\n"
                "    invoke-static {p0}, Lj$/media/IcsMediaConfig;->forcePhoneUiOnPreLollipop(Landroid/content/Context;)V",
                1,
            )
            if gx_new != gx_txt:
                open(gx_smali, "w", encoding="utf-8").write(gx_new)
                print("  Patched Gx.smali (forcePhoneUiOnPreLollipop in onCreate & onConfigurationChanged)!")

    # Patch ap.3.smali (AppCompatDelegateImpl.attachBaseContext2): guard API 26 Configuration.colorMode
    # with Build.VERSION.SDK_INT >= 26 so SettingsActivity / other Activities never crash with
    # NoSuchFieldError: android.content.res.Configuration.colorMode after Configuration updates!
    ap3_smali = os.path.join(SMALI_ROOT, "smali", "ap.3.smali")
    if os.path.exists(ap3_smali):
        ap3_txt = open(ap3_smali, "r", encoding="utf-8").read()
        target_ap3 = "    :cond_19\n    iget v4, v3, Landroid/content/res/Configuration;->colorMode:I"
        repl_ap3 = (
            "    :cond_19\n"
            "    sget v4, Landroid/os/Build$VERSION;->SDK_INT:I\n\n"
            "    const/16 v7, 0x1a\n\n"
            "    if-lt v4, v7, :cond_1b\n\n"
            "    iget v4, v3, Landroid/content/res/Configuration;->colorMode:I"
        )
        if "if-lt v4, v7, :cond_1b" not in ap3_txt and target_ap3 in ap3_txt:
            open(ap3_smali, "w", encoding="utf-8").write(ap3_txt.replace(target_ap3, repl_ap3, 1))
            print("  Patched ap.3.smali (guarded Configuration.colorMode with SDK_INT >= 26)!")

    # Patch SearchActivity.smali: GradientDrawable.getColor() is API 24+ -> crashes with NoSuchMethodError
    # on Android 4.0-6.0 when opening SearchActivity (e.g. Hub search / Search widget).
    sa_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "searchwidget", "SearchActivity.smali")
    if os.path.exists(sa_smali):
        sa_txt = open(sa_smali, "r", encoding="utf-8").read()
        target_sa = "    invoke-virtual {v0}, Landroid/graphics/drawable/GradientDrawable;->getColor()Landroid/content/res/ColorStateList;"
        repl_sa = (
            "    const/4 v0, -0x1\n\n"
            "    invoke-static {v0}, Landroid/content/res/ColorStateList;->valueOf(I)Landroid/content/res/ColorStateList;"
        )
        if target_sa in sa_txt:
            open(sa_smali, "w", encoding="utf-8").write(sa_txt.replace(target_sa, repl_sa))
            print("  Patched SearchActivity.smali (replaced API 24 GradientDrawable.getColor)!")

    # Patch CompositorViewHolder.smali: prevent ContentView / NewTabPage (zo2/PQ1) from getting stuck at
    # View.INVISIBLE (0x4) OR 0,0-0,0 bounds after closing the last tab in Hub and opening a new tab.
    cvh_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "compositor", "CompositorViewHolder.smali")
    if os.path.exists(cvh_smali):
        cvh_txt = open(cvh_smali, "r", encoding="utf-8").read()
        cvh_new = cvh_txt
        target_cvh = "    const/4 v0, 0x4\n\n    .line 110\n    invoke-virtual {p1, v0}, Landroid/view/View;->setVisibility(I)V"
        repl_cvh = "    const/4 v0, 0x0\n\n    .line 110\n    invoke-virtual {p1, v0}, Landroid/view/View;->setVisibility(I)V"
        if target_cvh in cvh_new:
            cvh_new = cvh_new.replace(target_cvh, repl_cvh, 1)
        for target_add in (
            "    invoke-virtual {p0, p1, v0, p2}, Landroid/view/ViewGroup;->addView(Landroid/view/View;ILandroid/view/ViewGroup$LayoutParams;)V",
            "    invoke-virtual {p0, v0, v1}, Landroid/view/ViewGroup;->addView(Landroid/view/View;I)V",
            "    invoke-virtual {p0, p1}, Landroid/view/ViewGroup;->addView(Landroid/view/View;)V",
        ):
            repl_add = target_add + "\n\n    invoke-static {p0}, Lj$/media/IcsMediaConfig;->postRequestLayout(Landroid/view/View;)V"
            if target_add in cvh_new and repl_add not in cvh_new:
                cvh_new = cvh_new.replace(target_add, repl_add, 1)
        if cvh_new != cvh_txt:
            open(cvh_smali, "w", encoding="utf-8").write(cvh_new)
            print("  Patched CompositorViewHolder.smali (VISIBLE + postRequestLayout on Hub close)!")

    # Patch mR1.1.smali (FeedSurfaceMediator): respect IcsMediaConfig.isDiscoverEnabled()
    # when checking PrefService.getBoolean("ntp_snippets.list_visible")!
    mr1_smali = os.path.join(SMALI_ROOT, "smali_classes5", "mR1.1.smali")
    if os.path.exists(mr1_smali):
        mr1_txt = open(mr1_smali, "r", encoding="utf-8").read()
        target_mr1 = (
            '    const-string v1, "ntp_snippets.list_visible"\n\n'
            '    .line 8\n'
            '    .line 9\n'
            '    invoke-virtual {v0, v1}, Lorg/chromium/components/prefs/PrefService;->b(Ljava/lang/String;)Z\n\n'
            '    .line 10\n'
            '    .line 11\n'
            '    .line 12\n'
            '    move-result v0'
        )
        repl_mr1 = (
            target_mr1 + "\n\n"
            "    invoke-static {}, Lj$/media/IcsMediaConfig;->isDiscoverEnabled()Z\n\n"
            "    move-result v1\n\n"
            "    and-int/2addr v0, v1"
        )
        if "isDiscoverEnabled" not in mr1_txt and target_mr1 in mr1_txt:
            open(mr1_smali, "w", encoding="utf-8").write(mr1_txt.replace(target_mr1, repl_mr1, 1))
            print("  Patched mR1.1.smali (Discover visibility toggle -> IcsMediaConfig.isDiscoverEnabled)!")

    # Patch Er2.smali (HubLayout.show(boolean animate)): force animate=false so tapping the [1]
    # tab-switcher button opens Hub instantly without stalling on GPU thumbnail capture during video playback!
    er2_smali = os.path.join(SMALI_ROOT, "smali_classes5", "Er2.smali")
    if os.path.exists(er2_smali):
        er2_txt = open(er2_smali, "r", encoding="utf-8").read()
        target_er2 = ".method public final x(Z)V\n    .locals 12"
        repl_er2 = ".method public final x(Z)V\n    .locals 12\n\n    const/4 p1, 0x0"
        if repl_er2 not in er2_txt and target_er2 in er2_txt:
            open(er2_smali, "w", encoding="utf-8").write(er2_txt.replace(target_er2, repl_er2, 1))
            print("  Patched Er2.smali (HubLayout.show animate=false for instant tab switcher during video)!")

    # Patch AudioManagerAndroid.smali: force isAudioLowLatencySupported() -> true so Android 4.0-4.4
    # devices without FEATURE_AUDIO_LOW_LATENCY (e.g. SH-08E) use OpenSL ES (libOpenKKES.so) instead
    # of failing silently on API 21+ AudioTrackOutputStream!
    ama_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "media", "AudioManagerAndroid.smali")
    if os.path.exists(ama_smali):
        ama_txt = open(ama_smali, "r", encoding="utf-8").read()
        target_ama = ".method public final isAudioLowLatencySupported()Z\n    .locals 2"
        repl_ama = ".method public final isAudioLowLatencySupported()Z\n    .locals 2\n\n    const/4 v0, 0x1\n\n    return v0"
        if repl_ama not in ama_txt and target_ama in ama_txt:
            open(ama_smali, "w", encoding="utf-8").write(ama_txt.replace(target_ama, repl_ama, 1))
            print("  Patched AudioManagerAndroid.smali (isAudioLowLatencySupported -> true for OpenSL ES audio)!")

    # Patch z23.smali (LibraryLoader): notify IcsMediaConfig.onNativeLibraryLoaded() right after
    # System.loadLibrary("monochrome") so the Settings VP9/AV1 toggle patches libmonochrome.so in memory!
    z23_smali = os.path.join(SMALI_ROOT, "smali", "z23.smali")
    if os.path.exists(z23_smali):
        z23_txt = open(z23_smali, "r", encoding="utf-8").read()
        target_z23 = "    invoke-static {p1}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V"
        repl_z23 = target_z23 + "\n\n    invoke-static {}, Lj$/media/IcsMediaConfig;->onNativeLibraryLoaded()V"
        if "onNativeLibraryLoaded" not in z23_txt and target_z23 in z23_txt:
            open(z23_smali, "w", encoding="utf-8").write(z23_txt.replace(target_z23, repl_z23, 1))
            print("  Patched z23.smali (LibraryLoader -> IcsMediaConfig.onNativeLibraryLoaded for VP9/AV1 toggle)!")

    # Patch YD.smali (Mojo AutoCloseableRouter): skip expensive per-allocation debug Exception stacktrace
    # in <init> and close cleanly in finalize() without throwing IllegalStateException on FinalizerDaemon!
    yd_smali = os.path.join(SMALI_ROOT, "smali", "YD.smali")
    if os.path.exists(yd_smali):
        yd_txt = open(yd_smali, "r", encoding="utf-8").read()
        yd_new = yd_txt
        if '"AutocloseableRouter allocated at:"' in yd_new:
            yd_new = re.sub(
                r'    new-instance p1, Ljava/lang/Exception;\s+(?:\.line \d+\s+)*const-string p2, "AutocloseableRouter allocated at:"\s+(?:\.line \d+\s+)*invoke-direct \{p1, p2\}, Ljava/lang/Exception;-><init>\(Ljava/lang/String;\)V\s+(?:\.line \d+\s+)*iput-object p1, p0, LYD;->G:Ljava/lang/Exception;',
                '    const/4 p1, 0x0\n\n    iput-object p1, p0, LYD;->G:Ljava/lang/Exception;',
                yd_new,
                count=1,
            )
        if '"Warning: Router objects should be explicitly closed' in yd_new:
            yd_new = re.sub(
                r'    new-instance v0, Ljava/lang/IllegalStateException;\s+(?:\.line \d+\s+)*const-string v1, "Warning: Router objects should be explicitly closed[^"]*"\s+(?:\.line \d+\s+)*iget-object v2, p0, LYD;->G:Ljava/lang/Exception;\s+(?:\.line \d+\s+)*invoke-direct \{v0, v1, v2\}, Ljava/lang/IllegalStateException;-><init>\(Ljava/lang/String;Ljava/lang/Throwable;\)V\s+(?:\.line \d+\s+)*throw v0',
                '    invoke-super {p0}, Ljava/lang/Object;->finalize()V\n\n    return-void',
                yd_new,
                count=1,
            )
        if yd_new != yd_txt:
            open(yd_smali, "w", encoding="utf-8").write(yd_new)
            print("  Patched YD.smali (Mojo AutoCloseableRouter: zero stacktrace alloc & clean finalize)!")

    # Patch H4.smali (AccountManagerFacadeImpl): on re-signed APK where GMS GoogleAuthUtil rejects
    # signature, return Collections.EMPTY_LIST on first failure instead of 5x 1-second Binder retry spam!
    h4_smali = os.path.join(SMALI_ROOT, "smali_classes5", "H4.smali")
    if os.path.exists(h4_smali):
        h4_txt = open(h4_smali, "r", encoding="utf-8").read()
        if '"Unable to retrieve accounts using GoogleAuthUtil."' in h4_txt:
            h4_new = re.sub(
                r'    :catch_1\s+new-instance v0, Lorg/chromium/components/signin/AccountManagerDelegateException;\s+(?:\.line \d+\s+)*const-string v1, "Unable to retrieve accounts using GoogleAuthUtil\."\s+(?:\.line \d+\s+)*invoke-direct \{v0, v1\}, Lorg/chromium/components/signin/AccountManagerDelegateException;-><init>\(Ljava/lang/String;\)V\s+(?:\.line \d+\s+)*throw v0',
                '    :catch_1\n    sget-object v0, Ljava/util/Collections;->EMPTY_LIST:Ljava/util/List;\n\n    return-object v0',
                h4_txt,
                count=1,
            )
            if h4_new != h4_txt:
                open(h4_smali, "w", encoding="utf-8").write(h4_new)
                print("  Patched H4.smali (short-circuit failed GMS GoogleAuthUtil -> EMPTY_LIST, zero 5x retry spam)!")

    # =========================================================================
    # Android 7.0+ (API 24-25+), Download, Clipboard, Accessibility & API 16-26 fixes
    # =========================================================================
    # 1) zY.smali (BindService): strip Context.BIND_EXTERNAL_SERVICE (0x80000000) and disable
    #    bindIsolatedService (c() -> false) because SandboxedProcessService* use isolatedProcess="false".
    #    Fixes immediate SecurityException crash on Android 7.0+ (API 24+)!
    zy_smali = os.path.join(SMALI_ROOT, "smali", "zY.smali")
    if os.path.exists(zy_smali):
        zy_txt = open(zy_smali, "r", encoding="utf-8").read()
        zy_new = zy_txt
        if "0x7fffffff" not in zy_new:
            zy_new = zy_new.replace(
                "    invoke-virtual {p0, p1, p2, p3}, Landroid/content/Context;->bindService(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z",
                "    const v0, 0x7fffffff\n\n    and-int/2addr p3, v0\n\n    invoke-virtual {p0, p1, p2, p3}, Landroid/content/Context;->bindService(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z",
                1,
            )
            zy_new = zy_new.replace(
                "    invoke-virtual {v2, v3, v4, v1}, Landroid/content/Context;->bindService(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z",
                "    const v0, 0x7fffffff\n\n    and-int/2addr v1, v0\n\n    invoke-virtual {v2, v3, v4, v1}, Landroid/content/Context;->bindService(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z",
                1,
            )
        zy_new = re.sub(
            r'(\.method public static c\(\)Z\s+\.locals 2\s+)[\s\S]*?(\.end method)',
            r'\1    const/4 v0, 0x0\n\n    return v0\n\2',
            zy_new,
            count=1,
        )
        if zy_new != zy_txt:
            open(zy_smali, "w", encoding="utf-8").write(zy_new)
            print("  Patched zY.smali (strip BIND_EXTERNAL_SERVICE & bindIsolatedService -> fixes Android 7.0+ crash)!")

    # 1b) Guard ALL Window.addFlags / setFlags / clearFlags calls (even in --quick mode):
    #     Strips API 21+ FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS (0x80000000) on API < 21, which OEM Android 4.4
    #     ROMs (HTC/LG/CM11) repurpose as FLAG_PREVENT_POWER_KEY -> SecurityException: PREVENT_POWER_KEY!
    win_flag_files = 0
    for sub in SUBDIRS:
        sub_root = os.path.join(SMALI_ROOT, sub)
        if not os.path.isdir(sub_root):
            continue
        for dp, _, fns in os.walk(sub_root):
            if "j$" in dp.split(os.sep):
                continue
            for fn in fns:
                if not fn.endswith(".smali"):
                    continue
                fp = os.path.join(dp, fn)
                wt = open(fp, "r", encoding="utf-8").read()
                if "Landroid/view/Window;->" not in wt:
                    continue
                wn = wt
                wn = re.sub(
                    r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/view/Window;->addFlags\(I\)V",
                    r"invoke-static\1\2, Lj$/AndroidIcsCompat;->windowAddFlags(Landroid/view/Window;I)V",
                    wn,
                )
                wn = re.sub(
                    r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/view/Window;->setFlags\(II\)V",
                    r"invoke-static\1\2, Lj$/AndroidIcsCompat;->windowSetFlags(Landroid/view/Window;II)V",
                    wn,
                )
                wn = re.sub(
                    r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/view/Window;->clearFlags\(I\)V",
                    r"invoke-static\1\2, Lj$/AndroidIcsCompat;->windowClearFlags(Landroid/view/Window;I)V",
                    wn,
                )
                if wn != wt:
                    open(fp, "w", encoding="utf-8").write(wn)
                    win_flag_files += 1
    if win_flag_files:
        print(f"  Guarded Window.addFlags/setFlags/clearFlags in {win_flag_files} smali files (fixes OEM PREVENT_POWER_KEY crash)!")

    # 1c) Guard ALL 4-arg PendingIntent.getActivity/getBroadcast/getService calls (even in --quick mode):
    #     On Android 4.0-4.4 (API < 23), strips FLAG_IMMUTABLE and mixes Process.myUid() into requestCode
    #     so ActivityManagerService never returns a stale PendingIntentRecord from a prior install's UID
    #     (which causes SecurityException: Permission Denial ... not exported on home screen widget taps!).
    pi_files = 0
    for sub in SUBDIRS:
        sub_root = os.path.join(SMALI_ROOT, sub)
        if not os.path.isdir(sub_root):
            continue
        for dp, _, fns in os.walk(sub_root):
            if "j$" in dp.split(os.sep):
                continue
            for fn in fns:
                if not fn.endswith(".smali"):
                    continue
                fp = os.path.join(dp, fn)
                pt = open(fp, "r", encoding="utf-8").read()
                if "Landroid/app/PendingIntent;->" not in pt:
                    continue
                pn = pt
                pn = re.sub(
                    r"invoke-static(/range)?(\s+\{[^}]+\}),\s*Landroid/app/PendingIntent;->getActivity\(Landroid/content/Context;ILandroid/content/Intent;I\)Landroid/app/PendingIntent;",
                    r"invoke-static\1\2, Lj$/AndroidIcsCompat;->getActivity(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;",
                    pn,
                )
                pn = re.sub(
                    r"invoke-static(/range)?(\s+\{[^}]+\}),\s*Landroid/app/PendingIntent;->getBroadcast\(Landroid/content/Context;ILandroid/content/Intent;I\)Landroid/app/PendingIntent;",
                    r"invoke-static\1\2, Lj$/AndroidIcsCompat;->getBroadcast(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;",
                    pn,
                )
                pn = re.sub(
                    r"invoke-static(/range)?(\s+\{[^}]+\}),\s*Landroid/app/PendingIntent;->getService\(Landroid/content/Context;ILandroid/content/Intent;I\)Landroid/app/PendingIntent;",
                    r"invoke-static\1\2, Lj$/AndroidIcsCompat;->getService(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;",
                    pn,
                )
                if pn != pt:
                    open(fp, "w", encoding="utf-8").write(pn)
                    pi_files += 1
    if pi_files:
        print(f"  Guarded PendingIntent.getActivity/getBroadcast/getService in {pi_files} smali files (fixes stale-UID widget Permission Denial)!")

    # 2) AppCompatSpinner.smali: replace unguarded API 23 android.widget.ThemedSpinnerAdapter with
    #    AndroidIcsCompat.applySpinnerAdapterTheme() -> fixes DownloadLocationCustomView crash on Download!
    acs_smali = os.path.join(SMALI_ROOT, "smali", "androidx", "appcompat", "widget", "AppCompatSpinner.smali")
    if os.path.exists(acs_smali):
        acs_txt = open(acs_smali, "r", encoding="utf-8").read()
        if "Landroid/widget/ThemedSpinnerAdapter;" in acs_txt:
            acs_new = re.sub(
                r'    :cond_2\s+if-eqz v1, :cond_3[\s\S]*?invoke-interface \{p1, v1\}, Landroid/widget/ThemedSpinnerAdapter;->setDropDownViewTheme\(Landroid/content/res/Resources\$Theme;\)V[\s\S]*?(    :cond_3)',
                '    :cond_2\n    if-eqz v1, :cond_3\n\n    invoke-static {p1, v1}, Lj$/AndroidIcsCompat;->applySpinnerAdapterTheme(Landroid/widget/SpinnerAdapter;Landroid/content/res/Resources$Theme;)V\n\n\\1',
                acs_txt,
                count=1,
            )
            if acs_new != acs_txt:
                open(acs_smali, "w", encoding="utf-8").write(acs_new)
                print("  Patched AppCompatSpinner.smali (replaced API 23 ThemedSpinnerAdapter -> fixes Download crash)!")

    # 3) ez4.2.smali (kotlin PlatformThreadLocalRandom): avoid API 21 java.util.concurrent.ThreadLocalRandom
    ez4_smali = os.path.join(SMALI_ROOT, "smali", "ez4.2.smali")
    if os.path.exists(ez4_smali):
        ez4_txt = open(ez4_smali, "r", encoding="utf-8").read()
        if "ThreadLocalRandom" in ez4_txt:
            ez4_new = ez4_txt.replace(
                "invoke-static {}, Ljava/util/concurrent/ThreadLocalRandom;->current()Ljava/util/concurrent/ThreadLocalRandom;",
                "invoke-static {}, Lj$/AndroidIcsCompat;->currentRandom()Ljava/util/Random;",
            )
            if ez4_new != ez4_txt:
                open(ez4_smali, "w", encoding="utf-8").write(ez4_new)
                print("  Patched ez4.2.smali (ThreadLocalRandom -> AndroidIcsCompat.currentRandom)!")

    # 4) I94.smali (PageViewObserver): guard API 21 UsageStatsManager with SDK_INT >= 21
    i94_smali = os.path.join(SMALI_ROOT, "smali_classes5", "I94.smali")
    if os.path.exists(i94_smali):
        i94_txt = open(i94_smali, "r", encoding="utf-8").read()
        if ":cond_ics_api21" not in i94_txt and "UsageStatsManager" in i94_txt:
            i94_new = i94_txt.replace(
                ".method public final onResult(Ljava/lang/Object;)V\n    .locals 7",
                ".method public final onResult(Ljava/lang/Object;)V\n    .locals 7\n\n"
                "    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n\n"
                "    const/16 v1, 0x15\n\n"
                "    if-ge v0, v1, :cond_ics_api21\n\n"
                "    return-void\n\n"
                "    :cond_ics_api21",
                1,
            )
            if i94_new != i94_txt:
                open(i94_smali, "w", encoding="utf-8").write(i94_new)
                print("  Patched I94.smali (guarded API 21 UsageStatsManager)!")

    # 5) Constructor rewrites for API 16/19/24 constructors (JSONArray(Object), ExifInterface(FD), RemoteViews(RV,RV))
    bn2_smali = os.path.join(SMALI_ROOT, "smali_classes6", "Bn2.1.smali")
    if os.path.exists(bn2_smali):
        t = open(bn2_smali, "r", encoding="utf-8").read()
        nt = re.sub(
            r'    new-instance (p\d+|v\d+), Lorg/json/JSONArray;\s+(?:\.line \d+\s+)*invoke-direct \{\1, (p\d+|v\d+)\}, Lorg/json/JSONArray;-><init>\(Ljava/lang/Object;\)V',
            r'    invoke-static {\2}, Lj$/AndroidIcsCompat;->newJSONArray(Ljava/lang/Object;)Lorg/json/JSONArray;\n\n    move-result-object \1',
            t,
        )
        if nt != t:
            open(bn2_smali, "w", encoding="utf-8").write(nt)
            print("  Patched Bn2.1.smali (API 19 JSONArray(Object))!")

    e00_smali = os.path.join(SMALI_ROOT, "smali_classes5", "e00.smali")
    if os.path.exists(e00_smali):
        t = open(e00_smali, "r", encoding="utf-8").read()
        nt = re.sub(
            r'    new-instance (p\d+|v\d+), Landroid/media/ExifInterface;\s+(?:\.line \d+\s+)*invoke-direct \{\1, (p\d+|v\d+)\}, Landroid/media/ExifInterface;-><init>\(Ljava/io/FileDescriptor;\)V',
            r'    invoke-static {\2}, Lj$/AndroidIcsCompat;->newExifInterface(Ljava/io/FileDescriptor;)Landroid/media/ExifInterface;\n\n    move-result-object \1',
            t,
        )
        if nt != t:
            open(e00_smali, "w", encoding="utf-8").write(nt)
            print("  Patched e00.smali (API 24 ExifInterface(FileDescriptor))!")

    dq4_smali = os.path.join(SMALI_ROOT, "smali_classes5", "dQ4.smali")
    if os.path.exists(dq4_smali):
        t = open(dq4_smali, "r", encoding="utf-8").read()
        nt = re.sub(
            r'    new-instance (p\d+|v\d+), Landroid/widget/RemoteViews;\s+(?:\.line \d+\s+)*invoke-direct \{\1, (p\d+|v\d+), (p\d+|v\d+)\}, Landroid/widget/RemoteViews;-><init>\(Landroid/widget/RemoteViews;Landroid/widget/RemoteViews;\)V',
            r'    invoke-static {\2, \3}, Lj$/AndroidIcsCompat;->newRemoteViews(Landroid/widget/RemoteViews;Landroid/widget/RemoteViews;)Landroid/widget/RemoteViews;\n\n    move-result-object \1',
            t,
        )
        if nt != t:
            open(dq4_smali, "w", encoding="utf-8").write(nt)
            print("  Patched dQ4.smali (API 16 RemoteViews(RemoteViews, RemoteViews))!")

    # 6) Targeted method rewrites for all remaining unguarded API 18-26 methods & broken j$ signatures
    API26_METHOD_FIXES = {
        ("Landroid/widget/PopupWindow;", "getMaxAvailableHeight(Landroid/view/View;IZ)I"):
            "getMaxAvailableHeight(Landroid/widget/PopupWindow;Landroid/view/View;IZ)I",
        ("Landroid/app/PendingIntent;", "getForegroundService(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;"):
            "getForegroundService(Landroid/content/Context;ILandroid/content/Intent;I)Landroid/app/PendingIntent;",
        ("Landroid/content/ClipDescription;", "getTimestamp()J"):
            "getClipTimestamp(Landroid/content/ClipDescription;)J",
        ("Landroid/content/ClipDescription;", "setExtras(Lj$/os/PersistableBundle;)V"):
            "setClipExtras(Landroid/content/ClipDescription;Lj$/os/PersistableBundle;)V",
        ("Landroid/content/ClipData;", "addItem(Landroid/content/ContentResolver;Landroid/content/ClipData$Item;)V"):
            "addClipItem(Landroid/content/ClipData;Landroid/content/ContentResolver;Landroid/content/ClipData$Item;)V",
        ("Landroid/view/ViewParent;", "onDescendantInvalidated(Landroid/view/View;Landroid/view/View;)V"):
            "onDescendantInvalidated(Landroid/view/ViewParent;Landroid/view/View;Landroid/view/View;)V",
        ("Landroid/graphics/drawable/GradientDrawable;", "getColors()[I"):
            "getColors(Landroid/graphics/drawable/GradientDrawable;)[I",
        ("Landroid/content/Intent;", "removeFlags(I)V"):
            "removeFlags(Landroid/content/Intent;I)V",
        ("Landroid/graphics/Path;", "approximate(F)[F"):
            "approximatePath(Landroid/graphics/Path;F)[F",
        ("Landroid/media/MediaPlayer;", "seekTo(JI)V"):
            "seekTo(Landroid/media/MediaPlayer;JI)V",
        ("Landroid/widget/TextView;", "getTextDirectionHeuristic()Lj$/text/TextDirectionHeuristic;"):
            "getTextDirectionHeuristic(Landroid/widget/TextView;)Lj$/text/TextDirectionHeuristic;",
        ("Landroid/text/BoringLayout;", "isBoring(Ljava/lang/CharSequence;Landroid/text/TextPaint;Lj$/text/TextDirectionHeuristic;ZLandroid/text/BoringLayout$Metrics;)Landroid/text/BoringLayout$Metrics;"):
            "isBoring(Ljava/lang/CharSequence;Landroid/text/TextPaint;Lj$/text/TextDirectionHeuristic;ZLandroid/text/BoringLayout$Metrics;)Landroid/text/BoringLayout$Metrics;",
        ("Landroid/bluetooth/BluetoothDevice;", "connectGatt(Landroid/content/Context;ZLj$/bluetooth/BluetoothGattCallback;I)Lj$/bluetooth/BluetoothGatt;"):
            "connectGatt(Landroid/bluetooth/BluetoothDevice;Landroid/content/Context;ZLj$/bluetooth/BluetoothGattCallback;I)Lj$/bluetooth/BluetoothGatt;",
        ("Landroid/animation/AnimatorSet;", "getTotalDuration()J"):
            "getTotalDuration(Landroid/animation/Animator;)J",
        ("Landroid/animation/AnimatorSet;", "getCurrentPlayTime()J"):
            "getCurrentPlayTime(Landroid/animation/AnimatorSet;)J",
        ("Landroid/animation/AnimatorSet;", "setCurrentPlayTime(J)V"):
            "setCurrentPlayTime(Landroid/animation/AnimatorSet;J)V",
        ("Landroid/animation/AnimatorSet;", "reverse()V"):
            "reverseAnimatorSet(Landroid/animation/AnimatorSet;)V",
        ("Landroid/animation/Animator$AnimatorListener;", "onAnimationStart(Landroid/animation/Animator;Z)V"):
            "onAnimationStart2(Landroid/animation/Animator$AnimatorListener;Landroid/animation/Animator;Z)V",
        ("Landroid/animation/Animator$AnimatorListener;", "onAnimationEnd(Landroid/animation/Animator;Z)V"):
            "onAnimationEnd2(Landroid/animation/Animator$AnimatorListener;Landroid/animation/Animator;Z)V",
        ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setAvailableExtraData(Ljava/util/List;)V"):
            "setAvailableExtraData(Landroid/view/accessibility/AccessibilityNodeInfo;Ljava/util/List;)V",
        ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setDrawingOrder(I)V"):
            "setDrawingOrder(Landroid/view/accessibility/AccessibilityNodeInfo;I)V",
        ("Landroid/view/accessibility/AccessibilityNodeInfo;", "setImportantForAccessibility(Z)V"):
            "setImportantForAccessibility(Landroid/view/accessibility/AccessibilityNodeInfo;Z)V",
        ("Landroid/view/accessibility/AccessibilityNodeInfo;", "isImportantForAccessibility()Z"):
            "isImportantForAccessibility(Landroid/view/accessibility/AccessibilityNodeInfo;)Z",
        ("Landroid/view/accessibility/AccessibilityNodeInfo;", "getHintText()Ljava/lang/CharSequence;"):
            "getHintText(Landroid/view/accessibility/AccessibilityNodeInfo;)Ljava/lang/CharSequence;",
        ("Landroid/view/accessibility/AccessibilityNodeInfo;", "isShowingHintText()Z"):
            "isShowingHintText(Landroid/view/accessibility/AccessibilityNodeInfo;)Z",
        ("Landroid/app/Activity;", "enterPictureInPictureMode(Landroid/app/PictureInPictureParams;)Z"):
            "enterPictureInPictureMode(Landroid/app/Activity;Ljava/lang/Object;)Z",
        ("Landroid/app/Activity;", "setPictureInPictureParams(Landroid/app/PictureInPictureParams;)V"):
            "setPictureInPictureParams(Landroid/app/Activity;Ljava/lang/Object;)V",
        ("Landroid/location/Location;", "hasBearingAccuracy()Z"):
            "hasBearingAccuracy(Landroid/location/Location;)Z",
        ("Landroid/location/Location;", "getBearingAccuracyDegrees()F"):
            "getBearingAccuracyDegrees(Landroid/location/Location;)F",
        ("Landroid/location/Location;", "hasSpeedAccuracy()Z"):
            "hasSpeedAccuracy(Landroid/location/Location;)Z",
        ("Landroid/location/Location;", "getSpeedAccuracyMetersPerSecond()F"):
            "getSpeedAccuracyMetersPerSecond(Landroid/location/Location;)F",
        ("Landroid/location/Location;", "hasVerticalAccuracy()Z"):
            "hasVerticalAccuracy(Landroid/location/Location;)Z",
        ("Landroid/location/Location;", "getVerticalAccuracyMeters()F"):
            "getVerticalAccuracyMeters(Landroid/location/Location;)F",
        ("Landroid/view/inputmethod/InputConnectionWrapper;", "closeConnection()V"):
            "closeConnection(Landroid/view/inputmethod/InputConnectionWrapper;)V",
        ("Landroid/view/inputmethod/InputConnectionWrapper;", "commitContent(Landroid/view/inputmethod/InputContentInfo;ILandroid/os/Bundle;)Z"):
            "commitContent(Landroid/view/inputmethod/InputConnectionWrapper;Ljava/lang/Object;ILandroid/os/Bundle;)Z",
        ("Landroid/view/Window$Callback;", "onPointerCaptureChanged(Z)V"):
            "onPointerCaptureChanged(Landroid/view/Window$Callback;Z)V",
        ("Landroid/view/Window$Callback;", "onProvideKeyboardShortcuts(Ljava/util/List;Landroid/view/Menu;I)V"):
            "onProvideKeyboardShortcuts(Landroid/view/Window$Callback;Ljava/util/List;Landroid/view/Menu;I)V",
    }
    API26_TARGET_FILES = [
        r"smali\q63.1.smali",
        r"smali\iy0.smali",
        r"smali\hy0.smali",
        r"smali\Aj.smali",
        r"smali\sq.2.smali",
        r"smali\Vc1.smali",
        r"smali\yG2.1.smali",
        r"smali\wp.3.smali",
        r"smali\org\chromium\device\bluetooth\ChromeBluetoothDevice.smali",
        r"smali\org\chromium\content\browser\accessibility\AccessibilityNodeInfoBuilder.smali",
        r"smali\org\chromium\content\browser\accessibility\WebContentsAccessibilityImpl.smali",
        r"smali\androidx\core\view\accessibility\AccessibilityNodeInfoCompat.smali",
        r"smali\com\google\android\gms\location\LocationResult.smali",
        r"smali_classes5\org\chromium\components\browser_ui\widget\SurfaceColorDrawable.smali",
        r"smali_classes5\org\chromium\chrome\browser\settings\SettingsActivity.smali",
        r"smali_classes5\org\chromium\chrome\browser\dragdrop\DragAndDropLauncherActivity.smali",
        r"smali_classes5\org\chromium\chrome\browser\media\PictureInPictureActivity.smali",
        r"smali_classes5\org\chromium\components\browser_ui\photo_picker\PickerVideoPlayer.smali",
        r"smali_classes5\zx4.smali",
        r"smali_classes5\fm0.2.smali",
        r"smali_classes5\f11.1.smali",
        r"smali_classes5\vu1.3.smali",
        r"smali_classes5\nH.1.smali",
        r"smali_classes6\Mf3.smali",
        r"smali_classes6\Cf3.smali",
        r"smali_classes6\P50.smali",
        r"smali_classes6\pt3.2.smali",
        r"smali_classes6\Kh2.smali",
        r"smali_classes6\PT3.smali",
        r"smali_classes6\b54.smali",
        r"smali_classes6\te.2.smali",
    ]
    api26_patched_files = 0
    api26_patched_calls = 0
    def _api26_repl(m):
        nonlocal api26_patched_calls
        op, regs, cls, msig = m.group(1), m.group(2), m.group(3), m.group(4)
        target = API26_METHOD_FIXES.get((cls, msig))
        if not target:
            return m.group(0)
        api26_patched_calls += 1
        new_op = "invoke-static/range" if "/range" in op else "invoke-static"
        return f"{new_op} {regs}, Lj$/AndroidIcsCompat;->{target}"

    for rel in API26_TARGET_FILES:
        fp = os.path.join(SMALI_ROOT, rel)
        if not os.path.exists(fp):
            continue
        t = open(fp, "r", encoding="utf-8").read()
        nt = INVOKE_ANY_RE.sub(_api26_repl, t)
        if nt != t:
            open(fp, "w", encoding="utf-8").write(nt)
            api26_patched_files += 1
    if api26_patched_files:
        print(f"  Patched {api26_patched_calls} unguarded API 18-26 calls across {api26_patched_files} smali files!")

    # 7) Safe AnimatedVectorDrawable / VectorDrawable wrapping (fixes ClassCastException: BitmapDrawable cannot be cast
    #    to j$.graphics.drawable.AnimatedVectorDrawable / VectorDrawable during Downloads, IPH dialogs, & VectorDrawable cloning!)
    avd_cast_re = re.compile(r'    check-cast ([vp]\d+), Lj\$/graphics/drawable/AnimatedVectorDrawable;')
    vd_cast_re  = re.compile(r'    check-cast ([vp]\d+), Lj\$/graphics/drawable/VectorDrawable;')
    for rel in (
        r"smali\ol.smali",
        r"smali_classes5\org\chromium\components\browser_ui\widget\IphDialogView.smali",
        r"smali_classes5\com\google\android\material\checkbox\b.smali",
    ):
        fp = os.path.join(SMALI_ROOT, rel)
        if os.path.exists(fp):
            t = open(fp, "r", encoding="utf-8").read()
            nt = avd_cast_re.sub(
                r'    invoke-static {\1}, Lj$/AndroidMCompat;->asAnimatedVectorDrawable(Landroid/graphics/drawable/Drawable;)Lj$/graphics/drawable/AnimatedVectorDrawable;\n\n    move-result-object \1',
                t,
            )
            if nt != t:
                open(fp, "w", encoding="utf-8").write(nt)
                print(f"  Patched {rel} (safe asAnimatedVectorDrawable -> fixes Download & IPH ClassCastException)!")
    kx6_fp = os.path.join(SMALI_ROOT, r"smali\KX6.smali")
    if os.path.exists(kx6_fp):
        t = open(kx6_fp, "r", encoding="utf-8").read()
        nt = vd_cast_re.sub(
            r'    invoke-static {\1}, Lj$/AndroidMCompat;->asVectorDrawable(Landroid/graphics/drawable/Drawable;)Lj$/graphics/drawable/VectorDrawable;\n\n    move-result-object \1',
            t,
        )
        if nt != t:
            open(kx6_fp, "w", encoding="utf-8").write(nt)
            print("  Patched smali\\KX6.smali (safe asVectorDrawable -> fixes VectorDrawableCompat clone ClassCastException)!")

    # Patch vR6.smali (UpdateMenuItemHelper.b()): suppress BOTH giant '!' badge on ⋮ AND
    # "Chrome can't update / Android version is unsupported" banner row at top of 3-dot Menu!
    vr6_smali = os.path.join(SMALI_ROOT, "smali_classes5", "vR6.smali")
    if os.path.exists(vr6_smali):
        vr6_txt = open(vr6_smali, "r", encoding="utf-8").read()
        target_vr6 = "    iput-object v2, p0, LvR6;->e:LPw3;\n\n    .line 21\n    .line 22\n    iget-object v2, p0, LvR6;->d:LDR6;"
        repl_vr6 = "    iput-object v2, p0, LvR6;->e:LPw3;\n\n    return-void\n\n    .line 21\n    .line 22\n    iget-object v2, p0, LvR6;->d:LDR6;"
        if "iput-object v2, p0, LvR6;->e:LPw3;\n\n    return-void" not in vr6_txt and target_vr6 in vr6_txt:
            open(vr6_smali, "w", encoding="utf-8").write(vr6_txt.replace(target_vr6, repl_vr6, 1))
            print("  Patched vR6.b() to suppress '!' badge AND 'Chrome can't update' menu banner!")

    # Patch Ms.smali (3-dot AppMenu) & vd.1.smali (AnchoredPopupWindow / IPH tooltips):
    #  Use j$.widget.IcsOverlayPopupWindow (renders inside Activity's HW-accelerated DecorView!) so 16dp rounded
    #  corners + soft Material 3 drop shadow + IPH speech bubbles render with ZERO black corners on Android 4.0!
    ms_menu_smali = os.path.join(SMALI_ROOT, "smali_classes5", "Ms.smali")
    if os.path.exists(ms_menu_smali):
        mst = open(ms_menu_smali, "r", encoding="utf-8").read()
        msn = mst
        if "Lj$/widget/IcsOverlayPopupWindow;" not in msn:
            msn = msn.replace(
                "    new-instance v10, Landroid/widget/PopupWindow;\n\n    .line 146\n    .line 147\n    invoke-direct {v10, v1}, Landroid/widget/PopupWindow;-><init>(Landroid/content/Context;)V",
                "    new-instance v10, Lj$/widget/IcsOverlayPopupWindow;\n\n    .line 146\n    .line 147\n    invoke-direct {v10, v1}, Lj$/widget/IcsOverlayPopupWindow;-><init>(Landroid/content/Context;)V",
                1,
            )
            if "Lj$/widget/IcsOverlayPopupWindow;" not in msn:
                msn = re.sub(
                    r"new-instance (v\d+), Landroid/widget/PopupWindow;\s+(?:\.line \d+\s+)*invoke-direct \{\1, (v\d+)\}, Landroid/widget/PopupWindow;-><init>\(Landroid/content/Context;\)V",
                    r"new-instance \1, Lj$/widget/IcsOverlayPopupWindow;\n    invoke-direct {\1, \2}, Lj$/widget/IcsOverlayPopupWindow;-><init>(Landroid/content/Context;)V",
                    msn,
                    count=1,
                )
        if "const/4 v12, 0x0\n    invoke-virtual {v11, v12}, Landroid/widget/PopupWindow;->setAnimationStyle(I)V" not in msn:
            msn = msn.replace(
                "    invoke-virtual {v11, v12}, Landroid/widget/PopupWindow;->setAnimationStyle(I)V",
                "    const/4 v12, 0x0\n    invoke-virtual {v11, v12}, Landroid/widget/PopupWindow;->setAnimationStyle(I)V",
                1,
            )
        if "styleAppMenuContainer" not in msn:
            msn2 = re.sub(
                r"(    check-cast v3, Landroid/view/ViewGroup;[\s\S]*?)(\n    :cond_a\s+new-instance v5, Landroid/graphics/Rect;)",
                r"    check-cast v3, Landroid/view/ViewGroup;\n\n    invoke-static {v3}, Lj$/AndroidIcsCompat;->styleAppMenuContainer(Landroid/view/View;)V\2",
                msn,
                count=1,
            )
            if msn2 != msn:
                msn = msn2
        if msn != mst:
            open(ms_menu_smali, "w", encoding="utf-8").write(msn)
            print("  Patched Ms.smali (3-dot Menu): IcsOverlayPopupWindow + 16dp rounded Material 3 shadow card!")

    vd_smali = os.path.join(SMALI_ROOT, "smali", "vd.1.smali")
    if os.path.exists(vd_smali):
        vdt = open(vd_smali, "r", encoding="utf-8").read()
        if "Lj$/widget/IcsOverlayPopupWindow;" not in vdt:
            vdn = re.sub(
                r"new-instance ([vp]\d+), Landroid/widget/PopupWindow;\s+(?:\.line \d+\s+)*invoke-direct \{\1, ([vp]\d+)\}, Landroid/widget/PopupWindow;-><init>\(Landroid/content/Context;\)V",
                r"new-instance \1, Lj$/widget/IcsOverlayPopupWindow;\n    invoke-direct {\1, \2}, Lj$/widget/IcsOverlayPopupWindow;-><init>(Landroid/content/Context;)V",
                vdt,
                count=1,
            )
            if vdn != vdt:
                open(vd_smali, "w", encoding="utf-8").write(vdn)
                print("  Patched vd.1.smali (AnchoredPopupWindow / IPH tooltips) -> IcsOverlayPopupWindow!")

    # Auto-fix ALL Dalvik VerifyError R8 grandparent <init> bypasses across smali (e.g. ui6, Fc6, td6, mK3, V01, RB6)!
    # Dalvik (API 14-19) strictly rejects `invoke-direct <init>` on `this` targeting a grandparent class!
    cls_re_v = re.compile(r"^\.class\s+.*?(L[^;\s]+;)", re.M)
    sup_re_v = re.compile(r"^\.super\s+(L[^;\s]+;)", re.M)
    inv_re_v = re.compile(r"(invoke-direct(?:/range)?\s+\{([^}]+)\},\s*)(L[^;]+;)(-><init>(\([^)]*\)V))")
    mv_re_v = re.compile(r"move-object(?:/from16|/16)?\s+([vp]\d+),\s*([vp]\d+)")
    class_to_file = {}
    gp_violations = []  # (child_fp, child_cls, super_cls, gp_cls, desc)
    for sub in ([] if QUICK else SUBDIRS):
        for dp, _, fns in os.walk(os.path.join(SMALI_ROOT, sub)):
            for fn in fns:
                if not fn.endswith(".smali"): continue
                fp = os.path.join(dp, fn)
                t = open(fp, "r", encoding="utf-8", errors="ignore").read()
                mc = cls_re_v.search(t)
                if mc:
                    class_to_file[mc.group(1)] = fp
                if "constructor <init>" not in t: continue
                ms = sup_re_v.search(t)
                if not mc or not ms: continue
                c_cls, s_cls = mc.group(1), ms.group(1)
                for mblock in t.split(".method ")[1:]:
                    ls_list = mblock.splitlines()
                    if "constructor <init>" not in ls_list[0]: continue
                    this_regs = {"p0"}
                    for ln in ls_list[1:]:
                        ls = ln.strip()
                        if ls == ".end method": break
                        if ls.startswith("new-instance "):
                            this_regs.discard(ls.split()[1].rstrip(","))
                        elif ls.startswith("move-object"):
                            mm = mv_re_v.match(ls)
                            if mm:
                                if mm.group(2) in this_regs: this_regs.add(mm.group(1))
                                else: this_regs.discard(mm.group(1))
                        elif "invoke-direct" in ls and "-><init>" in ls:
                            mi = inv_re_v.search(ls)
                            if mi:
                                r0 = mi.group(2).split(",")[0].split("..")[0].strip()
                                if r0 in this_regs:
                                    tgt_cls, desc = mi.group(3), mi.group(5)
                                    if tgt_cls != c_cls and tgt_cls != s_cls:
                                        gp_violations.append((fp, c_cls, s_cls, tgt_cls, desc))
                                    this_regs.clear()
    if gp_violations:
        def _count_param_regs(desc):
            # Count Dalvik parameter register slots (J and D take 2, others 1) inside (...)
            inner = desc[1:desc.index(")")]
            slots = 0
            i = 0
            while i < len(inner):
                ch = inner[i]
                if ch in ("J", "D"): slots += 2; i += 1
                elif ch == "L": slots += 1; i = inner.index(";", i) + 1
                elif ch == "[":
                    while i < len(inner) and inner[i] == "[": i += 1
                    if inner[i] == "L": i = inner.index(";", i) + 1
                    else: i += 1
                    slots += 1
                else: slots += 1; i += 1
            return slots
        for child_fp, c_cls, s_cls, gp_cls, desc in gp_violations:
            sup_fp = class_to_file.get(s_cls)
            if not sup_fp: continue
            st = open(sup_fp, "r", encoding="utf-8").read()
            sig_hdr = f".method public constructor <init>{desc}"
            if sig_hdr not in st:
                pslots = _count_param_regs(desc)
                if gp_cls == "Landroid/view/View$BaseSavedState;" and desc == "(Landroid/os/Parcel;Ljava/lang/ClassLoader;)V":
                    # BaseSavedState(Parcel, ClassLoader) is API 24+; forward to API 1 BaseSavedState(Parcel)
                    fwd_inv = "    invoke-direct {p0, p1}, Landroid/view/View$BaseSavedState;-><init>(Landroid/os/Parcel;)V"
                elif pslots == 0:
                    fwd_inv = f"    invoke-direct {{p0}}, {gp_cls}-><init>{desc}"
                else:
                    fwd_inv = f"    invoke-direct/range {{p0 .. p{pslots}}}, {gp_cls}-><init>{desc}"
                bridge = f"\n{sig_hdr}\n    .locals 0\n\n{fwd_inv}\n    return-void\n.end method\n"
                open(sup_fp, "w", encoding="utf-8").write(st + bridge)
            ct = open(child_fp, "r", encoding="utf-8").read()
            old_ref = f"{gp_cls}-><init>{desc}"
            new_ref = f"{s_cls}-><init>{desc}"
            if old_ref in ct:
                open(child_fp, "w", encoding="utf-8").write(ct.replace(old_ref, new_ref))
        print(f"  Fixed {len(gp_violations)} Dalvik VerifyError R8 grandparent <init> bypasses automatically!")

    # Patch qW.smali (Omnibox autocomplete): fix typo Lj$/Java8Compat; -> Lj$/J8Compat;
    qw_smali = os.path.join(SMALI_ROOT, "smali_classes5", "qW.smali")
    if os.path.exists(qw_smali):
        qwt = open(qw_smali, "r", encoding="utf-8").read()
        if "Lj$/Java8Compat;" in qwt:
            open(qw_smali, "w", encoding="utf-8").write(qwt.replace("Lj$/Java8Compat;", "Lj$/J8Compat;"))
            print("  Fixed Lj$/Java8Compat; -> Lj$/J8Compat; in qW.smali (Omnibox autocomplete)!")

    # Patch RG.smali (AutocompleteEditText): implement getHighlightColor()I (API 16+ TextView method required by interface!)
    rg_smali = os.path.join(SMALI_ROOT, "smali_classes5", "RG.smali")
    if os.path.exists(rg_smali):
        rgt = open(rg_smali, "r", encoding="utf-8").read()
        if ".method public getHighlightColor()I" not in rgt:
            rgt += (
                "\n.method public getHighlightColor()I\n"
                "    .locals 1\n\n"
                "    invoke-static {p0}, Lj$/AndroidIcsCompat;->getHighlightColor(Landroid/widget/TextView;)I\n"
                "    move-result v0\n\n"
                "    return v0\n"
                ".end method\n"
            )
            open(rg_smali, "w", encoding="utf-8").write(rgt)
            print("  Added getHighlightColor()I to RG.smali (fixes Omnibox tap AbstractMethodError on API 15)!")

    # Patch the 9 subclass invoke-super calls to API 16+ View/TextView/CheckBox/Button methods (prevents NoSuchMethodError!)
    super_fixes = [
        (r"smali\org\chromium\ui\widget\TextViewWithLeading.smali", [
            (r"invoke-super (\{[^}]+\}), Lorg/chromium/ui/widget/TextViewWithLeading;->performAccessibilityAction\(ILandroid/os/Bundle;\)Z",
             r"invoke-static \1, Lj$/AndroidIcsCompat;->performAccessibilityAction(Landroid/view/View;ILandroid/os/Bundle;)Z"),
        ]),
        (r"smali_classes5\org\chromium\ui\widget\TextViewWithLeading.smali", [
            (r"invoke-super (\{[^}]+\}), Lorg/chromium/ui/widget/TextViewWithLeading;->performAccessibilityAction\(ILandroid/os/Bundle;\)Z",
             r"invoke-static \1, Lj$/AndroidIcsCompat;->performAccessibilityAction(Landroid/view/View;ILandroid/os/Bundle;)Z"),
        ]),
        (r"smali_classes6\U73.smali", [
            (r"invoke-super \{[^}]+\}, Lcom/facebook/litho/ComponentHost;->setHasTransientState\(Z\)V", "nop"),
        ]),
    ]
    # Also scan for any file containing invoke-super to Lep/Lgp/LW/TextViewWithLeading API 16+ methods!
    super_patterns = [
        (r"invoke-super (\{[^}]+\}), Lorg/chromium/ui/widget/TextViewWithLeading;->performAccessibilityAction\(ILandroid/os/Bundle;\)Z",
         r"invoke-static \1, Lj$/AndroidIcsCompat;->performAccessibilityAction(Landroid/view/View;ILandroid/os/Bundle;)Z"),
        (r"invoke-super \{[^}]+\}, Lep;->setTextAlignment\(I\)V", "nop"),
        (r"invoke-super \{[^}]+\}, Lgp;->onRtlPropertiesChanged\(I\)V", "nop"),
        (r"invoke-super \{[^}]+\}, Lgp;->setLayoutDirection\(I\)V", "nop"),
        (r"invoke-super (\{[^}]+\}), Lgp;->setBackground\(Landroid/graphics/drawable/Drawable;\)V",
         r"invoke-super \1, Lgp;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V"),
        (r"invoke-super (\{[^}]+\}), Lgp;->setCompoundDrawablesRelativeWithIntrinsicBounds\(IIII\)V",
         r"invoke-super \1, Lgp;->setCompoundDrawablesWithIntrinsicBounds(IIII)V"),
        (r"invoke-super (\{[^}]+\}), Lgp;->setCompoundDrawablesRelativeWithIntrinsicBounds\(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;\)V",
         r"invoke-super \1, Lgp;->setCompoundDrawablesWithIntrinsicBounds(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V"),
        (r"invoke-super \{[^}]+\}, LW;->setLayoutDirection\(I\)V", "nop"),
        (r"invoke-super \{[^}]+\}, Lcom/facebook/litho/ComponentHost;->setHasTransientState\(Z\)V", "nop"),
    ]
    sup_fixed = 0
    for sub in ([] if QUICK else SUBDIRS):
        for dp, _, fns in os.walk(os.path.join(SMALI_ROOT, sub)):
            for fn in fns:
                if not fn.endswith(".smali"): continue
                fp = os.path.join(dp, fn)
                t = open(fp, "r", encoding="utf-8").read()
                if "invoke-super" not in t: continue
                nt = t
                for pat, rep in super_patterns:
                    if re.search(pat, nt):
                        nt = re.sub(pat, rep, nt)
                if nt != t:
                    open(fp, "w", encoding="utf-8").write(nt)
                    sup_fixed += 1
    if sup_fixed:
        print(f"  Patched subclass invoke-super API 16+ methods across {sup_fixed} smali files!")

    # Patch LocaleUtils.getDefaultLocaleListString(): replace API 21 java.util.Locale$Builder -> AndroidIcsCompat.replaceLocaleLanguage()
    lu_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "base", "LocaleUtils.smali")
    if os.path.exists(lu_smali):
        lut = open(lu_smali, "r", encoding="utf-8").read()
        if "Ljava/util/Locale$Builder;" in lut:
            lun = re.sub(
                r":cond_0\s+new-instance v4, Ljava/util/Locale\$Builder;[\s\S]*?invoke-virtual \{v3\}, Ljava/util/Locale\$Builder;->build\(\)Ljava/util/Locale;\s+(?:\.line \d+\s+)*move-result-object v3",
                ":cond_0\n    invoke-static {v3, v5}, Lj$/AndroidIcsCompat;->replaceLocaleLanguage(Ljava/util/Locale;Ljava/lang/String;)Ljava/util/Locale;\n    move-result-object v3",
                lut,
                count=1,
            )
            if lun != lut:
                open(lu_smali, "w", encoding="utf-8").write(lun)
                print("  Patched LocaleUtils.getDefaultLocaleListString() API 21 Locale$Builder -> AndroidIcsCompat!")

    # Patch VideoCaptureFactory: always use legacy Camera1 (LsZ6) so API < 21 lacks camera2 AND API 21-25
    # avoids Camera2 StreamConfigurationMap.getOutputSizes()[Lj$/util/Size; NoSuchMethodError!
    vcf_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "media", "VideoCaptureFactory.smali")
    if os.path.exists(vcf_smali):
        vcft = open(vcf_smali, "r", encoding="utf-8").read()
        vcfn = vcft
        if "getLegacyNumberOfCameras" not in vcfn:
            vcfn = re.sub(
                r"(\.method public static getNumberOfCameras\(\)I\s+\.locals \d+\s+)",
                r"\1    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n    const/16 v1, 0x7f\n    if-ge v0, v1, :cond_ics_cam2_num\n    invoke-static {}, Lj$/AndroidIcsCompat;->getLegacyNumberOfCameras()I\n    move-result v0\n    return v0\n    :cond_ics_cam2_num\n",
                vcfn,
                count=1,
            )
        if ":cond_ics_cam2_leg" not in vcfn:
            vcfn = re.sub(
                r"\.method public static isLegacyOrDeprecatedDevice\(I\)Z\s+\.locals \d+\s+",
                ".method public static isLegacyOrDeprecatedDevice(I)Z\n    .locals 2\n    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n    const/16 v1, 0x7f\n    if-ge v0, v1, :cond_ics_cam2_leg\n    const/4 v0, 0x1\n    return v0\n    :cond_ics_cam2_leg\n",
                vcfn,
                count=1,
            )
        # Upgrade existing API-21 threshold -> 0x7f (all Android versions use safe Camera1 without Lj$/util/Size crash)
        vcfn = vcfn.replace(
            "    const/16 v1, 0x15\n    if-ge v0, v1, :cond_ics_cam2_num",
            "    const/16 v1, 0x7f\n    if-ge v0, v1, :cond_ics_cam2_num",
        ).replace(
            "    const/16 v1, 0x15\n    if-ge v0, v1, :cond_ics_cam2_leg",
            "    const/16 v1, 0x7f\n    if-ge v0, v1, :cond_ics_cam2_leg",
        )
        if vcfn != vcft:
            open(vcf_smali, "w", encoding="utf-8").write(vcfn)
            print("  Patched VideoCaptureFactory (getNumberOfCameras + isLegacyOrDeprecatedDevice) -> safe Camera1 across Android 4.0-7.1!")

    # Patch MidiManagerAndroid.<init>: guard API 23 android.media.midi.MidiManager check-cast!
    midi_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "midi", "MidiManagerAndroid.smali")
    if os.path.exists(midi_smali):
        mt = open(midi_smali, "r", encoding="utf-8").read()
        if ":cond_ics_no_midi" not in mt and "check-cast v0, Landroid/media/midi/MidiManager;" in mt:
            mn = re.sub(
                r"(    sget-object v0, LoS0;->a:Landroid/content/Context;[\s\S]*?iput-object v0, p0, Lorg/chromium/midi/MidiManagerAndroid;->d:Landroid/media/midi/MidiManager;)",
                r"    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n    const/16 v1, 0x17\n    if-lt v0, v1, :cond_ics_no_midi\n\1\n    :cond_ics_no_midi",
                mt,
                count=1,
            )
            if mn != mt:
                open(midi_smali, "w", encoding="utf-8").write(mn)
                print("  Patched MidiManagerAndroid.<init> API 23 MidiManager guard!")

    # Patch As2.smali (:pswitch_2): fix Hub pane switcher pill (res/mTU.xml shape without <solid>) solid-black background on API 15!
    as2_smali = os.path.join(SMALI_ROOT, "smali_classes5", "As2.smali")
    if os.path.exists(as2_smali):
        as2t = open(as2_smali, "r", encoding="utf-8").read()
        if "setHubPillBgColor" not in as2t:
            as2n = re.sub(
                r"(:pswitch_2[\s\S]*?new-instance v0, Landroid/graphics/PorterDuffColorFilter;[\s\S]*?invoke-virtual \{p1, v0\}, Landroid/graphics/drawable/Drawable;->setColorFilter\(Landroid/graphics/ColorFilter;\)V)",
                ":pswitch_2\n    iget-object v0, v1, Lorg/chromium/chrome/browser/hub/HubToolbarView;->L:Landroid/widget/FrameLayout;\n    invoke-static {v0, p1}, Lj$/AndroidIcsCompat;->setHubPillBgColor(Landroid/view/View;I)V",
                as2t,
                count=1,
            )
            if as2n != as2t:
                open(as2_smali, "w", encoding="utf-8").write(as2n)
                print("  Patched As2.smali (Hub pane switcher pill) -> AndroidIcsCompat.setHubPillBgColor()!")

    # Patch SettingsActivity.onCreate(): guarantee crisp opaque surface background after setContentView(0x7f0e037e)!
    sa_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "settings", "SettingsActivity.smali")
    if os.path.exists(sa_smali):
        sat = open(sa_smali, "r", encoding="utf-8").read()
        if "ensureSettingsBg" not in sat:
            san = sat.replace(
                "    invoke-virtual {p0, v0}, LSm0;->setContentView(I)V",
                "    invoke-virtual {p0, v0}, LSm0;->setContentView(I)V\n    invoke-static {p0}, Lj$/AndroidIcsCompat;->ensureSettingsBg(Landroid/app/Activity;)V",
                1,
            )
            if san != sat:
                open(sa_smali, "w", encoding="utf-8").write(san)
                print("  Patched SettingsActivity.onCreate() -> AndroidIcsCompat.ensureSettingsBg()!")

    # Patch QM4.smali (API 24 android.icu.text.NumberFormat -> java.text.NumberFormat) and W5.smali (API 26 ListFormatter)!
    qm4_smali = os.path.join(SMALI_ROOT, "smali_classes5", "QM4.smali")
    if os.path.exists(qm4_smali):
        qt = open(qm4_smali, "r", encoding="utf-8").read()
        if "Landroid/icu/text/NumberFormat;" in qt:
            open(qm4_smali, "w", encoding="utf-8").write(qt.replace("Landroid/icu/text/NumberFormat;", "Ljava/text/NumberFormat;"))
            print("  Patched QM4.smali android.icu.text.NumberFormat -> java.text.NumberFormat!")
    w5_smali = os.path.join(SMALI_ROOT, "smali_classes5", "W5.smali")
    if os.path.exists(w5_smali):
        wt = open(w5_smali, "r", encoding="utf-8").read()
        if "Landroid/icu/text/ListFormatter;" in wt:
            wn = re.sub(
                r"invoke-static \{v5\}, Landroid/icu/text/ListFormatter;->getInstance\(Ljava/util/Locale;\)Landroid/icu/text/ListFormatter;\s+(?:\.line \d+\s+)*move-result-object v5\s+(?:\.line \d+\s+)*invoke-virtual \{v5, v4\}, Landroid/icu/text/ListFormatter;->format\(Ljava/util/Collection;\)Ljava/lang/String;\s+(?:\.line \d+\s+)*move-result-object v4",
                "invoke-static {v4}, Lj$/AndroidIcsCompat;->formatList(Ljava/util/Collection;)Ljava/lang/String;\n    move-result-object v4",
                wt,
                count=1,
            )
            if wn != wt:
                open(w5_smali, "w", encoding="utf-8").write(wn)
                print("  Patched W5.smali API 26 android.icu.text.ListFormatter -> AndroidIcsCompat.formatList()!")

    # Replace API 22 android.view.animation.BaseInterpolator -> API 1 android.view.animation.Interpolator across smali
    # (fixes RecyclerView LinearSmoothScroller & Litho transition NoClassDefFoundError on Android 4.0-5.0!)
    bi_fixed = 0
    for sub in ([] if QUICK else SUBDIRS):
        for dp, _, fns in os.walk(os.path.join(SMALI_ROOT, sub)):
            for fn in fns:
                if not fn.endswith(".smali"): continue
                fp = os.path.join(dp, fn)
                t = open(fp, "r", encoding="utf-8").read()
                if "Landroid/view/animation/BaseInterpolator;" in t:
                    open(fp, "w", encoding="utf-8").write(t.replace("Landroid/view/animation/BaseInterpolator;", "Landroid/view/animation/Interpolator;"))
                    bi_fixed += 1
    if bi_fixed:
        print(f"  Replaced API 22 BaseInterpolator -> Interpolator across {bi_fixed} smali files!")

    # Patch TabThumbnailView.<init>: enable software layer on API < 18 so Skia runs native Canvas.clipPath()
    # -> pixel-perfect stock Chrome 138 rounded thumbnail corners in Tab Switcher!
    ttv_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "tab_ui", "TabThumbnailView.smali")
    if os.path.exists(ttv_smali):
        ttvt = open(ttv_smali, "r", encoding="utf-8").read()
        if "enableSoftwareClipPath" not in ttvt:
            ttvn = ttvt.replace(
                "    invoke-direct {p0, p1, p2, v0}, Landroid/widget/ImageView;-><init>(Landroid/content/Context;Landroid/util/AttributeSet;I)V",
                "    invoke-direct {p0, p1, p2, v0}, Landroid/widget/ImageView;-><init>(Landroid/content/Context;Landroid/util/AttributeSet;I)V\n    invoke-static {p0}, Lj$/AndroidIcsCompat;->enableSoftwareClipPath(Landroid/view/View;)V",
                1,
            )
            if ttvn != ttvt:
                open(ttv_smali, "w", encoding="utf-8").write(ttvn)
                print("  Patched TabThumbnailView.<init> -> enableSoftwareClipPath() for crisp rounded tab thumbnails!")

    # Patch To.smali (AppBarLayout$LayoutParams): replace API 19 LinearLayout$LayoutParams(LinearLayout$LayoutParams) -> API 1 MarginLayoutParams copy!
    to_smali = os.path.join(SMALI_ROOT, "smali_classes5", "To.smali")
    if os.path.exists(to_smali):
        tot = open(to_smali, "r", encoding="utf-8").read()
        if "Landroid/widget/LinearLayout$LayoutParams;-><init>(Landroid/widget/LinearLayout$LayoutParams;)V" in tot:
            ton = tot.replace(
                ".method public constructor <init>(Landroid/widget/LinearLayout$LayoutParams;)V\n    .locals 0\n\n    invoke-direct {p0, p1}, Landroid/widget/LinearLayout$LayoutParams;-><init>(Landroid/widget/LinearLayout$LayoutParams;)V\n    return-void\n.end method",
                ".method public constructor <init>(Landroid/widget/LinearLayout$LayoutParams;)V\n    .locals 1\n\n    invoke-direct {p0, p1}, Landroid/widget/LinearLayout$LayoutParams;-><init>(Landroid/view/ViewGroup$MarginLayoutParams;)V\n    iget v0, p1, Landroid/widget/LinearLayout$LayoutParams;->weight:F\n    iput v0, p0, Landroid/widget/LinearLayout$LayoutParams;->weight:F\n    iget v0, p1, Landroid/widget/LinearLayout$LayoutParams;->gravity:I\n    iput v0, p0, Landroid/widget/LinearLayout$LayoutParams;->gravity:I\n    return-void\n.end method",
                1,
            )
            if ton != tot:
                open(to_smali, "w", encoding="utf-8").write(ton)
                print("  Patched To.smali (AppBarLayout$LayoutParams) API 19 copy ctor -> API 1 safe copy!")

    # Patch vf0.smali: replace API 19 3-arg PopupMenu(Context, View, int) -> API 11 2-arg PopupMenu(Context, View)!
    vf0_smali = os.path.join(SMALI_ROOT, "smali_classes5", "vf0.smali")
    if os.path.exists(vf0_smali):
        vf0t = open(vf0_smali, "r", encoding="utf-8").read()
        if "Landroid/widget/PopupMenu;-><init>(Landroid/content/Context;Landroid/view/View;I)V" in vf0t:
            vf0n = vf0t.replace(
                "    invoke-direct/range {v1 .. v4}, Landroid/widget/PopupMenu;-><init>(Landroid/content/Context;Landroid/view/View;I)V",
                "    invoke-direct {v1, v2, v3}, Landroid/widget/PopupMenu;-><init>(Landroid/content/Context;Landroid/view/View;)V",
            )
            if vf0n != vf0t:
                open(vf0_smali, "w", encoding="utf-8").write(vf0n)
                print("  Patched vf0.smali API 19 PopupMenu 3-arg ctor -> API 11 2-arg ctor!")

    # Patch QJ6.smali: replace API 24 Animator.getTotalDuration() & API 26 AnimatorSet.setCurrentPlayTime(J)!
    qj6_smali = os.path.join(SMALI_ROOT, "smali_classes5", "QJ6.smali")
    if os.path.exists(qj6_smali):
        qj6t = open(qj6_smali, "r", encoding="utf-8").read()
        qj6n = re.sub(
            r"invoke-virtual(\s+\{[^}]+\}),\s*Landroid/animation/Animator;->getTotalDuration\(\)J",
            r"invoke-static\1, Lj$/AndroidIcsCompat;->getTotalDuration(Landroid/animation/Animator;)J",
            qj6t,
        )
        qj6n = re.sub(
            r"invoke-virtual(\s+\{[^}]+\}),\s*Landroid/animation/AnimatorSet;->setCurrentPlayTime\(J\)V",
            r"invoke-static\1, Lj$/AndroidIcsCompat;->setCurrentPlayTime(Landroid/animation/AnimatorSet;J)V",
            qj6n,
        )
        if qj6n != qj6t:
            open(qj6_smali, "w", encoding="utf-8").write(qj6n)
            print("  Patched QJ6.smali API 24/26 Animator.getTotalDuration/setCurrentPlayTime -> AndroidIcsCompat!")

    # Patch sS3.smali: replace API 16 NdefMessage(NdefRecord, NdefRecord[]) -> AndroidIcsCompat.newNdefMessage()!
    ss3_smali = os.path.join(SMALI_ROOT, "smali", "sS3.smali")
    if os.path.exists(ss3_smali):
        ss3t = open(ss3_smali, "r", encoding="utf-8").read()
        if "Landroid/nfc/NdefMessage;-><init>(Landroid/nfc/NdefRecord;[Landroid/nfc/NdefRecord;)V" in ss3t:
            ss3n = re.sub(r"    new-instance [vp]\d+, Landroid/nfc/NdefMessage;\r?\n", "", ss3t)
            ss3n = re.sub(
                r"invoke-direct \{([vp]\d+), ([vp]\d+), ([vp]\d+)\}, Landroid/nfc/NdefMessage;-><init>\(Landroid/nfc/NdefRecord;\[Landroid/nfc/NdefRecord;\)V",
                r"invoke-static {\2, \3}, Lj$/AndroidIcsCompat;->newNdefMessage(Landroid/nfc/NdefRecord;[Landroid/nfc/NdefRecord;)Landroid/nfc/NdefMessage;\n    move-result-object \1",
                ss3n,
            )
            if ss3n != ss3t:
                open(ss3_smali, "w", encoding="utf-8").write(ss3n)
                print("  Patched sS3.smali API 16 NdefMessage ctor -> AndroidIcsCompat.newNdefMessage()!")

    # Patch CompositorView.setWillNotDraw(Z): on Android 4.0 (API < 16), SurfaceView.setWillNotDraw(false) clears SKIP_DRAW
    # and makes OpenGLRenderer DisplayList punch-through paint solid BLACK over the entire WebContents whenever
    # WindowAndroid.startAnimationOverContent() runs ("Translate page?" MessageBanner, Snackbars, Find-in-Page)!
    # Calling super.setWillNotDraw(p1) on the FrameLayout (background=null) preserves full overlay redraw WITHOUT touching SurfaceView!
    cv_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "compositor", "CompositorView.smali")
    if os.path.exists(cv_smali):
        cvt = open(cv_smali, "r", encoding="utf-8").read()
        if ":cond_ics_wnd2" not in cvt:
            cvn = re.sub(
                r"(\.method public final setWillNotDraw\(Z\)V\s+\.locals \d+\s+)(?:    if-nez p1, :cond_ics_wnd[\s\S]*?:cond_ics_wnd\s+)?",
                r"\1    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n    const/16 v1, 0x10\n    if-ge v0, v1, :cond_ics_wnd2\n    invoke-super {p0, p1}, Landroid/widget/FrameLayout;->setWillNotDraw(Z)V\n    return-void\n    :cond_ics_wnd2\n",
                cvt,
                count=1,
            )
            if cvn != cvt:
                open(cv_smali, "w", encoding="utf-8").write(cvn)
                print("  Patched CompositorView.setWillNotDraw(Z): super-only on API 15 (crisp Translate banner + zero black WebContents)!")

    # Patch ConstraintLayout.onMeasure(II)V: resolve child LayoutParams start/end constraints on API < 17!
    cl_smali = os.path.join(SMALI_ROOT, "smali_classes5", "androidx", "constraintlayout", "widget", "ConstraintLayout.smali")
    if os.path.exists(cl_smali):
        clt = open(cl_smali, "r", encoding="utf-8").read()
        if "resolveChildrenLayoutDirection" not in clt:
            cln = re.sub(
                r"(\.method public final onMeasure\(II\)V\s+\.locals \d+\s+)",
                r"\1    invoke-static/range {p0 .. p0}, Lj$/AndroidIcsCompat;->resolveChildrenLayoutDirection(Landroid/view/ViewGroup;)V\n",
                clt,
                count=1,
            )
            if cln != clt:
                open(cl_smali, "w", encoding="utf-8").write(cln)
                print("  Patched ConstraintLayout.onMeasure() -> resolveChildrenLayoutDirection() (fixes start/end constraints on API 15)!")

    # Patch TabGridView.smali: scale Tab Group 3-dot overflow vector PNG to crisp 20dp inside 48dp scaleType=CENTER button!
    tgv_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "tasks", "tab_management", "TabGridView.smali")
    if os.path.exists(tgv_smali):
        tgvt = open(tgv_smali, "r", encoding="utf-8").read()
        if "setTabGroupActionDrawable" not in tgvt:
            tgvn = tgvt.replace(
                "    invoke-virtual {p1, v0}, Landroid/widget/ImageView;->setImageDrawable(Landroid/graphics/drawable/Drawable;)V",
                "    invoke-static {p1, v0}, Lj$/AndroidIcsCompat;->setTabGroupActionDrawable(Landroid/widget/ImageView;Landroid/graphics/drawable/Drawable;)V",
                1,
            )
            if tgvn != tgvt:
                open(tgv_smali, "w", encoding="utf-8").write(tgvn)
                print("  Patched TabGridView.smali -> AndroidIcsCompat.setTabGroupActionDrawable() (fixes oversized Tab Group 3-dot icon)!")

    # Patch appmenu/a.smali: remap API 17 android.R.attr.paddingEnd (0x10103b4, which collides with a private boolean attr on ICS!)
    # -> API 1 android.R.attr.paddingRight (0x10100d8), matching convert_res_ics.py style remap in resources.arsc!
    ama_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "ui", "appmenu", "a.smali")
    if os.path.exists(ama_smali):
        amat = open(ama_smali, "r", encoding="utf-8").read()
        if "0x10103b4" in amat:
            aman = amat.replace("0x10103b4", "0x10100d8")
            open(ama_smali, "w", encoding="utf-8").write(aman)
            print("  Patched appmenu/a.smali 0x10103b4 (paddingEnd) -> 0x10100d8 (paddingRight) (fixes webpage 3-dot menu crash on API 15)!")

    # Patch NR5.smali (SplitCompatApplication): fix infinite StackOverflowError on Android 4.1-6.0!
    # NR5.startActivity(Intent) calls startActivity(Intent, null), and startActivity(Intent, Bundle) originally
    # called super.startActivity(Intent, Bundle); rewriting that to AndroidIcsCompat.startActivity(Context, ...)
    # looped back into NR5.startActivity(Intent)! Use API-1 invoke-super Application.startActivity(Intent) directly.
    nr5_smali = os.path.join(SMALI_ROOT, "smali", "NR5.smali")
    if os.path.exists(nr5_smali):
        nr5t = open(nr5_smali, "r", encoding="utf-8").read()
        old_nr5 = "    invoke-static {v0, p1, p2}, Lj$/AndroidIcsCompat;->startActivity(Landroid/content/Context;Landroid/content/Intent;Landroid/os/Bundle;)V"
        if old_nr5 in nr5t:
            nr5n = nr5t.replace(old_nr5, "    invoke-super {p0, p1}, Landroid/app/Application;->startActivity(Landroid/content/Intent;)V", 1)
            open(nr5_smali, "w", encoding="utf-8").write(nr5n)
            print("  Patched NR5.smali startActivity(Intent, Bundle) -> super.startActivity(Intent) (fixes Android 6.0 StackOverflowError)!")

    # Patch tg7.smali: avoid double-dispatching registerReceiver(BR, IF, String, Handler, int) through self override!
    tg7_smali = os.path.join(SMALI_ROOT, "smali", "tg7.smali")
    if os.path.exists(tg7_smali):
        tg7t = open(tg7_smali, "r", encoding="utf-8").read()
        old_tg7 = "    invoke-static/range {p0 .. p5}, Lj$/AndroidMCompat;->registerReceiver(Landroid/content/Context;Landroid/content/BroadcastReceiver;Landroid/content/IntentFilter;Ljava/lang/String;Landroid/os/Handler;I)Landroid/content/Intent;"
        if old_tg7 in tg7t:
            tg7n = tg7t.replace(old_tg7, "    invoke-super/range {p0 .. p4}, Landroid/content/ContextWrapper;->registerReceiver(Landroid/content/BroadcastReceiver;Landroid/content/IntentFilter;Ljava/lang/String;Landroid/os/Handler;)Landroid/content/Intent;", 1)
            open(tg7_smali, "w", encoding="utf-8").write(tg7n)
            print("  Patched tg7.smali registerReceiver(..., int) -> super.registerReceiver(...)!")

    # Patch ChromeUsbDevice & ChromeUsbInterface: guard API 21 methods when SDK_INT < 21!
    cud_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "device", "usb", "ChromeUsbDevice.smali")
    if os.path.exists(cud_smali):
        cudt = open(cud_smali, "r", encoding="utf-8").read()
        cudn = cudt
        if ":cond_ics_usb_cfg" not in cudn:
            cudn = re.sub(
                r"(\.method public final getConfigurations\(\)\[Landroid/hardware/usb/UsbConfiguration;\s+\.locals \d+\s+)",
                ".method public final getConfigurations()[Landroid/hardware/usb/UsbConfiguration;\n    .locals 5\n    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n    const/16 v1, 0x15\n    if-ge v0, v1, :cond_ics_usb_cfg\n    const/4 v0, 0x0\n    return-object v0\n    :cond_ics_usb_cfg\n",
                cudn, count=1,
            )
            cudn = re.sub(
                r"(\.method public final getDeviceVersion\(\)I\s+\.locals \d+\s+)",
                ".method public final getDeviceVersion()I\n    .locals 3\n    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n    const/16 v1, 0x15\n    if-ge v0, v1, :cond_ics_usb_ver\n    const/4 v0, 0x0\n    return v0\n    :cond_ics_usb_ver\n",
                cudn, count=1,
            )
            for mname, lbl in [("getManufacturerName", "mfg"), ("getProductName", "prod"), ("getSerialNumber", "ser")]:
                cudn = re.sub(
                    rf"(\.method public final {mname}\(\)Ljava/lang/String;\s+\.locals \d+\s+)",
                    f".method public final {mname}()Ljava/lang/String;\n    .locals 2\n    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n    const/16 v1, 0x15\n    if-ge v0, v1, :cond_ics_usb_{lbl}\n    const/4 v0, 0x0\n    return-object v0\n    :cond_ics_usb_{lbl}\n",
                    cudn, count=1,
                )
        if cudn != cudt:
            open(cud_smali, "w", encoding="utf-8").write(cudn)
            print("  Patched ChromeUsbDevice API 21 methods with SDK_INT < 21 guards!")

    cui_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "device", "usb", "ChromeUsbInterface.smali")
    if os.path.exists(cui_smali):
        cuit = open(cui_smali, "r", encoding="utf-8").read()
        if ":cond_ics_usb_alt" not in cuit and "getAlternateSetting()I" in cuit:
            cuin = re.sub(
                r"(\.method public final getAlternateSetting\(\)I\s+\.locals \d+\s+)",
                ".method public final getAlternateSetting()I\n    .locals 2\n    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n    const/16 v1, 0x15\n    if-ge v0, v1, :cond_ics_usb_alt\n    const/4 v0, 0x0\n    return v0\n    :cond_ics_usb_alt\n",
                cuit,
                count=1,
            )
            if cuin != cuit:
                open(cui_smali, "w", encoding="utf-8").write(cuin)
                print("  Patched ChromeUsbInterface.getAlternateSetting() API 21 guard!")

    # Patch ByteStore.create(): catch UnsatisfiedLinkError on ICS when Feed elements lib is not loaded
    bs_smali = os.path.join(SMALI_ROOT, "smali_classes6", "com", "google", "android", "libraries", "elements", "interfaces", "ByteStore.smali")
    if os.path.exists(bs_smali):
        bs_txt = open(bs_smali, "r", encoding="utf-8").read()
        if ":catch_ics_bs" not in bs_txt:
            bs_new = re.sub(
                r"(\.method public static create\(Lcom/google/android/libraries/elements/interfaces/ByteStoreConfig;Lcom/google/android/libraries/elements/interfaces/ExecutorRegistry;\)Lcom/google/android/libraries/elements/interfaces/ByteStore;\s+)\.locals \d+[\s\S]*?\.end method",
                r"\1.locals 1\n    :try_start_bs\n    invoke-static {p0, p1}, Lcom/google/android/libraries/elements/interfaces/ByteStore$CppProxy;->create(Lcom/google/android/libraries/elements/interfaces/ByteStoreConfig;Lcom/google/android/libraries/elements/interfaces/ExecutorRegistry;)Lcom/google/android/libraries/elements/interfaces/ByteStore;\n    move-result-object v0\n    :try_end_bs\n    .catch Ljava/lang/UnsatisfiedLinkError; {:try_start_bs .. :try_end_bs} :catch_ics_bs\n    return-object v0\n    :catch_ics_bs\n    const/4 v0, 0x0\n    return-object v0\n.end method",
                bs_txt,
                count=1,
            )
            if bs_new != bs_txt:
                open(bs_smali, "w", encoding="utf-8").write(bs_new)
                print("  Patched ByteStore.create() UnsatisfiedLinkError guard for ICS!")

    # Patch omnibox/f.smali y0(): guard null delete_button (v2) on ICS
    omf_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "omnibox", "f.smali")
    if os.path.exists(omf_smali):
        omf_txt = open(omf_smali, "r", encoding="utf-8").read()
        if ":cond_ics_has_del" not in omf_txt:
            target_del = "    iget-object v2, v1, Lga3;->E:Landroid/widget/ImageButton;"
            repl_del = target_del + "\n    if-nez v2, :cond_ics_has_del\n    return-void\n    :cond_ics_has_del"
            if target_del in omf_txt:
                open(omf_smali, "w", encoding="utf-8").write(omf_txt.replace(target_del, repl_del, 1))
                print("  Patched omnibox/f.y0() null delete_button guard for ICS!")

    # Patch qP6.f() (UiUtils.getTintedDrawable): guard null Drawable on ICS
    qp6_smali = os.path.join(SMALI_ROOT, "smali", "qP6.smali")
    if os.path.exists(qp6_smali):
        qp6_txt = open(qp6_smali, "r", encoding="utf-8").read()
        if ":cond_ics_has_qp6" not in qp6_txt:
            target_qp6 = "    invoke-virtual {p0}, Landroid/graphics/drawable/Drawable;->mutate()Landroid/graphics/drawable/Drawable;"
            repl_qp6 = (
                "    if-nez p0, :cond_ics_has_qp6\n"
                "    new-instance p0, Landroid/graphics/drawable/ColorDrawable;\n"
                "    const/4 p1, 0x0\n"
                "    invoke-direct {p0, p1}, Landroid/graphics/drawable/ColorDrawable;-><init>(I)V\n"
                "    return-object p0\n"
                "    :cond_ics_has_qp6\n" + target_qp6
            )
            if target_qp6 in qp6_txt:
                open(qp6_smali, "w", encoding="utf-8").write(qp6_txt.replace(target_qp6, repl_qp6, 1))
                print("  Patched qP6.f() null Drawable guard for ICS!")

    # Patch MenuButton.a(): guard null Drawable on ICS
    mb_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "toolbar", "menu_button", "MenuButton.smali")
    if os.path.exists(mb_smali):
        mb_txt = open(mb_smali, "r", encoding="utf-8").read()
        if ":cond_ics_has_dr" not in mb_txt:
            target_dr = "    invoke-virtual {v0}, Landroid/graphics/drawable/Drawable;->getConstantState()Landroid/graphics/drawable/Drawable$ConstantState;"
            repl_dr = "    if-nez v0, :cond_ics_has_dr\n    return-void\n    :cond_ics_has_dr\n" + target_dr
            if target_dr in mb_txt:
                open(mb_smali, "w", encoding="utf-8").write(mb_txt.replace(target_dr, repl_dr, 1))
                print("  Patched MenuButton.a() null Drawable guard for ICS!")

    # Patch um6.2.smali (TabSwitcherDrawable.<init>): guard null Bitmap p4 on ICS
    um6_smali = os.path.join(SMALI_ROOT, "smali_classes5", "um6.2.smali")
    if os.path.exists(um6_smali):
        um6_txt = open(um6_smali, "r", encoding="utf-8").read()
        if ":cond_ics_has_bmp" not in um6_txt:
            target_bmp = "    invoke-virtual {p4}, Landroid/graphics/Bitmap;->getWidth()I"
            repl_bmp = (
                "    if-nez p4, :cond_ics_has_bmp\n"
                "    const/16 v0, 0x30\n"
                "    sget-object v1, Landroid/graphics/Bitmap$Config;->ARGB_8888:Landroid/graphics/Bitmap$Config;\n"
                "    invoke-static {v0, v0, v1}, Landroid/graphics/Bitmap;->createBitmap(IILandroid/graphics/Bitmap$Config;)Landroid/graphics/Bitmap;\n"
                "    move-result-object p4\n"
                "    :cond_ics_has_bmp\n" + target_bmp
            )
            if target_bmp in um6_txt:
                open(um6_smali, "w", encoding="utf-8").write(um6_txt.replace(target_bmp, repl_bmp, 1))
                print("  Patched um6.2.smali (TabSwitcherDrawable) null Bitmap guard for ICS!")

    # Patch LocationBarPhone.onFinishInflate(): guard null url_action_container (Lga3;->P) on ICS
    lbp_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "omnibox", "LocationBarPhone.smali")
    if os.path.exists(lbp_smali):
        lbp_txt = open(lbp_smali, "r", encoding="utf-8").read()
        if ":cond_ics_has_p" not in lbp_txt:
            lbp_new = lbp_txt.replace(
                "    iget-object v1, p0, Lga3;->P:Landroid/widget/LinearLayout;",
                "    iget-object v1, p0, Lga3;->P:Landroid/widget/LinearLayout;\n    if-nez v1, :cond_ics_has_p\n    return-void\n    :cond_ics_has_p",
                1,
            )
            if lbp_new != lbp_txt:
                open(lbp_smali, "w", encoding="utf-8").write(lbp_new)
                print("  Patched LocationBarPhone.onFinishInflate() null guard for ICS!")

    # Inject HW Video Codec Settings toggle into MainSettings.f2() across ALL return paths
    # (Early return-voids in f2() happen when optional feature flags like SafetyHub are disabled!)
    ms_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "settings", "MainSettings.smali")
    if os.path.exists(ms_smali):
        ms_txt = open(ms_smali, "r", encoding="utf-8").read()
        if ":ics_hw_media_exit" not in ms_txt:
            m_f2 = re.search(
                r"(\.method public final f2\(Ljava/lang/String;Landroid/os/Bundle;\)V[\s\S]*?)(\.end method)",
                ms_txt,
            )
            if m_f2:
                body = m_f2.group(1)
                hook_call = "Lj$/media/IcsMediaConfig;->attachSettingsToggle"
                if hook_call in body:
                    # Upgrade existing end-only hook to labeled exit + redirect early returns
                    body_new = re.sub(
                        r"(\n)(    invoke-virtual \{p0\}, LGF4;->e2\(\)Landroidx/preference/PreferenceScreen;\n    move-result-object p1\n    iget-object p2, p1, Landroidx/preference/Preference;->E:Landroid/content/Context;\n    invoke-static \{p0, p1, p2\}, Lj\$/media/IcsMediaConfig;->attachSettingsToggle)",
                        r"\1    :ics_hw_media_exit\n\2",
                        body,
                        count=1,
                    )
                else:
                    # Insert labeled exit right before the final return-void in f2()
                    idx = body.rfind("    return-void")
                    if idx >= 0:
                        inject = (
                            "    :ics_hw_media_exit\n"
                            "    invoke-virtual {p0}, LGF4;->e2()Landroidx/preference/PreferenceScreen;\n"
                            "    move-result-object p1\n"
                            "    iget-object p2, p1, Landroidx/preference/Preference;->E:Landroid/content/Context;\n"
                            "    invoke-static {p0, p1, p2}, Lj$/media/IcsMediaConfig;->attachSettingsToggle(Ljava/lang/Object;Ljava/lang/Object;Landroid/content/Context;)V\n\n"
                        )
                        body_new = body[:idx] + inject + body[idx:]
                    else:
                        body_new = body
                # Redirect every earlier `return-void` before `:ics_hw_media_exit` to `goto :ics_hw_media_exit`
                exit_pos = body_new.find("    :ics_hw_media_exit")
                if exit_pos > 0:
                    head = body_new[:exit_pos].replace("    return-void", "    goto :ics_hw_media_exit")
                    body_new = head + body_new[exit_pos:]
                if body_new != body:
                    ms_new = ms_txt[:m_f2.start(1)] + body_new + ms_txt[m_f2.end(1):]
                    open(ms_smali, "w", encoding="utf-8").write(ms_new)
                    print("  Injected HW Video Codec toggle into MainSettings.f2() (all return paths)!")

    # =========================================================================
    # Lightweight 720p Rendering Pipeline for High-Res (>720p) Devices
    # (Default ON on >720p devices; user can switch to native resolution in Settings!
    #  No-op on <=720p devices. Scales SurfaceView + Native Chromium JNI boundary cleanly
    #  while keeping Android Java Views, Toolbar, Menu, Settings & Touch 100% pixel-aligned!)
    # =========================================================================
    rs_count = 0

    # 1) DisplayAndroidManager.e(LWm1): scale bounds[4], insets[4], and dipScale sent to native C++
    dam_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "ui", "display", "DisplayAndroidManager.smali")
    if os.path.exists(dam_smali):
        t = open(dam_smali, "r", encoding="utf-8").read()
        if "IcsMediaConfig;->scaleBounds" not in t:
            nt = t.replace(
                "    invoke-static/range {v0 .. v14}, LJ/N;->VFFIIIIJOOOOZZZ(FFIIIIJLjava/lang/Object;Ljava/lang/Object;Ljava/lang/Object;Ljava/lang/Object;ZZZ)V",
                "    invoke-static {v0}, Lj$/media/IcsMediaConfig;->scalePxF(F)F\n"
                "    move-result v0\n"
                "    invoke-static {v10}, Lj$/media/IcsMediaConfig;->scaleBounds([I)V\n"
                "    invoke-static {v11}, Lj$/media/IcsMediaConfig;->scaleBounds([I)V\n"
                "    invoke-static/range {v0 .. v14}, LJ/N;->VFFIIIIJOOOOZZZ(FFIIIIJLjava/lang/Object;Ljava/lang/Object;Ljava/lang/Object;Ljava/lang/Object;ZZZ)V",
                1,
            )
            if nt != t:
                open(dam_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    # 2) bM0.1.smali (CompositorSurfaceManagerImpl): setFixedSize before attach & intercept unscaled surfaceChanged
    bm0_smali = os.path.join(SMALI_ROOT, "smali_classes5", "bM0.1.smali")
    if os.path.exists(bm0_smali):
        t = open(bm0_smali, "r", encoding="utf-8").read()
        nt = t
        if "applyFixedSurfaceSizeForParent" not in nt:
            nt = nt.replace(
                "    invoke-virtual {v2, v1, v0}, Landroid/view/ViewGroup;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V",
                "    invoke-static {v1, v2}, Lj$/media/IcsMediaConfig;->applyFixedSurfaceSizeForParent(Landroid/view/SurfaceView;Landroid/view/ViewGroup;)V\n"
                "    invoke-virtual {v2, v1, v0}, Landroid/view/ViewGroup;->addView(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V",
                1,
            )
        if "interceptUnscaledSurfaceChanged" not in nt:
            nt = re.sub(
                r"(\.method public final surfaceChanged\(Landroid/view/SurfaceHolder;III\)V\s+\.locals \d+\s+)",
                r"\1    iget-object v0, p0, LbM0;->J:Landroid/view/ViewGroup;\n"
                r"    invoke-static {p1, v0, p3, p4}, Lj$/media/IcsMediaConfig;->interceptUnscaledSurfaceChanged(Landroid/view/SurfaceHolder;Landroid/view/ViewGroup;II)Z\n"
                r"    move-result v0\n"
                r"    if-eqz v0, :cond_ics_surf_ok\n"
                r"    return-void\n"
                r"    :cond_ics_surf_ok\n",
                nt,
                count=1,
            )
        if nt != t:
            open(bm0_smali, "w", encoding="utf-8").write(nt)
            rs_count += 1

    # 2b) aM0.1.smali (CompositorSurfaceManagerImpl$SurfaceState): use IcsScaledSurfaceView so setFixedSize(720p)
    #     NEVER shrinks CompositorView's WRAP_CONTENT height in SurfaceView.onMeasure()!
    am0_smali = os.path.join(SMALI_ROOT, "smali_classes5", "aM0.1.smali")
    if os.path.exists(am0_smali):
        t = open(am0_smali, "r", encoding="utf-8").read()
        if "IcsScaledSurfaceView" not in t:
            nt = t.replace(
                "    new-instance v0, Landroid/view/SurfaceView;",
                "    new-instance v0, Lj$/media/IcsScaledSurfaceView;",
                1,
            ).replace(
                "    invoke-direct {v0, p1}, Landroid/view/SurfaceView;-><init>(Landroid/content/Context;)V",
                "    invoke-direct {v0, p1}, Lj$/media/IcsScaledSurfaceView;-><init>(Landroid/content/Context;)V",
                1,
            )
            if nt != t:
                open(am0_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    # 3) CompositorView.onMeasure(): keep SurfaceView fixed size synced on resize / orientation change
    cv_rs_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "compositor", "CompositorView.smali")
    if os.path.exists(cv_rs_smali):
        t = open(cv_rs_smali, "r", encoding="utf-8").read()
        if "syncCompositorSurfaces" not in t:
            nt = t.replace(
                "    invoke-super {p0, p1, p2}, Landroid/widget/FrameLayout;->onMeasure(II)V",
                "    invoke-super {p0, p1, p2}, Landroid/widget/FrameLayout;->onMeasure(II)V\n"
                "    invoke-static {p0}, Lj$/media/IcsMediaConfig;->syncCompositorSurfaces(Landroid/view/ViewGroup;)V",
                1,
            )
            if nt != t:
                open(cv_rs_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    # 4) WebContentsImpl.e(II)V (setSize): scale physical width/height to 720p native coords
    wci_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "content", "browser", "webcontents", "WebContentsImpl.smali")
    if os.path.exists(wci_smali):
        t = open(wci_smali, "r", encoding="utf-8").read()
        if "IcsMediaConfig;->scaleDim" not in t:
            nt = re.sub(
                r"(\.method public final e\(II\)V\s+\.locals \d+\s+)",
                r"\1    invoke-static {p1}, Lj$/media/IcsMediaConfig;->scaleDim(I)I\n"
                r"    move-result p1\n"
                r"    invoke-static {p2}, Lj$/media/IcsMediaConfig;->scaleDim(I)I\n"
                r"    move-result p2\n",
                t,
                count=1,
            )
            if nt != t:
                open(wci_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    # 5) EventForwarder: offset + scale MotionEvents cleanly (touch, scroll, pinch, hover, wheel)
    ef_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "ui", "base", "EventForwarder.smali")
    if os.path.exists(ef_smali):
        t = open(ef_smali, "r", encoding="utf-8").read()
        nt = t
        if "transformMotionEvent" not in nt:
            nt = re.sub(
                r"\.method public final a\(Landroid/view/MotionEvent;\)Landroid/view/MotionEvent;[\s\S]*?\.end method",
                ".method public final a(Landroid/view/MotionEvent;)Landroid/view/MotionEvent;\n"
                "    .locals 1\n\n"
                "    iget v0, p0, Lorg/chromium/ui/base/EventForwarder;->f:F\n"
                "    invoke-static {p1, v0}, Lj$/media/IcsMediaConfig;->transformMotionEvent(Landroid/view/MotionEvent;F)Landroid/view/MotionEvent;\n"
                "    move-result-object p1\n"
                "    return-object p1\n"
                ".end method",
                nt,
                count=1,
            )
        if "needsEventTransform" not in nt:
            # Replace the 3 `cmpl-float vX, vX, vZero` checks after `iget vX, ..., EventForwarder;->f:F`
            # preserving `const/4 vZero, 0x0` (since v9=0.0f is reused later in sendTouchEvent!)
            for reg, zreg in (("v0", "v6"), ("v3", "v4"), ("v8", "v9")):
                nt = nt.replace(
                    f"    cmpl-float {reg}, {reg}, {zreg}",
                    f"    invoke-static {{{reg}}}, Lj$/media/IcsMediaConfig;->needsEventTransform(F)Z\n    move-result {reg}",
                    1,
                )
        if nt != t:
            open(ef_smali, "w", encoding="utf-8").write(nt)
            rs_count += 1

    # 6) TabWebContentsDelegateAndroidImpl: scale browser controls & keyboard pixel heights sent to native
    twc_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "tab", "TabWebContentsDelegateAndroidImpl.smali")
    if os.path.exists(twc_smali):
        t = open(twc_smali, "r", encoding="utf-8").read()
        if "IcsMediaConfig;->scalePx" not in t:
            nt = t
            for mname in (
                "getBottomControlsHeight",
                "getBottomControlsMinHeight",
                "getTopControlsHeight",
                "getTopControlsMinHeight",
                "getVirtualKeyboardHeight",
            ):
                nt = re.sub(
                    rf"(\.method public final {mname}\(\)I[\s\S]*?move-result v0\s+(?:\.line \d+\s+)*)(    return v0)",
                    r"\1    invoke-static {v0}, Lj$/media/IcsMediaConfig;->scalePx(I)I\n    move-result v0\n\2",
                    nt,
                    count=1,
                )
            if nt != t:
                open(twc_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    # 7) Sn6.smali (TabViewAndroidDelegate.onControlsChanged): unscale 5 native pixel offsets back to Android View pixels
    sn6_smali = os.path.join(SMALI_ROOT, "smali_classes5", "Sn6.smali")
    if os.path.exists(sn6_smali):
        t = open(sn6_smali, "r", encoding="utf-8").read()
        if "IcsMediaConfig;->unscalePx" not in t:
            nt = re.sub(
                r"(\.method public final onControlsChanged\(IIIII\)V\s+\.locals \d+\s+)",
                r"\1    invoke-static {p1}, Lj$/media/IcsMediaConfig;->unscalePx(I)I\n"
                r"    move-result p1\n"
                r"    invoke-static {p2}, Lj$/media/IcsMediaConfig;->unscalePx(I)I\n"
                r"    move-result p2\n"
                r"    invoke-static {p3}, Lj$/media/IcsMediaConfig;->unscalePx(I)I\n"
                r"    move-result p3\n"
                r"    invoke-static {p4}, Lj$/media/IcsMediaConfig;->unscalePx(I)I\n"
                r"    move-result p4\n"
                r"    invoke-static {p5}, Lj$/media/IcsMediaConfig;->unscalePx(I)I\n"
                r"    move-result p5\n",
                t,
                count=1,
            )
            if nt != t:
                open(sn6_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    # 8) ViewAndroidDelegate: unscale setViewPosition (native->Java) & scale getX/YLocation (Java->native)
    vad_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "ui", "base", "ViewAndroidDelegate.smali")
    if os.path.exists(vad_smali):
        t = open(vad_smali, "r", encoding="utf-8").read()
        nt = t
        if "IcsMediaConfig;->unscalePxF" not in nt:
            nt = re.sub(
                r"(\.method public setViewPosition\(Landroid/view/View;FFFFII\)V\s+\.locals \d+\s+)",
                r"\1    invoke-static {p2}, Lj$/media/IcsMediaConfig;->unscalePxF(F)F\n"
                r"    move-result p2\n"
                r"    invoke-static {p3}, Lj$/media/IcsMediaConfig;->unscalePxF(F)F\n"
                r"    move-result p3\n"
                r"    invoke-static {p4}, Lj$/media/IcsMediaConfig;->unscalePxF(F)F\n"
                r"    move-result p4\n"
                r"    invoke-static {p5}, Lj$/media/IcsMediaConfig;->unscalePxF(F)F\n"
                r"    move-result p5\n"
                r"    invoke-static {p6}, Lj$/media/IcsMediaConfig;->unscalePx(I)I\n"
                r"    move-result p6\n"
                r"    invoke-static {p7}, Lj$/media/IcsMediaConfig;->unscalePx(I)I\n"
                r"    move-result p7\n",
                nt,
                count=1,
            )
        if "IcsMediaConfig;->scalePx" not in nt:
            for mname in (
                "getXLocationOfContainerViewInWindow",
                "getXLocationOnScreen",
                "getYLocationOfContainerViewInWindow",
                "getYLocationOnScreen",
            ):
                nt = re.sub(
                    rf"(\.method public final {mname}\(\)I[\s\S]*?aget v0, v[12], v[01]\s+(?:\.line \d+\s+)*)(    return v0)",
                    r"\1    invoke-static {v0}, Lj$/media/IcsMediaConfig;->scalePx(I)I\n    move-result v0\n\2",
                    nt,
                    count=1,
                )
        if nt != t:
            open(vad_smali, "w", encoding="utf-8").write(nt)
            rs_count += 1

    # 9) ViewResourceAdapter (I27 + H27 + PC6): capture toolbar bitmap natively at 720p scale & scale toolbar/location rects
    i27_smali = os.path.join(SMALI_ROOT, "smali", "I27.smali")
    if os.path.exists(i27_smali):
        t = open(i27_smali, "r", encoding="utf-8").read()
        if "getRenderScale" not in t:
            nt = re.sub(
                r"    const/high16 v2, 0x3f800000    # 1\.0f\s+(?:\.line \d+\s+)*iput v2, p0, LI27;->I:F",
                "    invoke-static {}, Lj$/media/IcsMediaConfig;->getRenderScale()F\n    move-result v2\n    iput v2, p0, LI27;->I:F",
                t,
                count=1,
            )
            if nt != t:
                open(i27_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    h27_smali = os.path.join(SMALI_ROOT, "smali", "H27.smali")
    if os.path.exists(h27_smali):
        t = open(h27_smali, "r", encoding="utf-8").read()
        if "scaleRectCopy" not in t:
            nt = t.replace(
                "    iget-object v2, v1, LI27;->G:Landroid/graphics/Rect;",
                "    iget-object v2, v1, LI27;->G:Landroid/graphics/Rect;\n"
                "    invoke-static {v2}, Lj$/media/IcsMediaConfig;->scaleRectCopy(Landroid/graphics/Rect;)Landroid/graphics/Rect;\n"
                "    move-result-object v2",
                1,
            )
            if nt != t:
                open(h27_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    pc6_smali = os.path.join(SMALI_ROOT, "smali_classes5", "PC6.smali")
    if os.path.exists(pc6_smali):
        t = open(pc6_smali, "r", encoding="utf-8").read()
        if "IcsMediaConfig;->scaleRect" not in t:
            nt = re.sub(
                r"(    iget-object v1, v0, LPC6;->O:Landroid/view/View;\s+(?:\.line \d+\s+)*invoke-virtual \{v1\}, Landroid/view/View;->getHeight\(\)I\s+(?:\.line \d+\s+)*move-result v17)",
                r"\1\n    invoke-static {v8}, Lj$/media/IcsMediaConfig;->scaleRect(Landroid/graphics/Rect;)V\n"
                r"    invoke-static {v3}, Lj$/media/IcsMediaConfig;->scaleRect(Landroid/graphics/Rect;)V\n"
                r"    invoke-static/range {v17 .. v17}, Lj$/media/IcsMediaConfig;->scalePx(I)I\n"
                r"    move-result v17",
                t,
                count=1,
            )
            if nt != t:
                open(pc6_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    # 10) TopToolbarSceneLayer (WE6) & StaticTabSceneLayer (zW5.1): scale compositor layer offsets & progress bar rects
    we6_smali = os.path.join(SMALI_ROOT, "smali_classes5", "WE6.smali")
    if os.path.exists(we6_smali):
        t = open(we6_smali, "r", encoding="utf-8").read()
        if "IcsMediaConfig;->scalePxF" not in t:
            nt = t.replace(
                "    invoke-static/range {v1 .. v14}, LJ/N;->VFFIIIIJOOOZZZ(FFIIIIJLjava/lang/Object;Ljava/lang/Object;Ljava/lang/Object;ZZZ)V",
                "    invoke-static {v1}, Lj$/media/IcsMediaConfig;->scalePxF(F)F\n"
                "    move-result v1\n"
                "    invoke-static {v2}, Lj$/media/IcsMediaConfig;->scalePxF(F)F\n"
                "    move-result v2\n"
                "    invoke-static/range {v1 .. v14}, LJ/N;->VFFIIIIJOOOZZZ(FFIIIIJLjava/lang/Object;Ljava/lang/Object;Ljava/lang/Object;ZZZ)V",
                1,
            )
            nt = nt.replace(
                "    iget-object v3, v0, LYx0;->a:Landroid/graphics/Rect;",
                "    iget-object v3, v0, LYx0;->a:Landroid/graphics/Rect;\n"
                "    invoke-static {v1}, Lj$/media/IcsMediaConfig;->scaleRectCopy(Landroid/graphics/Rect;)Landroid/graphics/Rect;\n"
                "    move-result-object v1\n"
                "    invoke-static {v2}, Lj$/media/IcsMediaConfig;->scaleRectCopy(Landroid/graphics/Rect;)Landroid/graphics/Rect;\n"
                "    move-result-object v2\n"
                "    invoke-static {v3}, Lj$/media/IcsMediaConfig;->scaleRectCopy(Landroid/graphics/Rect;)Landroid/graphics/Rect;\n"
                "    move-result-object v3",
                1,
            )
            nt = nt.replace(
                "    iget-object v12, v0, LYx0;->c:Landroid/graphics/Rect;",
                "    iget-object v12, v0, LYx0;->c:Landroid/graphics/Rect;\n"
                "    invoke-static {v12}, Lj$/media/IcsMediaConfig;->scaleRectCopy(Landroid/graphics/Rect;)Landroid/graphics/Rect;\n"
                "    move-result-object v12",
                1,
            )
            nt = nt.replace(
                "    iget v1, v0, LYx0;->h:F",
                "    iget v1, v0, LYx0;->h:F\n"
                "    invoke-static {v1}, Lj$/media/IcsMediaConfig;->scalePxF(F)F\n"
                "    move-result v1",
                1,
            )
            if nt != t:
                open(we6_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    zw5_smali = os.path.join(SMALI_ROOT, "smali_classes5", "zW5.1.smali")
    if os.path.exists(zw5_smali):
        t = open(zw5_smali, "r", encoding="utf-8").read()
        if "IcsMediaConfig;->scalePxF" not in t:
            nt = t.replace(
                "    invoke-static/range {v2 .. v10}, LJ/N;->VFFIIJOOZ(FFIIJLjava/lang/Object;Ljava/lang/Object;Z)V",
                "    invoke-static {v2}, Lj$/media/IcsMediaConfig;->scalePxF(F)F\n"
                "    move-result v2\n"
                "    invoke-static {v3}, Lj$/media/IcsMediaConfig;->scalePxF(F)F\n"
                "    move-result v3\n"
                "    invoke-static/range {v2 .. v10}, LJ/N;->VFFIIJOOZ(FFIIJLjava/lang/Object;Ljava/lang/Object;Z)V",
                1,
            )
            if nt != t:
                open(zw5_smali, "w", encoding="utf-8").write(nt)
                rs_count += 1

    if rs_count:
        print(f"  Applied 720p lightweight render-scaling hooks across {rs_count} smali files!")

    # API 15 UI fixes across smali (safe & idempotent in --quick mode):
    #  (a) GradientDrawable.<init>()V leaves mFillPaint = 0xFF000000 (solid black) on API 15 -> call setColor(0)!
    #      Fixes pitch-black Continue / Got it / Settings ButtonCompat pills!
    #  (b) PopupWindow.setBackgroundDrawable(null) uses PixelFormat.OPAQUE (solid black box behind IPH tooltips) ->
    #      route through AndroidIcsCompat.setBackgroundDrawable() which substitutes transparent ColorDrawable(0)!
    gd_files_fixed = 0
    pw_files_fixed = 0
    ui_scan = []
    for sub in ([] if QUICK else SUBDIRS):
        for dp, _, fns in os.walk(os.path.join(SMALI_ROOT, sub)):
            for fn in fns:
                if fn.endswith(".smali"):
                    ui_scan.append(os.path.join(dp, fn))
    def _patch_ics_ui_smali(fp):
        if "j$" in fp.split(os.sep):
            return (0, 0)
        t = open(fp, "r", encoding="utf-8").read()
        nt = t
        gd_h = 0
        pw_h = 0
        if "Landroid/graphics/drawable/GradientDrawable;-><init>()V" in nt and "initGradientDrawable" not in nt:
            nt2 = re.sub(
                r"(invoke-direct \{([vp]\d+)\}, Landroid/graphics/drawable/GradientDrawable;-><init>\(\)V)",
                r"\1\n    invoke-static {\2}, Lj$/AndroidIcsCompat;->initGradientDrawable(Landroid/graphics/drawable/GradientDrawable;)V",
                nt,
            )
            if nt2 != nt:
                nt = nt2
                gd_h = 1
        if "Landroid/widget/PopupWindow;->setBackgroundDrawable(Landroid/graphics/drawable/Drawable;)V" in nt:
            nt2 = re.sub(
                r"invoke-virtual(\s+\{[^}]+\}),\s*Landroid/widget/PopupWindow;->setBackgroundDrawable\(Landroid/graphics/drawable/Drawable;\)V",
                r"invoke-static\1, Lj$/AndroidIcsCompat;->setBackgroundDrawable(Landroid/widget/PopupWindow;Landroid/graphics/drawable/Drawable;)V",
                nt,
            )
            if nt2 != nt:
                nt = nt2
                pw_h = 1
        if "Landroid/graphics/drawable/GradientDrawable;->setCornerRadi" in nt:
            nt2 = re.sub(
                r"invoke-virtual(\s+\{[^}]+\}),\s*Landroid/graphics/drawable/GradientDrawable;->setCornerRadius\(F\)V",
                r"invoke-static\1, Lj$/AndroidIcsCompat;->setCornerRadius(Landroid/graphics/drawable/GradientDrawable;F)V",
                nt,
            )
            nt2 = re.sub(
                r"invoke-virtual(\s+\{[^}]+\}),\s*Landroid/graphics/drawable/GradientDrawable;->setCornerRadii\(\[F\)V",
                r"invoke-static\1, Lj$/AndroidIcsCompat;->setCornerRadii(Landroid/graphics/drawable/GradientDrawable;[F)V",
                nt2,
            )
            if nt2 != nt:
                nt = nt2
                gd_h = 1
        # Guard getSystemService(String) overrides (e.g. Gt0.smali, lS0.smali): NEVER intercept inside an override
        # because Android 4.2-4.4 framework ContextImpl calls outerContext.getSystemService("display")!
        if "getSystemService(Ljava/lang/String;)Ljava/lang/Object;" in nt:
            if ".method " in nt and re.search(r"^\.method\s+.*?\sgetSystemService\(Ljava/lang/String;\)Ljava/lang/Object;", nt, re.M):
                if "Lj$/AndroidMCompat;->getSystemService(Landroid/content/Context;Ljava/lang/String;)Ljava/lang/Object;" in nt:
                    nt2 = re.sub(
                        r"invoke-static(/range)?(\s+\{[^}]+\}),\s*Lj\$/AndroidMCompat;->getSystemService\(Landroid/content/Context;Ljava/lang/String;\)Ljava/lang/Object;",
                        r"invoke-virtual\1\2, Landroid/content/Context;->getSystemService(Ljava/lang/String;)Ljava/lang/Object;",
                        nt,
                    )
                    if nt2 != nt:
                        nt = nt2
                        pw_h = 1
            elif any(mk in nt for mk in ICS_SVC_MARKERS):
                nt2 = re.sub(
                    r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*L(?:android/content/Context|android/app/Activity|android/content/ContextWrapper|android/app/Application|android/app/Service|android/view/ContextThemeWrapper);->getSystemService\(Ljava/lang/String;\)Ljava/lang/Object;",
                    r"invoke-static\1\2, Lj$/AndroidMCompat;->getSystemService(Landroid/content/Context;Ljava/lang/String;)Ljava/lang/Object;",
                    nt,
                )
                if nt2 != nt:
                    nt = nt2
                    pw_h = 1
        if "Landroid/graphics/Canvas;->" in nt:
            # Guard ALL Android 4.0-4.2 GLES20Canvas UnsupportedOperationException methods (fixes TabThumbnailView / Tab Switcher!)
            canvas_subs = [
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->clipPath\(Landroid/graphics/Path;\)Z",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->clipPath(Landroid/graphics/Canvas;Landroid/graphics/Path;)Z"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->clipPath\(Landroid/graphics/Path;Landroid/graphics/Region\$Op;\)Z",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->clipPath(Landroid/graphics/Canvas;Landroid/graphics/Path;Landroid/graphics/Region$Op;)Z"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->clipRect\(FFFFLandroid/graphics/Region\$Op;\)Z",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->clipRect(Landroid/graphics/Canvas;FFFFLandroid/graphics/Region$Op;)Z"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->clipRect\(Landroid/graphics/Rect;Landroid/graphics/Region\$Op;\)Z",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->clipRect(Landroid/graphics/Canvas;Landroid/graphics/Rect;Landroid/graphics/Region$Op;)Z"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->clipRect\(Landroid/graphics/RectF;Landroid/graphics/Region\$Op;\)Z",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->clipRect(Landroid/graphics/Canvas;Landroid/graphics/RectF;Landroid/graphics/Region$Op;)Z"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->drawPicture\(Landroid/graphics/Picture;\)V",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->drawPicture(Landroid/graphics/Canvas;Landroid/graphics/Picture;)V"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->drawPicture\(Landroid/graphics/Picture;Landroid/graphics/Rect;\)V",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->drawPicture(Landroid/graphics/Canvas;Landroid/graphics/Picture;Landroid/graphics/Rect;)V"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->drawPicture\(Landroid/graphics/Picture;Landroid/graphics/RectF;\)V",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->drawPicture(Landroid/graphics/Canvas;Landroid/graphics/Picture;Landroid/graphics/RectF;)V"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->drawPosText\(Ljava/lang/String;\[FLandroid/graphics/Paint;\)V",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->drawPosText(Landroid/graphics/Canvas;Ljava/lang/String;[FLandroid/graphics/Paint;)V"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->drawPosText\(\[CII\[FLandroid/graphics/Paint;\)V",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->drawPosText(Landroid/graphics/Canvas;[CII[FLandroid/graphics/Paint;)V"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->drawTextOnPath\(Ljava/lang/String;Landroid/graphics/Path;FFLandroid/graphics/Paint;\)V",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->drawTextOnPath(Landroid/graphics/Canvas;Ljava/lang/String;Landroid/graphics/Path;FFLandroid/graphics/Paint;)V"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->drawTextOnPath\(\[CIILandroid/graphics/Path;FFLandroid/graphics/Paint;\)V",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->drawTextOnPath(Landroid/graphics/Canvas;[CIILandroid/graphics/Path;FFLandroid/graphics/Paint;)V"),
                (r"invoke-virtual(/range)?(\s+\{[^}]+\}),\s*Landroid/graphics/Canvas;->drawVertices\(Landroid/graphics/Canvas\$VertexMode;I\[FI\[FI\[II\[SIILandroid/graphics/Paint;\)V",
                 r"invoke-static\1\2, Lj$/AndroidIcsCompat;->drawVertices(Landroid/graphics/Canvas;Landroid/graphics/Canvas$VertexMode;I[FI[FI[II[SIILandroid/graphics/Paint;)V"),
            ]
            nt2 = nt
            for cp, cr in canvas_subs:
                nt2 = re.sub(cp, cr, nt2)
            if nt2 != nt:
                nt = nt2
                gd_h = 1
        if nt != t:
            open(fp, "w", encoding="utf-8").write(nt)
        return (gd_h, pw_h)
    with ThreadPoolExecutor(max_workers=12) as ex:
        for gdh, pwh in ex.map(_patch_ics_ui_smali, ui_scan):
            gd_files_fixed += gdh
            pw_files_fixed += pwh
    if gd_files_fixed or pw_files_fixed:
        print(f"  Applied API 15 UI hooks: GradientDrawable.setColor(0) in {gd_files_fixed} files, PopupWindow translucent bg in {pw_files_fixed} files!")

    # Litho Start Page / Discover Feed crash hardening (identical to KitKat port!)
    ch_smali = os.path.join(SMALI_ROOT, "smali_classes6", "com", "facebook", "litho", "ComponentHost.smali")
    if os.path.exists(ch_smali):
        t = open(ch_smali, "r", encoding="utf-8").read()
        if "kkClearLeftovers()V" not in t:
            clear_m = """
.method public final kkClearLeftovers()V
    .locals 2

    :goto_kk_rm
    invoke-virtual {p0}, Landroid/view/ViewGroup;->getChildCount()I
    move-result v0

    if-lez v0, :cond_kk_done

    add-int/lit8 v0, v0, -0x1
    invoke-virtual {p0, v0}, Landroid/view/ViewGroup;->getChildAt(I)Landroid/view/View;
    move-result-object v1

    if-eqz v1, :cond_kk_done

    invoke-virtual {p0, v1}, Lcom/facebook/litho/ComponentHost;->q(Landroid/view/View;)V
    goto :goto_kk_rm

    :cond_kk_done
    const/4 v0, 0x0

    new-instance v1, LPQ5;
    invoke-direct {v1, v0}, LPQ5;-><init>(Ljava/lang/Object;)V
    iput-object v1, p0, Lcom/facebook/litho/ComponentHost;->E:LPQ5;

    iput-object v0, p0, Lcom/facebook/litho/ComponentHost;->F:LPQ5;

    new-instance v1, LPQ5;
    invoke-direct {v1, v0}, LPQ5;-><init>(Ljava/lang/Object;)V
    iput-object v1, p0, Lcom/facebook/litho/ComponentHost;->G:LPQ5;

    iput-object v0, p0, Lcom/facebook/litho/ComponentHost;->H:LPQ5;

    new-instance v1, LPQ5;
    invoke-direct {v1, v0}, LPQ5;-><init>(Ljava/lang/Object;)V
    iput-object v1, p0, Lcom/facebook/litho/ComponentHost;->I:LPQ5;

    iput-object v0, p0, Lcom/facebook/litho/ComponentHost;->J:LPQ5;

    iget-object v1, p0, Lcom/facebook/litho/ComponentHost;->K:Ljava/util/ArrayList;
    if-eqz v1, :cond_kk_ret
    invoke-virtual {v1}, Ljava/util/ArrayList;->clear()V

    :cond_kk_ret
    return-void
.end method
"""
            open(ch_smali, "w", encoding="utf-8").write(t + clear_m)
            print("  Added ComponentHost.kkClearLeftovers() for safe Litho unmount recovery!")

    gh3_smali = os.path.join(SMALI_ROOT, "smali_classes6", "gH3.1.smali")
    if os.path.exists(gh3_smali):
        t = open(gh3_smali, "r", encoding="utf-8").read()
        nt = t
        if "cond_kk_parent_ok" not in nt:
            nt2 = re.sub(
                r"(invoke-virtual \{v2, v11, v12\}, LEY2;->j\(J\)I\s+(?:\.line \d+\s+)*move-result v5)",
                r"\1\n\n    if-gez v5, :cond_kk_parent_ok\n    const-wide/16 v13, 0x0\n    cmp-long v5, v11, v13\n    if-nez v5, :cond_kk_skip_mount\n    iget-object v5, v0, LgH3;->j:LU73;\n    invoke-virtual {v3, v11, v12, v5}, Lme3;->h(JLjava/lang/Object;)V\n    goto :cond_0\n    :cond_kk_skip_mount\n    return-void\n    :cond_kk_parent_ok",
                nt,
                count=1,
            )
            nt2 = re.sub(
                r"(invoke-virtual \{v3, v11, v12\}, Lme3;->b\(J\)Ljava/lang/Object;\s+(?:\.line \d+\s+)*move-result-object v2\s+(?:\.line \d+\s+)*move-object v5, v2\s+(?:\.line \d+\s+)*check-cast v5, Lcom/facebook/litho/ComponentHost;)",
                r"\1\n\n    if-nez v5, :cond_0\n    return-void",
                nt2,
                count=1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched gH3.m() against missing parent host (EY2.j == -1 -> AIOOBE)!")
        if "kkClearLeftovers" not in nt:
            nt2 = re.sub(
                r"(:cond_4\s+)iget-object v0, v0, LWG3;->d:LC25;[\s\S]*?Recursively unmounting items from a ComponentHost[\s\S]*?throw v0",
                r"\1invoke-virtual {v13}, Lcom/facebook/litho/ComponentHost;->kkClearLeftovers()V\n    goto :goto_3",
                nt,
                count=1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched gH3.y() leftover-items IllegalStateException -> kkClearLeftovers()!")
        if "invoke-virtual {v2, v9}, Lme3;->e(Ljava/lang/Object;)I" in nt and "if-ltz v6, :cond_9" not in nt:
            nt2 = re.sub(
                r"(invoke-virtual \{v2, v9\}, Lme3;->e\(Ljava/lang/Object;\)I\s+(?:\.line \d+\s+)*move-result v6)",
                r"\1\n\n    if-ltz v6, :cond_9",
                nt,
                count=1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched gH3.y() Lme3.e() index-not-found (-1) guard!")
        if '"Attempting to move MountItem from index: "' in nt:
            nt2 = re.sub(
                r"(:cond_19\s+:goto_6\s+)iget-object p1, v8, LWG3;->d:LC25;[\s\S]*?Attempting to move MountItem from index: [\s\S]*?throw v0",
                r"\1invoke-virtual {p0, v3, v2}, LgH3;->x(ILme3;)V\n    goto :goto_8",
                nt,
                count=1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched gH3.q() MountItem-move IllegalStateException -> safe unmount!")
        if nt != t:
            open(gh3_smali, "w", encoding="utf-8").write(nt)

    ct_smali = os.path.join(SMALI_ROOT, "smali_classes6", "com", "facebook", "litho", "ComponentTree.smali")
    if os.path.exists(ct_smali):
        t = open(ct_smali, "r", encoding="utf-8").read()
        nt = t
        if '"Suppressed Litho mount error"' not in nt:
            nt2 = re.sub(
                r"(:goto_2\s+):try_start_1\s+instance-of p2, p1, Lcom/facebook/litho/LithoMetadataExceptionWrapper;[\s\S]*?throw p1\s+:try_end_1\s+\.catchall \{:try_start_1 \.\. :try_end_1\} :catchall_0",
                r'\1const-string p2, "LithoCompat"\n    const-string v0, "Suppressed Litho mount error"\n    invoke-static {p2, v0, p1}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I\n    iget-object p1, v1, LU73;->k0:LgH3;\n    if-eqz p1, :goto_0\n    iput-boolean v4, p1, LgH3;->f:Z\n    iput-boolean v3, p1, LgH3;->e:Z\n    goto :goto_0',
                nt,
                count=1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched ComponentTree.t() to catch & recover from transient Litho mount exceptions!")
        # Give ComponentLayoutThread a 256KB Dalvik stack (default ICS 12KB stack causes StackOverflowError on Discover cards!)
        if "createBigStackLooper" not in nt:
            nt2 = re.sub(
                r'new-instance v2, Landroid/os/HandlerThread;[\s\S]*?const-string v3, "ComponentLayoutThread"[\s\S]*?invoke-virtual \{v2\}, Landroid/os/HandlerThread;->getLooper\(\)Landroid/os/Looper;\s+(?:\.line \d+\s+)*move-result-object v2',
                'const-string v3, "ComponentLayoutThread"\n    const/4 v4, 0x5\n    invoke-static {v3, v4}, Lj$/AndroidIcsCompat;->createBigStackLooper(Ljava/lang/String;I)Landroid/os/Looper;\n    move-result-object v2',
                nt,
                count=1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched ComponentTree ComponentLayoutThread -> 256KB big-stack Looper for ICS Dalvik!")
        # Also catch StackOverflowError/Error in ComponentTree.f() :goto_10 instead of crashing main thread!
        if '"Suppressed Litho async layout error"' not in nt:
            nt2 = re.sub(
                r"(:goto_10\s+:try_start_e\s+invoke-virtual \{p1\}, Ljava/lang/Throwable;->getCause\(\)Ljava/lang/Throwable;\s+(?:\.line \d+\s+)*move-result-object p2\s+(?:\.line \d+\s+)*instance-of v0, p2, Ljava/lang/RuntimeException;\s+(?:\.line \d+\s+)*if-eqz v0, :cond_18\s+(?:\.line \d+\s+)*check-cast p2, Ljava/lang/RuntimeException;\s+(?:\.line \d+\s+)*throw p2\s+(?:\.line \d+\s+)*:cond_18\s+)new-instance p2, Ljava/lang/RuntimeException;[\s\S]*?throw p2",
                r'\1const-string p2, "LithoCompat"\n    const-string v0, "Suppressed Litho async layout error"\n    invoke-static {p2, v0, p1}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I\n    if-eqz v9, :cond_ics_f_ret\n    invoke-static {v9}, Ly73;->b(Lss4;)V\n    :cond_ics_f_ret\n    const/4 p2, 0x0\n    return-object p2',
                nt,
                count=1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched ComponentTree.f() to recover gracefully if async layout throws StackOverflowError!")
            # Offload ComponentTree.f() main-thread FutureTask.run() onto 256KB-stack worker thread
        # (Android 4.0 Dalvik main thread has only a 12KB-16KB stack and is already 45 frames deep in View.measure!)
        if "runFutureTaskOnBigStack" not in nt:
            nt2 = nt.replace(
                "    invoke-virtual {v0}, Ljava/util/concurrent/FutureTask;->run()V",
                "    invoke-static {v0}, Lj$/AndroidIcsCompat;->runFutureTaskOnBigStack(Ljava/util/concurrent/FutureTask;)V",
                1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched ComponentTree.f() FutureTask.run() -> 256KB big-stack executor for ICS Dalvik!")
        # Also prevent ComponentTree.e() from crashing with IllegalStateException if LayoutState is ever null
        if '"Suppressed null LayoutState"' not in nt:
            nt2 = re.sub(
                r"new-instance v2, Ljava/lang/IllegalStateException;\s+(?:\.line \d+\s+)*invoke-direct \{v2, v0\}, Ljava/lang/IllegalStateException;-><init>\(Ljava/lang/String;\)V\s+(?:\.line \d+\s+)*throw v2",
                'const-string v2, "LithoCompat"\n    invoke-static {v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I\n    return-void',
                nt,
                count=1,
            )
            if nt2 != nt:
                nt = nt2
                print("  Patched ComponentTree.e() null-LayoutState IllegalStateException -> safe return!")
        if nt != t:
            open(ct_smali, "w", encoding="utf-8").write(nt)

    # Give SectionChangeSetThread (oo5.2.smali) & RxThreadFactory (Va5.1.smali, Wa5.1.smali) 256KB Dalvik stacks!
    oo5_smali = os.path.join(SMALI_ROOT, "smali_classes6", "oo5.2.smali")
    if os.path.exists(oo5_smali):
        t = open(oo5_smali, "r", encoding="utf-8").read()
        if "createBigStackLooper" not in t:
            nt = re.sub(
                r'new-instance v2, Landroid/os/HandlerThread;[\s\S]*?const-string v4, "SectionChangeSetThread"[\s\S]*?invoke-virtual \{v2\}, Landroid/os/HandlerThread;->getLooper\(\)Landroid/os/Looper;\s+(?:\.line \d+\s+)*move-result-object v2',
                'const-string v4, "SectionChangeSetThread"\n    invoke-static {v4, v3}, Lj$/AndroidIcsCompat;->createBigStackLooper(Ljava/lang/String;I)Landroid/os/Looper;\n    move-result-object v2',
                t,
                count=1,
            )
            if nt != t:
                open(oo5_smali, "w", encoding="utf-8").write(nt)
                print("  Patched oo5.2.smali SectionChangeSetThread -> 256KB big-stack Looper for ICS Dalvik!")

    va5_smali = os.path.join(SMALI_ROOT, "smali_classes6", "Va5.1.smali")
    if os.path.exists(va5_smali):
        t = open(va5_smali, "r", encoding="utf-8").read()
        if "0x40000" not in t:
            nt = (
                '.class public final LVa5;\n'
                '.super Ljava/lang/Thread;\n'
                '.source "chromium-Monochrome.aab-stable-720418026"\n\n'
                '.method public constructor <init>(Ljava/lang/Runnable;Ljava/lang/String;)V\n'
                '    .locals 6\n\n'
                '    const/4 v1, 0x0\n'
                '    const-wide/32 v4, 0x40000\n'
                '    move-object v0, p0\n'
                '    move-object v2, p1\n'
                '    move-object v3, p2\n'
                '    invoke-direct/range {v0 .. v5}, Ljava/lang/Thread;-><init>(Ljava/lang/ThreadGroup;Ljava/lang/Runnable;Ljava/lang/String;J)V\n'
                '    return-void\n'
                '.end method\n'
            )
            open(va5_smali, "w", encoding="utf-8").write(nt)
            print("  Patched Va5.1.smali (RxThreadFactory Thread) -> 256KB Dalvik stack!")

    wa5_smali = os.path.join(SMALI_ROOT, "smali_classes6", "Wa5.1.smali")
    if os.path.exists(wa5_smali):
        t = open(wa5_smali, "r", encoding="utf-8").read()
        if "newBigStackThread" not in t:
            nt = re.sub(
                r"new-instance v1, Ljava/lang/Thread;\s+(?:\.line \d+\s+)*invoke-direct \{v1, p1, v0\}, Ljava/lang/Thread;-><init>\(Ljava/lang/Runnable;Ljava/lang/String;\)V",
                "invoke-static {p1, v0}, Lj$/AndroidIcsCompat;->newBigStackThread(Ljava/lang/Runnable;Ljava/lang/String;)Ljava/lang/Thread;\n    move-result-object v1",
                t,
                count=1,
            )
            if nt != t:
                open(wa5_smali, "w", encoding="utf-8").write(nt)
                print("  Patched Wa5.1.smali (RxThreadFactory) -> 256KB Dalvik stack!")

    # =========================================================================
    # Exhaustive API 21-26 bytecode audit crash-bomb fixes (Android 4.0-7.1)
    # =========================================================================
    # A1. ea7.1.smali: ApplicationInfo.storageUuid (API 26+) -> AndroidMCompat.UUID_DEFAULT
    ea7_smali = os.path.join(SMALI_ROOT, "smali", "ea7.1.smali")
    if os.path.exists(ea7_smali):
        t = open(ea7_smali, "r", encoding="utf-8").read()
        old = "    iget-object v3, v3, Landroid/content/pm/ApplicationInfo;->storageUuid:Ljava/util/UUID;"
        if old in t:
            open(ea7_smali, "w", encoding="utf-8").write(
                t.replace(old, "    sget-object v3, Lj$/AndroidMCompat;->UUID_DEFAULT:Ljava/util/UUID;")
            )
            print("  Patched ea7.1.smali ApplicationInfo.storageUuid (API 26+) -> UUID_DEFAULT!")

    # A2. lq.3.smali: Paint.getFontVariationSettings() (API 26+) -> AndroidMCompat.getFontVariationSettings(Paint)
    lq3_smali = os.path.join(SMALI_ROOT, "smali", "lq.3.smali")
    if os.path.exists(lq3_smali):
        t = open(lq3_smali, "r", encoding="utf-8").read()
        old = "    invoke-virtual {v6}, Landroid/graphics/Paint;->getFontVariationSettings()Ljava/lang/String;"
        if old in t:
            open(lq3_smali, "w", encoding="utf-8").write(
                t.replace(old, "    invoke-static {v6}, Lj$/AndroidMCompat;->getFontVariationSettings(Landroid/graphics/Paint;)Ljava/lang/String;")
            )
            print("  Patched lq.3.smali Paint.getFontVariationSettings() (API 26+) -> AndroidMCompat!")

    # A3. vn1.smali: Notification.audioAttributes:Lj$/media/AudioAttributes; (type mismatch/missing field) -> nop
    vn1_smali = os.path.join(SMALI_ROOT, "smali", "vn1.smali")
    if os.path.exists(vn1_smali):
        t = open(vn1_smali, "r", encoding="utf-8").read()
        old = "    iput-object v0, v11, Landroid/app/Notification;->audioAttributes:Lj$/media/AudioAttributes;"
        if old in t:
            open(vn1_smali, "w", encoding="utf-8").write(t.replace(old, "    nop"))
            print("  Patched vn1.smali Notification.audioAttributes NoSuchFieldError -> nop!")

    # A4. ViewPager2$SavedState.smali: BaseSavedState(Parcel, ClassLoader) (API 24+) -> BaseSavedState(Parcel)
    vp2_smali = os.path.join(SMALI_ROOT, "smali_classes5", "androidx", "viewpager2", "widget", "ViewPager2$SavedState.smali")
    if os.path.exists(vp2_smali):
        t = open(vp2_smali, "r", encoding="utf-8").read()
        nt = t.replace(
            "invoke-direct {p0, p1, p2}, Landroid/view/View$BaseSavedState;-><init>(Landroid/os/Parcel;Ljava/lang/ClassLoader;)V",
            "invoke-direct {p0, p1}, Landroid/view/View$BaseSavedState;-><init>(Landroid/os/Parcel;)V",
        ).replace(
            "invoke-direct/range {p0 .. p2}, Landroid/view/View$BaseSavedState;-><init>(Landroid/os/Parcel;Ljava/lang/ClassLoader;)V",
            "invoke-direct {p0, p1}, Landroid/view/View$BaseSavedState;-><init>(Landroid/os/Parcel;)V",
        )
        if nt != t:
            open(vp2_smali, "w", encoding="utf-8").write(nt)
            print("  Patched ViewPager2$SavedState BaseSavedState(Parcel, ClassLoader) -> API 1 BaseSavedState(Parcel)!")

    # A5. Ip.1.smali: EditorInfo.contentMimeTypes (API 25+) + requestDragAndDropPermissions (API 24+)
    ip1_smali = os.path.join(SMALI_ROOT, "smali", "Ip.1.smali")
    if os.path.exists(ip1_smali):
        t = open(ip1_smali, "r", encoding="utf-8").read()
        nt = t.replace(
            "    iput-object v1, p1, Landroid/view/inputmethod/EditorInfo;->contentMimeTypes:[Ljava/lang/String;",
            "    invoke-static {p1, v1}, Lj$/AndroidIcsCompat;->setEditorContentMimeTypes(Landroid/view/inputmethod/EditorInfo;[Ljava/lang/String;)V",
        ).replace(
            "    invoke-virtual {v0, p1}, Landroid/app/Activity;->requestDragAndDropPermissions(Landroid/view/DragEvent;)Landroid/view/DragAndDropPermissions;",
            "    invoke-static {v0, p1}, Lj$/AndroidIcsCompat;->requestDragAndDropPermissions(Landroid/app/Activity;Landroid/view/DragEvent;)Ljava/lang/Object;",
        )
        if nt != t:
            open(ip1_smali, "w", encoding="utf-8").write(nt)
            print("  Patched Ip.1.smali EditorInfo.contentMimeTypes & requestDragAndDropPermissions!")

    # A6. kO5.smali: ApplicationInfo.deviceProtectedDataDir (API 24+) -> AndroidIcsCompat.getDeviceProtectedDataDir
    ko5_smali = os.path.join(SMALI_ROOT, "smali", "kO5.smali")
    if os.path.exists(ko5_smali):
        t = open(ko5_smali, "r", encoding="utf-8").read()
        old = "    iget-object v0, v0, Landroid/content/pm/ApplicationInfo;->deviceProtectedDataDir:Ljava/lang/String;"
        if old in t:
            open(ko5_smali, "w", encoding="utf-8").write(
                t.replace(old, "    invoke-static {v0}, Lj$/AndroidIcsCompat;->getDeviceProtectedDataDir(Landroid/content/pm/ApplicationInfo;)Ljava/lang/String;\n    move-result-object v0")
            )
            print("  Patched kO5.smali ApplicationInfo.deviceProtectedDataDir (API 24+) -> AndroidIcsCompat!")

    # A7. DeviceInfo.smali: FeatureInfo.version (API 24+) -> AndroidIcsCompat.getFeatureInfoVersion
    di_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "base", "DeviceInfo.smali")
    if os.path.exists(di_smali):
        t = open(di_smali, "r", encoding="utf-8").read()
        old = "    iget v1, v4, Landroid/content/pm/FeatureInfo;->version:I"
        if old in t:
            open(di_smali, "w", encoding="utf-8").write(
                t.replace(old, "    invoke-static {v4}, Lj$/AndroidIcsCompat;->getFeatureInfoVersion(Landroid/content/pm/FeatureInfo;)I\n    move-result v1")
            )
            print("  Patched DeviceInfo.smali FeatureInfo.version (API 24+) -> AndroidIcsCompat!")

    # A8. HN.smali, Wn0.1.smali, CompositorViewHolder.smali: guard API 24 requestDragAndDropPermissions with SDK_INT >= 24
    hn_smali = os.path.join(SMALI_ROOT, "smali", "HN.smali")
    if os.path.exists(hn_smali):
        t = open(hn_smali, "r", encoding="utf-8").read()
        old = "    invoke-virtual {v1, p1}, Landroid/app/Activity;->requestDragAndDropPermissions(Landroid/view/DragEvent;)Landroid/view/DragAndDropPermissions;"
        if old in t and "add-int/lit8 v2, v2, -0x18" not in t:
            rep = (
                "    sget v2, Landroid/os/Build$VERSION;->SDK_INT:I\n"
                "    add-int/lit8 v2, v2, -0x18\n"
                "    if-ltz v2, :cond_2\n"
                + old
            )
            open(hn_smali, "w", encoding="utf-8").write(t.replace(old, rep, 1))
            print("  Patched HN.smali requestDragAndDropPermissions -> SDK_INT >= 24 guard!")

    wn0_smali = os.path.join(SMALI_ROOT, "smali_classes5", "Wn0.1.smali")
    if os.path.exists(wn0_smali):
        t = open(wn0_smali, "r", encoding="utf-8").read()
        old = ".method public final c(Landroid/view/DragEvent;)Landroid/view/DragAndDropPermissions;\n    .locals 2\n"
        if old in t and ":cond_ics_dnd_ok" not in t:
            rep = (
                old
                + "\n    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n"
                + "    add-int/lit8 v0, v0, -0x18\n"
                + "    if-gez v0, :cond_ics_dnd_ok\n"
                + "    const/4 p1, 0x0\n"
                + "    return-object p1\n"
                + "    :cond_ics_dnd_ok\n"
            )
            open(wn0_smali, "w", encoding="utf-8").write(t.replace(old, rep, 1))
            print("  Patched Wn0.1.smali requestDragAndDropPermissions -> SDK_INT >= 24 guard!")

    cvh_smali = os.path.join(SMALI_ROOT, "smali_classes5", "org", "chromium", "chrome", "browser", "compositor", "CompositorViewHolder.smali")
    if os.path.exists(cvh_smali):
        t = open(cvh_smali, "r", encoding="utf-8").read()
        if ":cond_ics_skip_dnd" not in t:
            nt = re.sub(
                r"(    iget-object v1, p0, Lorg/chromium/chrome/browser/compositor/CompositorViewHolder;->J:Landroid/app/Activity;\s+(?:\.line \d+\s+)*invoke-virtual \{v1, p1\}, Landroid/app/Activity;->requestDragAndDropPermissions\(Landroid/view/DragEvent;\)Landroid/view/DragAndDropPermissions;\s+(?:\.line \d+\s+)*move-result-object v1\s+(?:\.line \d+\s+)*iput-object v1, p0, Lorg/chromium/chrome/browser/compositor/CompositorViewHolder;->u0:Landroid/view/DragAndDropPermissions;)",
                "    sget v1, Landroid/os/Build$VERSION;->SDK_INT:I\n    add-int/lit8 v1, v1, -0x18\n    if-ltz v1, :cond_ics_skip_dnd\n\\1\n    :cond_ics_skip_dnd",
                t,
                count=1,
            )
            if nt != t:
                open(cvh_smali, "w", encoding="utf-8").write(nt)
                print("  Patched CompositorViewHolder.smali requestDragAndDropPermissions -> SDK_INT >= 24 guard!")

    # A9. y72.smali: guard API 26 PictureInPictureParams$Builder & setPictureInPictureParams with SDK_INT >= 26
    y72_smali = os.path.join(SMALI_ROOT, "smali_classes5", "y72.smali")
    if os.path.exists(y72_smali):
        t = open(y72_smali, "r", encoding="utf-8").read()
        old = "    new-instance v1, Landroid/app/PictureInPictureParams$Builder;"
        if old in t and ":cond_ics_pip_ok" not in t:
            rep = (
                "    sget v1, Landroid/os/Build$VERSION;->SDK_INT:I\n"
                "    const/16 v2, 0x1a\n"
                "    if-ge v1, v2, :cond_ics_pip_ok\n"
                "    return-void\n"
                "    :cond_ics_pip_ok\n"
                + old
            )
            open(y72_smali, "w", encoding="utf-8").write(t.replace(old, rep, 1))
            print("  Patched y72.smali PictureInPictureParams (API 26+) -> SDK_INT >= 26 guard!")

    # A10. Um0.1.smali: guard API 21 BluetoothAdapter.getBluetoothLeScanner() with SDK_INT >= 21
    um0_smali = os.path.join(SMALI_ROOT, "smali", "Um0.1.smali")
    if os.path.exists(um0_smali):
        t = open(um0_smali, "r", encoding="utf-8").read()
        old = "    iget-object v1, v0, Lorg/chromium/device/bluetooth/wrapper/BluetoothAdapterWrapper;->a:Landroid/bluetooth/BluetoothAdapter;"
        if old in t and ":cond_ics_ble_ok" not in t:
            rep = (
                "    sget v1, Landroid/os/Build$VERSION;->SDK_INT:I\n"
                "    const/16 v2, 0x15\n"
                "    if-ge v1, v2, :cond_ics_ble_ok\n"
                "    goto :goto_0\n"
                "    :cond_ics_ble_ok\n"
                + old
            )
            open(um0_smali, "w", encoding="utf-8").write(t.replace(old, rep, 1))
            print("  Patched Um0.1.smali getBluetoothLeScanner() (API 21+) -> SDK_INT >= 21 guard!")

    # A11. N91.smali & U91.smali: guard AudioTrack OnRoutingChangedListener with SDK_INT >= 26
    #      (API 24-25 also avoids LP91 AudioRouting.getRoutedDevice()Lj$/media/AudioDeviceInfo; NoSuchMethodError!)
    n91_smali = os.path.join(SMALI_ROOT, "smali_classes6", "N91.smali")
    if os.path.exists(n91_smali):
        t = open(n91_smali, "r", encoding="utf-8").read()
        nt = t
        old = "    new-instance p2, LP91;"
        if old in nt and ":cond_ics_audiorouting_ok" not in nt:
            rep = (
                "    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n"
                "    add-int/lit8 v0, v0, -0x1a\n"
                "    if-gez v0, :cond_ics_audiorouting_ok\n"
                "    return-void\n"
                "    :cond_ics_audiorouting_ok\n"
                + old
            )
            nt = nt.replace(old, rep, 1)
        nt = nt.replace(
            "    add-int/lit8 v0, v0, -0x18\n    if-gez v0, :cond_ics_audiorouting_ok",
            "    add-int/lit8 v0, v0, -0x1a\n    if-gez v0, :cond_ics_audiorouting_ok",
        )
        if nt != t:
            open(n91_smali, "w", encoding="utf-8").write(nt)
            print("  Patched N91.smali AudioTrack.addOnRoutingChangedListener -> SDK_INT >= 26 guard!")

    # A12. fm0.2.smali (ChromeBaseAppCompatActivity.P1 / onConfigurationChanged):
    #      Configuration.colorMode is API 26+ -> instant FATAL NoSuchFieldError on EVERY screen rotation on Android 4.0-7.1!
    fm0_smali = os.path.join(SMALI_ROOT, "smali_classes5", "fm0.2.smali")
    if os.path.exists(fm0_smali):
        t = open(fm0_smali, "r", encoding="utf-8").read()
        old = "    iget v0, p1, Landroid/content/res/Configuration;->colorMode:I"
        if old in t and "const/16 v2, 0x1a\n    if-lt v0, v2, :cond_9" not in t:
            rep = (
                "    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I\n"
                "    const/16 v2, 0x1a\n"
                "    if-lt v0, v2, :cond_9\n"
                + old
            )
            open(fm0_smali, "w", encoding="utf-8").write(t.replace(old, rep, 1))
            print("  Patched fm0.2.smali Configuration.colorMode (API 26+) -> fixes screen rotation crash on Android 4.0-7.1!")

    # A13. Bl1.1.smali: Notification.audioAttributes:Lj$/media/AudioAttributes; -> nop (fixes notification NoSuchFieldError!)
    bl1_smali = os.path.join(SMALI_ROOT, "smali_classes5", "Bl1.1.smali")
    if os.path.exists(bl1_smali):
        t = open(bl1_smali, "r", encoding="utf-8").read()
        old = "    iput-object v3, v2, Landroid/app/Notification;->audioAttributes:Lj$/media/AudioAttributes;"
        if old in t:
            open(bl1_smali, "w", encoding="utf-8").write(t.replace(old, "    nop"))
            print("  Patched Bl1.1.smali Notification.audioAttributes NoSuchFieldError -> nop!")

    # A14. Xt5.1.smali: Context.bindServiceAsUser(..., Lj$/os/UserHandle;) -> standard Context.bindService()
    xt5_smali = os.path.join(SMALI_ROOT, "smali_classes6", "Xt5.1.smali")
    if os.path.exists(xt5_smali):
        t = open(xt5_smali, "r", encoding="utf-8").read()
        old = "    invoke-virtual {p0, p1, p2, p3, p4}, Landroid/content/Context;->bindServiceAsUser(Landroid/content/Intent;Landroid/content/ServiceConnection;ILj$/os/UserHandle;)Z"
        if old in t:
            open(xt5_smali, "w", encoding="utf-8").write(
                t.replace(old, "    invoke-virtual {p0, p1, p2, p3}, Landroid/content/Context;->bindService(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z")
            )
            print("  Patched Xt5.1.smali bindServiceAsUser(Lj$/os/UserHandle) -> Context.bindService()!")

    u91_smali = os.path.join(SMALI_ROOT, "smali_classes6", "U91.smali")
    if os.path.exists(u91_smali):
        t = open(u91_smali, "r", encoding="utf-8").read()
        if ":cond_ics_skip_routing" not in t:
            nt = re.sub(
                r"(    check-cast v6, Landroid/media/AudioRouting\$OnRoutingChangedListener;\s+(?:\.line \d+\s+)*invoke-virtual \{v6\}, Ljava/lang/Object;->getClass\(\)Ljava/lang/Class;\s+(?:\.line \d+\s+)*invoke-virtual \{v5, v6\}, Landroid/media/AudioTrack;->removeOnRoutingChangedListener\(Landroid/media/AudioRouting\$OnRoutingChangedListener;\)V)",
                "    if-eqz v6, :cond_ics_skip_routing\n\\1\n    :cond_ics_skip_routing",
                t,
                count=1,
            )
            if nt != t:
                open(u91_smali, "w", encoding="utf-8").write(nt)
                print("  Patched U91.smali AudioTrack.removeOnRoutingChangedListener -> null/API 24 guard!")

    # =========================================================================
    # Material 3 Settings Containment UI hooks (GF4, LF4, DF4)
    # =========================================================================
    gf4_smali = os.path.join(SMALI_ROOT, "smali_classes5", "GF4.smali")
    if os.path.exists(gf4_smali):
        t = open(gf4_smali, "r", encoding="utf-8").read()
        old = "    iput-object p1, p0, LGF4;->G0:Landroidx/recyclerview/widget/RecyclerView;"
        if old in t and "styleSettingsRecyclerView" not in t:
            rep = old + "\n    invoke-static {p1}, Lj$/AndroidIcsCompat;->styleSettingsRecyclerView(Landroid/view/View;)V"
            open(gf4_smali, "w", encoding="utf-8").write(t.replace(old, rep, 1))
            print("  Patched GF4.z1() -> AndroidIcsCompat.styleSettingsRecyclerView()!")

    lf4_smali = os.path.join(SMALI_ROOT, "smali_classes5", "LF4.smali")
    if os.path.exists(lf4_smali):
        t = open(lf4_smali, "r", encoding="utf-8").read()
        if "styleSettingsPreferenceRow" not in t:
            nt = re.sub(
                r"(\.method public final A\(LFY4;I\)V\s+\.locals )4(\s+[\s\S]*?)(    invoke-virtual \{p2, p1\}, Landroidx/preference/Preference;->v\(LQF4;\)V)",
                r"\g<1>5\n    move v4, p2\g<2>\g<3>\n\n    iget-object v0, p1, LFY4;->E:Landroid/view/View;\n    iget-object v1, p0, LLF4;->J:Ljava/util/ArrayList;\n    invoke-static {v0, v4, v1}, Lj$/AndroidIcsCompat;->styleSettingsPreferenceRow(Landroid/view/View;ILjava/util/List;)V",
                t,
                count=1,
            )
            if nt != t:
                open(lf4_smali, "w", encoding="utf-8").write(nt)
                print("  Patched LF4.A() -> AndroidIcsCompat.styleSettingsPreferenceRow() (M3 rounded cards)!")

    df4_smali = os.path.join(SMALI_ROOT, "smali_classes5", "DF4.smali")
    if os.path.exists(df4_smali):
        t = open(df4_smali, "r", encoding="utf-8").read()
        nt = t
        if "getSettingsItemOffsets" not in nt:
            nt = re.sub(
                r"\.method public final f\(Landroid/graphics/Rect;Landroid/view/View;Landroidx/recyclerview/widget/RecyclerView;LCY4;\)V[\s\S]*?\.end method",
                (
                    ".method public final f(Landroid/graphics/Rect;Landroid/view/View;Landroidx/recyclerview/widget/RecyclerView;LCY4;)V\n"
                    "    .locals 2\n\n"
                    "    iget-object v0, p3, Landroidx/recyclerview/widget/RecyclerView;->Q:LcY4;\n"
                    "    instance-of v1, v0, LLF4;\n"
                    "    if-eqz v1, :cond_ics_div_fb\n"
                    "    check-cast v0, LLF4;\n"
                    "    iget-object v0, v0, LLF4;->J:Ljava/util/ArrayList;\n"
                    "    invoke-static {p2}, Landroidx/recyclerview/widget/RecyclerView;->N(Landroid/view/View;)I\n"
                    "    move-result v1\n"
                    "    invoke-static {p1, p2, v1, v0}, Lj$/AndroidIcsCompat;->getSettingsItemOffsets(Landroid/graphics/Rect;Landroid/view/View;ILjava/util/List;)V\n"
                    "    return-void\n\n"
                    "    :cond_ics_div_fb\n"
                    "    invoke-virtual {p0, p2, p3}, LDF4;->i(Landroid/view/View;Landroidx/recyclerview/widget/RecyclerView;)Z\n"
                    "    move-result p2\n"
                    "    if-eqz p2, :cond_0\n"
                    "    iget p2, p0, LDF4;->F:I\n"
                    "    iput p2, p1, Landroid/graphics/Rect;->bottom:I\n"
                    "    :cond_0\n"
                    "    return-void\n"
                    ".end method"
                ),
                nt,
                count=1,
            )
        if ":cond_ics_div_orig" not in nt:
            old_h = ".method public final h(Landroid/graphics/Canvas;Landroidx/recyclerview/widget/RecyclerView;)V\n    .locals 7\n"
            if old_h in nt:
                nt = nt.replace(
                    old_h,
                    old_h
                    + "\n    iget-object v0, p2, Landroidx/recyclerview/widget/RecyclerView;->Q:LcY4;\n"
                    + "    instance-of v0, v0, LLF4;\n"
                    + "    if-eqz v0, :cond_ics_div_orig\n"
                    + "    return-void\n"
                    + "    :cond_ics_div_orig\n",
                    1,
                )
        if nt != t:
            open(df4_smali, "w", encoding="utf-8").write(nt)
            print("  Patched DF4.f() & DF4.h() -> Material 3 Settings Containment card spacing & zero boxy dividers!")

    # Also suppress Chrome's PaddedItemDecorationWithDivider (k74.smali) full-width horizontal lines on LLF4 Settings lists!
    k74_smali = os.path.join(SMALI_ROOT, "smali_classes5", "k74.smali")
    if os.path.exists(k74_smali):
        t = open(k74_smali, "r", encoding="utf-8").read()
        nt = t
        if ":cond_ics_k74_orig" not in nt:
            old_g = ".method public final g(Landroid/graphics/Canvas;Landroidx/recyclerview/widget/RecyclerView;)V\n    .locals 11\n"
            if old_g in nt:
                nt = nt.replace(
                    old_g,
                    old_g
                    + "\n    iget-object v0, p2, Landroidx/recyclerview/widget/RecyclerView;->Q:LcY4;\n"
                    + "    instance-of v0, v0, LLF4;\n"
                    + "    if-eqz v0, :cond_ics_k74_orig\n"
                    + "    return-void\n"
                    + "    :cond_ics_k74_orig\n",
                    1,
                )
        if ":cond_ics_k74_f_orig" not in nt:
            old_f_div = "    invoke-virtual {p0, p2, p3}, Lk74;->i(Landroid/view/View;Landroidx/recyclerview/widget/RecyclerView;)Z"
            if old_f_div in nt:
                nt = nt.replace(
                    old_f_div,
                    "    iget-object p4, p3, Landroidx/recyclerview/widget/RecyclerView;->Q:LcY4;\n"
                    + "    instance-of p4, p4, LLF4;\n"
                    + "    if-eqz p4, :cond_ics_k74_f_orig\n"
                    + "    return-void\n"
                    + "    :cond_ics_k74_f_orig\n"
                    + old_f_div,
                    1,
                )
        if nt != t:
            open(k74_smali, "w", encoding="utf-8").write(nt)
            print("  Patched k74.f() & k74.g() (PaddedItemDecorationWithDivider) -> zero edge-to-edge dividers on Settings cards!")

    # =========================================================================
    # YouTube Background Playback hooks (WebContentsImpl.O1 + WebContentsObserverProxy)
    # =========================================================================
    wc_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "content", "browser", "webcontents", "WebContentsImpl.smali")
    if os.path.exists(wc_smali):
        t = open(wc_smali, "r", encoding="utf-8").read()
        if "onWebContentsVisibility" not in t:
            nt = re.sub(
                r"(\.method public final O1\(I\)V[\s\S]*?:cond_1\s+)(iget-wide v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsImpl;->F:J)",
                r"\1invoke-static {p0, p1}, Lj$/media/IcsMediaConfig;->onWebContentsVisibility(Ljava/lang/Object;I)Z\n    move-result v0\n    if-eqz v0, :cond_ics_vis_ok\n    return-void\n\n    :cond_ics_vis_ok\n    \2",
                t,
                count=1,
            )
            if nt != t:
                open(wc_smali, "w", encoding="utf-8").write(nt)
                print("  Patched WebContentsImpl.O1(I) -> IcsMediaConfig.onWebContentsVisibility() (YouTube background play)!")

    wcop_smali = os.path.join(SMALI_ROOT, "smali", "org", "chromium", "content", "browser", "webcontents", "WebContentsObserverProxy.smali")
    if os.path.exists(wcop_smali):
        t = open(wcop_smali, "r", encoding="utf-8").read()
        nt = t
        if "mIcsWc" not in nt:
            nt = nt.replace(
                ".field public H:I\n",
                ".field public H:I\n\n.field public mIcsWc:Ljava/lang/ref/WeakReference;\n",
                1,
            )
            nt = nt.replace(
                "    invoke-direct {p0}, Lb87;-><init>()V\n",
                "    invoke-direct {p0}, Lb87;-><init>()V\n\n    new-instance v0, Ljava/lang/ref/WeakReference;\n    invoke-direct {v0, p1}, Ljava/lang/ref/WeakReference;-><init>(Ljava/lang/Object;)V\n    iput-object v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsObserverProxy;->mIcsWc:Ljava/lang/ref/WeakReference;\n",
                1,
            )
        # Ensure primaryMainDocumentElementAvailable does NOT inject javascript: before load completes
        nt = re.sub(
            r"(\.method public final primaryMainDocumentElementAvailable\(\)V[\s\S]*?)    iget-object v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsObserverProxy;->mIcsWc:Ljava/lang/ref/WeakReference;\n    invoke-static \{v0\}, Lj\$/media/IcsMediaConfig;->onWebContentsYoutubeReady\(Ljava/lang/ref/WeakReference;\)V\n\n(    return-void\n\.end method)",
            r"\1\2",
            nt,
            count=1,
        )
        for meth in (
            r"\.method public final documentLoadedInPrimaryMainFrame\(Lorg/chromium/content_public/browser/Page;III\)V",
            r"\.method public final didFinishLoadInPrimaryMainFrame\(Lorg/chromium/content_public/browser/Page;IILorg/chromium/url/GURL;ZI\)V",
        ):
            m_obj = re.search(meth + r"[\s\S]*?\.end method", nt)
            if m_obj and "onWebContentsYoutubeReady" not in m_obj.group(0):
                nt = re.sub(
                    r"(" + meth + r"[\s\S]*?)(    return-void\n\.end method)",
                    r"\1    iget-object v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsObserverProxy;->mIcsWc:Ljava/lang/ref/WeakReference;\n    invoke-static {v0}, Lj$/media/IcsMediaConfig;->onWebContentsYoutubeReady(Ljava/lang/ref/WeakReference;)V\n\n\2",
                    nt,
                    count=1,
                )
        # mediaStartedPlaying -> onWebContentsMediaState(mIcsWc, true) (replace older onWebContentsYoutubeReady if present)
        nt = re.sub(
            r"(\.method public final mediaStartedPlaying\(\)V[\s\S]*?)    iget-object v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsObserverProxy;->mIcsWc:Ljava/lang/ref/WeakReference;\n    invoke-static \{v0\}, Lj\$/media/IcsMediaConfig;->onWebContentsYoutubeReady\(Ljava/lang/ref/WeakReference;\)V\n\n(    return-void\n\.end method)",
            r"\1    iget-object v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsObserverProxy;->mIcsWc:Ljava/lang/ref/WeakReference;\n    const/4 v1, 0x1\n    invoke-static {v0, v1}, Lj$/media/IcsMediaConfig;->onWebContentsMediaState(Ljava/lang/ref/WeakReference;Z)V\n\n\2",
            nt,
            count=1,
        )
        m_msp = re.search(r"\.method public final mediaStartedPlaying\(\)V[\s\S]*?\.end method", nt)
        if m_msp and "onWebContentsMediaState" not in m_msp.group(0):
            nt = re.sub(
                r"(\.method public final mediaStartedPlaying\(\)V[\s\S]*?)(    return-void\n\.end method)",
                r"\1    iget-object v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsObserverProxy;->mIcsWc:Ljava/lang/ref/WeakReference;\n    const/4 v1, 0x1\n    invoke-static {v0, v1}, Lj$/media/IcsMediaConfig;->onWebContentsMediaState(Ljava/lang/ref/WeakReference;Z)V\n\n\2",
                nt,
                count=1,
            )
        m_mstop = re.search(r"\.method public final mediaStoppedPlaying\(\)V[\s\S]*?\.end method", nt)
        if m_mstop and "onWebContentsMediaState" not in m_mstop.group(0):
            nt = re.sub(
                r"(\.method public final mediaStoppedPlaying\(\)V[\s\S]*?)(    return-void\n\.end method)",
                r"\1    iget-object v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsObserverProxy;->mIcsWc:Ljava/lang/ref/WeakReference;\n    const/4 v1, 0x0\n    invoke-static {v0, v1}, Lj$/media/IcsMediaConfig;->onWebContentsMediaState(Ljava/lang/ref/WeakReference;Z)V\n\n\2",
                nt,
                count=1,
            )
        m_wcd = re.search(r"\.method public final webContentsDestroyed\(\)V[\s\S]*?\.end method", nt)
        if m_wcd and "onWebContentsDestroyed" not in m_wcd.group(0):
            nt = re.sub(
                r"(\.method public final webContentsDestroyed\(\)V[\s\S]*?)(    return-void\n\.end method)",
                r"\1    iget-object v0, p0, Lorg/chromium/content/browser/webcontents/WebContentsObserverProxy;->mIcsWc:Ljava/lang/ref/WeakReference;\n    invoke-static {v0}, Lj$/media/IcsMediaConfig;->onWebContentsDestroyed(Ljava/lang/ref/WeakReference;)V\n\n\2",
                nt,
                count=1,
            )
        if nt != t:
            open(wcop_smali, "w", encoding="utf-8").write(nt)
            print("  Patched WebContentsObserverProxy -> safe post-load JS shield + media WakeLock hooks!")

    # Assemble DEX 035 via apktool b
    print("=== Step 2: Assembling DEX 035 (apiLevel=15) via apktool b ===")
    dex_built = os.path.join(PROJ, "dex_built.apk")
    if os.path.exists(dex_built):
        os.remove(dex_built)
    subprocess.run([JAVA, "-Xmx2048m", "-jar", APKTOOL, "b", SMALI_ROOT, "-o", dex_built], check=True)

    # Repackage APK
    print("=== Step 3: Repackaging Chrome 138 for Android 4.0 ICS ===")
    patch_manifest_disable_external_service(os.path.join(RES_OUT, "AndroidManifest.xml"))
    meta = json.load(open(os.path.join(RES_OUT, "res_meta.json"), "r", encoding="utf-8"))
    flipped_paths = meta["flipped_paths"]
    xml_repls = set(meta["xml_replacements"])
    webp_pngs = set(meta.get("webp_pngs", []))
    lib_prefix = f"lib/{ABI}/"

    unsigned_apk = os.path.join(PROJ, "unsigned.apk")
    aligned_apk = os.path.join(PROJ, "aligned.apk")

    with zipfile.ZipFile(dex_built, "r") as zdex:
        dex_blobs = {n: zdex.read(n) for n in ("classes.dex", "classes5.dex", "classes6.dex")}
        for dn, db in dex_blobs.items():
            print(f"  Built {dn}: {len(db):,} bytes, magic={db[:8]}")

    with zipfile.ZipFile(ORIG_APK, "r") as zin, zipfile.ZipFile(os.path.join(RES_OUT, "res_overlay.zip"), "r") as zov, zipfile.ZipFile(unsigned_apk, "w") as zout:
        for dn, db in dex_blobs.items():
            zout.writestr(dn, db, compress_type=zipfile.ZIP_DEFLATED)
        zout.write(os.path.join(RES_OUT, "AndroidManifest.xml"), "AndroidManifest.xml", compress_type=zipfile.ZIP_DEFLATED)
        zout.write(os.path.join(RES_OUT, "resources.arsc"), "resources.arsc", compress_type=zipfile.ZIP_STORED)

        for info in zin.infolist():
            name = info.filename
            if name.startswith("META-INF/") or name in ("AndroidManifest.xml", "resources.arsc") or name in dex_blobs:
                continue
            elif name.startswith(lib_prefix) and name.endswith(".so"):
                base = os.path.basename(name)
                cand = os.path.join(LIB_OUT, base)
                if os.path.exists(cand):
                    zout.write(cand, name, compress_type=zipfile.ZIP_DEFLATED)
                else:
                    zi = zipfile.ZipInfo(name); zi.compress_type = info.compress_type
                    zout.writestr(zi, zin.read(name))
            elif name in flipped_paths:
                new_png = flipped_paths[name]
                zi = zipfile.ZipInfo(new_png); zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, zov.read(new_png))
            elif name in xml_repls:
                zi = zipfile.ZipInfo(name); zi.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(zi, zov.read(name))
            elif name in webp_pngs:
                zi = zipfile.ZipInfo(name); zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, zov.read(name))
            elif name == "assets/resources.pak":
                zi = zipfile.ZipInfo(name); zi.compress_type = info.compress_type
                zout.writestr(zi, patch_resources_pak_version(zin.read(name)))
            elif name.endswith(".dex"):
                zi = zipfile.ZipInfo(name); zi.compress_type = info.compress_type
                zout.writestr(zi, downgrade_dex_header(zin.read(name)))
            else:
                zi = zipfile.ZipInfo(name); zi.compress_type = info.compress_type
                zout.writestr(zi, zin.read(name))

        zout.write(os.path.join(LIB_OUT, "libaaudio.so"), f"{lib_prefix}libaaudio.so", compress_type=zipfile.ZIP_DEFLATED)
        zout.write(os.path.join(LIB_OUT, "libmediandk.so"), f"{lib_prefix}libmediandk.so", compress_type=zipfile.ZIP_DEFLATED)
        zout.write(os.path.join(LIB_OUT, "libOpenKKES.so"), f"{lib_prefix}libOpenKKES.so", compress_type=zipfile.ZIP_DEFLATED)
        zout.write(os.path.join(LIB_OUT, "libEG_.so"), f"{lib_prefix}libEG_.so", compress_type=zipfile.ZIP_DEFLATED)

    print(f"  Repackaged unsigned APK ({os.path.getsize(unsigned_apk):,} bytes) in {time.time() - t0:.1f}s")
    print("=== Step 4: Zipalign & Sign (minSdk=14, v1+v2) ===")
    subprocess.run([os.path.join(BT, "zipalign.exe"), "-f", "-p", "4", unsigned_apk, aligned_apk], check=True)
    subprocess.run([
        JAVA, "-Xmx2048m", "-jar", os.path.join(BT, "lib", "apksigner.jar"), "sign",
        "--v1-signing-enabled", "true", "--v2-signing-enabled", "true",
        "--min-sdk-version", "14",
        "--ks", KEYSTORE, "--ks-key-alias", "androiddebugkey",
        "--ks-pass", "pass:android", "--key-pass", "pass:android",
        "--out", FINAL_APK, aligned_apk
    ], check=True)
    print(f"=== COMPLETE: {FINAL_APK} ({os.path.getsize(FINAL_APK):,} bytes) in {time.time() - t0:.1f}s ===")

if __name__ == "__main__":
    main()
