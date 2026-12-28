#!/usr/bin/env python3
"""
Wall 3: Convert Chrome 138 APK resources for Android 4.4 KitKat (API 19):
  1. Rasterize all 609 <vector>, 36 <animated-vector>, and 2 <adaptive-icon>
     drawables into crisp antialiased PNGs using JDK Graphics2D.
  2. In-place zero-offset patch resources.arsc:
     - Flip rasterized res/xxx.xml -> res/xxx.png (identical 11-byte UTF-8 length).
     - Remap all 92 API 21+ Material style parent IDs (0x0103xxxx) that collide
       with private KitKat style IDs -> exact API 19 Holo/DeviceDefault equivalents.
  3. Replace 43 <ripple>, 9 <animated-selector>, and 34 <pathInterpolator>
     binary XMLs with API 19 compatible binary XMLs.
  4. Binary-patch AndroidManifest.xml:
     - minSdkVersion 26 -> 19
     - extractNativeLibs false -> true
     - largeHeap false -> true
     - isolatedProcess true -> false (allows renderer to read MultiDex odex)
"""
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

PROJ = r"."
ORIG_APK = r"input/chrome_138_x86.apk"
RES_OUT = os.path.join(PROJ, "res_out")
for _a in sys.argv[1:]:
    if _a == "--arm":
        ORIG_APK = r"input/chrome_138_armeabi-v7a.apk"
        RES_OUT = os.path.join(PROJ, "res_out_arm")
    elif _a.startswith("--apk="):
        ORIG_APK = _a.split("=", 1)[1]
    elif _a.startswith("--out="):
        RES_OUT = _a.split("=", 1)[1]
JAVA = r"java"
JAVAC = r"javac"
AAPT = r"<ANDROID_SDK>/build-tools/28.0.3/aapt"
ANDROID_19 = r"<ANDROID_SDK>/platforms/android-15/android.jar"
ANDROID_23 = r"<ANDROID_SDK>/platforms/android-23/android.jar"

VECTOR_RASTERIZER_JAVA = r'''
import java.awt.*;
import java.awt.geom.*;
import java.awt.image.BufferedImage;
import java.io.*;
import java.util.*;
import javax.imageio.ImageIO;

public class VectorRasterizer {
    static class PathCmd {
        String d;
        int fillColor;
        int strokeColor;
        float strokeWidth;
        float fillAlpha;
        float strokeAlpha;
        boolean evenOdd;
        String cap;
        String join;
        double[] matrix; // 6-element affine [m00, m10, m01, m11, m02, m12]
    }

    public static void main(String[] args) throws Exception {
        String specPath = args[0];
        String outDir = args[1];
        new File(outDir).mkdirs();
        BufferedReader br = new BufferedReader(new InputStreamReader(new FileInputStream(specPath), "UTF-8"));
        String line;
        int count = 0;
        int errors = 0;
        while ((line = br.readLine()) != null) {
            if (line.isEmpty()) continue;
            // Tab-separated: outName \t width \t height \t vpW \t vpH \t tint \t alpha \t numPaths
            String[] hdr = line.split("\t");
            String outName = hdr[0];
            int pxW = Integer.parseInt(hdr[1]);
            int pxH = Integer.parseInt(hdr[2]);
            float vpW = Float.parseFloat(hdr[3]);
            float vpH = Float.parseFloat(hdr[4]);
            int tint = (int) Long.parseLong(hdr[5], 16);
            boolean hasTint = Integer.parseInt(hdr[6]) != 0;
            float alpha = Float.parseFloat(hdr[7]);
            int nPaths = Integer.parseInt(hdr[8]);

            BufferedImage img = new BufferedImage(pxW, pxH, BufferedImage.TYPE_INT_ARGB);
            Graphics2D g = img.createGraphics();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            g.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY);
            g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE);
            g.scale(pxW / (double) vpW, pxH / (double) vpH);

            for (int i = 0; i < nPaths; i++) {
                String pl = br.readLine();
                if (pl == null) break;
                String[] p = pl.split("\t", -1);
                // fillColor \t hasFill \t strokeColor \t hasStroke \t strokeW \t fillAlpha \t strokeAlpha \t evenOdd \t m00..m12 \t pathData
                int fillColor = (int) Long.parseLong(p[0], 16);
                boolean hasFill = Integer.parseInt(p[1]) != 0;
                int strokeColor = (int) Long.parseLong(p[2], 16);
                boolean hasStroke = Integer.parseInt(p[3]) != 0;
                float strokeW = Float.parseFloat(p[4]);
                float fillAlpha = Float.parseFloat(p[5]);
                float strokeAlpha = Float.parseFloat(p[6]);
                boolean evenOdd = Integer.parseInt(p[7]) != 0;
                double[] mat = new double[6];
                for (int k = 0; k < 6; k++) mat[k] = Double.parseDouble(p[8 + k]);
                String d = p[14];
                if (d == null || d.isEmpty()) continue;

                try {
                    Path2D.Double path = parsePathData(d, evenOdd);
                    AffineTransform saved = g.getTransform();
                    g.transform(new AffineTransform(mat));
                    if (hasFill) {
                        int c = hasTint ? applyTint(fillColor, tint) : fillColor;
                        int a = Math.min(255, Math.max(0, Math.round(((c >>> 24) & 0xff) * fillAlpha * alpha)));
                        if (a > 0) {
                            g.setColor(new Color((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff, a));
                            g.fill(path);
                        }
                    }
                    if (hasStroke && strokeW > 0f) {
                        int c = hasTint ? applyTint(strokeColor, tint) : strokeColor;
                        int a = Math.min(255, Math.max(0, Math.round(((c >>> 24) & 0xff) * strokeAlpha * alpha)));
                        if (a > 0) {
                            g.setColor(new Color((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff, a));
                            g.setStroke(new BasicStroke(strokeW, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
                            g.draw(path);
                        }
                    }
                    g.setTransform(saved);
                } catch (Exception ex) {
                    errors++;
                }
            }
            g.dispose();
            File outFile = new File(outDir, outName);
            outFile.getParentFile().mkdirs();
            ImageIO.write(img, "PNG", outFile);
            count++;
        }
        br.close();
        System.out.println("Rasterized " + count + " vector PNGs (" + errors + " path warnings)");
    }

    static int applyTint(int orig, int tint) {
        int oa = (orig >>> 24) & 0xff;
        int ta = (tint >>> 24) & 0xff;
        int na = (oa * ta) / 255;
        return (na << 24) | (tint & 0x00ffffff);
    }

    static Path2D.Double parsePathData(String d, boolean evenOdd) {
        Path2D.Double path = new Path2D.Double(evenOdd ? Path2D.WIND_EVEN_ODD : Path2D.WIND_NON_ZERO);
        int len = d.length();
        int idx = 0;
        char cmd = 0;
        double cx = 0, cy = 0, sx = 0, sy = 0;
        double lastCtrlX = 0, lastCtrlY = 0;
        char lastCmd = 0;

        while (idx < len) {
            idx = skipWs(d, idx);
            if (idx >= len) break;
            char ch = d.charAt(idx);
            if ((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z')) {
                cmd = ch;
                idx++;
            } else if (cmd == 0) {
                idx++;
                continue;
            }
            if (cmd == 'Z' || cmd == 'z') {
                path.closePath();
                cx = sx; cy = sy;
                lastCtrlX = cx; lastCtrlY = cy;
                lastCmd = cmd;
                cmd = 0;
                continue;
            }
            double[] r = new double[1];
            switch (cmd) {
                case 'M': case 'm': {
                    idx = readNum(d, idx, r); double x = r[0];
                    idx = readNum(d, idx, r); double y = r[0];
                    if (cmd == 'm') { x += cx; y += cy; }
                    path.moveTo(x, y);
                    cx = sx = x; cy = sy = y;
                    lastCtrlX = cx; lastCtrlY = cy;
                    lastCmd = cmd;
                    cmd = (cmd == 'm') ? 'l' : 'L';
                    break;
                }
                case 'L': case 'l': {
                    idx = readNum(d, idx, r); double x = r[0];
                    idx = readNum(d, idx, r); double y = r[0];
                    if (cmd == 'l') { x += cx; y += cy; }
                    path.lineTo(x, y);
                    cx = x; cy = y;
                    lastCtrlX = cx; lastCtrlY = cy;
                    lastCmd = cmd;
                    break;
                }
                case 'H': case 'h': {
                    idx = readNum(d, idx, r); double x = r[0];
                    if (cmd == 'h') x += cx;
                    path.lineTo(x, cy);
                    cx = x;
                    lastCtrlX = cx; lastCtrlY = cy;
                    lastCmd = cmd;
                    break;
                }
                case 'V': case 'v': {
                    idx = readNum(d, idx, r); double y = r[0];
                    if (cmd == 'v') y += cy;
                    path.lineTo(cx, y);
                    cy = y;
                    lastCtrlX = cx; lastCtrlY = cy;
                    lastCmd = cmd;
                    break;
                }
                case 'C': case 'c': {
                    idx = readNum(d, idx, r); double x1 = r[0];
                    idx = readNum(d, idx, r); double y1 = r[0];
                    idx = readNum(d, idx, r); double x2 = r[0];
                    idx = readNum(d, idx, r); double y2 = r[0];
                    idx = readNum(d, idx, r); double x = r[0];
                    idx = readNum(d, idx, r); double y = r[0];
                    if (cmd == 'c') { x1 += cx; y1 += cy; x2 += cx; y2 += cy; x += cx; y += cy; }
                    path.curveTo(x1, y1, x2, y2, x, y);
                    lastCtrlX = x2; lastCtrlY = y2;
                    cx = x; cy = y;
                    lastCmd = cmd;
                    break;
                }
                case 'S': case 's': {
                    double x1 = cx, y1 = cy;
                    if (lastCmd == 'C' || lastCmd == 'c' || lastCmd == 'S' || lastCmd == 's') {
                        x1 = 2 * cx - lastCtrlX;
                        y1 = 2 * cy - lastCtrlY;
                    }
                    idx = readNum(d, idx, r); double x2 = r[0];
                    idx = readNum(d, idx, r); double y2 = r[0];
                    idx = readNum(d, idx, r); double x = r[0];
                    idx = readNum(d, idx, r); double y = r[0];
                    if (cmd == 's') { x2 += cx; y2 += cy; x += cx; y += cy; }
                    path.curveTo(x1, y1, x2, y2, x, y);
                    lastCtrlX = x2; lastCtrlY = y2;
                    cx = x; cy = y;
                    lastCmd = cmd;
                    break;
                }
                case 'Q': case 'q': {
                    idx = readNum(d, idx, r); double x1 = r[0];
                    idx = readNum(d, idx, r); double y1 = r[0];
                    idx = readNum(d, idx, r); double x = r[0];
                    idx = readNum(d, idx, r); double y = r[0];
                    if (cmd == 'q') { x1 += cx; y1 += cy; x += cx; y += cy; }
                    path.quadTo(x1, y1, x, y);
                    lastCtrlX = x1; lastCtrlY = y1;
                    cx = x; cy = y;
                    lastCmd = cmd;
                    break;
                }
                case 'T': case 't': {
                    double x1 = cx, y1 = cy;
                    if (lastCmd == 'Q' || lastCmd == 'q' || lastCmd == 'T' || lastCmd == 't') {
                        x1 = 2 * cx - lastCtrlX;
                        y1 = 2 * cy - lastCtrlY;
                    }
                    idx = readNum(d, idx, r); double x = r[0];
                    idx = readNum(d, idx, r); double y = r[0];
                    if (cmd == 't') { x += cx; y += cy; }
                    path.quadTo(x1, y1, x, y);
                    lastCtrlX = x1; lastCtrlY = y1;
                    cx = x; cy = y;
                    lastCmd = cmd;
                    break;
                }
                case 'A': case 'a': {
                    idx = readNum(d, idx, r); double rx = r[0];
                    idx = readNum(d, idx, r); double ry = r[0];
                    idx = readNum(d, idx, r); double rot = r[0];
                    idx = readFlag(d, idx, r); boolean largeArc = r[0] != 0;
                    idx = readFlag(d, idx, r); boolean sweep = r[0] != 0;
                    idx = readNum(d, idx, r); double x = r[0];
                    idx = readNum(d, idx, r); double y = r[0];
                    if (cmd == 'a') { x += cx; y += cy; }
                    drawArc(path, cx, cy, x, y, rx, ry, rot, largeArc, sweep);
                    cx = x; cy = y;
                    lastCtrlX = cx; lastCtrlY = cy;
                    lastCmd = cmd;
                    break;
                }
                default:
                    idx++;
                    break;
            }
        }
        return path;
    }

    static void drawArc(Path2D.Double p, double x0, double y0, double x1, double y1,
                        double a, double b, double theta, boolean isMoreThanHalf, boolean isPositiveArc) {
        if (a == 0 || b == 0 || (x0 == x1 && y0 == y1)) {
            p.lineTo(x1, y1);
            return;
        }
        a = Math.abs(a);
        b = Math.abs(b);
        double thetaD = Math.toRadians(theta);
        double cosTheta = Math.cos(thetaD);
        double sinTheta = Math.sin(thetaD);
        double x0p = (x0 * cosTheta + y0 * sinTheta) / a;
        double y0p = (-x0 * sinTheta + y0 * cosTheta) / b;
        double x1p = (x1 * cosTheta + y1 * sinTheta) / a;
        double y1p = (-x1 * sinTheta + y1 * cosTheta) / b;
        double dx = x0p - x1p;
        double dy = y0p - y1p;
        double xm = (x0p + x1p) / 2;
        double ym = (y0p + y1p) / 2;
        double dsq = dx * dx + dy * dy;
        if (dsq == 0.0) return;
        double disc = 1.0 / dsq - 0.25;
        if (disc < 0.0) {
            double adjust = Math.sqrt(dsq) / 1.99999;
            drawArc(p, x0, y0, x1, y1, a * adjust, b * adjust, theta, isMoreThanHalf, isPositiveArc);
            return;
        }
        double s = Math.sqrt(disc);
        double sdx = s * dx;
        double sdy = s * dy;
        double cx, cy;
        if (isMoreThanHalf == isPositiveArc) {
            cx = xm - sdy;
            cy = ym + sdx;
        } else {
            cx = xm + sdy;
            cy = ym - sdx;
        }
        double eta0 = Math.atan2(y0p - cy, x0p - cx);
        double eta1 = Math.atan2(y1p - cy, x1p - cx);
        double sweep = eta1 - eta0;
        if (isPositiveArc != (sweep >= 0)) {
            if (sweep > 0) sweep -= 2 * Math.PI;
            else sweep += 2 * Math.PI;
        }
        cx *= a;
        cy *= b;
        double tcx = cx;
        cx = cx * cosTheta - cy * sinTheta;
        cy = tcx * sinTheta + cy * cosTheta;

        int numSegments = Math.max(1, (int) Math.ceil(Math.abs(sweep * 4 / Math.PI)));
        double eta1x = x0, eta1y = y0;
        double anglePerSeg = sweep / numSegments;
        double cosEta1 = Math.cos(eta0), sinEta1 = Math.sin(eta0);
        double ep1x = (-a * cosTheta * sinEta1) - (b * sinTheta * cosEta1);
        double ep1y = (-a * sinTheta * sinEta1) + (b * cosTheta * cosEta1);
        double curEta = eta0;
        for (int i = 0; i < numSegments; i++) {
            double eta2 = curEta + anglePerSeg;
            double sinEta2 = Math.sin(eta2), cosEta2 = Math.cos(eta2);
            double e2x = cx + (a * cosTheta * cosEta2) - (b * sinTheta * sinEta2);
            double e2y = cy + (a * sinTheta * cosEta2) + (b * cosTheta * sinEta2);
            double ep2x = -a * cosTheta * sinEta2 - b * sinTheta * cosEta2;
            double ep2y = -a * sinTheta * sinEta2 + b * cosTheta * cosEta2;
            double tanDiff2 = Math.tan((eta2 - curEta) / 2);
            double alpha = Math.sin(eta2 - curEta) * (Math.sqrt(4 + 3 * tanDiff2 * tanDiff2) - 1) / 3;
            p.curveTo(eta1x + alpha * ep1x, eta1y + alpha * ep1y,
                      e2x - alpha * ep2x, e2y - alpha * ep2y, e2x, e2y);
            curEta = eta2;
            eta1x = e2x; eta1y = e2y;
            ep1x = ep2x; ep1y = ep2y;
        }
    }

    static int skipWs(String s, int i) {
        int n = s.length();
        while (i < n) {
            char c = s.charAt(i);
            if (c == ' ' || c == ',' || c == '\t' || c == '\n' || c == '\r') i++;
            else break;
        }
        return i;
    }

    static int readFlag(String s, int i, double[] out) {
        i = skipWs(s, i);
        if (i < s.length() && (s.charAt(i) == '0' || s.charAt(i) == '1')) {
            out[0] = (s.charAt(i) == '1') ? 1.0 : 0.0;
            return i + 1;
        }
        return readNum(s, i, out);
    }

    static int readNum(String s, int i, double[] out) {
        i = skipWs(s, i);
        int n = s.length();
        int start = i;
        if (i < n && (s.charAt(i) == '+' || s.charAt(i) == '-')) i++;
        boolean seenDot = false, seenExp = false;
        while (i < n) {
            char c = s.charAt(i);
            if (c >= '0' && c <= '9') { i++; }
            else if (c == '.' && !seenDot && !seenExp) { seenDot = true; i++; }
            else if ((c == 'e' || c == 'E') && !seenExp && i > start) {
                seenExp = true; i++;
                if (i < n && (s.charAt(i) == '+' || s.charAt(i) == '-')) i++;
            } else break;
        }
        if (i == start) { out[0] = 0; return Math.min(n, i + 1); }
        try { out[0] = Double.parseDouble(s.substring(start, i)); }
        catch (Exception e) { out[0] = 0; }
        return i;
    }
}
'''


def decode_axml(b: bytes):
    """Parse Android binary AXML into (strings, res_ids, events) where events are ('START', tag, attrs) / ('END', tag)."""
    if len(b) < 16 or struct.unpack_from("<H", b, 0)[0] != 0x0003:
        return None, None, []
    pos = 8
    strings = []
    res_ids = []
    events = []
    while pos + 8 <= len(b):
        ct, hs, cs = struct.unpack_from("<HHI", b, pos)
        if cs <= 0:
            break
        if ct == 0x0001:
            scnt, _, flags, s_start, _ = struct.unpack_from("<IIIII", b, pos + 8)
            is_utf8 = (flags & 0x100) != 0
            offsets = struct.unpack_from(f"<{scnt}I", b, pos + hs)
            base = pos + s_start
            for off in offsets:
                p = base + off
                if is_utf8:
                    l1 = b[p]; p += 1
                    if l1 & 0x80: p += 1
                    l2 = b[p]; p += 1
                    if l2 & 0x80: l2 = ((l2 & 0x7f) << 8) | b[p]; p += 1
                    strings.append(b[p:p + l2].decode("utf-8", "replace"))
                else:
                    l1, = struct.unpack_from("<H", b, p); p += 2
                    if l1 & 0x8000: l1 = ((l1 & 0x7fff) << 16) | struct.unpack_from("<H", b, p)[0]; p += 2
                    strings.append(b[p:p + l1 * 2].decode("utf-16-le", "replace"))
        elif ct == 0x0180:
            res_ids = list(struct.unpack_from(f"<{(cs - hs) // 4}I", b, pos + hs))
        elif ct == 0x0102:
            ns, name_idx = struct.unpack_from("<II", b, pos + 16)
            astart, asize, acnt = struct.unpack_from("<HHH", b, pos + 24)
            tag = strings[name_idx] if name_idx < len(strings) else ""
            attrs = {}
            apos = pos + 16 + astart
            for i in range(acnt):
                a_ns, a_name, a_raw, a_sz, a_res0, a_type, a_data = struct.unpack_from("<IIIHBBI", b, apos + i * asize)
                rid = res_ids[a_name] if a_name < len(res_ids) else 0
                aname = strings[a_name] if a_name < len(strings) else ""
                sval = strings[a_raw] if a_raw < len(strings) else (strings[a_data] if a_type == 3 and a_data < len(strings) else None)
                attrs[rid if rid else aname] = (a_type, a_data, sval, aname)
            events.append(("START", tag, attrs))
        elif ct == 0x0103:
            ns, name_idx = struct.unpack_from("<II", b, pos + 16)
            tag = strings[name_idx] if name_idx < len(strings) else ""
            events.append(("END", tag, None))
        pos += cs
    return strings, res_ids, events


def decode_dimen(val: int) -> float:
    """Decode Android TYPE_DIMENSION complex value into dp/px float."""
    mantissa = val >> 8
    if mantissa >= 0x800000:
        mantissa -= 0x1000000
    radix = (val >> 4) & 3
    shifts = (0, 7, 15, 23)
    f = mantissa / float(1 << shifts[radix])
    return f


def decode_float(val: int) -> float:
    return struct.unpack("<f", struct.pack("<I", val & 0xffffffff))[0]


def mat_mul(a, b):
    # AffineTransform matrix [m00, m10, m01, m11, m02, m12]
    return [
        a[0]*b[0] + a[2]*b[1],
        a[1]*b[0] + a[3]*b[1],
        a[0]*b[2] + a[2]*b[3],
        a[1]*b[2] + a[3]*b[3],
        a[0]*b[4] + a[2]*b[5] + a[4],
        a[1]*b[4] + a[3]*b[5] + a[5],
    ]


def build_group_matrix(tx, ty, px, py, rot_deg, sx, sy):
    import math
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    # T(tx+px, ty+py) * R(rot) * S(sx, sy) * T(-px, -py)
    m = [1.0, 0.0, 0.0, 1.0, tx + px, ty + py]
    m = mat_mul(m, [c, s, -s, c, 0.0, 0.0])
    m = mat_mul(m, [sx, 0.0, 0.0, sy, 0.0, 0.0])
    m = mat_mul(m, [1.0, 0.0, 0.0, 1.0, -px, -py])
    return m


def parse_arsc_res_maps(arsc: bytes):
    """Parse resources.arsc once to map:
      - res_id -> solid color int (for @color/*)
      - res_id -> string / file path (for @drawable/* and @string/*)
      - res_id -> dimen float (for @dimen/*)
      - res_id -> float value (for @dimen/* TYPE_FLOAT alpha resources)
      - res_id -> int value (for @integer/* resources, e.g. mtrl_switch_* viewports/pivots)
    """
    # Read global string pool (chunk at offset 12)
    pos = 12
    gstrings = []
    color_map = {}
    file_map = {}
    dimen_map = {}
    float_map = {}
    int_map = {}
    while pos + 8 <= len(arsc):
        ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
        if cs <= 0:
            break
        if ct == 0x0001 and not gstrings:
            scnt, _, flags, s_start, _ = struct.unpack_from("<IIIII", arsc, pos + 8)
            is_utf8 = (flags & 0x100) != 0
            offsets = struct.unpack_from(f"<{scnt}I", arsc, pos + hs)
            base = pos + s_start
            for off in offsets:
                p = base + off
                if is_utf8:
                    l1 = arsc[p]; p += 1
                    if l1 & 0x80: p += 1
                    l2 = arsc[p]; p += 1
                    if l2 & 0x80: l2 = ((l2 & 0x7f) << 8) | arsc[p]; p += 1
                    gstrings.append(arsc[p:p + l2].decode("utf-8", "replace"))
                else:
                    l1, = struct.unpack_from("<H", arsc, p); p += 2
                    if l1 & 0x8000: l1 = ((l1 & 0x7fff) << 16) | struct.unpack_from("<H", arsc, p)[0]; p += 2
                    gstrings.append(arsc[p:p + l1 * 2].decode("utf-16-le", "replace"))
        elif ct == 0x0200:
            pkg_id, = struct.unpack_from("<I", arsc, pos + 8)
            ppos = pos + hs
            pend = pos + cs
            while ppos + 8 <= pend:
                pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                if pcs <= 0:
                    break
                if pct == 0x0201:
                    tid = arsc[ppos + 8]
                    ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                    cfg_sz = struct.unpack_from("<I", arsc, ppos + 20)[0]
                    sdk = struct.unpack_from("<H", arsc, ppos + 24)[0] if cfg_sz >= 26 else 0
                    # Check night mode (uiMode byte at config offset 32+1? skip night overrides so light theme colors win!)
                    ui_mode = arsc[ppos + 20 + 33] if cfg_sz >= 34 else 0
                    is_night = (ui_mode & 0x30) == 0x20
                    if sdk <= 15 and not is_night:
                        offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                        base = ppos + estart
                        for eid, o in enumerate(offs):
                            if o == 0xffffffff:
                                continue
                            ep = base + o
                            esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                            if (eflg & 1) == 0:
                                _, _, vtype, vdata = struct.unpack_from("<HBBI", arsc, ep + esz)
                                rid = (pkg_id << 24) | (tid << 16) | eid
                                if vtype in (0x1c, 0x1d, 0x1e, 0x1f) and rid not in color_map:
                                    color_map[rid] = vdata
                                elif vtype == 0x03 and vdata < len(gstrings) and rid not in file_map:
                                    file_map[rid] = gstrings[vdata]
                                elif vtype == 0x05 and rid not in dimen_map:
                                    dimen_map[rid] = decode_dimen(vdata)
                                elif vtype == 0x04 and rid not in float_map:
                                    float_map[rid] = decode_float(vdata)
                                elif vtype in (0x10, 0x11) and rid not in int_map:
                                    int_map[rid] = struct.unpack("<i", struct.pack("<I", vdata))[0]
                                elif vtype == 0x01:
                                    if rid not in color_map:
                                        color_map[rid] = ("REF", vdata)
                                    if rid not in float_map:
                                        float_map[rid] = ("REF", vdata)
                                    if rid not in dimen_map:
                                        dimen_map[rid] = ("REF", vdata)
                                    if rid not in int_map:
                                        int_map[rid] = ("REF", vdata)
                                    if rid not in file_map:
                                        file_map[rid] = ("REF", vdata)
                ppos += pcs
        pos += cs

    def resolve_ref_map(raw_map, val_types):
        resolved = {}
        def _res(rid, depth=0):
            if depth > 8:
                return None
            if rid in resolved:
                return resolved[rid]
            v = raw_map.get(rid)
            if isinstance(v, val_types):
                resolved[rid] = v
                return v
            if isinstance(v, tuple) and v[0] == "REF":
                r = _res(v[1], depth + 1)
                if r is not None:
                    resolved[rid] = r
                return r
            return None
        for k in list(raw_map.keys()):
            _res(k)
        return resolved

    resolved_colors = resolve_ref_map(color_map, (int,))
    resolved_files = resolve_ref_map(file_map, (str,))
    resolved_dimens = resolve_ref_map(dimen_map, (float, int))
    resolved_floats = resolve_ref_map(float_map, (float,))
    resolved_ints = resolve_ref_map(int_map, (int,))
    return resolved_colors, resolved_files, resolved_dimens, resolved_floats, resolved_ints


def build_theme_attr_map(arsc: bytes, color_map: dict):
    """Extract default light-theme attribute values from resources.arsc styles so we can
    statically resolve TYPE_ATTRIBUTE (0x02, ?attr/...) inside drawable & color XMLs.
    Android 4.4 KitKat (API 19) cannot inflate ?attr/ references inside drawables/CSLs."""
    pos = 12
    key_strings = []
    style_maps = {}   # style_rid -> (parent_rid, name_str, {attr_rid: (vtype, vdata)})
    attr_names = {}   # attr_rid -> name_str
    while pos + 8 <= len(arsc):
        ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
        if cs <= 0:
            break
        if ct == 0x0200:
            pkg_id, = struct.unpack_from("<I", arsc, pos + 8)
            ppos = pos + hs
            pend = pos + cs
            sp_idx = 0
            while ppos + 8 <= pend:
                pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                if pcs <= 0:
                    break
                if pct == 0x0001:
                    sp_idx += 1
                    if sp_idx == 2:  # key string pool
                        scnt, _, flags, s_start, _ = struct.unpack_from("<IIIII", arsc, ppos + 8)
                        is_utf8 = (flags & 0x100) != 0
                        offsets = struct.unpack_from(f"<{scnt}I", arsc, ppos + phs)
                        base = ppos + s_start
                        for off in offsets:
                            p = base + off
                            if is_utf8:
                                l1 = arsc[p]; p += 1
                                if l1 & 0x80: p += 1
                                l2 = arsc[p]; p += 1
                                if l2 & 0x80: l2 = ((l2 & 0x7f) << 8) | arsc[p]; p += 1
                                key_strings.append(arsc[p:p + l2].decode("utf-8", "replace"))
                            else:
                                l1, = struct.unpack_from("<H", arsc, p); p += 2
                                if l1 & 0x8000: l1 = ((l1 & 0x7fff) << 16) | struct.unpack_from("<H", arsc, p)[0]; p += 2
                                key_strings.append(arsc[p:p + l1 * 2].decode("utf-16-le", "replace"))
                elif pct == 0x0201:
                    tid = arsc[ppos + 8]
                    ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                    cfg_sz = struct.unpack_from("<I", arsc, ppos + 20)[0]
                    sdk = struct.unpack_from("<H", arsc, ppos + 24)[0] if cfg_sz >= 26 else 0
                    ui_mode = arsc[ppos + 20 + 33] if cfg_sz >= 34 else 0
                    is_night = (ui_mode & 0x30) == 0x20
                    if sdk <= 15 and not is_night:
                        offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                        base = ppos + estart
                        for eid, o in enumerate(offs):
                            if o == 0xffffffff:
                                continue
                            ep = base + o
                            esz, eflg, ekey = struct.unpack_from("<HHI", arsc, ep)
                            rid = (pkg_id << 24) | (tid << 16) | eid
                            kname = key_strings[ekey] if ekey < len(key_strings) else ""
                            if kname and rid not in attr_names:
                                attr_names[rid] = kname
                            if (eflg & 1) and rid not in style_maps:
                                parent, cnt = struct.unpack_from("<II", arsc, ep + 8)
                                mp = {}
                                mpos = ep + esz
                                for _ in range(cnt):
                                    if mpos + 12 > pend:
                                        break
                                    aid = struct.unpack_from("<I", arsc, mpos)[0]
                                    vt = arsc[mpos + 7]
                                    vd = struct.unpack_from("<I", arsc, mpos + 8)[0]
                                    mp[aid] = (vt, vd)
                                    mpos += 12
                                style_maps[rid] = (parent, kname, mp)
                ppos += pcs
        pos += cs

    # Merge light theme attributes by walking Chrome 138's actual manifest theme parent chains!
    # (Chrome 138 AAB collapses style key names to empty strings, so we resolve by real resource IDs!)
    theme_vals = {}
    def merge_style_chain(srid):
        chain = []
        seen = set()
        cur = srid
        while cur in style_maps and cur not in seen:
            seen.add(cur)
            chain.append(cur)
            cur = style_maps[cur][0]
        # Apply from base parent -> child so child overrides parent
        for rid in reversed(chain):
            for aid, val in style_maps[rid][2].items():
                theme_vals[aid] = val

    # 1. Seed from general non-empty styles first (lowest priority)
    for rid, (_, sname, mp) in style_maps.items():
        if "Dark" in sname or "Night" in sname or "Incognito" in sname:
            continue
        if len(mp) >= 20:
            for aid, val in mp.items():
                theme_vals.setdefault(aid, val)
    # 2. Walk Chrome 138's exact Manifest light activity themes:
    #    0x7f1506a1 = FirstRunActivity, 0x7f1506ab = ChromeTabbedActivity, 0x7f150246 = ChromeLauncherActivity
    for manifest_theme in (0x7f150246, 0x7f1506a1, 0x7f1506ab):
        if manifest_theme in style_maps:
            merge_style_chain(manifest_theme)

    # Resolve references and chained attributes inside theme_vals -> concrete values
    def resolve_val(val, depth=0):
        if depth > 8:
            return val
        vt, vd = val
        if vt == 0x02 and vd in theme_vals:
            return resolve_val(theme_vals[vd], depth + 1)
        if vt == 0x01 and vd in color_map:
            return (0x1c, color_map[vd])
        return (vt, vd)

    resolved = {}
    for aid, val in theme_vals.items():
        rv = resolve_val(val)
        if rv[0] != 0x02:
            resolved[aid] = rv

    # Well-known Android framework theme attributes (Light Material/Chrome defaults)
    def flt_bits(f):
        return struct.unpack("<I", struct.pack("<f", f))[0]

    fw_defaults = {
        0x01010030: (0x1c, 0xFF202124),  # colorForeground
        0x01010031: (0x1c, 0xFFFFFFFF),  # colorBackground
        0x01010033: (0x04, flt_bits(0.5)),  # disabledAlpha
        0x01010036: (0x1c, 0xFF202124),  # textColorPrimary
        0x01010038: (0x1c, 0xFF5F6368),  # textColorSecondary
        0x01010429: (0x1c, 0xFF5F6368),  # colorControlNormal
        0x0101042a: (0x1c, 0xFF1A73E8),  # colorControlActivated
        0x0101042c: (0x1c, 0x1F000000),  # colorControlHighlight
        0x01010433: (0x1c, 0xFF1A73E8),  # colorPrimary
        0x01010434: (0x1c, 0xFF174EA6),  # colorPrimaryDark
        0x01010435: (0x1c, 0xFF1A73E8),  # colorAccent
        0x010104e2: (0x1c, 0xFFD93025),  # colorError
    }
    for k, v in fw_defaults.items():
        resolved.setdefault(k, v)

    return resolved, attr_names


def patch_axml_theme_attrs(raw: bytes, resolved_attrs: dict, attr_names: dict, xml_name: str = ""):
    """Patch TYPE_ATTRIBUTE (0x02) values in a binary drawable/color XML in-place (exact same byte length)."""
    if len(raw) < 8 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None, 0
    ba = bytearray(raw)
    pos = 8
    sp = []
    root_tag = None
    patched = 0
    xl = xml_name.lower()
    DRAWABLE_ROOTS = {
        "shape", "selector", "layer-list", "inset", "level-list",
        "transition", "clip", "scale", "rotate", "bitmap", "nine-patch", "color",
    }

    def flt_bits(f):
        return struct.unpack("<I", struct.pack("<f", f))[0]

    while pos + 8 <= len(ba):
        ct, hs, cs = struct.unpack_from("<HHI", ba, pos)
        if cs < 8 or pos + cs > len(ba):
            break
        if ct == 0x0001 and not sp:
            scnt, _, flags, sstart, _ = struct.unpack_from("<IIIII", ba, pos + 8)
            is_utf8 = (flags & 0x100) != 0
            offs = struct.unpack_from(f"<{scnt}I", ba, pos + 28)
            base = pos + sstart
            for o in offs:
                p = base + o
                if is_utf8:
                    l1 = ba[p]; p += 1
                    if l1 & 0x80: p += 1
                    l2 = ba[p]; p += 1
                    if l2 & 0x80: l2 = ((l2 & 0x7f) << 8) | ba[p]; p += 1
                    sp.append(ba[p:p + l2].decode("utf-8", "replace"))
                else:
                    l1, = struct.unpack_from("<H", ba, p); p += 2
                    if l1 & 0x8000: l1 = ((l1 & 0x7fff) << 16) | struct.unpack_from("<H", ba, p)[0]; p += 2
                    sp.append(ba[p:p + l1 * 2].decode("utf-16-le", "replace"))
        elif ct == 0x0102:
            ni = struct.unpack_from("<i", ba, pos + 20)[0]
            if root_tag is None and 0 <= ni < len(sp):
                root_tag = sp[ni]
            if root_tag not in DRAWABLE_ROOTS:
                return None, 0
            astart, asize, acnt = struct.unpack_from("<HHH", ba, pos + 24)
            apos = pos + 16 + astart
            for _ in range(acnt):
                if ba[apos + 15] == 0x02:
                    an_idx = struct.unpack_from("<i", ba, apos + 4)[0]
                    aname = sp[an_idx] if 0 <= an_idx < len(sp) else ""
                    aid = struct.unpack_from("<I", ba, apos + 16)[0]
                    val = resolved_attrs.get(aid)
                    if val is None or val[0] == 0x02:
                        # Clean semantic fallback by XML attribute name / file role / target attr name
                        tname = attr_names.get(aid, "").lower()
                        if aname == "alpha":
                            val = (0x04, flt_bits(0.5))
                        elif aname == "interpolator":
                            val = (0x01, 0x010a000b)  # @android:anim/linear_interpolator
                        elif aname in ("duration", "startDelay"):
                            val = (0x10, 150 if aname == "duration" else 0)
                        elif aname in ("radius", "cornerSize"):
                            val = (0x05, (8 << 8) | 0x01)  # 8dp
                        elif "text_button_background" in xl or "outlined_background" in xl:
                            val = (0x1c, 0x00000000)  # M3 text/outlined button default container is transparent!
                        elif "button_background" in xl or "icon_button_container" in xl or "fab_efab_background" in xl:
                            val = (0x1c, 0xFFE9EEF6)  # M3 light tonal container surface
                        elif "surface" in tname or "background" in tname:
                            val = (0x1c, 0xFFFFFFFF)
                        elif "primary" in tname or "accent" in tname:
                            val = (0x1c, 0xFF0B57D0)
                        elif "outline" in tname or "divider" in tname:
                            val = (0x1c, 0xFFDADCE0)
                        elif "error" in tname:
                            val = (0x1c, 0xFFD93025)
                        else:
                            val = (0x1c, 0xFF444746)
                    # If XML expects a color/tint/startColor/endColor but theme resolved to a non-color ref, fall back to solid color
                    if aname in ("color", "tint", "startColor", "endColor") and val[0] not in (0x1c, 0x1d, 0x1e, 0x1f, 0x01):
                        val = (0x1c, 0xFFFFFFFF)
                    ba[apos + 15] = val[0]
                    struct.pack_into("<I", ba, apos + 16, val[1] & 0xffffffff)
                    patched += 1
                apos += asize
        pos += cs
    return (bytes(ba), patched) if patched > 0 else (None, 0)


# API 21+ framework theme attrs that KitKat themes never define -> API 19 equivalents / light defaults
FW_ATTR_FIX = {
    0x0101045c: (0x02, 0x0101030e),  # selectableItemBackgroundBorderless -> selectableItemBackground
    0x01010429: (0x1c, 0xFF5F6368),  # colorControlNormal
    0x0101042a: (0x1c, 0xFF1A73E8),  # colorControlActivated
    0x0101042b: (0x1c, 0xFFDADCE0),  # colorButtonNormal
    0x0101042c: (0x1c, 0x1F000000),  # colorControlHighlight
    0x01010433: (0x1c, 0xFF1A73E8),  # colorPrimary
    0x01010434: (0x1c, 0xFF174EA6),  # colorPrimaryDark
    0x01010435: (0x1c, 0xFF1A73E8),  # colorAccent
    0x010104e2: (0x1c, 0xFFD93025),  # colorError
}


def build_string_pool_utf16(strings):
    offsets = []
    blob = bytearray()
    for s in strings:
        offsets.append(len(blob))
        u16 = s.encode("utf-16-le")
        nchars = len(u16) // 2
        if nchars >= 0x8000:
            blob += struct.pack("<HH", 0x8000 | (nchars >> 16), nchars & 0xffff)
        else:
            blob += struct.pack("<H", nchars)
        blob += u16 + b"\x00\x00"
    while len(blob) % 4 != 0:
        blob.append(0)
    hdr_sz = 28
    strings_start = hdr_sz + 4 * len(strings)
    chunk_sz = strings_start + len(blob)
    hdr = struct.pack("<HHIIIIII", 0x0001, hdr_sz, chunk_sz, len(strings), 0, 0, strings_start, 0)
    off_bytes = struct.pack(f"<{len(offsets)}I", *offsets) if offsets else b""
    return hdr + off_bytes + bytes(blob)


def rewrite_axml_container(raw: bytes, new_root_tag: str, drop_mask: bool = False, drop_transitions: bool = False):
    """Rewrite a <ripple> -> <layer-list> (dropping @android:id/mask) or
    <animated-selector> -> <selector> (dropping <transition>) while preserving ALL real content items!
    Returns None if no content items remain (caller should use fallback stub)."""
    strings, res_ids, _ = decode_axml(raw)
    if not strings:
        return None
    new_tag_idx = len(strings)
    out_strings = list(strings) + [new_root_tag]

    pos = 8
    chunks = []
    depth = 0
    skip_depth = 0
    kept_items = 0

    while pos + 8 <= len(raw):
        ct, hs, cs = struct.unpack_from("<HHI", raw, pos)
        if cs < 8 or pos + cs > len(raw):
            break
        chunk = bytearray(raw[pos:pos + cs])
        if ct == 0x0001:
            chunks.append(build_string_pool_utf16(out_strings))
        elif ct == 0x0102:  # START_TAG
            ns, name_idx = struct.unpack_from("<II", chunk, 16)
            astart, asize, acnt = struct.unpack_from("<HHH", chunk, 24)
            tag = strings[name_idx] if name_idx < len(strings) else ""
            if depth == 0:
                # Replace root tag name & strip root attributes (ripple color/radius, animated-selector w/h)
                new_root = bytearray(36)
                new_root[0:16] = chunk[0:16]
                struct.pack_into("<I", new_root, 4, 36)
                struct.pack_into("<IIHHHHHH", new_root, 16, ns, new_tag_idx, 20, 20, 0, 0, 0, 0)
                chunks.append(bytes(new_root))
                depth = 1
            elif skip_depth > 0:
                depth += 1
            else:
                # Check if depth-1 mask item or transition should be dropped
                should_drop = False
                if depth == 1:
                    if drop_transitions and tag == "transition":
                        should_drop = True
                    elif drop_mask and tag == "item":
                        apos = 16 + astart
                        for i in range(acnt):
                            a_name = struct.unpack_from("<I", chunk, apos + i * asize + 4)[0]
                            a_type = chunk[apos + i * asize + 15]
                            a_data = struct.unpack_from("<I", chunk, apos + i * asize + 16)[0]
                            rid = res_ids[a_name] if a_name < len(res_ids) else 0
                            if rid == 0x010100d0 and a_type == 0x01 and a_data == 0x0102002e:
                                should_drop = True
                                break
                depth += 1
                if should_drop:
                    skip_depth = depth
                else:
                    if depth == 2 and tag == "item":
                        kept_items += 1
                    # Also patch any API 21+ framework @android:color refs (>0x0106001b) -> light Material surface
                    apos = 16 + astart
                    for i in range(acnt):
                        if chunk[apos + i * asize + 15] == 0x01:
                            ad = struct.unpack_from("<I", chunk, apos + i * asize + 16)[0]
                            if 0x0106001c <= ad <= 0x0106ffff:
                                chunk[apos + i * asize + 15] = 0x1c
                                struct.pack_into("<I", chunk, apos + i * asize + 16, 0xFFE9EEF6)
                    chunks.append(bytes(chunk))
        elif ct == 0x0103:  # END_TAG
            if skip_depth > 0:
                if depth == skip_depth:
                    skip_depth = 0
                depth -= 1
            else:
                depth -= 1
                if depth == 0:
                    struct.pack_into("<I", chunk, 20, new_tag_idx)
                chunks.append(bytes(chunk))
        elif ct == 0x0104:  # CDATA
            if skip_depth == 0:
                chunks.append(bytes(chunk))
        else:
            chunks.append(bytes(chunk))
        pos += cs

    if kept_items == 0 or depth != 0:
        return None
    body = b"".join(chunks)
    out = struct.pack("<HHI", 0x0003, 0x0008, 8 + len(body)) + body
    # Self-verify parsed AXML is valid and balanced!
    _, _, evs = decode_axml(out)
    if not evs or evs[0][1] != new_root_tag:
        return None
    return out


def rewrite_nested_ripples(raw: bytes):
    """Convert any nested <ripple> (e.g. inside <inset> or <layer-list> such as QuickActionSearchWidget
    backgrounds) into <layer-list>, dropping direct @android:id/mask items so Android 4.0-4.4 Launchers
    and View inflaters never throw XmlPullParserException: invalid drawable tag ripple!"""
    if len(raw) < 16 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None
    strings, res_ids, evs = decode_axml(raw)
    if not strings or not any(k == "START" and t == "ripple" for k, t, _ in evs):
        return None

    ll_idx = len(strings)
    out_strings = list(strings) + ["layer-list"]

    pos = 8
    chunks = []
    depth = 0
    ripple_depths = set()
    skip_depth = 0

    while pos + 8 <= len(raw):
        ct, hs, cs = struct.unpack_from("<HHI", raw, pos)
        if cs < 8 or pos + cs > len(raw):
            break
        chunk = bytearray(raw[pos:pos + cs])
        if ct == 0x0001:
            chunks.append(build_string_pool_utf16(out_strings))
        elif ct == 0x0102:  # START_TAG
            ns, name_idx = struct.unpack_from("<II", chunk, 16)
            astart, asize, acnt = struct.unpack_from("<HHH", chunk, 24)
            tag = strings[name_idx] if name_idx < len(strings) else ""
            if skip_depth > 0:
                depth += 1
            elif tag == "ripple":
                new_tag = bytearray(36)
                new_tag[0:16] = chunk[0:16]
                struct.pack_into("<I", new_tag, 4, 36)
                struct.pack_into("<IIHHHHHH", new_tag, 16, ns, ll_idx, 20, 20, 0, 0, 0, 0)
                chunks.append(bytes(new_tag))
                depth += 1
                ripple_depths.add(depth)
            else:
                should_drop = False
                if depth in ripple_depths and tag == "item":
                    apos = 16 + astart
                    for i in range(acnt):
                        a_name = struct.unpack_from("<I", chunk, apos + i * asize + 4)[0]
                        a_type = chunk[apos + i * asize + 15]
                        a_data = struct.unpack_from("<I", chunk, apos + i * asize + 16)[0]
                        rid = res_ids[a_name] if a_name < len(res_ids) else 0
                        if rid == 0x010100d0 and a_type == 0x01 and a_data == 0x0102002e:
                            should_drop = True
                            break
                depth += 1
                if should_drop:
                    skip_depth = depth
                else:
                    apos = 16 + astart
                    for i in range(acnt):
                        if chunk[apos + i * asize + 15] == 0x01:
                            ad = struct.unpack_from("<I", chunk, apos + i * asize + 16)[0]
                            if 0x0106001c <= ad <= 0x0106ffff:
                                chunk[apos + i * asize + 15] = 0x1c
                                struct.pack_into("<I", chunk, apos + i * asize + 16, 0xFFE9EEF6)
                    chunks.append(bytes(chunk))
        elif ct == 0x0103:  # END_TAG
            if skip_depth > 0:
                if depth == skip_depth:
                    skip_depth = 0
                depth -= 1
            else:
                if depth in ripple_depths:
                    ripple_depths.remove(depth)
                    struct.pack_into("<I", chunk, 20, ll_idx)
                depth -= 1
                chunks.append(bytes(chunk))
        elif ct == 0x0104:
            if skip_depth == 0:
                chunks.append(bytes(chunk))
        else:
            chunks.append(bytes(chunk))
        pos += cs

    if depth != 0:
        return None
    body = b"".join(chunks)
    out = struct.pack("<HHI", 0x0003, 0x0008, 8 + len(body)) + body
    _, _, cevs = decode_axml(out)
    if not cevs or any(k == "START" and t == "ripple" for k, t, _ in cevs):
        return None
    return out


def bake_csl_alpha(raw: bytes, color_map: dict, float_map: dict, resolved_attrs: dict):
    """Bake API 23 android:alpha (0x0101031f) into android:color (0x010101a5) in-place for
    ColorStateList <selector> XMLs (Android 4.4 KitKat ignores android:alpha on ColorStateList items!)."""
    if len(raw) < 8 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None, 0
    strings, res_ids, evs = decode_axml(raw)
    if not evs or evs[0][1] != "selector":
        return None, 0

    ba = bytearray(raw)
    pos = 8
    baked = 0
    while pos + 8 <= len(ba):
        ct, hs, cs = struct.unpack_from("<HHI", ba, pos)
        if cs < 8 or pos + cs > len(ba):
            break
        if ct == 0x0102:
            name_idx = struct.unpack_from("<I", ba, pos + 20)[0]
            tag = strings[name_idx] if name_idx < len(strings) else ""
            if tag == "item":
                astart, asize, acnt = struct.unpack_from("<HHH", ba, pos + 24)
                apos = pos + 16 + astart
                color_off = None
                alpha_val = None
                for i in range(acnt):
                    off = apos + i * asize
                    a_name = struct.unpack_from("<I", ba, off + 4)[0]
                    rid = res_ids[a_name] if a_name < len(res_ids) else 0
                    if rid == 0x010101a5:
                        color_off = off
                    elif rid == 0x0101031f:
                        at = ba[off + 15]
                        ad = struct.unpack_from("<I", ba, off + 16)[0]
                        if at == 0x04:
                            alpha_val = decode_float(ad)
                        elif at == 0x01 and ad in float_map:
                            alpha_val = float_map[ad]
                        elif at == 0x02 and ad in resolved_attrs and resolved_attrs[ad][0] == 0x04:
                            alpha_val = decode_float(resolved_attrs[ad][1])
                if color_off is not None and alpha_val is not None:
                    ct_v = ba[color_off + 15]
                    cd_v = struct.unpack_from("<I", ba, color_off + 16)[0]
                    base_argb = None
                    if ct_v in (0x1c, 0x1d, 0x1e, 0x1f):
                        base_argb = cd_v | (0xFF000000 if ct_v in (0x1d, 0x1f) else 0)
                    elif ct_v == 0x01:
                        if cd_v in color_map:
                            base_argb = color_map[cd_v]
                        elif cd_v == 0x0106000b:
                            base_argb = 0xFFFFFFFF
                        elif cd_v == 0x0106000c:
                            base_argb = 0xFF000000
                        elif cd_v == 0x0106000d:
                            base_argb = 0x00000000
                    elif ct_v == 0x02 and cd_v in resolved_attrs:
                        rvt, rvd = resolved_attrs[cd_v]
                        if rvt in (0x1c, 0x1d, 0x1e, 0x1f):
                            base_argb = rvd | (0xFF000000 if rvt in (0x1d, 0x1f) else 0)
                        elif rvt == 0x01 and rvd in color_map:
                            base_argb = color_map[rvd]
                    if base_argb is not None:
                        old_a = (base_argb >> 24) & 0xFF
                        new_a = max(0, min(255, int(round(old_a * alpha_val))))
                        new_argb = (new_a << 24) | (base_argb & 0x00FFFFFF)
                        ba[color_off + 15] = 0x1c
                        struct.pack_into("<I", ba, color_off + 16, new_argb)
                        baked += 1
        pos += cs
    return (bytes(ba), baked) if baked > 0 else (None, 0)


def bake_shape_tint(raw: bytes, color_map: dict, resolved_attrs: dict):
    """Bake API 21 <shape android:tint="..."> into child <solid>/<stroke> android:color in-place!
    On Android 4.4 KitKat (API 19), GradientDrawable ignores android:tint on <shape>, so shapes like
    Preference dividers (<shape android:tint="#FFDDE3EA"><solid android:color="@android:color/black"/>)
    render as harsh solid pitch-black (#FF000000) lines without this baking."""
    if len(raw) < 8 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None, 0
    strings, res_ids, evs = decode_axml(raw)
    if not evs or evs[0][1] != "shape":
        return None, 0
    root_attrs = evs[0][2]
    if 0x01010121 not in root_attrs:
        return None, 0

    def _resolve_argb(vt, vd):
        if vt in (0x1c, 0x1d, 0x1e, 0x1f):
            return vd | (0xFF000000 if vt in (0x1d, 0x1f) else 0)
        if vt == 0x01:
            if vd in color_map:
                return color_map[vd]
            if vd == 0x0106000b: return 0xFFFFFFFF
            if vd == 0x0106000c: return 0xFF000000
            if vd == 0x0106000d: return 0x00000000
        if vt == 0x02 and vd in resolved_attrs:
            rvt, rvd = resolved_attrs[vd]
            if rvt in (0x1c, 0x1d, 0x1e, 0x1f):
                return rvd | (0xFF000000 if rvt in (0x1d, 0x1f) else 0)
            if rvt == 0x01 and rvd in color_map:
                return color_map[rvd]
        return None

    tt, td, _, _ = root_attrs[0x01010121]
    tint_argb = _resolve_argb(tt, td)
    if tint_argb is None:
        return None, 0

    ba = bytearray(raw)
    pos = 8
    baked = 0
    tint_a = (tint_argb >> 24) & 0xFF
    tint_rgb = tint_argb & 0x00FFFFFF
    while pos + 8 <= len(ba):
        ct, hs, cs = struct.unpack_from("<HHI", ba, pos)
        if cs < 8 or pos + cs > len(ba):
            break
        if ct == 0x0102:
            name_idx = struct.unpack_from("<I", ba, pos + 20)[0]
            tag = strings[name_idx] if name_idx < len(strings) else ""
            if tag in ("solid", "stroke"):
                astart, asize, acnt = struct.unpack_from("<HHH", ba, pos + 24)
                apos = pos + 16 + astart
                for i in range(acnt):
                    off = apos + i * asize
                    a_name = struct.unpack_from("<I", ba, off + 4)[0]
                    rid = res_ids[a_name] if a_name < len(res_ids) else 0
                    if rid == 0x010101a5:
                        orig_argb = _resolve_argb(ba[off + 15], struct.unpack_from("<I", ba, off + 16)[0])
                        orig_a = ((orig_argb >> 24) & 0xFF) if orig_argb is not None else 0xFF
                        final_a = (orig_a * tint_a) // 255
                        final_argb = (final_a << 24) | tint_rgb
                        ba[off + 15] = 0x1c
                        struct.pack_into("<I", ba, off + 16, final_argb)
                        baked += 1
        pos += cs
    return (bytes(ba), baked) if baked > 0 else (None, 0)



def flatten_shape_csl_colors(raw: bytes, color_map: dict, xml_rids: set):
    """Flatten <solid>/<stroke> android:color referencing a .xml ColorStateList into concrete ARGB8."""
    if len(raw) < 8 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None, 0
    strings, res_ids, evs = decode_axml(raw)
    if not evs or evs[0][1] not in ("shape", "layer-list", "selector", "inset"):
        return None, 0
    ba = bytearray(raw)
    pos = 8
    fixed = 0
    while pos + 8 <= len(ba):
        ct, hs, cs = struct.unpack_from("<HHI", ba, pos)
        if cs < 8 or pos + cs > len(ba):
            break
        if ct == 0x0102:
            name_idx = struct.unpack_from("<I", ba, pos + 20)[0]
            tag = strings[name_idx] if name_idx < len(strings) else ""
            if tag in ("solid", "stroke"):
                astart, asize, acnt = struct.unpack_from("<HHH", ba, pos + 24)
                apos = pos + 16 + astart
                for i in range(acnt):
                    off = apos + i * asize
                    a_name = struct.unpack_from("<I", ba, off + 4)[0]
                    rid = res_ids[a_name] if a_name < len(res_ids) else 0
                    if rid == 0x010101a5 and ba[off + 15] == 0x01:
                        ref_id = struct.unpack_from("<I", ba, off + 16)[0]
                        if ref_id in xml_rids and ref_id in color_map:
                            ba[off + 15] = 0x1c
                            struct.pack_into("<I", ba, off + 16, color_map[ref_id] & 0xffffffff)
                            fixed += 1
        pos += cs
    return (bytes(ba), fixed) if fixed > 0 else (None, 0)


def strip_relative_gravity_axml(raw: bytes):
    """Mask off API 17 RELATIVE_LAYOUT_DIRECTION (0x00800000) from gravity/layout_gravity attrs in binary XML.
    Android 4.0 (API 15) FrameLayout/LinearLayout do not clear bit 0x00800000, causing END (0x800005) to
    fall through to LEFT and pile right-aligned toolbar buttons on top of the left edge!"""
    if len(raw) < 8 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None, 0
    ba = bytearray(raw)
    pos = 8
    rids = []
    fixed = 0
    while pos + 8 <= len(ba):
        ct, hs, cs = struct.unpack_from("<HHI", ba, pos)
        if cs < 8 or pos + cs > len(ba):
            break
        if ct == 0x0180:
            rids = list(struct.unpack_from(f"<{(cs - hs) // 4}I", ba, pos + hs))
        elif ct == 0x0102:
            astart, asize, acnt = struct.unpack_from("<HHH", ba, pos + 24)
            apos = pos + 16 + astart
            for i in range(acnt):
                off = apos + i * asize
                a_name = struct.unpack_from("<I", ba, off + 4)[0]
                rid = rids[a_name] if a_name < len(rids) else 0
                if rid in (0x010100af, 0x010100b3) and ba[off + 15] in (0x10, 0x11):
                    val = struct.unpack_from("<I", ba, off + 16)[0]
                    if val & 0x00800000:
                        struct.pack_into("<I", ba, off + 16, val & ~0x00800000)
                        fixed += 1
        pos += cs
    return (bytes(ba), fixed) if fixed > 0 else (None, 0)


ICS_RTL_TO_LTR = {
    0x010103b3: 0x010100d6,  # paddingStart -> paddingLeft
    0x010103b4: 0x010100d8,  # paddingEnd -> paddingRight
    0x010103b5: 0x010100f7,  # layout_marginStart -> layout_marginLeft
    0x010103b6: 0x010100f9,  # layout_marginEnd -> layout_marginRight
    0x01010392: 0x0101016f,  # drawableStart -> drawableLeft
    0x01010393: 0x01010170,  # drawableEnd -> drawableRight
    0x010103b7: 0x01010182,  # layout_toStartOf -> layout_toLeftOf
    0x010103b8: 0x01010183,  # layout_toEndOf -> layout_toRightOf
    0x010103b9: 0x01010187,  # layout_alignStart -> layout_alignLeft
    0x010103ba: 0x01010189,  # layout_alignEnd -> layout_alignRight
    0x010103bb: 0x0101018b,  # layout_alignParentStart -> layout_alignParentLeft
    0x010103bc: 0x0101018d,  # layout_alignParentEnd -> layout_alignParentRight
}


def backport_rtl_attrs_axml(raw: bytes):
    """Backport API 17 RTL layout attributes -> API 15 LTR attributes while deduplicating collisions
    and strictly re-sorting START_TAG attributes by ascending res_id (preserving id/class/style indices)
    so Android 4.0 ResTable::applyStyle & ResXMLParser::indexOfAttribute work 100% reliably."""
    if len(raw) < 16 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None, 0
    pos = 8
    orig_rids = None
    while pos + 8 <= len(raw):
        ct, hs, cs = struct.unpack_from("<HHI", raw, pos)
        if cs < 8 or pos + cs > len(raw):
            break
        if ct == 0x0180:
            orig_rids = list(struct.unpack_from(f"<{(cs - hs) // 4}I", raw, pos + hs))
            break
        pos += cs
    if not orig_rids or not any(r in ICS_RTL_TO_LTR for r in orig_rids):
        return None, 0

    new_rids = list(orig_rids)
    existing_ltr_idx = {r: idx for idx, r in enumerate(orig_rids)}
    idx_remap = {}
    for idx, r in enumerate(orig_rids):
        if r in ICS_RTL_TO_LTR:
            ltr = ICS_RTL_TO_LTR[r]
            if ltr in existing_ltr_idx:
                idx_remap[idx] = existing_ltr_idx[ltr]
            else:
                new_rids[idx] = ltr
                existing_ltr_idx[ltr] = idx

    chunks = []
    pos = 8
    total_remapped = 0
    while pos + 8 <= len(raw):
        ct, hs, cs = struct.unpack_from("<HHI", raw, pos)
        if cs < 8 or pos + cs > len(raw):
            break
        chunk = bytearray(raw[pos:pos + cs])
        if ct == 0x0180:
            struct.pack_into(f"<{len(new_rids)}I", chunk, hs, *new_rids)
            chunks.append(bytes(chunk))
        elif ct == 0x0102:
            astart, asize, acnt, id_idx, cls_idx, sty_idx = struct.unpack_from("<HHHHHH", chunk, 24)
            apos = 16 + astart
            attrs_list = []
            tag_changed = False
            for i in range(acnt):
                off = apos + i * asize
                rec = bytearray(chunk[off:off + asize])
                a_name = struct.unpack_from("<I", rec, 4)[0]
                orig_rid = orig_rids[a_name] if a_name < len(orig_rids) else 0
                is_rtl = orig_rid in ICS_RTL_TO_LTR
                if is_rtl:
                    tag_changed = True
                    total_remapped += 1
                    # Replace undefined/API-17+ ?android:attr/* dimension references on backported padding/margin
                    # (e.g. ?android:attr/scrollbarSize=0x01010063 in Preference layouts crashes API 15 View.<init>,
                    #  and ?android:attr/listPreferredItemPaddingStart/End 0x010103bd/0x010103be don't exist on API 15!)
                    if rec[15] == 0x02:
                        ref_attr = struct.unpack_from("<I", rec, 16)[0]
                        if ref_attr in (0x010103bd, 0x010103be):
                            rec[15] = 0x05  # TYPE_DIMENSION: 16dp
                            struct.pack_into("<I", rec, 16, (16 << 8) | 0x01)
                        elif ref_attr == 0x01010063:
                            rec[15] = 0x05  # TYPE_DIMENSION: 10dp
                            struct.pack_into("<I", rec, 16, (10 << 8) | 0x01)
                        elif ref_attr == 0x0101004e:
                            rec[15] = 0x05  # TYPE_DIMENSION: 48dp
                            struct.pack_into("<I", rec, 16, (48 << 8) | 0x01)
                    if a_name in idx_remap:
                        a_name = idx_remap[a_name]
                        struct.pack_into("<I", rec, 4, a_name)
                    eff_rid = new_rids[a_name] if a_name < len(new_rids) else 0
                else:
                    eff_rid = orig_rid
                attrs_list.append((i + 1, eff_rid, is_rtl, bytes(rec)))

            if tag_changed:
                by_rid = {}
                deduped = []
                for item in attrs_list:
                    orig1, eff_rid, is_rtl, rec_b = item
                    if eff_rid != 0:
                        if eff_rid in by_rid:
                            prev_pos, prev_is_rtl = by_rid[eff_rid]
                            if is_rtl and not prev_is_rtl:
                                deduped[prev_pos] = item
                                by_rid[eff_rid] = (prev_pos, is_rtl)
                            continue
                        by_rid[eff_rid] = (len(deduped), is_rtl)
                    deduped.append(item)

                deduped.sort(key=lambda x: (x[1] if x[1] != 0 else 0xFFFFFFFF, x[0]))

                orig_to_new = {item[0]: new_i + 1 for new_i, item in enumerate(deduped)}
                new_id = orig_to_new.get(id_idx, 0) if id_idx else 0
                new_cls = orig_to_new.get(cls_idx, 0) if cls_idx else 0
                new_sty = orig_to_new.get(sty_idx, 0) if sty_idx else 0

                new_chunk = bytearray(chunk[:apos])
                for _, _, _, rec_b in deduped:
                    new_chunk += rec_b
                struct.pack_into("<I", new_chunk, 4, len(new_chunk))
                struct.pack_into("<HHHH", new_chunk, 28, len(deduped), new_id, new_cls, new_sty)
                chunks.append(bytes(new_chunk))
            else:
                chunks.append(bytes(chunk))
        else:
            chunks.append(bytes(chunk))
        pos += cs

    if total_remapped == 0:
        return None, 0
    body = b"".join(chunks)
    out = struct.pack("<HHI", 0x0003, 0x0008, 8 + len(body)) + body
    return out, total_remapped


ICS_API26_BOX_EXPAND = {
    0x0101053b: ((0x010100f7, "layout_marginLeft"), (0x010100f9, "layout_marginRight")),
    0x0101053c: ((0x010100f8, "layout_marginTop"),  (0x010100fa, "layout_marginBottom")),
    0x0101053d: ((0x010100d6, "paddingLeft"),       (0x010100d8, "paddingRight")),
    0x0101053e: ((0x010100d7, "paddingTop"),        (0x010100d9, "paddingBottom")),
}


def expand_api26_box_attrs_axml(raw: bytes):
    """Expand API 26 android:layout_marginHorizontal/Vertical & paddingHorizontal/Vertical
    into API 1 left/right/top/bottom pairs, properly inserting missing names into STRING_POOL
    and RESOURCE_MAP, deduplicating without overwriting explicit sides, and sorting START_TAG
    attributes by ascending res_id for Android 4.0 ResXMLParser."""
    if len(raw) < 16 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None, 0
    strings, orig_rids, _ = decode_axml(raw)
    if not orig_rids or not any(r in ICS_API26_BOX_EXPAND for r in orig_rids):
        return None, 0

    # Determine which target (rid, name) pairs need to be inserted at index M = len(orig_rids)
    M = len(orig_rids)
    rid_to_idx = {r: idx for idx, r in enumerate(orig_rids)}
    inserted_names = []
    inserted_rids = []
    for r in orig_rids:
        if r in ICS_API26_BOX_EXPAND:
            for trid, tname in ICS_API26_BOX_EXPAND[r]:
                if trid not in rid_to_idx:
                    rid_to_idx[trid] = M + len(inserted_rids)
                    inserted_rids.append(trid)
                    inserted_names.append(tname)

    K = len(inserted_rids)
    new_strings = strings[:M] + inserted_names + strings[M:]
    new_rids = list(orig_rids) + inserted_rids

    def shift_idx(sidx):
        if sidx == 0xFFFFFFFF:
            return sidx
        return sidx + K if sidx >= M else sidx

    chunks = []
    pos = 8
    total_expanded = 0
    while pos + 8 <= len(raw):
        ct, hs, cs = struct.unpack_from("<HHI", raw, pos)
        if cs < 8 or pos + cs > len(raw):
            break
        chunk = bytearray(raw[pos:pos + cs])
        if ct == 0x0001:
            chunks.append(build_string_pool_utf16(new_strings))
        elif ct == 0x0180:
            rmap = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(new_rids)) + struct.pack(f"<{len(new_rids)}I", *new_rids)
            chunks.append(rmap)
        elif ct in (0x0100, 0x0101, 0x0103):  # START_NS, END_NS, END_TAG
            if K > 0:
                v1, v2 = struct.unpack_from("<II", chunk, 16)
                struct.pack_into("<II", chunk, 16, shift_idx(v1), shift_idx(v2))
            chunks.append(bytes(chunk))
        elif ct == 0x0104:  # CDATA
            if K > 0:
                v1 = struct.unpack_from("<I", chunk, 16)[0]
                struct.pack_into("<I", chunk, 16, shift_idx(v1))
                if len(chunk) >= 28 and chunk[23] == 0x03:
                    v2 = struct.unpack_from("<I", chunk, 24)[0]
                    struct.pack_into("<I", chunk, 24, shift_idx(v2))
            chunks.append(bytes(chunk))
        elif ct == 0x0102:  # START_TAG
            if K > 0:
                ns_i, nm_i = struct.unpack_from("<II", chunk, 16)
                struct.pack_into("<II", chunk, 16, shift_idx(ns_i), shift_idx(nm_i))
            astart, asize, acnt, id_idx, cls_idx, sty_idx = struct.unpack_from("<HHHHHH", chunk, 24)
            apos = 16 + astart
            attrs_list = []
            tag_expanded = False
            for i in range(acnt):
                off = apos + i * asize
                rec = bytearray(chunk[off:off + asize])
                a_ns, a_name, a_raw = struct.unpack_from("<III", rec, 0)
                orig_rid = orig_rids[a_name] if a_name < len(orig_rids) else 0
                if K > 0:
                    a_ns = shift_idx(a_ns)
                    a_name = shift_idx(a_name)
                    a_raw = shift_idx(a_raw)
                    struct.pack_into("<III", rec, 0, a_ns, a_name, a_raw)
                    if rec[15] == 0x03:
                        a_dat = struct.unpack_from("<I", rec, 16)[0]
                        struct.pack_into("<I", rec, 16, shift_idx(a_dat))
                if orig_rid in ICS_API26_BOX_EXPAND:
                    tag_expanded = True
                    total_expanded += 1
                    for trid, _ in ICS_API26_BOX_EXPAND[orig_rid]:
                        rec2 = bytearray(rec)
                        struct.pack_into("<I", rec2, 4, rid_to_idx[trid])
                        attrs_list.append((i + 1, trid, True, bytes(rec2)))
                else:
                    attrs_list.append((i + 1, orig_rid, False, bytes(rec)))

            if tag_expanded:
                # Deduplicate: explicit left/right/top/bottom (is_exp=False) takes priority over expanded Horizontal/Vertical!
                by_rid = {}
                deduped = []
                for item in attrs_list:
                    orig1, eff_rid, is_exp, rec_b = item
                    if eff_rid != 0:
                        if eff_rid in by_rid:
                            prev_pos, prev_is_exp = by_rid[eff_rid]
                            if not is_exp and prev_is_exp:
                                deduped[prev_pos] = item
                                by_rid[eff_rid] = (prev_pos, is_exp)
                            continue
                        by_rid[eff_rid] = (len(deduped), is_exp)
                    deduped.append(item)
                deduped.sort(key=lambda x: (x[1] if x[1] != 0 else 0xFFFFFFFF, x[0]))
                orig_to_new = {}
                for new_i, item in enumerate(deduped):
                    if item[0] not in orig_to_new:
                        orig_to_new[item[0]] = new_i + 1
                new_id = orig_to_new.get(id_idx, 0) if id_idx else 0
                new_cls = orig_to_new.get(cls_idx, 0) if cls_idx else 0
                new_sty = orig_to_new.get(sty_idx, 0) if sty_idx else 0
                new_chunk = bytearray(chunk[:apos])
                for _, _, _, rec_b in deduped:
                    new_chunk += rec_b
                struct.pack_into("<I", new_chunk, 4, len(new_chunk))
                struct.pack_into("<HHHH", new_chunk, 28, len(deduped), new_id, new_cls, new_sty)
                chunks.append(bytes(new_chunk))
            else:
                new_chunk = bytearray(chunk[:apos])
                for _, _, _, rec_b in attrs_list:
                    new_chunk += rec_b
                chunks.append(bytes(new_chunk))
        else:
            chunks.append(bytes(chunk))
        pos += cs

    if total_expanded == 0:
        return None, 0
    body = b"".join(chunks)
    out = struct.pack("<HHI", 0x0003, 0x0008, 8 + len(body)) + body
    return out, total_expanded

def patch_axml_fw_attrs(raw: bytes):
    """Rewrite TYPE_ATTRIBUTE values pointing to API 21+ framework attrs in any binary XML (same length)."""
    if len(raw) < 8 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None
    ba = bytearray(raw)
    pos, n = 8, 0
    while pos + 8 <= len(ba):
        ct, hs, cs = struct.unpack_from("<HHI", ba, pos)
        if cs < 8 or pos + cs > len(ba):
            break
        if ct == 0x0102:
            astart, asize, acnt = struct.unpack_from("<HHH", ba, pos + 24)
            apos = pos + 16 + astart
            for _ in range(acnt):
                if ba[apos + 15] == 0x02:
                    rep = FW_ATTR_FIX.get(struct.unpack_from("<I", ba, apos + 16)[0])
                    if rep:
                        ba[apos + 15] = rep[0]
                        struct.pack_into("<I", ba, apos + 16, rep[1])
                        n += 1
                apos += asize
        pos += cs
    return bytes(ba) if n else None


def build_style_remap():
    """Build exact API 23 -> API 19 remap table for colliding 0x0103xxxx framework styles."""
    out19 = subprocess.check_output([AAPT, "dump", "resources", ANDROID_19], text=True, errors="replace")
    fw19 = {int(m.group(1), 16): m.group(2).rstrip(":") for m in re.finditer(r"resource (0x01[0-9a-fA-F]{6}) (android:\S+)", out19)}
    fw19_by_name = {v: k for k, v in fw19.items()}

    out23 = subprocess.check_output([AAPT, "dump", "resources", ANDROID_23], text=True, errors="replace")
    fw23 = {int(m.group(1), 16): m.group(2).rstrip(":") for m in re.finditer(r"resource (0x01[0-9a-fA-F]{6}) (android:\S+)", out23)}

    remap = {}
    for rid, name23 in fw23.items():
        if (rid >> 16) != 0x0103:
            continue
        if fw19.get(rid) == name23:
            continue
        # Try direct name match (in case ID moved)
        if name23 in fw19_by_name:
            remap[rid] = fw19_by_name[name23]
            continue
        # Map Material -> Holo, or progressively strip suffixes
        cand = name23.replace(".Material", ".Holo")
        # Special well-known mappings
        special = {
            "android:style/Theme.Material.Light": "android:style/Theme.Holo.Light",
            "android:style/Theme.Material.Light.NoActionBar": "android:style/Theme.Holo.Light.NoActionBar",
            "android:style/Theme.Material.NoActionBar": "android:style/Theme.Holo.NoActionBar",
            "android:style/Theme.Material": "android:style/Theme.Holo",
            "android:style/Theme.DeviceDefault.Dialog.Alert": "android:style/Theme.Holo.Dialog",
            "android:style/Theme.DeviceDefault.Light.Dialog.Alert": "android:style/Theme.Holo.Light.Dialog",
            "android:style/TextAppearance.Material.Body1": "android:style/TextAppearance.Holo.Small",
            "android:style/TextAppearance.Material.Body2": "android:style/TextAppearance.Holo.Small",
            "android:style/TextAppearance.Material.Caption": "android:style/TextAppearance.Holo.Small",
            "android:style/TextAppearance.Material.Subhead": "android:style/TextAppearance.Holo.Medium",
            "android:style/TextAppearance.Material.Title": "android:style/TextAppearance.Holo.Large",
            "android:style/TextAppearance.Material.Headline": "android:style/TextAppearance.Holo.Large",
            "android:style/TextAppearance.Material.Display1": "android:style/TextAppearance.Holo.Large",
            "android:style/TextAppearance.Material.Display2": "android:style/TextAppearance.Holo.Large",
            "android:style/TextAppearance.Material.Display3": "android:style/TextAppearance.Holo.Large",
            "android:style/TextAppearance.Material.Display4": "android:style/TextAppearance.Holo.Large",
            "android:style/TextAppearance.Material.Button": "android:style/TextAppearance.Holo.Medium",
            "android:style/Widget.Material.Button.Colored": "android:style/Widget.Holo.Button",
            "android:style/Widget.Material.Toolbar.Button.Navigation": "android:style/Widget.Holo.Light.ActionButton",
            "android:style/Animation.VoiceActivity": "android:style/Animation.Activity",
            "android:style/Animation.LockScreen": "android:style/Animation",
            "android:style/Animation.OptionsPanel": "android:style/Animation",
            "android:style/DialogWindowTitleBackground": "android:style/WindowTitleBackground",
        }
        if name23 in special and special[name23] in fw19_by_name:
            remap[rid] = fw19_by_name[special[name23]]
            continue
        # Progressive prefix fallback
        cur = cand
        while "." in cur:
            if cur in fw19_by_name:
                remap[rid] = fw19_by_name[cur]
                break
            cur = cur.rsplit(".", 1)[0]
        if rid not in remap:
            if "TextAppearance" in name23:
                remap[rid] = fw19_by_name["android:style/TextAppearance.Holo"]
            elif "Theme" in name23:
                remap[rid] = fw19_by_name["android:style/Theme.Holo.Light" if "Light" in name23 else "android:style/Theme.Holo"]
            elif "Animation" in name23:
                remap[rid] = fw19_by_name["android:style/Animation"]
            else:
                remap[rid] = fw19_by_name["android:style/Widget.Holo"]
    return remap


def compile_stub_xmls():
    """Use aapt.exe + android-19.jar to compile clean API-19 binary XML templates."""
    tmp = tempfile.mkdtemp(prefix="kk_xml_")
    os.makedirs(os.path.join(tmp, "res", "anim"), exist_ok=True)
    os.makedirs(os.path.join(tmp, "res", "drawable"), exist_ok=True)
    open(os.path.join(tmp, "AndroidManifest.xml"), "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="kk.stub">'
        '<uses-sdk android:minSdkVersion="14"/>'
        '<application/>'
        '</manifest>'
    )
    open(os.path.join(tmp, "res", "anim", "interp.xml"), "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<accelerateDecelerateInterpolator xmlns:android="http://schemas.android.com/apk/res/android"/>'
    )
    open(os.path.join(tmp, "res", "drawable", "ripple_fb.xml"), "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<selector xmlns:android="http://schemas.android.com/apk/res/android">'
        '<item android:state_pressed="true"><color android:color="#26808080"/></item>'
        '<item android:state_focused="true"><color android:color="#1A808080"/></item>'
        '<item><color android:color="#00000000"/></item>'
        '</selector>'
    )
    open(os.path.join(tmp, "res", "drawable", "selector_fb.xml"), "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<selector xmlns:android="http://schemas.android.com/apk/res/android">'
        '<item><color android:color="#00000000"/></item>'
        '</selector>'
    )
    out_apk = os.path.join(tmp, "stub.apk")
    subprocess.run([AAPT, "package", "-f", "-M", os.path.join(tmp, "AndroidManifest.xml"),
                    "-S", os.path.join(tmp, "res"), "-I", ANDROID_19, "-F", out_apk], check=True)
    with zipfile.ZipFile(out_apk) as z:
        interp_b = z.read("res/anim/interp.xml")
        ripple_b = z.read("res/drawable/ripple_fb.xml")
        sel_b = z.read("res/drawable/selector_fb.xml")
    return interp_b, ripple_b, sel_b


NEW_PKG = "com.androidics.chrome"
OLD_PKG = "com.android.chrome"


def rename_axml_package(raw: bytes, old_pkg: str = OLD_PKG, new_pkg: str = NEW_PKG):
    """Rebuild an AXML file's StringPool replacing old_pkg -> new_pkg (supports arbitrary length change!)."""
    if len(raw) < 16 or struct.unpack_from("<H", raw, 0)[0] != 0x0003:
        return None, 0
    ct, hs, cs = struct.unpack_from("<HHI", raw, 8)
    if ct != 0x0001 or cs < 28 or 8 + cs > len(raw):
        return None, 0
    scnt, style_cnt, flags, sstart, _ = struct.unpack_from("<IIIII", raw, 16)
    assert style_cnt == 0, f"Unexpected style_cnt={style_cnt} in AXML StringPool"
    is_utf8 = (flags & 0x100) != 0
    offs = struct.unpack_from(f"<{scnt}I", raw, 8 + hs)
    base = 8 + sstart
    strings = []
    for o in offs:
        p = base + o
        if is_utf8:
            l1 = raw[p]; p += 1
            if l1 & 0x80: p += 1
            l2 = raw[p]; p += 1
            if l2 & 0x80: l2 = ((l2 & 0x7f) << 8) | raw[p]; p += 1
            strings.append(raw[p:p + l2].decode("utf-8", "replace"))
        else:
            l1, = struct.unpack_from("<H", raw, p); p += 2
            if l1 & 0x8000: l1 = ((l1 & 0x7fff) << 16) | struct.unpack_from("<H", raw, p)[0]; p += 2
            strings.append(raw[p:p + l1 * 2].decode("utf-16-le", "replace"))
    cnt = 0
    new_strings = []
    for s in strings:
        if old_pkg in s:
            cnt += s.count(old_pkg)
            s = s.replace(old_pkg, new_pkg)
        new_strings.append(s)
    if cnt == 0:
        return None, 0
    new_sp = build_string_pool_utf16(new_strings)
    rest = raw[8 + cs:]
    total_sz = 8 + len(new_sp) + len(rest)
    return struct.pack("<HHI", 0x0003, 8, total_sz) + new_sp + rest, cnt


def patch_manifest_kk(ba: bytearray) -> bytes:
    pos = 8
    res_ids = []
    counts = {"minSdk": 0, "extractNativeLibs": 0, "largeHeap": 0, "isolatedProcess": 0}
    while pos + 8 <= len(ba):
        ct, hs, cs = struct.unpack_from("<HHI", ba, pos)
        if cs <= 0:
            break
        if ct == 0x0180:
            res_ids = list(struct.unpack_from(f"<{(cs - hs) // 4}I", ba, pos + hs))
        elif ct == 0x0102:
            astart, asize, acnt = struct.unpack_from("<HHH", ba, pos + 24)
            apos = pos + 16 + astart
            for i in range(acnt):
                _, aname, _, _, _, atype, adata = struct.unpack_from("<IIIHBBI", ba, apos + i * asize)
                rid = res_ids[aname] if aname < len(res_ids) else 0
                if rid == 0x0101020c and atype == 0x10 and adata == 26:
                    struct.pack_into("<I", ba, apos + i * asize + 16, 14)
                    counts["minSdk"] += 1
                elif rid == 0x010104ea and atype == 0x12 and adata == 0:
                    struct.pack_into("<I", ba, apos + i * asize + 16, 0xffffffff)
                    counts["extractNativeLibs"] += 1
                elif rid == 0x0101035a and atype == 0x12 and adata == 0:
                    struct.pack_into("<I", ba, apos + i * asize + 16, 0xffffffff)
                    counts["largeHeap"] += 1
                elif rid == 0x010103a9 and atype == 0x12 and adata != 0:
                    struct.pack_into("<I", ba, apos + i * asize + 16, 0)
                    counts["isolatedProcess"] += 1
        pos += cs
    assert counts["minSdk"] == 1
    renamed, pkg_cnt = rename_axml_package(bytes(ba), OLD_PKG, NEW_PKG)
    assert renamed is not None and pkg_cnt > 0, "Failed renaming package in AndroidManifest.xml!"
    counts["pkgRename"] = pkg_cnt
    print(f"  Manifest patches ({OLD_PKG} -> {NEW_PKG}):", counts)
    return renamed


def main():
    t0 = time.time()
    os.makedirs(RES_OUT, exist_ok=True)
    png_dir = os.path.join(RES_OUT, "png")
    xml_dir = os.path.join(RES_OUT, "xml")
    os.makedirs(png_dir, exist_ok=True)
    os.makedirs(xml_dir, exist_ok=True)

    # Compile VectorRasterizer.java
    java_src = os.path.join(PROJ, "VectorRasterizer.java")
    with open(java_src, "w", encoding="utf-8") as f:
        f.write(VECTOR_RASTERIZER_JAVA)
    subprocess.run([JAVAC, "-d", PROJ, java_src], check=True)

    print("=== Parsing resources.arsc & scanning XML drawables ===")
    with zipfile.ZipFile(ORIG_APK) as z:
        arsc = bytearray(z.read("resources.arsc"))
        color_map, file_map, dimen_map, float_map, int_map = parse_arsc_res_maps(bytes(arsc))
        print(f"  arsc maps: {len(color_map)} colors, {len(file_map)} strings/paths, {len(dimen_map)} dimens, {len(float_map)} floats, {len(int_map)} ints")

        # Resolve light-theme attributes EARLY so VectorRasterizer, xml_color_map, CSL alpha baking,
        # and android:tint flattening all share the exact Material 3 light theme palette!
        resolved_attrs, attr_names = build_theme_attr_map(bytes(arsc), color_map)
        print(f"  Resolved {len(resolved_attrs)} light-theme attributes from resources.arsc")

        def resolve_csl_item_argb(attrs):
            """Resolve an <item>'s android:color (+ optional android:alpha) to concrete ARGB8."""
            if 0x010101a5 not in attrs:
                return None
            t, d, _, _ = attrs[0x010101a5]
            argb = None
            if t in (0x1c, 0x1d, 0x1e, 0x1f):
                argb = d | (0xFF000000 if t in (0x1d, 0x1f) else 0)
            elif t == 0x01:
                if d in color_map:
                    argb = color_map[d]
                elif d == 0x0106000b:
                    argb = 0xFFFFFFFF
                elif d == 0x0106000c:
                    argb = 0xFF000000
                elif d == 0x0106000d:
                    argb = 0x00000000
            elif t == 0x02 and d in resolved_attrs:
                rvt, rvd = resolved_attrs[d]
                if rvt in (0x1c, 0x1d, 0x1e, 0x1f):
                    argb = rvd | (0xFF000000 if rvt in (0x1d, 0x1f) else 0)
                elif rvt == 0x01 and rvd in color_map:
                    argb = color_map[rvd]
            if argb is None:
                return None
            if 0x0101031f in attrs:
                at, ad, _, _ = attrs[0x0101031f]
                af = None
                if at == 0x04:
                    af = decode_float(ad)
                elif at == 0x01 and ad in float_map:
                    af = float_map[ad]
                elif at == 0x02 and ad in resolved_attrs and resolved_attrs[ad][0] == 0x04:
                    af = decode_float(resolved_attrs[ad][1])
                if af is not None:
                    old_a = (argb >> 24) & 0xFF
                    new_a = max(0, min(255, int(round(old_a * af))))
                    argb = (new_a << 24) | (argb & 0x00FFFFFF)
            return argb

        # Extract default solid color (with alpha baked!) from <gradient> and color-state-list <selector> XMLs
        xml_color_map = {}
        for rid, path in file_map.items():
            if not path.endswith(".xml"):
                continue
            try:
                raw = z.read(path)
            except KeyError:
                continue
            _, _, evs = decode_axml(raw)
            if not evs:
                continue
            root = evs[0][1]
            if root == "selector":
                # Prefer the default stateless <item> (usually last!) so disabled state_enabled=false doesn't win
                fallback_c = None
                default_c = None
                for kind, tag, attrs in evs:
                    if kind != "START" or tag != "item" or 0x010101a5 not in attrs:
                        continue
                    c = resolve_csl_item_argb(attrs)
                    if c is None:
                        continue
                    fallback_c = c
                    has_state = any(k not in (0x010101a5, 0x0101031f, 0x01010647) for k in attrs.keys())
                    if not has_state:
                        default_c = c
                chosen = default_c if default_c is not None else fallback_c
                if chosen is not None:
                    xml_color_map[rid] = chosen
            elif root == "gradient":
                for kind, tag, attrs in evs:
                    if kind != "START":
                        continue
                    for aid in (0x010101a5, 0x0101019d, 0x0101019e): # color, startColor, endColor
                        if aid in attrs:
                            t, d, _, _ = attrs[aid]
                            if t in (0x1c, 0x1d, 0x1e, 0x1f):
                                xml_color_map[rid] = d
                                break
                            elif t == 0x01 and d in color_map:
                                xml_color_map[rid] = color_map[d]
                                break
                    if rid in xml_color_map:
                        break
        color_map.update(xml_color_map)
        print(f"  Expanded color_map (incl. selectors & gradients): {len(color_map)}")

        # Classify all res/*.xml
        vectors = {}       # path -> events
        anim_vectors = {}  # path -> target vector path
        ripples = []
        anim_selectors = []
        path_interps = []
        adaptive_icons = []
        surface_drawables = []
        hollow_shapes = []

        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")):
                continue
            raw = z.read(name)
            _, _, evs = decode_axml(raw)
            if not evs:
                continue
            root = evs[0][1]
            if root == "vector":
                vectors[name] = evs
            elif root == "animated-vector":
                # Find android:drawable (0x01010199)
                attrs = evs[0][2]
                tgt = None
                if 0x01010199 in attrs and attrs[0x01010199][0] == 0x01:
                    tgt = file_map.get(attrs[0x01010199][1])
                anim_vectors[name] = tgt
            elif root == "ripple" or root.endswith("RippleDrawable"):
                ripples.append((name, evs))
            elif root.endswith("SurfaceColorDrawable"):
                surface_drawables.append((name, evs))
            elif root == "shape":
                child_tags = {t for k, t, _ in evs[1:] if k == "START"}
                if not (child_tags & {"solid", "gradient", "stroke", "size"}):
                    hollow_shapes.append((name, evs))
            elif root == "animated-selector":
                anim_selectors.append(name)
            elif root == "pathInterpolator":
                path_interps.append(name)
            elif root == "adaptive-icon":
                adaptive_icons.append(name)

        print(f"  Found: {len(vectors)} <vector>, {len(anim_vectors)} <animated-vector>, "
              f"{len(adaptive_icons)} <adaptive-icon>, {len(ripples)} <ripple/CustomRipple>, "
              f"{len(surface_drawables)} <SurfaceColorDrawable>, {len(hollow_shapes)} hollow <shape>, "
              f"{len(anim_selectors)} <animated-selector>, {len(path_interps)} <pathInterpolator>")

        # Helper to resolve color attribute (including ?attr/ via resolved_attrs!)
        DEFAULT_ICON_COLOR = 0xFF444746
        def resolve_color(attr_tuple):
            t, d, _, _ = attr_tuple
            if t in (0x1c, 0x1d, 0x1e, 0x1f):
                return d
            if t == 0x01:
                if d in color_map:
                    return color_map[d]
                # Standard android colors
                if d == 0x0106000b: return 0xFFFFFFFF # white
                if d == 0x0106000c: return 0xFF000000 # black
                if d == 0x0106000d: return 0x00000000 # transparent
                return DEFAULT_ICON_COLOR
            if t == 0x02: # ?attr/
                rv = resolved_attrs.get(d)
                if rv is not None:
                    if rv[0] in (0x1c, 0x1d, 0x1e, 0x1f):
                        return rv[1]
                    if rv[0] == 0x01 and rv[1] in color_map:
                        return color_map[rv[1]]
                return DEFAULT_ICON_COLOR
            return DEFAULT_ICON_COLOR

        def resolve_dim(attr_tuple, default=24.0):
            t, d, _, _ = attr_tuple
            if t == 0x05:
                return max(1.0, decode_dimen(d))
            if t == 0x04:
                return max(1.0, decode_float(d))
            if t == 0x01 and d in dimen_map:
                return max(1.0, dimen_map[d])
            return default

        def resolve_flt(attr_tuple, default=1.0):
            t, d, _, _ = attr_tuple
            if t == 0x04:
                return decode_float(d)
            if t in (0x10, 0x11):
                return float(struct.unpack("<i", struct.pack("<I", d & 0xffffffff))[0])
            if t == 0x01:
                if d in int_map:
                    return float(int_map[d])
                if d in float_map:
                    return float(float_map[d])
                if d in dimen_map:
                    return float(dimen_map[d])
            return default

        # Build rasterizer spec for every <vector>, <animated-vector>, and <adaptive-icon>
        spec_lines = []
        flipped_paths = {}  # old res/xxx.xml -> new res/xxx.png
        png_disk_map = {}   # new res/xxx.png -> case-safe disk filename (avoids Windows NTFS case collisions!)

        def emit_vector_spec(out_rel_png, evs, force_px=None):
            disk_png = hashlib.md5(out_rel_png.encode("utf-8")).hexdigest() + ".png"
            png_disk_map[out_rel_png] = disk_png
            root_attrs = evs[0][2]
            # 0x01010159 = android:width, 0x01010155 = android:height!
            w_dp = resolve_dim(root_attrs[0x01010159], 24.0) if 0x01010159 in root_attrs else 24.0
            h_dp = resolve_dim(root_attrs[0x01010155], 24.0) if 0x01010155 in root_attrs else 24.0
            vp_w = resolve_flt(root_attrs[0x01010402], w_dp) if 0x01010402 in root_attrs else w_dp
            vp_h = resolve_flt(root_attrs[0x01010403], h_dp) if 0x01010403 in root_attrs else h_dp
            if vp_w <= 0: vp_w = 24.0
            if vp_h <= 0: vp_h = 24.0
            if force_px:
                px_w = px_h = force_px
            else:
                # Render at 2x (xhdpi/320dpi exact dp sizing), clamped [24, 256]
                px_w = max(24, min(256, int(round(w_dp * 2.0))))
                px_h = max(24, min(256, int(round(h_dp * 2.0))))
            has_tint = 0
            tint_col = DEFAULT_ICON_COLOR
            if 0x01010121 in root_attrs:
                t, d, _, _ = root_attrs[0x01010121]
                # Apply concrete, @color, AND ?attr/ light-theme root tints so white-path monochrome icons are visible!
                if t in (0x1c, 0x1d, 0x1e, 0x1f) or (t == 0x01 and d in color_map) or t == 0x02:
                    has_tint = 1
                    tint_col = resolve_color(root_attrs[0x01010121])
            alpha = resolve_flt(root_attrs[0x0101031f], 1.0) if 0x0101031f in root_attrs else 1.0

            mat_stack = [[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]]
            paths_out = []
            for kind, tag, attrs in evs[1:]:
                if kind == "START" and tag == "group":
                    tx = resolve_flt(attrs[0x0101045a], 0.0) if 0x0101045a in attrs else 0.0
                    ty = resolve_flt(attrs[0x0101045b], 0.0) if 0x0101045b in attrs else 0.0
                    px = resolve_flt(attrs[0x010101b5], 0.0) if 0x010101b5 in attrs else 0.0
                    py = resolve_flt(attrs[0x010101b6], 0.0) if 0x010101b6 in attrs else 0.0
                    rot = resolve_flt(attrs[0x01010326], 0.0) if 0x01010326 in attrs else 0.0
                    sx = resolve_flt(attrs[0x01010324], 1.0) if 0x01010324 in attrs else 1.0
                    sy = resolve_flt(attrs[0x01010325], 1.0) if 0x01010325 in attrs else 1.0
                    m = mat_mul(mat_stack[-1], build_group_matrix(tx, ty, px, py, rot, sx, sy))
                    mat_stack.append(m)
                elif kind == "END" and tag == "group":
                    if len(mat_stack) > 1:
                        mat_stack.pop()
                elif kind == "START" and tag == "path":
                    pd = ""
                    if 0x01010405 in attrs:
                        pt_p, pd_v, pd_s, _ = attrs[0x01010405]
                        pd = pd_s if pd_s else (file_map.get(pd_v, "") if pt_p == 0x01 else "")
                    if not pd:
                        continue
                    has_fill = 1 if 0x01010404 in attrs else 0
                    fill_c = resolve_color(attrs[0x01010404]) if has_fill else 0
                    has_stroke = 1 if 0x01010406 in attrs else 0
                    stroke_c = resolve_color(attrs[0x01010406]) if has_stroke else 0
                    stroke_w = resolve_flt(attrs[0x01010407], 0.0) if 0x01010407 in attrs else 0.0
                    fill_a = resolve_flt(attrs[0x010104cc], 1.0) if 0x010104cc in attrs else 1.0
                    stroke_a = resolve_flt(attrs[0x010104cb], 1.0) if 0x010104cb in attrs else 1.0
                    even_odd = 1 if (0x0101051e in attrs and attrs[0x0101051e][1] == 1) else 0
                    m = mat_stack[-1]
                    paths_out.append(
                        f"{fill_c & 0xffffffff:08x}\t{has_fill}\t{stroke_c & 0xffffffff:08x}\t{has_stroke}\t"
                        f"{stroke_w:.4f}\t{fill_a:.4f}\t{stroke_a:.4f}\t{even_odd}\t"
                        f"{m[0]:.6f}\t{m[1]:.6f}\t{m[2]:.6f}\t{m[3]:.6f}\t{m[4]:.6f}\t{m[5]:.6f}\t"
                        f"{pd.replace(chr(10), ' ').replace(chr(13), ' ').replace(chr(9), ' ')}"
                    )
            spec_lines.append(
                f"{disk_png}\t{px_w}\t{px_h}\t{vp_w:.4f}\t{vp_h:.4f}\t"
                f"{tint_col & 0xffffffff:08x}\t{has_tint}\t{alpha:.4f}\t{len(paths_out)}"
            )
            spec_lines.extend(paths_out)

        # 1. Rasterize all <vector>
        for vpath, evs in sorted(vectors.items()):
            png_path = vpath[:-4] + ".png"
            emit_vector_spec(png_path, evs)
            flipped_paths[vpath] = png_path

        # 2. Rasterize all <animated-vector> via their target <vector>
        for avpath, tgt in sorted(anim_vectors.items()):
            png_path = avpath[:-4] + ".png"
            if tgt and tgt in vectors:
                emit_vector_spec(png_path, vectors[tgt])
            else:
                # fallback blank 24x24
                disk_png = hashlib.md5(png_path.encode("utf-8")).hexdigest() + ".png"
                png_disk_map[png_path] = disk_png
                spec_lines.append(f"{disk_png}\t48\t48\t24.0\t24.0\tff5f6368\t0\t1.0\t0")
            flipped_paths[avpath] = png_path

        # 3. Rasterize <adaptive-icon> using Chrome vector logo res/qbT.xml
        logo_evs = vectors.get("res/qbT.xml")
        for aipath in sorted(adaptive_icons):
            png_path = aipath[:-4] + ".png"
            if logo_evs:
                emit_vector_spec(png_path, logo_evs, force_px=192)
            else:
                disk_png = hashlib.md5(png_path.encode("utf-8")).hexdigest() + ".png"
                png_disk_map[png_path] = disk_png
                spec_lines.append(f"{disk_png}\t192\t192\t48.0\t48.0\tff4285f4\t0\t1.0\t0")
            flipped_paths[aipath] = png_path

        spec_file = os.path.join(RES_OUT, "vectors_spec.tsv")
        with open(spec_file, "w", encoding="utf-8") as f:
            f.write("\n".join(spec_lines) + "\n")

        print(f"=== Running Java VectorRasterizer on {len(flipped_paths)} icons ===")
        subprocess.run([JAVA, "-Xmx1024m", "-cp", PROJ, "VectorRasterizer", spec_file, png_dir], check=True)

        # 4. In-place zero-offset patch resources.arsc: flip .xml -> .png!
        print("=== Patching resources.arsc in-place (zero offset shift) ===")
        flipped_ok = 0
        for old_p, new_p in flipped_paths.items():
            ob = old_p.encode("utf-8")
            nb = new_p.encode("utf-8")
            assert len(ob) == len(nb)
            idx = arsc.find(ob)
            if idx >= 0:
                while idx >= 0:
                    arsc[idx:idx + len(ob)] = nb
                    flipped_ok += 1
                    idx = arsc.find(ob, idx + len(ob))
        print(f"  Flipped {flipped_ok} res/xxx.xml -> res/xxx.png paths in resources.arsc")

        # 4b. Move all 2x rasterized vector PNG entries from default drawable (dens=0, mdpi 160dpi)
        #     into drawable-xhdpi (dens=320) so KitKat decodes 48x48px icons at EXACT 24dp intrinsic size
        #     (instead of scaling mdpi 48x48px up to 96x96px = 2x oversized icons on 320dpi screens!)
        flipped_png_set = set(flipped_paths.values())
        gstrings_cur = []
        pos = 12
        pkg_pos = pkg_cs = 0
        d0_info = None
        d320_info = None
        anydpi_fixed = 0
        while pos + 8 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0:
                break
            if ct == 0x0001 and not gstrings_cur:
                scnt, _, flags, s_start, _ = struct.unpack_from("<IIIII", arsc, pos + 8)
                is_utf8 = (flags & 0x100) != 0
                offsets = struct.unpack_from(f"<{scnt}I", arsc, pos + hs)
                base = pos + s_start
                for off in offsets:
                    p = base + off
                    if is_utf8:
                        l1 = arsc[p]; p += 1
                        if l1 & 0x80: p += 1
                        l2 = arsc[p]; p += 1
                        if l2 & 0x80: l2 = ((l2 & 0x7f) << 8) | arsc[p]; p += 1
                        gstrings_cur.append(arsc[p:p + l2].decode("utf-8", "replace"))
                    else:
                        l1, = struct.unpack_from("<H", arsc, p); p += 2
                        if l1 & 0x8000: l1 = ((l1 & 0x7fff) << 16) | struct.unpack_from("<H", arsc, p)[0]; p += 2
                        gstrings_cur.append(arsc[p:p + l1 * 2].decode("utf-16-le", "replace"))
            elif ct == 0x0200:
                pkg_pos, pkg_cs = pos, cs
                ppos, pend = pos + hs, pos + cs
                while ppos + 8 <= pend:
                    pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                    if pcs <= 0:
                        break
                    if pct == 0x0201 and arsc[ppos + 8] == 9:
                        ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                        cfg_sz = struct.unpack_from("<I", arsc, ppos + 20)[0]
                        cfg = bytes(arsc[ppos + 20:ppos + 20 + cfg_sz])
                        dens = struct.unpack_from("<H", cfg, 14)[0]
                        other_zero = all(b == 0 for b in cfg[4:14]) and all(b == 0 for b in cfg[16:])
                        if other_zero and dens == 0 and d0_info is None:
                            d0_info = (ppos, phs, pcs, ecnt, estart)
                        elif other_zero and dens == 320 and d320_info is None:
                            d320_info = (ppos, phs, pcs, ecnt, estart)
                        elif dens == 65534:  # anydpi -> xhdpi (320) so KitKat scales 2x rasterized PNGs cleanly!
                            struct.pack_into("<H", arsc, ppos + 20 + 14, 320)
                            anydpi_fixed += 1
                    ppos += pcs
            pos += cs

        moved_xhdpi = 0
        if d0_info and d320_info and d0_info[3] == d320_info[3]:
            p0, phs0, pcs0, ecnt0, es0 = d0_info
            p3, phs3, pcs3, ecnt3, es3 = d320_info
            offs0 = list(struct.unpack_from(f"<{ecnt0}I", arsc, p0 + phs0))
            offs3 = list(struct.unpack_from(f"<{ecnt3}I", arsc, p3 + phs3))
            old_entries_sz = pcs3 - es3
            append_blob = bytearray()
            for eid in range(ecnt0):
                o0 = offs0[eid]
                if o0 == 0xffffffff or offs3[eid] != 0xffffffff:
                    continue
                ep = p0 + es0 + o0
                esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                if (eflg & 1) == 0:
                    _, _, vt, vd = struct.unpack_from("<HBBI", arsc, ep + esz)
                    if vt == 0x03 and vd < len(gstrings_cur) and gstrings_cur[vd] in flipped_png_set:
                        rec_sz = esz + 8
                        new_off = old_entries_sz + len(append_blob)
                        append_blob += arsc[ep:ep + rec_sz]
                        offs3[eid] = new_off
                        offs0[eid] = 0xffffffff
                        moved_xhdpi += 1
            if moved_xhdpi > 0:
                struct.pack_into(f"<{ecnt0}I", arsc, p0 + phs0, *offs0)
                struct.pack_into(f"<{ecnt3}I", arsc, p3 + phs3, *offs3)
                delta = len(append_blob)
                struct.pack_into("<I", arsc, p3 + 4, pcs3 + delta)
                struct.pack_into("<I", arsc, pkg_pos + 4, pkg_cs + delta)
                root_sz = struct.unpack_from("<I", arsc, 4)[0]
                struct.pack_into("<I", arsc, 4, root_sz + delta)
                insert_at = p3 + pcs3
                arsc[insert_at:insert_at] = append_blob
        print(f"  Migrated {moved_xhdpi} 2x rasterized vector entries from mdpi -> xhdpi (320dpi) & patched {anydpi_fixed} anydpi chunks (exact 24dp sizing!)")

        # 5. Remap all colliding API 21+ Material style parent IDs in resources.arsc -> API 19 Holo equivalents!
        style_remap = build_style_remap()
        remapped_cnt = 0
        pos = 12
        while pos + 8 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0:
                break
            if ct == 0x0200:
                ppos = pos + hs
                pend = pos + cs
                while ppos + 8 <= pend:
                    pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                    if pcs <= 0:
                        break
                    if pct == 0x0201:
                        ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                        cfg_sz = struct.unpack_from("<I", arsc, ppos + 20)[0]
                        sdk = struct.unpack_from("<H", arsc, ppos + 24)[0] if cfg_sz >= 26 else 0
                        if sdk <= 15:
                            offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                            base = ppos + estart
                            for o in offs:
                                if o == 0xffffffff:
                                    continue
                                ep = base + o
                                esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                                if eflg & 1:
                                    parent, _ = struct.unpack_from("<II", arsc, ep + 8)
                                    if parent in style_remap:
                                        struct.pack_into("<I", arsc, ep + 8, style_remap[parent])
                                        remapped_cnt += 1
                    ppos += pcs
            pos += cs
        print(f"  Remapped {remapped_cnt} colliding API 21+ Material style parents -> API 19 Holo styles!")

        # 5b. Rewrite ?android:attr/ references to API 21+ framework attrs inside ALL style values
        #     (KitKat framework themes never define them -> unresolved TYPE_ATTRIBUTE at runtime).
        #     Also map ?android:attr/homeAsUpIndicator (0x0101030b) -> Chrome's own crisp Material arrow_back
        #     drawable so Settings Toolbar shows a clean Material back arrow instead of KitKat's Holo '<'!
        fw_attr_fix_arsc = dict(FW_ATTR_FIX)
        path_to_rid = {p: rid for rid, p in file_map.items() if isinstance(p, str) and p.startswith("res/")}
        arrow_back_rid = None
        for vpath, evs in sorted(vectors.items()):
            if 0x01010121 not in evs[0][2]:
                continue
            for kind, tag, attrs in evs[1:]:
                if kind == "START" and tag == "path" and 0x01010405 in attrs:
                    pd = attrs[0x01010405][2] or ""
                    if pd.startswith("M20,11H7.83l5.59,-5.59L12,4l-8,8"):
                        cand_rid = path_to_rid.get(vpath)
                        if cand_rid:
                            arrow_back_rid = cand_rid
                            break
            if arrow_back_rid:
                break
        if arrow_back_rid:
            fw_attr_fix_arsc[0x0101030b] = (0x01, arrow_back_rid)
            print(f"  Mapped ?android:attr/homeAsUpIndicator -> Material arrow_back {hex(arrow_back_rid)}")

        fw_fix_cnt = 0
        pos = 12
        while pos + 8 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0:
                break
            if ct == 0x0200:
                ppos, pend = pos + hs, pos + cs
                while ppos + 8 <= pend:
                    pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                    if pcs <= 0:
                        break
                    if pct == 0x0201:
                        ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                        offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                        for o in offs:
                            if o == 0xffffffff:
                                continue
                            ep = ppos + estart + o
                            esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                            if eflg & 1:
                                _, cnt = struct.unpack_from("<II", arsc, ep + 8)
                                m = ep + esz
                                for _ in range(cnt):
                                    if arsc[m + 7] == 0x02:
                                        rep = fw_attr_fix_arsc.get(struct.unpack_from("<I", arsc, m + 8)[0])
                                        if rep:
                                            arsc[m + 7] = rep[0]
                                            struct.pack_into("<I", arsc, m + 8, rep[1])
                                            fw_fix_cnt += 1
                                    m += 12
                            else:
                                if arsc[ep + esz + 3] == 0x02:
                                    rep = fw_attr_fix_arsc.get(struct.unpack_from("<I", arsc, ep + esz + 4)[0])
                                    if rep:
                                        arsc[ep + esz + 3] = rep[0]
                                        struct.pack_into("<I", arsc, ep + esz + 4, rep[1])
                                        fw_fix_cnt += 1
                    ppos += pcs
            pos += cs
        print(f"  Rewrote {fw_fix_cnt} ?android:attr/ API 21+ framework attr refs in resources.arsc")

        # 5c. Rewrite android:tint (0x01010121) -> ColorStateList/attr inside resources.arsc styles -> solid ARGB8
        #     (On KitKat API 19, ImageView.<init> calls TypedArray.getInt() on android:tint, crashing with
        #      NumberFormatException whenever android:tint points to a res/color/*.xml ColorStateList!)
        xml_rids = {rid for rid, p in file_map.items() if p.endswith(".xml")}

        def resolve_tint_solid(vt, vd):
            if vt == 0x01 and vd in xml_rids:
                return color_map.get(vd, 0xFF444746)
            if vt == 0x02:
                rv = resolved_attrs.get(vd)
                if rv is not None:
                    rvt, rvd = rv
                    if rvt in (0x1c, 0x1d, 0x1e, 0x1f):
                        return rvd
                    if rvt == 0x01 and rvd in color_map:
                        return color_map[rvd]
                return 0xFF444746
            return None

        arsc_tint_cnt = 0
        pos = 12
        while pos + 8 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0:
                break
            if ct == 0x0200:
                ppos, pend = pos + hs, pos + cs
                while ppos + 8 <= pend:
                    pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                    if pcs <= 0:
                        break
                    if pct == 0x0201:
                        ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                        offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                        for o in offs:
                            if o == 0xffffffff:
                                continue
                            ep = ppos + estart + o
                            esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                            if eflg & 1:
                                _, cnt = struct.unpack_from("<II", arsc, ep + 8)
                                m = ep + esz
                                for _ in range(cnt):
                                    if struct.unpack_from("<I", arsc, m)[0] == 0x01010121:
                                        argb = resolve_tint_solid(arsc[m + 7], struct.unpack_from("<I", arsc, m + 8)[0])
                                        if argb is not None:
                                            arsc[m + 7] = 0x1c
                                            struct.pack_into("<I", arsc, m + 8, argb & 0xffffffff)
                                            arsc_tint_cnt += 1
                                    m += 12
                    ppos += pcs
            pos += cs
        print(f"  Flattened {arsc_tint_cnt} android:tint ColorStateList style refs in resources.arsc -> ARGB8")

        # 5c2. Flatten ALL TYPE_ATTRIBUTE (0x02, ?attr/...) inside styles used by AppWidget layouts!
        #      RemoteViews inflates widget layouts in the Home Launcher process, where android:theme on root Views
        #      is ignored on Android 4.0-4.4 (API < 21) -> unresolved ?attr/colorOnSurfaceVariant (e.g. 0x7f0501c4)
        #      in SearchWidget & QuickActionSearchWidget TextView styles threw Resources$NotFoundException!
        widget_layout_rids = set()
        widget_theme_rids = set()
        # (a) Discover all <appwidget-provider> XMLs -> initialLayout (0x01010251) & previewLayout (0x01010627)
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")):
                continue
            b = z.read(name)
            if len(b) < 16 or struct.unpack_from("<H", b, 0)[0] != 0x0003:
                continue
            _, _, evs_w = decode_axml(b)
            if evs_w and evs_w[0][1] == "appwidget-provider":
                wa = evs_w[0][2]
                for lkey in (0x01010251, 0x01010627):
                    if lkey in wa and wa[lkey][0] == 0x01:
                        widget_layout_rids.add(wa[lkey][1])
        # (b) Find android:theme (0x01010000) used by those widget layouts, then include ALL layouts sharing that theme
        #     (catches all QuickActionSearchWidget size variants: extra-small/small/medium/large/dino & bookmark rows!)
        def _scan_layout_refs(b_xml):
            s_out, inc_out, th_out = set(), set(), set()
            if len(b_xml) < 16 or struct.unpack_from("<H", b_xml, 0)[0] != 0x0003:
                return s_out, inc_out, th_out
            strs_l, rids_l, _ = decode_axml(b_xml)
            p_l = 8
            first_tag = True
            while p_l + 8 <= len(b_xml):
                ct_l, _, cs_l = struct.unpack_from("<HHI", b_xml, p_l)
                if cs_l < 8 or p_l + cs_l > len(b_xml):
                    break
                if ct_l == 0x0102:
                    ni_l = struct.unpack_from("<I", b_xml, p_l + 20)[0]
                    tag_l = strs_l[ni_l] if ni_l < len(strs_l) else ""
                    as_l, az_l, ac_l, _, _, sty_l = struct.unpack_from("<HHHHHH", b_xml, p_l + 24)
                    ap_l = p_l + 16 + as_l
                    for idx_a in range(ac_l):
                        off_a = ap_l + idx_a * az_l
                        an_a = struct.unpack_from("<I", b_xml, off_a + 4)[0]
                        at_a = b_xml[off_a + 15]
                        ad_a = struct.unpack_from("<I", b_xml, off_a + 16)[0]
                        arid_a = rids_l[an_a] if an_a < len(rids_l) else 0
                        aname_a = strs_l[an_a] if an_a < len(strs_l) else ""
                        if at_a == 0x01:
                            if first_tag and arid_a == 0x01010000:
                                th_out.add(ad_a)
                            if (sty_l and idx_a + 1 == sty_l) or arid_a == 0x01010034:
                                s_out.add(ad_a)
                            if tag_l == "include" and aname_a == "layout":
                                inc_out.add(ad_a)
                    first_tag = False
                p_l += cs_l
            return s_out, inc_out, th_out

        # Map layout rid -> file path(s)
        rid_to_paths = {}
        for rid_f, path_f in file_map.items():
            if isinstance(path_f, str) and path_f.endswith(".xml"):
                rid_to_paths.setdefault(rid_f, set()).add(path_f)
        for lrid in list(widget_layout_rids):
            for lp in rid_to_paths.get(lrid, ()):
                if lp in z.namelist():
                    _, incs, ths = _scan_layout_refs(z.read(lp))
                    widget_theme_rids |= ths
                    widget_layout_rids |= incs
        # Also include every layout XML in APK that uses any widget_theme_rid on its root element!
        widget_xml_paths = set()
        for lrid in widget_layout_rids:
            widget_xml_paths |= rid_to_paths.get(lrid, set())
        if widget_theme_rids:
            for name in z.namelist():
                if not (name.startswith("res/") and name.endswith(".xml")) or name in widget_xml_paths:
                    continue
                b = z.read(name)
                _, incs, ths = _scan_layout_refs(b)
                if ths & widget_theme_rids:
                    widget_xml_paths.add(name)
                    for ir in incs:
                        widget_xml_paths |= rid_to_paths.get(ir, set())

        widget_style_rids = set()
        for wp in widget_xml_paths:
            if wp in z.namelist():
                sts, _, _ = _scan_layout_refs(z.read(wp))
                widget_style_rids |= sts

        # Build style parent map & widget theme attr values from arsc
        arsc_style_parents = {}
        arsc_style_items = {}
        pos = 12
        while pos + 8 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0: break
            if ct == 0x0200:
                pkg_id_w = struct.unpack_from("<I", arsc, pos + 8)[0]
                ppos, pend = pos + hs, pos + cs
                while ppos + 8 <= pend:
                    pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                    if pcs <= 0: break
                    if pct == 0x0201:
                        tid_w = arsc[ppos + 8]
                        ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                        offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                        for ei, o in enumerate(offs):
                            if o == 0xffffffff: continue
                            ep = ppos + estart + o
                            esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                            if eflg & 1:
                                srid = (pkg_id_w << 24) | (tid_w << 16) | ei
                                par_id, cnt = struct.unpack_from("<II", arsc, ep + 8)
                                if par_id:
                                    arsc_style_parents.setdefault(srid, set()).add(par_id)
                                m = ep + esz
                                bag = arsc_style_items.setdefault(srid, {})
                                for _ in range(cnt):
                                    aid_s = struct.unpack_from("<I", arsc, m)[0]
                                    vt_s = arsc[m + 7]
                                    vd_s = struct.unpack_from("<I", arsc, m + 8)[0]
                                    if aid_s not in bag:
                                        bag[aid_s] = (vt_s, vd_s)
                                    m += 12
                    ppos += pcs
            pos += cs

        # Expand widget_style_rids transitively across all parent styles
        q_st = list(widget_style_rids)
        while q_st:
            cur_s = q_st.pop()
            for p_s in arsc_style_parents.get(cur_s, ()):
                if (p_s >> 24) == 0x7f and p_s not in widget_style_rids:
                    widget_style_rids.add(p_s)
                    q_st.append(p_s)

        # Resolve widget theme attributes (starting from widget_theme_rids parent chains, falling back to resolved_attrs)
        widget_attr_map = dict(resolved_attrs)
        wt_queue = list(widget_theme_rids)
        wt_seen = set()
        while wt_queue:
            ts = wt_queue.pop(0)
            if ts in wt_seen: continue
            wt_seen.add(ts)
            for aid_t, (vt_t, vd_t) in arsc_style_items.get(ts, {}).items():
                if vt_t != 0x02:
                    widget_attr_map[aid_t] = (vt_t, vd_t)
            for ps in arsc_style_parents.get(ts, ()):
                if (ps >> 24) == 0x7f and ps not in wt_seen:
                    wt_queue.append(ps)

        sans_str_idx = gstrings_cur.index("sans-serif") if "sans-serif" in gstrings_cur else -1
        widget_style_flat_cnt = 0
        pos = 12
        while pos + 8 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0: break
            if ct == 0x0200:
                pkg_id_w = struct.unpack_from("<I", arsc, pos + 8)[0]
                ppos, pend = pos + hs, pos + cs
                while ppos + 8 <= pend:
                    pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                    if pcs <= 0: break
                    if pct == 0x0201:
                        tid_w = arsc[ppos + 8]
                        ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                        offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                        for ei, o in enumerate(offs):
                            if o == 0xffffffff: continue
                            srid = (pkg_id_w << 24) | (tid_w << 16) | ei
                            if srid not in widget_style_rids:
                                continue
                            ep = ppos + estart + o
                            esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                            if eflg & 1:
                                _, cnt = struct.unpack_from("<II", arsc, ep + 8)
                                m = ep + esz
                                for _ in range(cnt):
                                    aid_k = struct.unpack_from("<I", arsc, m)[0]
                                    if arsc[m + 7] == 0x02:
                                        ref_attr = struct.unpack_from("<I", arsc, m + 8)[0]
                                        if aid_k == 0x010103ac and sans_str_idx >= 0:
                                            # android:fontFamily -> concrete "sans-serif"
                                            arsc[m + 7] = 0x03
                                            struct.pack_into("<I", arsc, m + 8, sans_str_idx)
                                            widget_style_flat_cnt += 1
                                        else:
                                            rv = widget_attr_map.get(ref_attr)
                                            if aid_k in (0x01010098, 0x0101009a, 0x0101009b, 0x01010121, 0x0101046b):
                                                argb_w = 0xFF444746
                                                if rv is not None:
                                                    rvt, rvd = rv
                                                    if rvt in (0x1c, 0x1d, 0x1e, 0x1f):
                                                        argb_w = rvd
                                                    elif rvt == 0x01 and rvd in color_map:
                                                        argb_w = color_map[rvd]
                                                arsc[m + 7] = 0x1c
                                                struct.pack_into("<I", arsc, m + 8, argb_w & 0xffffffff)
                                                widget_style_flat_cnt += 1
                                            elif rv is not None and rv[0] != 0x02:
                                                arsc[m + 7] = rv[0]
                                                struct.pack_into("<I", arsc, m + 8, rv[1] & 0xffffffff)
                                                widget_style_flat_cnt += 1
                                    m += 12
                    ppos += pcs
            pos += cs
        print(f"  Flattened {widget_style_flat_cnt} unresolved ?attr/ style items across {len(widget_style_rids)} AppWidget styles ({len(widget_xml_paths)} widget layouts)!")

        # 5d. Mask off API 17 RELATIVE_LAYOUT_DIRECTION (0x00800000) in resources.arsc style gravity/layout_gravity!
        arsc_grav_cnt = 0
        pos = 12
        while pos + 8 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0:
                break
            if ct == 0x0200:
                ppos, pend = pos + hs, pos + cs
                while ppos + 8 <= pend:
                    pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                    if pcs <= 0:
                        break
                    if pct == 0x0201:
                        ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                        offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                        for o in offs:
                            if o == 0xffffffff:
                                continue
                            ep = ppos + estart + o
                            esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                            if eflg & 1:
                                _, cnt = struct.unpack_from("<II", arsc, ep + 8)
                                m = ep + esz
                                for _ in range(cnt):
                                    aid = struct.unpack_from("<I", arsc, m)[0]
                                    if aid in (0x010100af, 0x010100b3) and arsc[m + 7] in (0x10, 0x11):
                                        gval = struct.unpack_from("<I", arsc, m + 8)[0]
                                        if gval & 0x00800000:
                                            struct.pack_into("<I", arsc, m + 8, gval & ~0x00800000)
                                            arsc_grav_cnt += 1
                                    m += 12
                    ppos += pcs
            pos += cs
        print(f"  Cleared RELATIVE_LAYOUT_DIRECTION (0x00800000) on {arsc_grav_cnt} gravity style attrs in resources.arsc")

        # 5e. In-place remap API 17 RTL paddingStart/End & layout_marginStart/End keys inside resources.arsc style bags
        #     -> API 1 paddingLeft/Right & layout_marginLeft/Right (sorted by ascending aid, zero byte shift!).
        #     Fixes tight button text (e.g. "Show me how" pill on NTP) and 68+ Material 3 styles on Android 4.0!
        ARSC_RTL_MAP = {
            0x010103b3: 0x010100d6,  # paddingStart -> paddingLeft
            0x010103b4: 0x010100d8,  # paddingEnd -> paddingRight
            0x010103b5: 0x010100f7,  # layout_marginStart -> layout_marginLeft
            0x010103b6: 0x010100f9,  # layout_marginEnd -> layout_marginRight
        }
        arsc_rtl_cnt = 0
        arsc_rtl_bags = 0
        pos = 12
        while pos + 8 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0:
                break
            if ct == 0x0200:
                ppos, pend = pos + hs, pos + cs
                while ppos + 8 <= pend:
                    pct, phs, pcs = struct.unpack_from("<HHI", arsc, ppos)
                    if pcs <= 0:
                        break
                    if pct == 0x0201:
                        ecnt, estart = struct.unpack_from("<II", arsc, ppos + 12)
                        offs = struct.unpack_from(f"<{ecnt}I", arsc, ppos + phs)
                        for o in offs:
                            if o == 0xffffffff:
                                continue
                            ep = ppos + estart + o
                            esz, eflg, _ = struct.unpack_from("<HHI", arsc, ep)
                            if eflg & 1:
                                _, cnt = struct.unpack_from("<II", arsc, ep + 8)
                                if cnt <= 0:
                                    continue
                                m0 = ep + esz
                                items = []
                                existing = set()
                                for k in range(cnt):
                                    off_k = m0 + k * 12
                                    aid = struct.unpack_from("<I", arsc, off_k)[0]
                                    existing.add(aid)
                                    items.append([aid, bytes(arsc[off_k + 4:off_k + 12])])
                                changed = False
                                for it in items:
                                    tgt = ARSC_RTL_MAP.get(it[0])
                                    if tgt is not None and tgt not in existing:
                                        existing.add(tgt)
                                        it[0] = tgt
                                        changed = True
                                        arsc_rtl_cnt += 1
                                if changed:
                                    items.sort(key=lambda x: x[0])
                                    for k, (aid, rest) in enumerate(items):
                                        off_k = m0 + k * 12
                                        struct.pack_into("<I", arsc, off_k, aid)
                                        arsc[off_k + 4:off_k + 12] = rest
                                    arsc_rtl_bags += 1
                    ppos += pcs
            pos += cs
        print(f"  Remapped {arsc_rtl_cnt} API 17 RTL padding/margin style attrs across {arsc_rtl_bags} style bags in resources.arsc!")

        # 5f. Rename ResTable_package.name (fixed 256-byte UTF-16LE buffer at +12 of 0x0200 chunk) -> com.androidics.chrome!
        arsc_pkg_renamed = 0
        pos = 12
        while pos + 268 <= len(arsc):
            ct, hs, cs = struct.unpack_from("<HHI", arsc, pos)
            if cs <= 0:
                break
            if ct == 0x0200:
                raw_name = bytes(arsc[pos + 12:pos + 268]).decode("utf-16-le", "ignore").split("\x00", 1)[0]
                if raw_name == OLD_PKG:
                    new_name_b = NEW_PKG.encode("utf-16-le")
                    assert len(new_name_b) <= 254
                    arsc[pos + 12:pos + 268] = new_name_b.ljust(256, b"\x00")
                    arsc_pkg_renamed += 1
            pos += cs
        assert arsc_pkg_renamed >= 1, f"Failed to rename {OLD_PKG} in resources.arsc!"
        print(f"  Renamed ResTable_package.name in resources.arsc: {OLD_PKG} -> {NEW_PKG} ({arsc_pkg_renamed} package chunk)")

        open(os.path.join(RES_OUT, "resources.arsc"), "wb").write(arsc)

        # 6. Convert <pathInterpolator>, <ripple>, <animated-selector> -> API 19 drawables
        #    (Preserving real content layers in <ripple> -> <layer-list> and real states in <animated-selector> -> <selector>!)
        interp_b, ripple_b, sel_b = compile_stub_xmls()
        xml_replacements = {}
        stub_only_xmls = set()
        for p in path_interps:
            xml_replacements[p] = interp_b
            stub_only_xmls.add(p)
        ripple_preserved, ripple_stubbed = 0, 0
        for p, _ in ripples:
            conv = rewrite_axml_container(z.read(p), "layer-list", drop_mask=True)
            if conv is not None:
                # If ripple only wraps a gravity=center width/height hover highlight (API 23 LayerDrawable attrs
                # that KitKat ignores and stretches to full bounds!), use clean pressed/focused selector instead.
                _, _, cevs = decode_axml(conv)
                top_items = [a for k, t, a in cevs[1:] if k == "START" and t == "item"]
                is_sized_hover = (len(top_items) == 1 and (0x01010155 in top_items[0] or 0x01010159 in top_items[0]) and 0x01010199 in top_items[0])
                if is_sized_hover:
                    xml_replacements[p] = ripple_b
                    stub_only_xmls.add(p)
                    ripple_stubbed += 1
                else:
                    xml_replacements[p] = conv
                    ripple_preserved += 1
            else:
                xml_replacements[p] = ripple_b
                stub_only_xmls.add(p)
                ripple_stubbed += 1
        asel_preserved, asel_stubbed = 0, 0
        for p in anim_selectors:
            conv = rewrite_axml_container(z.read(p), "selector", drop_transitions=True)
            if conv is not None:
                xml_replacements[p] = conv
                asel_preserved += 1
            else:
                xml_replacements[p] = sel_b
                stub_only_xmls.add(p)
                asel_stubbed += 1
        print(f"  Converted ripples: {ripple_preserved} preserved -> <layer-list>, {ripple_stubbed} mask/hover -> selector; "
              f"animated-selectors: {asel_preserved} preserved -> <selector>, {asel_stubbed} stubbed")

        # 6a1. Also convert nested <ripple> inside <inset>/<layer-list> (e.g. QuickActionSearchWidget backgrounds!)
        nested_ripple_cnt = 0
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")):
                continue
            if name in flipped_paths or name in stub_only_xmls:
                continue
            src_r = xml_replacements.get(name) or z.read(name)
            conv_nr = rewrite_nested_ripples(src_r)
            if conv_nr is not None:
                xml_replacements[name] = conv_nr
                nested_ripple_cnt += 1
        if nested_ripple_cnt:
            print(f"  Converted {nested_ripple_cnt} nested <ripple> drawables (inside <inset>/<layer-list>) -> <layer-list>!")

        # 6a2. Compile API 15 <shape> replacements for API 24+ <SurfaceColorDrawable> (fixes Bookmarks crash!)
        #      and hollow <shape> XMLs lacking <solid>/<gradient>/<stroke> (API 15 paints them solid #FF000000 -> fixes black Hub pill!)
        shape_compile_items = []  # (orig_zip_path, xml_source_str)
        def _corners_xml(evs):
            attrs_out = []
            CORNER_ATTR_NAMES = [
                (0x010101a8, "radius"),
                (0x010101a9, "topLeftRadius"),
                (0x010101aa, "topRightRadius"),
                (0x010101ab, "bottomLeftRadius"),
                (0x010101ac, "bottomRightRadius"),
            ]
            for k, t, a in evs[1:]:
                if k == "START" and t == "corners":
                    for rid, aname in CORNER_ATTR_NAMES:
                        if rid in a:
                            dp = min(24.0, max(0.0, resolve_dim(a[rid], 0.0)))
                            attrs_out.append(f'android:{aname}="{dp:.1f}dp"')
            return f'<corners {" ".join(attrs_out)}/>' if attrs_out else ""

        for p, evs in surface_drawables:
            cxml = _corners_xml(evs)
            xml_s = (
                '<?xml version="1.0" encoding="utf-8"?>'
                '<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">'
                '<solid android:color="#FFF0F4F9"/>'
                f'{cxml}'
                '</shape>'
            )
            shape_compile_items.append((p, xml_s))

        for p, evs in hollow_shapes:
            root_a = evs[0][2]
            if 0x01010121 in root_a:
                argb = resolve_color(root_a[0x01010121]) & 0xffffffff
            else:
                argb = 0x00000000
            cxml = _corners_xml(evs)
            xml_s = (
                '<?xml version="1.0" encoding="utf-8"?>'
                '<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">'
                f'<solid android:color="#{argb:08x}"/>'
                f'{cxml}'
                '</shape>'
            )
            shape_compile_items.append((p, xml_s))

        if shape_compile_items:
            tmp_sh = tempfile.mkdtemp(prefix="ics_sh_")
            os.makedirs(os.path.join(tmp_sh, "res", "drawable"), exist_ok=True)
            open(os.path.join(tmp_sh, "AndroidManifest.xml"), "w", encoding="utf-8").write(
                '<?xml version="1.0" encoding="utf-8"?>'
                '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="ics.sh">'
                '<uses-sdk android:minSdkVersion="14"/><application/></manifest>'
            )
            for idx_s, (_, xstr) in enumerate(shape_compile_items):
                open(os.path.join(tmp_sh, "res", "drawable", f"sh_{idx_s}.xml"), "w", encoding="utf-8").write(xstr)
            sh_apk = os.path.join(tmp_sh, "sh.apk")
            subprocess.run([AAPT, "package", "-f", "-M", os.path.join(tmp_sh, "AndroidManifest.xml"),
                            "-S", os.path.join(tmp_sh, "res"), "-I", ANDROID_19, "-F", sh_apk], check=True)
            with zipfile.ZipFile(sh_apk) as zsh:
                for idx_s, (orig_p, _) in enumerate(shape_compile_items):
                    xml_replacements[orig_p] = zsh.read(f"res/drawable/sh_{idx_s}.xml")
                    stub_only_xmls.add(orig_p)
            print(f"  Compiled {len(surface_drawables)} SurfaceColorDrawable + {len(hollow_shapes)} hollow <shape> XMLs to clean API 15 shapes!")

        # 6b. Resolve ALL TYPE_ATTRIBUTE (0x02, ?attr/...) inside drawable & color binary XMLs (including converted ripples/selectors!)
        attr_xml_cnt = 0
        attr_patch_cnt = 0
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")):
                continue
            if name in flipped_paths or name in stub_only_xmls:
                continue
            src = xml_replacements.get(name) or z.read(name)
            patched_b, n_p = patch_axml_theme_attrs(src, resolved_attrs, attr_names, xml_name=name)
            if patched_b is not None:
                xml_replacements[name] = patched_b
                attr_xml_cnt += 1
                attr_patch_cnt += n_p
        print(f"  Statically resolved {attr_patch_cnt} ?attr/ values across {attr_xml_cnt} drawable/color XMLs for KitKat!")

        # 6c. Rewrite ?android:attr/ API 21+ framework attr refs + android:tint ColorStateList refs inside ALL XMLs (layouts too!)
        fw_xml_cnt = 0
        tint_xml_cnt = 0
        tint_patch_cnt = 0
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")) or name in flipped_paths:
                continue
            src = xml_replacements.get(name) or z.read(name)
            nb = patch_axml_fw_attrs(src)
            if nb is not None:
                src = nb
                xml_replacements[name] = src
                fw_xml_cnt += 1
            # Flatten android:tint (0x01010121) -> ColorStateList XML / ?attr/ in layout XMLs (prevents KitKat ImageView NumberFormatException!)
            if len(src) >= 8 and struct.unpack_from("<H", src, 0)[0] == 0x0003:
                ba = bytearray(src)
                p2 = 8
                rids = []
                tp = 0
                while p2 + 8 <= len(ba):
                    ct2, hs2, cs2 = struct.unpack_from("<HHI", ba, p2)
                    if cs2 < 8 or p2 + cs2 > len(ba):
                        break
                    if ct2 == 0x0180:
                        rids = list(struct.unpack_from(f"<{(cs2 - 8) // 4}I", ba, p2 + 8))
                    elif ct2 == 0x0102:
                        astart2, asize2, acnt2 = struct.unpack_from("<HHH", ba, p2 + 24)
                        apos2 = p2 + 16 + astart2
                        for _ in range(acnt2):
                            an2 = struct.unpack_from("<i", ba, apos2 + 4)[0]
                            if 0 <= an2 < len(rids) and rids[an2] == 0x01010121:
                                argb = resolve_tint_solid(ba[apos2 + 15], struct.unpack_from("<I", ba, apos2 + 16)[0])
                                if argb is not None:
                                    ba[apos2 + 15] = 0x1c
                                    struct.pack_into("<I", ba, apos2 + 16, argb & 0xffffffff)
                                    tp += 1
                            apos2 += asize2
                    p2 += cs2
                if tp > 0:
                    xml_replacements[name] = bytes(ba)
                    tint_xml_cnt += 1
                    tint_patch_cnt += tp
        print(f"  Rewrote API 21+ ?android:attr/ refs in {fw_xml_cnt} XMLs; flattened {tint_patch_cnt} ImageView android:tint CSLs across {tint_xml_cnt} XMLs!")

        # 6d. Bake API 23 android:alpha (0x0101031f) into android:color (0x010101a5) across ALL ColorStateList XMLs!
        csl_alpha_files = 0
        csl_alpha_items = 0
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")) or name in flipped_paths or name in stub_only_xmls:
                continue
            src = xml_replacements.get(name) or z.read(name)
            baked_b, n_b = bake_csl_alpha(src, color_map, float_map, resolved_attrs)
            if baked_b is not None:
                xml_replacements[name] = baked_b
                csl_alpha_files += 1
                csl_alpha_items += n_b
        print(f"  Baked API 23 android:alpha into android:color for {csl_alpha_items} items across {csl_alpha_files} ColorStateList XMLs!")

        # 6e. Bake API 21 <shape android:tint="..."> into <solid>/<stroke> android:color (fixes pitch-black Preference dividers!)
        shape_tint_files = 0
        shape_tint_items = 0
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")) or name in flipped_paths or name in stub_only_xmls:
                continue
            src = xml_replacements.get(name) or z.read(name)
            baked_s, n_s = bake_shape_tint(src, color_map, resolved_attrs)
            if baked_s is not None:
                xml_replacements[name] = baked_s
                shape_tint_files += 1
                shape_tint_items += n_s
        print(f"  Baked API 21 <shape android:tint> into {shape_tint_items} <solid>/<stroke> elements across {shape_tint_files} shape XMLs!")

        # 6f. Flatten <solid>/<stroke> android:color -> .xml ColorStateList refs directly to concrete ARGB8!
        shape_csl_files = 0
        shape_csl_items = 0
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")) or name in flipped_paths or name in stub_only_xmls:
                continue
            src = xml_replacements.get(name) or z.read(name)
            flat_s, n_f = flatten_shape_csl_colors(src, color_map, xml_rids)
            if flat_s is not None:
                xml_replacements[name] = flat_s
                shape_csl_files += 1
                shape_csl_items += n_f
        print(f"  Flattened {shape_csl_items} <solid>/<stroke> CSL XML refs -> concrete ARGB8 across {shape_csl_files} shape XMLs!")

        # 6g. Clamp oversized <corners> radii (> 28dp -> 24dp) so API 15 Skia doesn't stretch pill shapes into ovals,
        #     strip RELATIVE_LAYOUT_DIRECTION (0x00800000) from gravity/layout_gravity, AND properly
        #     backport API 17 RTL -> LTR attributes (deduplicated & strictly sorted by ascending res_id)!
        CORNER_RIDS = {0x010101a8, 0x010101a9, 0x010101aa, 0x010101ab, 0x010101ac}
        corner_files = 0
        grav_files = 0
        grav_attrs = 0
        rtl_files = 0
        rtl_attrs = 0
        box_files = 0
        box_attrs = 0
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")) or name in flipped_paths or name in stub_only_xmls:
                continue
            src = xml_replacements.get(name) or z.read(name)
            # Clamp oversized <corners> radii > 28dp -> 28dp (true semicircle pill for 56dp search bars without API 15 oval stretch!)
            if len(src) >= 16 and struct.unpack_from("<H", src, 0)[0] == 0x0003:
                sp_c, rids_c, evs_c = decode_axml(src)
                if evs_c and any(k == "START" and t == "corners" for k, t, _ in evs_c):
                    ba_c = bytearray(src)
                    p_c = 8
                    c_mod = 0
                    while p_c + 8 <= len(ba_c):
                        ct_c, hs_c, cs_c = struct.unpack_from("<HHI", ba_c, p_c)
                        if cs_c < 8 or p_c + cs_c > len(ba_c): break
                        if ct_c == 0x0102:
                            ni_c = struct.unpack_from("<I", ba_c, p_c + 20)[0]
                            if ni_c < len(sp_c) and sp_c[ni_c] == "corners":
                                astart_c, asize_c, acnt_c = struct.unpack_from("<HHH", ba_c, p_c + 24)
                                apos_c = p_c + 16 + astart_c
                                for i_c in range(acnt_c):
                                    off_c = apos_c + i_c * asize_c
                                    an_c = struct.unpack_from("<I", ba_c, off_c + 4)[0]
                                    rid_c = rids_c[an_c] if an_c < len(rids_c) else 0
                                    if rid_c in CORNER_RIDS:
                                        at_c = ba_c[off_c + 15]
                                        ad_c = struct.unpack_from("<I", ba_c, off_c + 16)[0]
                                        dp_v = decode_dimen(ad_c) if at_c == 0x05 else (dimen_map.get(ad_c) if at_c == 0x01 else None)
                                        if dp_v is not None and dp_v > 28.0:
                                            ba_c[off_c + 15] = 0x05
                                            struct.pack_into("<I", ba_c, off_c + 16, (28 << 8) | 0x01)
                                            c_mod += 1
                        p_c += cs_c
                    if c_mod > 0:
                        src = bytes(ba_c)
                        xml_replacements[name] = src
                        corner_files += 1
            g_b, n_g = strip_relative_gravity_axml(src)
            if g_b is not None:
                src = g_b
                xml_replacements[name] = src
                grav_files += 1
                grav_attrs += n_g
            r_b, n_r = backport_rtl_attrs_axml(src)
            if r_b is not None:
                src = r_b
                xml_replacements[name] = src
                rtl_files += 1
                rtl_attrs += n_r
            b_b, n_b2 = expand_api26_box_attrs_axml(src)
            if b_b is not None:
                src = b_b
                xml_replacements[name] = src
                box_files += 1
                box_attrs += n_b2
        print(f"  Clamped oversized <corners> (>28dp->28dp) in {corner_files} XMLs; "
              f"cleared RELATIVE_LAYOUT_DIRECTION on {grav_attrs} attrs in {grav_files} XMLs; "
              f"backported {rtl_attrs} RTL->LTR attrs across {rtl_files} XMLs; "
              f"expanded {box_attrs} API 26 H/V margin/padding attrs across {box_files} XMLs!")

        # 6g2. Rename com.android.chrome -> com.androidics.chrome in any res/*.xml (e.g. shortcuts.xml, searchable.xml)!
        pkg_xml_files = 0
        pkg_xml_refs = 0
        old_u8 = OLD_PKG.encode("utf-8")
        old_u16 = OLD_PKG.encode("utf-16-le")
        for name in z.namelist():
            if not (name.startswith("res/") and name.endswith(".xml")) or name in flipped_paths or name in stub_only_xmls:
                continue
            src = xml_replacements.get(name) or z.read(name)
            if old_u8 in src or old_u16 in src:
                ren_b, n_ren = rename_axml_package(src, OLD_PKG, NEW_PKG)
                if ren_b is not None:
                    xml_replacements[name] = ren_b
                    pkg_xml_files += 1
                    pkg_xml_refs += n_ren
        print(f"  Renamed {pkg_xml_refs} package refs ({OLD_PKG} -> {NEW_PKG}) across {pkg_xml_files} res/*.xml files!")

        # 6h. Convert ALL WEBPVP8L lossless WebP drawables in res/ -> PNG in memory (case-safe!)
        webp_items = []
        for name in z.namelist():
            if not name.startswith("res/"):
                continue
            raw = z.read(name)
            if len(raw) >= 16 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
                webp_items.append((name, raw))

        def _conv_webp(item):
            name, raw = item
            img = Image.open(io.BytesIO(raw))
            if img.mode not in ("RGBA", "RGB", "LA", "L", "P"):
                img = img.convert("RGBA")
            buf = io.BytesIO()
            img.save(buf, "PNG")
            return (name, buf.getvalue())

        with ThreadPoolExecutor(max_workers=12) as ex:
            webp_png_blobs = dict(ex.map(_conv_webp, webp_items))
        print(f"  Converted {len(webp_png_blobs)} WEBPVP8L lossless WebP drawables -> PNG (API 15 compatible, exact entry paths)!")

        # Write ALL converted resources (PNGs, XMLs, WebP->PNGs) into a single case-sensitive ZIP overlay
        # to eliminate all 57 Windows NTFS case-insensitive filename collisions (e.g. res/89H.xml vs res/89h.xml)!
        overlay_zip = os.path.join(RES_OUT, "res_overlay.zip")
        with zipfile.ZipFile(overlay_zip, "w") as zov:
            for rel_png, disk_png in png_disk_map.items():
                zov.write(os.path.join(png_dir, disk_png), rel_png, compress_type=zipfile.ZIP_STORED)
            for rel_xml, content in xml_replacements.items():
                zov.writestr(rel_xml, content, compress_type=zipfile.ZIP_DEFLATED)
            for rel_wp, blob in webp_png_blobs.items():
                zov.writestr(rel_wp, blob, compress_type=zipfile.ZIP_STORED)
        print(f"  Packed {len(png_disk_map)} vector PNGs + {len(xml_replacements)} XMLs + {len(webp_png_blobs)} WebP->PNGs into case-sensitive res_overlay.zip!")

        # 7. Patch AndroidManifest.xml
        patched_manifest = patch_manifest_kk(bytearray(z.read("AndroidManifest.xml")))
        open(os.path.join(RES_OUT, "AndroidManifest.xml"), "wb").write(patched_manifest)

        # Save metadata for build_ics_apk.py
        meta = {
            "flipped_paths": flipped_paths,
            "xml_replacements": sorted(xml_replacements.keys()),
            "webp_pngs": sorted(webp_png_blobs.keys()),
            "overlay_zip": "res_overlay.zip",
        }
        json.dump(meta, open(os.path.join(RES_OUT, "res_meta.json"), "w", encoding="utf-8"), indent=2)
    print(f"=== Wall 3 Resource Conversion COMPLETE in {time.time() - t0:.1f}s ===")


if __name__ == "__main__":
    main()
