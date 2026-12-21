#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Legend Code 2  -  Code. Build. Create.
-------------------------------------
A fast, modern code editor for Python and C/C++ in ONE file.
No installs needed: just Python 3.8+ (Tk is included on Windows / macOS).
C/C++ needs a compiler (g++ / gcc / clang) on your PATH.

Built-in AI:  works out of the box with NO sign-up and NO key
  1. A local Ollama model if one is running on this PC (private, offline)
  2. Otherwise a free online model (your code is sent to that service)
  3. Optionally Claude, if you paste an API key in Settings

Run:   python legend_ide_v2.pyw
"""
import glob
import os
import re
import sys
import math
import base64
import struct
import zlib
import unicodedata
import json
import time
import bisect
import codecs
import queue
import shlex
import shutil
import hashlib
import keyword
import builtins
import tempfile
import threading
import importlib
import traceback
import subprocess
import webbrowser
import random
import http.client
import urllib.error
import urllib.request
import urllib.parse

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import font as tkfont

APP = "Legend Code"
VERSION = "3.0"
APP_BUILD = 45                    # bump on every release; the app updates itself when GitHub has a higher build
UPDATE_BASE = "https://github.com/MATRIX5578/legend-code/releases/latest/download/"
HOME = os.path.expanduser("~")
SCRIPT_PATH = os.path.abspath(sys.executable if (getattr(sys, "frozen", False) or os.path.basename(sys.executable or "").lower().startswith("legend"))
                              else (globals().get("__file__") or sys.argv[0] or "legend_code.pyw"))
CONFIG_PATH = os.path.join(HOME, ".legend_ide.json")          # same settings file as v1
SESSION_PATH = os.path.join(HOME, ".legend_ide_session.json")  # unsaved-work safety copy
CRASH_LOG = os.path.join(HOME, ".legend_ide_crash.log")
TMP = os.path.join(tempfile.gettempdir(), "legend_ide")
IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
MAX_HL = 2_000_000        # never syntax-highlight more than this many characters at once
FULL_HL_LINES = 1500      # files up to this many lines are highlighted whole; bigger ones lazily (visible part)
TAB = "    "
RIGHT_CLICK = ("<Button-2>", "<Control-Button-1>") if IS_MAC else ("<Button-3>",)   # macOS: right button = Button-2
MIDDLE_CLICK = "<Button-3>" if IS_MAC else "<Button-2>"


def fs(n):
    """Font size helper: Tk on macOS draws point sizes noticeably smaller than on Windows."""
    return int(round(n * 1.3)) if IS_MAC else n


def K(s):
    """Show shortcut text the Mac way (⌘ ⇧ ⌥) on macOS; unchanged elsewhere."""
    if not IS_MAC or not s:
        return s
    return s.replace("Ctrl+Shift+", "⇧⌘").replace("Ctrl+", "⌘").replace("Shift+", "⇧").replace("Alt+", "⌥")


# ---- appearance variants (accent colours, colourful mode, glass, corner style) and language -----------------------
def make_theme(cfg):
    """The active theme = base theme + the user's accent / colourful / glass choices."""
    if cfg.get("custom_themes") and cfg.get("theme") not in THEMES:
        register_custom_themes(cfg)
    base = THEMES.get(cfg.get("theme"), THEMES["Legend Dark"])
    th = dict(base)
    acc = cfg.get("accent", "auto")
    if acc in ACCENTS or (isinstance(acc, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", acc)):
        th["accent"] = ACCENTS.get(acc, acc)
        th["accent_fg"] = "#ffffff" if is_dark(th["accent"]) else "#14110a"
        th["sel"] = mix(base["sel"], th["accent"], .22)
    th["hues"] = HUES if cfg.get("colorful") else None
    th["glass"] = bool(cfg.get("glass"))
    th["glass"] = bool(cfg.get("glass")) and not cfg.get("lite")
    if th["glass"]:
        dark = th["dark"]
        tint = "#9db8ff" if dark else "#ffffff"
        for k in ("panel", "side", "act", "bar"):
            th[k] = mix(th[k], tint, .03 if dark else .25)
        th["pop"] = mix(th["pop"], tint, .04 if dark else .3)
        th["border"] = mix(th["border"], "#ffffff", .20 if dark else .55)
        th["hover"] = mix(th["hover"], "#ffffff", .05 if dark else .0)
    return th


def blend_theme(a, b, p):
    """Colour-by-colour mix of two themes (used for the smooth theme cross-fade)."""
    out = dict(b)
    for k, v in b.items():
        if isinstance(v, str) and v.startswith("#") and len(v) == 7 and isinstance(a.get(k), str) and a[k].startswith("#") and len(a[k]) == 7:
            out[k] = mix(a[k], v, p)
    return out


SHAPE = {"k": 1.0, "n": 2.0}


def set_shape(cfg):
    SHAPE["k"], SHAPE["n"] = SHAPES.get(cfg.get("shape"), SHAPES["soft"])


def R(r):
    """Corner radius scaled by the user's shape choice (sharp / soft / round)."""
    return max(0.0, r * SHAPE["k"])


_LANG = ["en"]
STR_AR = {}          # filled in below (Arabic interface strings)


def set_lang(cfg):
    _LANG[0] = cfg.get("ui_lang", "en")


def tr(text):
    """Translate a UI string (identity in English or when no translation exists)."""
    if _LANG[0] == "en" or not isinstance(text, str):
        return text
    if _LANG[0] == "es":
        return STR_ES.get(text, text)
    if _LANG[0] == "fr":
        return STR_FR.get(text, text)
    t = STR_AR.get(text, text)
    return t.replace("C++", "C++\u200e") if "C++" in t else t


def ease_out(p):
    return 1 - (1 - p) ** 3


def ease_in_out(p):
    return p * p * (3 - 2 * p)


def ease_in(p):
    return p * p * p


def ease_out_expo(p):
    return 1.0 if p >= 1 else 1 - 2 ** (-10 * p)


def ease_out_back(p, k=1.15):
    """Overshoots a little and settles: the 'spring' feel of the Expressive animation style."""
    p -= 1
    return 1 + (k + 1) * p ** 3 + k * p ** 2


def ease_out_quint(p):
    return 1 - (1 - p) ** 5


def spring(p):
    """Gentle overshoot that settles (the 'alive' feel of Apple's UI); exactly 1.0 at the end."""
    if p >= 1:
        return 1.0
    return 1 - math.exp(-7.5 * p) * math.cos(9.5 * p)


STR_AR.update({
    # --- top bar / menus
    "File": "ملف", "Edit": "تحرير", "View": "عرض", "Run": "تشغيل", "AI": "المساعد", "Help": "مساعدة",
    "Build": "بناء", "Stop": "إيقاف", "Ask AI": "المساعد", "Settings": "الإعدادات", "Home": "الرئيسية",
    "Search commands…        Ctrl+Shift+P": "ابحث في الأوامر…        Ctrl+Shift+P",
    "New file (Ctrl+N)": "ملف جديد (Ctrl+N)", "Open file (Ctrl+O)": "فتح ملف (Ctrl+O)", "Save (Ctrl+S)": "حفظ (Ctrl+S)",
    "Run (F5 or Ctrl+R)": "تشغيل (F5 أو Ctrl+R)", "Stop (Shift+F5 or Ctrl+.)": "إيقاف (Shift+F5 أو Ctrl+.)",
    "Build / check only (F7)": "بناء / فحص فقط (F7)", "Assistant (Ctrl+L)": "المساعد (Ctrl+L)", "Settings (Ctrl+,)": "الإعدادات (Ctrl+,)",
    "Explorer (Ctrl+Shift+E)": "المستكشف (Ctrl+Shift+E)", "Search (Ctrl+Shift+F)": "بحث (Ctrl+Shift+F)", "Run & Build": "تشغيل وبناء",
    "New Python File": "ملف بايثون جديد", "New C++ File": "ملف C++ جديد", "New C File": "ملف C جديد", "New from template…": "جديد من قالب…",
    "Open File…": "فتح ملف…", "Open Folder…": "فتح مجلد…", "Open Recent…": "المفتوحة مؤخرًا…", "Save": "حفظ", "Save As…": "حفظ باسم…",
    "Save All": "حفظ الكل", "Close Tab": "إغلاق التبويب", "Exit": "خروج", "Undo": "تراجع", "Redo": "إعادة", "Cut": "قص", "Copy": "نسخ",
    "Paste": "لصق", "Select All": "تحديد الكل", "Find…": "بحث…", "Replace…": "استبدال…", "Go to Line…": "الانتقال إلى سطر…",
    "Toggle Comment": "تعليق / إلغاء التعليق", "Duplicate Line": "تكرار السطر", "Format Document": "تنسيق المستند",
    "Toggle Sidebar": "إظهار / إخفاء الشريط الجانبي", "Toggle Bottom Panel": "إظهار / إخفاء اللوحة السفلية",
    "Toggle Assistant": "إظهار / إخفاء المساعد", "Full Screen": "ملء الشاشة", "Full screen - press F11 or Esc to leave": "ملء الشاشة - اضغط F11 أو Esc للخروج", "Start in full screen": "ابدأ بملء الشاشة", "Home Page": "الصفحة الرئيسية", "Explorer": "المستكشف",
    "Search in Files": "بحث في الملفات", "Theme…": "السمة…", "Word Wrap: On": "التفاف الأسطر: يعمل", "Word Wrap: Off": "التفاف الأسطر: متوقف",
    "Zoom In": "تكبير", "Zoom Out": "تصغير", "Reset Zoom": "إعادة الحجم", "Fold All": "طي الكل", "Unfold All": "فتح الكل",
    "Run without debugging": "تشغيل بدون تصحيح", "Build only": "بناء فقط", "Show Terminal": "إظهار الطرفية", "Show Problems": "إظهار المشاكل",
    "Compiler & Python settings…": "إعدادات المترجم وبايثون…", "Open Assistant": "فتح المساعد",
    "Ask AI to write code here…": "اطلب من المساعد كتابة كود هنا…", "Explain this code": "اشرح هذا الكود", "Fix errors": "أصلح الأخطاء",
    "Explain last error": "اشرح آخر خطأ", "Improve this code": "حسّن هذا الكود", "Refactor": "إعادة هيكلة", "Generate code…": "توليد كود…",
    "Add comments": "أضف تعليقات", "Write tests": "اكتب اختبارات", "Stop AI": "إيقاف المساعد", "AI settings…": "إعدادات المساعد…",
    "Keyboard Shortcuts": "اختصارات لوحة المفاتيح", "Command Palette": "قائمة الأوامر", "About Legend Code": "عن Legend Code",
    "Open crash log": "فتح سجل الأعطال", "Indent": "إزاحة", "Outdent": "إزاحة عكسية", "Fold / Unfold block": "طي / فتح الكتلة",
    "Ask AI about selection": "اسأل المساعد عن التحديد", "Ask AI about this file": "اسأل المساعد عن هذا الملف",
    "Fix with AI": "أصلح بالمساعد", "Improve with AI": "حسّن بالمساعد", "Ask AI to write here…": "اطلب من المساعد الكتابة هنا…",
    "Close": "إغلاق", "Close Others": "إغلاق الأخرى", "Close All": "إغلاق الكل", "Copy path": "نسخ المسار",
    "Reveal in file manager": "إظهار في مدير الملفات", "Open": "فتح", "No open files": "لا توجد ملفات مفتوحة",
    "Nothing opened yet": "لم يُفتح شيء بعد",
    # --- explorer / search / run sidebar
    "New File…": "ملف جديد…", "New Folder…": "مجلد جديد…", "Rename…": "إعادة تسمية…", "Rename": "إعادة تسمية", "Delete": "حذف",
    "Refresh": "تحديث", "New file": "ملف جديد", "New folder": "مجلد جديد", "Open folder": "فتح مجلد", "Explorer refreshed": "تم تحديث المستكشف",
    "No folder open": "لا يوجد مجلد مفتوح", "Open Folder": "فتح مجلد", "Open File": "فتح ملف",
    "Open a folder to browse and\nmanage its files here.": "افتح مجلدًا لتتصفح ملفاته\nوتديرها من هنا.",
    "Search": "بحث", "Type to search the open folder and open files.": "اكتب للبحث في المجلد المفتوح والملفات المفتوحة.",
    "Run current file": "تشغيل الملف الحالي", "Program arguments": "معاملات البرنامج", "Save the file before running": "احفظ الملف قبل التشغيل",
    "Clear the terminal on each run": "امسح الطرفية عند كل تشغيل", "Compiler settings": "إعدادات المترجم",
    "Tip: errors in the Terminal and Problems list are clickable and jump to the exact line.\nStep-by-step debugging isn't built in yet.":
        "نصيحة: الأخطاء في الطرفية وقائمة المشاكل قابلة للنقر وتنقلك إلى السطر المحدد.\nالتنفيذ خطوة بخطوة غير متوفر بعد.",
    # --- bottom panel / status
    "Terminal": "الطرفية", "Output": "المخرجات", "Problems": "المشاكل", "Debug Console": "وحدة التصحيح", "No problems found": "لا توجد مشاكل",
    "  input ›": "  إدخال ›", "Send": "إرسال", "Close input (Ctrl+D)": "إغلاق الإدخال (Ctrl+D)", "Ready": "جاهز",
    "Press F5 to run": "اضغط F5 للتشغيل", "Running…": "يعمل…", "Building…": "جاري البناء…", "Build OK": "تم البناء",
    "Build failed": "فشل البناء", "Stopped": "متوقف", "Finished": "انتهى", "Language mode": "لغة الملف",
    "Compilers found on this PC": "المترجمات الموجودة على هذا الجهاز", "Indentation": "المسافات البادئة", "AI provider": "مزوّد المساعد",
    "✔ No syntax errors": "✔ لا أخطاء في الصياغة", "'%s' is not defined - a typo, or it is used before it gets a value?": "'%s' مو معرّف - غلط في الكتابة، أو تستخدمه قبل ما تعطيه قيمة؟",
    "'%s' is imported but never used": "'%s' مستورد بس ما استخدمته", "Hide panel (Ctrl+J)": "إخفاء اللوحة (Ctrl+J)", "Clear": "مسح",
    "Build successful": "تم البناء بنجاح", "Build failed - click an error to jump to it": "فشل البناء - اضغط على خطأ للانتقال إليه",
    "Open a file first": "افتح ملفًا أولًا", "Open the file with the error first": "افتح الملف الذي فيه الخطأ أولًا",
    "That folder no longer exists": "هذا المجلد لم يعد موجودًا", "Input closed (EOF sent)": "تم إغلاق الإدخال",
    "Started in safe mode: the last start did not finish. Your files are untouched.": "بدأ البرنامج في الوضع الآمن: المرة السابقة لم تكتمل. ملفاتك سليمة.",
    "Shortcuts with a custom icon are for Windows.": "الاختصارات ذات الأيقونة المخصصة خاصة بويندوز.",
    "Add the Legend Code icon to your Desktop?": "هل تريد إضافة أيقونة Legend Code إلى سطح المكتب؟", "Add": "إضافة",
    "Shortcut created on your Desktop": "تم إنشاء الاختصار على سطح المكتب", "Could not create the shortcut": "تعذّر إنشاء الاختصار",
    "Theme": "السمة", "Restart": "إعادة التشغيل", "Restart to apply the language": "أعد التشغيل لتطبيق اللغة", "Panels reset": "تمت إعادة ضبط اللوحات",
    "Recovered %d unsaved file(s)": "تمت استعادة %d ملف(ات) غير محفوظة", "No unsaved work to recover": "لا يوجد عمل غير محفوظ لاستعادته",
    "No crash log - everything has been running smoothly.": "لا يوجد سجل أعطال - كل شيء يعمل بسلاسة.",
    # --- assistant
    "Assistant": "المساعد", "Explain": "اشرح", "Fix": "أصلح", "Improve": "حسّن", "Generate": "ولّد", "Comment": "علّق", "Tests": "اختبارات",
    "Error help": "مساعدة الخطأ", "Current file": "الملف الحالي", "Terminal output": "مخرجات الطرفية", "You": "أنت",
    "Set up local AI": "إعداد المساعد المحلي", "Got it": "حسنًا", "Close (Esc)": "إغلاق (Esc)", "Hide (Ctrl+L)": "إخفاء (Ctrl+L)",
    "Clear chat": "مسح المحادثة", "thinking…": "يفكر…", "Describe the code to generate…": "صف الكود المطلوب توليده…",
    "Hi! I'm your coding assistant.\n\nAsk me anything, or press a button above. Select some code first to work on just that part.\n\n"
    "No account, no key, no cost. When something fails, press Error help - it works even offline.":
        "أهلًا! أنا مساعدك في البرمجة.\n\nاسألني أي شيء أو اضغط أحد الأزرار بالأعلى. حدّد جزءًا من الكود أولًا لأعمل عليه وحده.\n\n"
        "بدون حساب ولا مفتاح ولا تكلفة. وعند حدوث خطأ اضغط «مساعدة الخطأ» - تعمل حتى بدون إنترنت.",
    "Ask the assistant…   Enter = send · Shift+Enter = new line": "اسأل المساعد…   Enter = إرسال · Shift+Enter = سطر جديد",
    "The assistant is built in and free - no account needed. It uses a free online model, so your code is sent to that service. "
    "For fully private, offline use, set up a local model.":
        "المساعد مدمج ومجاني - بدون حساب. يستخدم نموذجًا مجانيًا عبر الإنترنت، لذلك يُرسل الكود إلى تلك الخدمة. للخصوصية الكاملة وللعمل بدون إنترنت أعدّ نموذجًا محليًا.",
    "Explain the last error": "اشرح آخر خطأ", "Quick diagnosis (works offline)": "تشخيص سريع (يعمل بدون إنترنت)",
    "I could not recognise this error offline. Press Fix and I will ask the online assistant.":
        "لم أتعرف على هذا الخطأ بدون إنترنت. اضغط «أصلح» وسأسأل المساعد عبر الإنترنت.",
    "Meanwhile, from the error text (offline)": "في الأثناء، من نص الخطأ (بدون إنترنت)",
    "Nothing to explain yet - run your program first": "لا شيء لشرحه بعد - شغّل برنامجك أولًا",
    "Insert at cursor": "أدرج عند المؤشر", "Ask the assistant": "اسأل المساعد",
    "Built-in assistant · no account needed        Ctrl+Shift+P  commands        F5  run        Ctrl+L  assistant":
        "مساعد مدمج · بدون حساب        Ctrl+Shift+P  الأوامر        F5  تشغيل        Ctrl+L  المساعد",
    # --- home page
    "New Python File ": "ملف بايثون جديد", "Start a C++ program": "ابدأ برنامج C++", "Recent projects": "المشاريع الأخيرة",
    "Recent files": "الملفات الأخيرة", "Folders you open will appear here.": "المجلدات التي تفتحها ستظهر هنا.",
    "Files you open will appear here.": "الملفات التي تفتحها ستظهر هنا.", "Code. Build. Create.": "اكتب. ابنِ. أبدع.",
    # --- palette
    "No matching commands": "لا توجد أوامر مطابقة", "↑ ↓ to choose · Enter to run · Esc to close": "↑ ↓ للاختيار · Enter للتنفيذ · Esc للإغلاق",
    "Toggle Terminal / Bottom Panel": "إظهار / إخفاء الطرفية", "Toggle AI": "إظهار / إخفاء المساعد", "Show Explorer": "إظهار المستكشف",
    "Show Output": "إظهار المخرجات", "Show Debug Console": "إظهار وحدة التصحيح", "Change Theme": "تغيير السمة", "Find": "بحث",
    "Replace": "استبدال", "Go to Line": "الانتقال إلى سطر", "Toggle Word Wrap": "تبديل التفاف الأسطر", "AI Settings": "إعدادات المساعد",
    "AI: Explain Code": "المساعد: اشرح الكود", "AI: Fix Errors": "المساعد: أصلح الأخطاء", "AI: Improve Code": "المساعد: حسّن الكود",
    "AI: Refactor": "المساعد: إعادة هيكلة", "AI: Generate Code": "المساعد: ولّد كودًا", "AI: Add Comments": "المساعد: أضف تعليقات",
    "AI: Write Tests": "المساعد: اكتب اختبارات", "AI: Ask Inline at Cursor": "المساعد: اكتب عند المؤشر",
    # --- settings
    "General": "عام", "Appearance": "المظهر", "Editor": "المحرر", "Python": "بايثون", "C/C++": "C/C++", "Advanced": "متقدم",
    "Reset settings": "إعادة ضبط الإعدادات", "Changes are saved automatically.": "التغييرات تُحفظ تلقائيًا.",
    "Language, start-up and saving.": "اللغة والبدء والحفظ.", "Colours, shapes, glass and motion.": "الألوان والأشكال والزجاج والحركة.",
    "How the code editor behaves.": "طريقة عمل محرر الكود.", "The interpreter and how programs are run.": "المفسّر وطريقة تشغيل البرامج.",
    "Compilers and build flags.": "المترجمات وخيارات البناء.",
    "The assistant works out of the box: no account, no key, no cost. Everything here is optional.":
        "المساعد يعمل مباشرة: بدون حساب ولا مفتاح ولا تكلفة. كل ما هنا اختياري.",
    "Performance, safety and diagnostics.": "الأداء والأمان والتشخيص.",
    "Language": "اللغة", "Interface language": "لغة الواجهة", "The interface changes after a restart.": "تتغير الواجهة بعد إعادة التشغيل.",
    "Start": "البدء", "When Legend starts": "عند تشغيل البرنامج", "Reopen my last files": "أعد فتح ملفاتي الأخيرة",
    "Show the Home page": "اعرض الصفحة الرئيسية", "Start with a new file": "ابدأ بملف جديد", "Short welcome message": "رسالة ترحيب قصيرة",
    "One quiet line when the app opens. Never blocks or slows the start.": "سطر هادئ عند فتح البرنامج. لا يعطّل البدء ولا يبطّئه.",
    "Saving": "الحفظ", "Autosave": "حفظ تلقائي", "Saves files that already have a name.": "يحفظ الملفات التي لها اسم.",
    "Autosave every": "احفظ كل", "15 seconds": "15 ثانية", "30 seconds": "30 ثانية", "1 minute": "دقيقة", "2 minutes": "دقيقتان",
    "Confirm before closing": "تأكيد قبل الإغلاق",
    "Always ask before Legend Code quits. (Unsaved changes are always asked about.)": "اسأل دائمًا قبل إغلاق Legend Code. (التغييرات غير المحفوظة يُسأل عنها دائمًا.)",
    "Windows": "ويندوز", "Desktop icon": "أيقونة سطح المكتب", "Create shortcut": "إنشاء اختصار",
    "Adds a Legend Code shortcut that shows the logo (Windows shows Python's icon for .pyw files).":
        "يضيف اختصار Legend Code يعرض الشعار (ويندوز يعرض أيقونة بايثون لملفات .pyw).",
    "Look": "المظهر", "Theme ": "السمة", "Colours cross-fade smoothly.": "الألوان تتبدّل بنعومة.", "Accent colour": "لون التمييز",
    "Colour of highlights, buttons and selections.": "لون العناصر المميّزة والأزرار والتحديد.", "Colourful interface": "واجهة ملوّنة",
    "Gives each part its own colour: sidebar icons, menus and the home cards.": "يمنح كل جزء لونه: أيقونات الشريط والقوائم وبطاقات الرئيسية.",
    "Shapes": "الأشكال", "The corner style of buttons, cards and menus.": "شكل زوايا الأزرار والبطاقات والقوائم.",
    "Sharp": "حادة", "Soft": "ناعمة", "Round": "مستديرة", "Glass": "زجاج", "Glass style": "طابع زجاجي", "Liquid Glass": "الزجاج السائل",
    "Apple-style glass: see-through controls with a lit rim that bend the colours behind them.": "زجاج بأسلوب Apple: عناصر شفافة بحافة لامعة تثني الألوان اللي خلفها.",
    "Lighter, cooler surfaces with soft glowing edges, plus a see-through window.": "أسطح أفتح وأبرد بحواف متوهجة ناعمة، مع نافذة شفافة قليلًا.",
    "Window transparency": "شفافية النافذة", "Used together with Glass style.": "تُستخدم مع الطابع الزجاجي.",
    "None (100%)": "بدون (100%)", "Slight (95%)": "خفيفة (95%)", "Medium (90%)": "متوسطة (90%)", "Strong (85%)": "قوية (85%)",
    "Very strong (80%)": "قوية جدًا (80%)", "Motion": "الحركة", "Smooth animations": "حركة سلسة", "Gentle fades, glides and springs.": "تلاشٍ وانزلاق ونوابض ناعمة.",
    "Animation style": "نمط الحركة", "Smooth (richer)": "سلس (أغنى)", "Subtle (shorter)": "هادئ (أقصر)", "Editor text": "نص المحرر",
    "Editor font": "خط المحرر", "Monospaced fonts found on this PC.": "الخطوط أحادية المسافة الموجودة على هذا الجهاز.", "Font size": "حجم الخط",
    "Typing": "الكتابة", "Tab size": "حجم Tab", "2 spaces": "مسافتان", "4 spaces": "4 مسافات", "8 spaces": "8 مسافات", "Autocomplete": "إكمال تلقائي",
    "Suggest variables, functions and keywords as you type (Ctrl+Space any time).": "يقترح المتغيرات والدوال والكلمات أثناء الكتابة (Ctrl+Space في أي وقت).",
    "Display": "العرض", "Word wrap": "التفاف الأسطر", "Line numbers": "أرقام الأسطر", "Highlight current line": "تمييز السطر الحالي",
    "Bracket matching": "مطابقة الأقواس", "Highlights the partner of the bracket next to the cursor.": "يميّز القوس المقابل للقوس بجانب المؤشر.",
    "Interpreter": "المفسّر", "Python executable": "ملف بايثون التنفيذي", "Leave empty to auto-detect.": "اتركه فارغًا للكشف التلقائي.",
    "Running": "التشغيل", "Passed to your program (same box as the Run sidebar).": "تُمرَّر إلى برنامجك (نفس خانة شريط التشغيل).",
    "Compiler": "المترجم", "C++ compiler (g++)": "مترجم C++ ‏(g++)", "Leave empty to auto-detect (also finds MinGW on Windows).": "اتركه فارغًا للكشف التلقائي (يجد MinGW أيضًا).",
    "Flags": "الخيارات", "C++ flags": "خيارات C++", "C flags": "خيارات C", "Example: -std=c++17 -O2 -Wall": "مثال: -std=c++17 -O2 -Wall",
    "Example: -std=c17 -O2 -Wall": "مثال: -std=c17 -O2 -Wall", "Unbuffered output": "مخرجات فورية", "Makes prompts appear immediately in the terminal.": "تجعل الرسائل تظهر فورًا في الطرفية.",
    "Provider": "المزوّد", "Auto (recommended)": "تلقائي (موصى به)", "Free online - no account": "مجاني عبر الإنترنت - بدون حساب",
    "Local model - Ollama": "نموذج محلي - Ollama", "Claude - needs an API key": "Claude - يحتاج مفتاح API",
    "Auto uses a local model when one is running, otherwise the free online model.": "التلقائي يستخدم نموذجًا محليًا إن وُجد، وإلا النموذج المجاني عبر الإنترنت.",
    "Reply language": "لغة الردود", "Arabic": "العربية", "English": "English", "Same as my question": "مثل لغة سؤالي",
    "Check that it works": "تأكد أنه يعمل", "Test the assistant": "اختبر المساعد", "Local AI - private, offline, free": "ذكاء محلي - خاص وبدون إنترنت ومجاني",
    "Runs on your own PC with Ollama. Your code never leaves your computer, and there are no limits.": "يعمل على جهازك عبر Ollama. كودك لا يغادر جهازك وبدون حدود.",
    "Ollama status": "حالة Ollama", "Set up": "الإعداد", "1. Get Ollama": "1. نزّل Ollama", "Check again": "تحقق مجددًا",
    "Download progress": "تقدم التحميل", "Ollama address": "عنوان Ollama", "Ollama model": "نموذج Ollama", "Use the name from 'ollama list'.": "استخدم الاسم الظاهر في 'ollama list'.",
    "Free online model": "النموذج المجاني عبر الإنترنت", "Service address": "عنوان الخدمة", "Empty = built-in default.": "فارغ = الافتراضي المدمج.", "Model name": "اسم النموذج",
    "Claude (optional)": "Claude (اختياري)", "API key": "مفتاح API", "Claude model": "نموذج Claude", "Checking…": "جاري الفحص…",
    "Performance": "الأداء", "Lite mode": "الوضع الخفيف", "Turns off animations and glass: the lightest and fastest feel.": "يوقف الحركة والزجاج: أخف وأسرع إحساس.",
    "Safety": "الأمان", "Unsaved work": "عمل غير محفوظ", "If Legend ever closes unexpectedly, your unsaved text is kept safely.": "إذا أُغلق البرنامج فجأة فنصوصك غير المحفوظة محفوظة بأمان.",
    "Recover unsaved work": "استعادة العمل غير المحفوظ", "Panels": "اللوحات", "Brings the side panels back to their normal size.": "يعيد اللوحات الجانبية لحجمها الطبيعي.",
    "Reset layout": "إعادة ضبط التخطيط", "Crash log": "سجل الأعطال", "Where errors are written (send it if something breaks).": "المكان الذي تُكتب فيه الأخطاء (أرسله إذا تعطل شيء).",
    "Information": "معلومات", "Browse…": "استعراض…", "Cancel": "إلغاء", "Create": "إنشاء",
})


# ---- Arabic / right-to-left text: Tk 8.6 draws text strictly left-to-right, so Arabic comes out reversed and unjoined.
# ---- These helpers join the letters (shaping) and put the line in visual order (bidi) before it is drawn.
_NEED_BIDI = [True]                                   # True = handle right-to-left lines specially
_SHAPE_RTL = [sys.platform.startswith("linux")]        # True = Tk cannot shape Arabic here (X11), do it ourselves
RLE, PDF = "\u202b", "\u202c"
_AR = {}


def _arabic_tables():
    if _AR:
        return _AR
    forms, lig = {}, {}
    for cp in range(0xFE70, 0xFF00):
        d = unicodedata.decomposition(chr(cp))
        if not d.startswith("<"):
            continue
        tag, _, rest = d.partition(" ")
        tag = tag.strip("<>")
        base = [int(x, 16) for x in rest.split()]
        if tag not in ("isolated", "initial", "medial", "final"):
            continue
        if len(base) == 1:
            forms.setdefault(base[0], {})[tag] = chr(cp)
        elif len(base) == 2 and base[0] == 0x644:
            lig.setdefault(base[1], {})[tag] = chr(cp)
    _AR["forms"], _AR["lig"] = forms, lig
    return _AR


def _has_rtl(s):
    for ch in s:
        o = ord(ch)
        if 0x0590 <= o <= 0x08FF or 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF:
            return True
    return False


def _joining(ch):
    """'D' joins both sides, 'R' joins the previous letter only, 'T' is a mark (ignored), 'N' joins nothing."""
    o = ord(ch)
    if unicodedata.category(ch) == "Mn":
        return "T"
    if o == 0x0640:
        return "D"
    f = _arabic_tables()["forms"].get(o)
    if not f:
        return "N"
    return "D" if "initial" in f else "R"


def shape_arabic(s):
    """Replace Arabic letters by their joined (initial / medial / final / isolated) presentation forms."""
    t = _arabic_tables()
    forms, lig = t["forms"], t["lig"]
    chars = list(s)
    n = len(chars)
    types = [_joining(c) for c in chars]

    def prev_t(i):
        j = i - 1
        while j >= 0 and types[j] == "T":
            j -= 1
        return types[j] if j >= 0 else "N"

    def next_i(i):
        j = i + 1
        while j < n and types[j] == "T":
            j += 1
        return j

    out, i = [], 0
    while i < n:
        c, o = chars[i], ord(chars[i])
        if types[i] in ("D", "R") and o in forms:
            cp = prev_t(i) == "D"
            j = next_i(i)
            if o == 0x644 and j < n and ord(chars[j]) in lig:
                out.append(lig[ord(chars[j])].get("final" if cp else "isolated", c))
                i = j + 1
                continue
            cn = types[i] == "D" and j < n and types[j] in ("D", "R")
            form = "medial" if (cp and cn) else "final" if cp else "initial" if cn else "isolated"
            out.append(forms[o].get(form) or forms[o].get("isolated") or c)
        else:
            out.append(c)
        i += 1
    return "".join(out)


_MIRROR = {"(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{", "<": ">", ">": "<", "«": "»", "»": "«"}


def _bidi_line(s):
    """Logical order -> visual order for one line, right-to-left paragraph (a compact version of Unicode UAX #9)."""
    n = len(s)
    cls, last_strong = [], None
    for ch in s:
        b = unicodedata.bidirectional(ch)
        if b in ("L", "R", "AL"):
            last_strong = b
        if b == "EN" and last_strong == "AL":
            b = "AN"
        cls.append(b)
    for i, b in enumerate(cls):                       # numbers: 1,000  3.5  -5  50%
        if b in ("CS", "ES") and 0 < i < n - 1 and cls[i - 1] in ("EN", "AN") and cls[i + 1] == cls[i - 1]:
            cls[i] = cls[i - 1]
        elif b == "ET" and ((i > 0 and cls[i - 1] == "EN") or (i < n - 1 and cls[i + 1] == "EN")):
            cls[i] = "EN"
    kind = []
    for b in cls:
        kind.append("R" if b in ("R", "AL") else "L" if b == "L" else "D" if b in ("EN", "AN") else None)
    lv = [0] * n
    i = 0
    while i < n:
        if kind[i] is None:
            j = i
            while j < n and kind[j] is None:
                j += 1
            a = kind[i - 1] if i > 0 else "R"
            b = kind[j] if j < n else "R"
            a, b = ("R" if a == "D" else a), ("R" if b == "D" else b)
            d = a if a == b else "R"
            for k in range(i, j):
                lv[k] = 1 if d == "R" else 2
            i = j
        else:
            lv[i] = 1 if kind[i] == "R" else 2
            i += 1
    idx, cur = list(range(n)), lv[:]
    for L in range(max(cur) if cur else 0, 0, -1):
        i = 0
        while i < n:
            if cur[i] >= L:
                j = i
                while j < n and cur[j] >= L:
                    j += 1
                idx[i:j] = idx[i:j][::-1]
                cur[i:j] = cur[i:j][::-1]
                i = j
            else:
                i += 1
    return "".join((_MIRROR.get(s[k], s[k]) if lv[k] % 2 == 1 else s[k]) for k in idx)


def visual(s):
    """Text ready to draw: right-to-left lines get the right reading order (no-op for English)."""
    if not _NEED_BIDI[0] or not isinstance(s, str) or not _has_rtl(s):
        return s
    if not _SHAPE_RTL[0]:
        # Windows / macOS shape and reorder Arabic themselves; they only need to know the line reads right-to-left,
        # otherwise a line that mixes Arabic with English or code comes out scrambled.
        return "\n".join((RLE + line + PDF) if (_has_rtl(line) and not line.startswith(RLE)) else line for line in s.split("\n"))
    if any(0xFE70 <= ord(c) <= 0xFEFF for c in s) and not any(0x0621 <= ord(c) <= 0x064A for c in s):
        return s                                     # already converted
    return "\n".join(_bidi_line(shape_arabic(line)) if _has_rtl(line) else line for line in s.split("\n"))


def wrap_logical(text, font, max_px):
    """Greedy word wrap on LOGICAL text (wrap first, reorder each line after)."""
    lines, cur = [], ""
    for w in text.split(" "):
        trial = (cur + " " + w) if cur else w
        if cur and font.measure(shape_arabic(trial) if _SHAPE_RTL[0] else trial) > max_px:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    lines.append(cur)
    return lines


# ---- anti-aliased rounded shapes -----------------------------------------------------------------------------
# Tk's own polygons are not anti-aliased (jagged corners). We build small PNG corners with real alpha and place them on a
# canvas; the straight parts are plain rectangles. Results are cached, so a repaint costs almost nothing.
SHAPES = {"sharp": (0.15, 2.0), "soft": (1.0, 2.0), "round": (1.8, 2.0), "squircle": (1.5, 4.6), "pill": (99.0, 2.0)}
_AA = {}


def _png(w, h, rows):
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


def _photo(w, h, rows):
    return tk.PhotoImage(data=base64.b64encode(_png(w, h, rows)))


def _corners(r, fill, line, lw, n):
    key = ("c", r, fill, line, lw, n)
    hit = _AA.get(key)
    if hit is not None:
        return hit
    if len(_AA) > 600:
        _AA.clear()
    fr = _rgb(fill)
    lr = _rgb(line) if line else fr
    tl = []
    for py in range(r):
        row = bytearray()
        for px in range(r):
            dx, dy = r - (px + .5), r - (py + .5)
            d = (dx ** n + dy ** n) ** (1.0 / n)
            a_out = min(1.0, max(0.0, r - d + .5))
            if a_out <= 0:
                row += b"\x00\x00\x00\x00"
                continue
            a_in = min(1.0, max(0.0, r - lw - d + .5)) if line else a_out
            t = a_in / a_out
            row += bytes((int(fr[0] * t + lr[0] * (1 - t) + .5), int(fr[1] * t + lr[1] * (1 - t) + .5),
                          int(fr[2] * t + lr[2] * (1 - t) + .5), int(a_out * 255 + .5)))
        tl.append(bytes(row))

    def mirror(rows):
        return [b"".join(row[i:i + 4] for i in range(len(row) - 4, -1, -4)) for row in rows]
    sets = (tl, mirror(tl), tl[::-1], mirror(tl[::-1]))            # tl, tr, bl, br
    imgs = tuple(_photo(r, r, rows) for rows in sets)
    _AA[key] = imgs
    return imgs


def aa_round_rect(c, x1, y1, x2, y2, r, fill, line=None, lw=1, n=None, grad=None, rim=None, tag=None):
    """Anti-aliased rounded rectangle. grad=(top, bottom) fill colours; rim=(top, bottom) edge colours (glass look)."""
    x1, y1, x2, y2 = int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2))
    w, h = x2 - x1, y2 - y1
    if w < 2 or h < 2:
        return
    r = int(min(r, w // 2, h // 2))
    n = n if n is not None else SHAPE["n"]
    tags = (tag,) if tag else ()
    top_c, bot_c = grad if grad else (fill, fill)
    rim_t, rim_b = rim if rim else (line, line)
    if not hasattr(c, "_imgs"):
        c._imgs = []
    if r < 2:
        c.create_rectangle(x1, y1, x2, y2, fill=top_c, outline=rim_t or "", tags=tags)
        return
    tl, tr_, _, _ = _corners(r, top_c, rim_t, lw, n)
    _, _, bl, br = _corners(r, bot_c, rim_b, lw, n)
    c._imgs.extend((tl, tr_, bl, br))
    c.create_image(x1, y1, image=tl, anchor="nw", tags=tags)
    c.create_image(x2 - r, y1, image=tr_, anchor="nw", tags=tags)
    c.create_image(x1, y2 - r, image=bl, anchor="nw", tags=tags)
    c.create_image(x2 - r, y2 - r, image=br, anchor="nw", tags=tags)
    bands = max(1, min(14, h // 4)) if grad else 1

    def paint(ya, yb, col):
        for lo, hi, xa, xb in ((ya, min(yb, y1 + r), x1 + r, x2 - r), (max(ya, y1 + r), min(yb, y2 - r), x1, x2),
                               (max(ya, y2 - r), yb, x1 + r, x2 - r)):
            if hi > lo and xb > xa:
                c.create_rectangle(xa, lo, xb, hi, fill=col, outline="", tags=tags)
    for k in range(bands):
        ya, yb = y1 + h * k // bands, y1 + h * (k + 1) // bands
        paint(ya, yb, mix(top_c, bot_c, (k + .5) / bands) if grad else fill)
    if line or rim:
        c.create_rectangle(x1 + r, y1, x2 - r, y1 + lw, fill=rim_t or line, outline="", tags=tags)
        c.create_rectangle(x1 + r, y2 - lw, x2 - r, y2, fill=rim_b or line, outline="", tags=tags)
        mid = mix(rim_t or line, rim_b or line, .5)
        c.create_rectangle(x1, y1 + r, x1 + lw, y2 - r, fill=mid, outline="", tags=tags)
        c.create_rectangle(x2 - lw, y1 + r, x2, y2 - r, fill=mid, outline="", tags=tags)


def aa_circle(c, cx, cy, r, fill, line=None, lw=1, tag=None):
    """Anti-aliased filled circle (optional ring)."""
    d = int(2 * r) + 2
    key = ("o", d, fill, line, lw)
    img = _AA.get(key)
    if img is None:
        if len(_AA) > 600:
            _AA.clear()
        fr = _rgb(fill)
        lr = _rgb(line) if line else fr
        rr, mid, rows = r, d / 2.0, []
        for py in range(d):
            row = bytearray()
            for px in range(d):
                dist = math.hypot(px + .5 - mid, py + .5 - mid)
                a_out = min(1.0, max(0.0, rr - dist + .5))
                if a_out <= 0:
                    row += b"\x00\x00\x00\x00"
                    continue
                a_in = min(1.0, max(0.0, rr - lw - dist + .5)) if line else a_out
                t = a_in / a_out
                row += bytes((int(fr[0] * t + lr[0] * (1 - t) + .5), int(fr[1] * t + lr[1] * (1 - t) + .5),
                              int(fr[2] * t + lr[2] * (1 - t) + .5), int(a_out * 255 + .5)))
            rows.append(bytes(row))
        img = _photo(d, d, rows)
        _AA[key] = img
    if not hasattr(c, "_imgs"):
        c._imgs = []
    c._imgs.append(img)
    c.create_image(int(round(cx - d / 2.0)), int(round(cy - d / 2.0)), image=img, anchor="nw", tags=(tag,) if tag else ())


def glass_colors(th, base, strength=1.0):
    """(gradient, rim) pair that makes a surface look like lit glass: bright top, soft bottom, lit edge."""
    dark = th["dark"]
    top = mix(base, "#ffffff", (.16 if dark else .55) * strength)
    bot = mix(base, "#000000" if dark else th["accent"], (.10 if dark else .07) * strength)
    return (top, bot), (mix(th["border"], "#ffffff", .55 if dark else .9), mix(th["border"], "#000000" if dark else th["accent"], .25))


# ---- Liquid Glass (Apple-style material) ----------------------------------------------------------------------
# A glass surface is one RGBA image: a see-through body (it shows whatever is drawn under it), a lens band along the
# rim that bends the backdrop (magnifies it toward the edge), a specular rim lit from the top-left and bottom-right,
# a soft inner glow, and a floating shadow. Only the rim band and shadow are computed per pixel; the body rows are
# copied, so even a big card renders in a few tens of ms. Results are cached.
_LG = {}


class GlassWall:
    """Soft colour field (a few large blurred light blobs) behind the welcome screen; glass refracts it.
    Coordinates are welcome-canvas pixels; it fades into the plain background below `fade_to`."""

    def __init__(self, th, width, fade_to=334):
        self.bg = _rgb(th["bg"])
        self.dark = th["dark"]
        acc = th["accent"]
        cx = width / 2.0
        hues = [acc, _hue(acc, 200), _hue(acc, 150), _hue(acc, 250)] if self.dark else [acc, _hue(acc, 38), _hue(acc, -46), _hue(acc, 180)]
        a = .50 if self.dark else .42
        self.blobs = [(cx - 300, 70, 170, _rgb(hues[1]), a), (cx + 260, 110, 180, _rgb(hues[2]), a),
                      (cx - 40, 250, 120, _rgb(hues[0]), a), (cx + 430, 270, 90, _rgb(hues[3]), a * .9),
                      (cx - 470, 250, 100, _rgb(hues[0]), a * .8), (cx + 120, 300, 85, _rgb(hues[1]), a * .9),
                      (cx - 230, 300, 90, _rgb(hues[2]), a * .9)]
        self.fade_to = fade_to
        self.key = (th["bg"], acc, int(width), fade_to)

    def at(self, x, y):
        r, g, b = self.bg
        if y >= self.fade_to:
            return r, g, b
        f = 1.0 if y < self.fade_to - 50 else (self.fade_to - y) / 50.0
        f = f * f * (3 - 2 * f)
        ex = math.exp
        for bx, by, s, (cr, cg, cb), a in self.blobs:
            dx, dy = x - bx, y - by
            w = a * f * ex(-(dx * dx + dy * dy) / (2.0 * s * s))
            if w > .003:
                r += (cr - r) * w
                g += (cg - g) * w
                b += (cb - b) * w
        return r, g, b

    def photo(self, x0, y0, w, h, step=3):
        """The field as an image covering (x0, y0, w, h), sampled every `step` px and zoomed (it is very soft)."""
        key = ("wall", self.key, int(x0), int(y0), int(w), int(h), step)
        hit = _LG.get(key)
        if hit is not None:
            return hit
        sw, sh = max(1, -(-int(w) // step)), max(1, -(-int(h) // step))
        xs = [x0 + (i + .5) * step for i in range(sw)]
        ex = math.exp
        tabs = [([ex(-(x - bx) ** 2 / (2.0 * s * s)) for x in xs], s, by, col, a) for bx, by, s, col, a in self.blobs]
        rows, R0, G0, B0 = [], self.bg[0], self.bg[1], self.bg[2]
        for j in range(sh):
            y = y0 + (j + .5) * step
            if y >= self.fade_to:
                rows.append(bytes((R0, G0, B0, 255)) * sw)
                continue
            f = 1.0 if y < self.fade_to - 50 else (self.fade_to - y) / 50.0
            f = f * f * (3 - 2 * f)
            live = [(xt, a * f * ex(-(y - by) ** 2 / (2.0 * s * s)), col) for xt, s, by, col, a in tabs]
            live = [(xt, wy, col) for xt, wy, col in live if wy > .003]
            row = bytearray()
            for i in range(sw):
                r, g, b = R0, G0, B0
                for xt, wy, (cr, cg, cb) in live:
                    q = wy * xt[i]
                    if q > .003:
                        r += (cr - r) * q
                        g += (cg - g) * q
                        b += (cb - b) * q
                row += bytes((int(r), int(g), int(b), 255))
            rows.append(bytes(row))
        img = _photo(sw, sh, rows)
        if step > 1:
            img = img.zoom(step, step)
        _lg_keep(key, img)
        return img


def _hue(c, deg):
    import colorsys
    r, g, b = (v / 255.0 for v in _rgb(c))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb((h + deg / 360.0) % 1.0, min(.68, max(.42, l)), min(1.0, s * 1.05 + .1))
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def _lg_keep(key, img):
    if len(_LG) > 260:
        _LG.clear()
    _LG[key] = img


def lg_photo(w, h, r, dark, tint=None, tint_a=0.0, wall=None, ox=0, oy=0, k=0.0, m=10, lift=0.0):
    """Liquid Glass image for a w*h rounded surface; returned image is (w+2m)*(h+2m), surface at offset (m, m).
    tint: colour the glass is stained with (tint_a 0..1). wall: GlassWall to refract (image placed at ox-m, oy-m
    in wall coordinates); without one the body is see-through over a flat colour. k: hover glow 0..1."""
    w, h, m = int(w), int(h), int(m)
    r = float(min(r, w / 2.0, h / 2.0))
    key = ("lg", w, h, round(r, 1), dark, tint, round(tint_a, 2), wall.key if wall else None,
           int(ox), int(oy), round(k, 2), m, round(lift, 2))
    hit = _LG.get(key)
    if hit is not None:
        return hit
    W, H = w + 2 * m, h + 2 * m
    cx, cy, hx, hy = W / 2.0, H / 2.0, w / 2.0 - r, h / 2.0 - r
    band = max(4.0, min(14.0, min(w, h) * .24))          # width of the lens along the rim
    lens = band * 1.8
    sqrt = math.sqrt
    # body: a light veil (+ stain) over what is beneath
    tr_ = _rgb(tint) if tint else (255, 255, 255)
    veil = (.07 + .05 * k) if dark else (.22 + .08 * k)
    if tint:
        veil = max(veil, tint_a)
    sh_a = ((.40 if dark else .10) + .08 * k + .08 * lift)
    sh_r = max(.5, m * .95)
    sh_dy = 1.5 + 2.5 * lift + 1.0 * k

    def sdf(x, y):
        qx, qy = abs(x) - hx, abs(y) - hy
        ax, ay = (qx if qx > 0 else 0.0), (qy if qy > 0 else 0.0)
        return sqrt(ax * ax + ay * ay) + min(max(qx, qy), 0.0) - r, qx, qy, ax, ay

    rows = []
    for py in range(H):
        y = py + .5 - cy
        sheen = max(0.0, 1.0 - (py - m) / max(1.0, h * .55))            # brighter toward the top
        va = min(1.0, veil + (.04 if dark else .06) * sheen * sheen)
        deep = bytes((tr_[0], tr_[1], tr_[2], int(va * 255)))
        row = bytearray()
        inner_lo = inner_hi = None
        if abs(y) < h / 2.0 - band:
            inner_lo, inner_hi = int(cx - (w / 2.0 - band)) + 1, int(cx + (w / 2.0 - band)) - 1
        px = 0
        while px < W:
            if inner_lo is not None and px == inner_lo and inner_hi > inner_lo:
                row += deep * (inner_hi - inner_lo)
                px = inner_hi
                continue
            x = px + .5 - cx
            d, qx, qy, ax, ay = sdf(x, y)
            if d > .5:                                                  # outside: shadow only
                ds = sdf(x, y - sh_dy)[0]
                s = 1.0 - max(0.0, ds) / sh_r
                row += bytes((0, 0, 0, int(sh_a * s * s * 255))) if s > 0 else b"\x00\x00\x00\x00"
                px += 1
                continue
            cov = min(1.0, .5 - d)
            t = -d
            if ax > 0 or ay > 0:
                L = sqrt(ax * ax + ay * ay)
                nx, ny = (ax / L if x > 0 else -ax / L), (ay / L if y > 0 else -ay / L)
            elif qx > qy:
                nx, ny = (1.0 if x > 0 else -1.0), 0.0
            else:
                nx, ny = 0.0, (1.0 if y > 0 else -1.0)
            e = t / band
            if e < 1.0:
                if wall is not None:                                    # lens: magnify the backdrop toward the rim
                    disp = lens * (1.0 - e) * (1.0 - e)
                    br, bg_, bb = wall.at(ox - m + px + .5 - nx * disp, oy - m + py + .5 - ny * disp)
                    a = 1.0
                else:
                    br = bg_ = bb = None
                    a = 0.0
                g = (1.0 - e) ** 2
                lit = max(0.0, -(nx * .6 + ny * .8)) ** 2                # light from the top-left
                back = max(0.0, nx * .6 + ny * .8) ** 2 * .6            # and its bounce bottom-right
                spec = max(0.0, 1.0 - t / 2.2) * min(1.0, .22 + lit * 1.2 + back * 1.1)
                glow = g * g * (.30 if dark else .38) * (.35 + .65 * lit + .5 * back)
                shade = g * (.14 if dark else .08) * max(0.0, ny) * (1 - lit)
                wv = min(1.0, va * (1 - g * .5) + glow + spec * (.85 if dark else 1.0))
                if br is None:                                          # translucent: veil + rim, shade as dark alpha
                    cr = tr_[0] * (1 - shade)
                    cg = tr_[1] * (1 - shade)
                    cb = tr_[2] * (1 - shade)
                    a = min(1.0, wv + shade)
                    if not dark and spec > .2 and t < 1.2:              # light themes: a hairline so white glass shows
                        cr, cg, cb, a = cr * .78, cg * .78, cb * .80, max(a, .45 * spec)
                    sat = 1.0
                else:
                    sat = 1.12                                          # glass deepens colour a touch
                    l_ = (br + bg_ + bb) / 3.0
                    br, bg_, bb = l_ + (br - l_) * sat, l_ + (bg_ - l_) * sat, l_ + (bb - l_) * sat
                    cr = br + (tr_[0] - br) * wv
                    cg = bg_ + (tr_[1] - bg_) * wv
                    cb = bb + (tr_[2] - bb) * wv
                    cr, cg, cb = cr * (1 - shade), cg * (1 - shade), cb * (1 - shade)
                a *= cov
                row += bytes((max(0, min(255, int(cr))), max(0, min(255, int(cg))), max(0, min(255, int(cb))), int(a * 255)))
            else:
                row += bytes((deep[0], deep[1], deep[2], int(deep[3] * cov)))
            px += 1
        rows.append(bytes(row))
    img = _photo(W, H, rows)
    _lg_keep(key, img)
    return img


def lg_rect(c, x1, y1, x2, y2, r, th, tint=None, tint_a=0.0, k=0.0, m=None, lift=0.0, tag=None, wall=None, ox=0, oy=0):
    """Draw a Liquid Glass surface on canvas `c` (over whatever is already drawn there)."""
    x1, y1, x2, y2 = int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2))
    if x2 - x1 < 4 or y2 - y1 < 4:
        return
    m = int(m if m is not None else 8)
    # few distinct states -> few renders (each costs a few ms): hover glow in halves, tint in steps of 0.05
    img = lg_photo(x2 - x1, y2 - y1, r, th["dark"], tint, round(tint_a * 20) / 20.0, wall, ox, oy, round(k * 2) / 2.0, m, round(lift * 2) / 2.0)
    if not hasattr(c, "_imgs"):
        c._imgs = []
    c._imgs.append(img)
    return c.create_image(x1 - m, y1 - m, image=img, anchor="nw", tags=(tag,) if tag else ())

STR_AR.update({
    "Remember my work when I close": "تذكّر عملي عند الإغلاق",
    "Open tabs, unsaved text, cursor positions and the chat come back next time, without asking to save.": "تعود التبويبات والنص غير المحفوظ ومواضع المؤشر والمحادثة في المرة القادمة دون سؤال عن الحفظ.",
    "New files are": "الملفات الجديدة تكون", "Show the activity bar": "إظهار شريط الأنشطة", "The icon column on the far left.": "عمود الأيقونات في أقصى اليسار.",
    "Show the status bar": "إظهار شريط الحالة", "Full screen": "ملء الشاشة", "Press F11 any time (Esc leaves it).": "اضغط F11 في أي وقت (Esc للخروج).",
    "Toggle full screen": "تبديل ملء الشاشة", "Layout": "التخطيط", "Smooth scrolling": "تمرير سلس", "Eased mouse-wheel scrolling.": "تمرير عجلة الفأرة بنعومة.",
    "Scroll speed": "سرعة التمرير", "Slow (2 lines)": "بطيء (سطران)", "Normal (3 lines)": "عادي (3 أسطر)", "Fast (5 lines)": "سريع (5 أسطر)",
    "Very fast (8 lines)": "سريع جدًا (8 أسطر)", "Auto-close brackets and quotes": "إغلاق الأقواس والاقتباس تلقائيًا",
    "Typing ( [ { or a quote adds the closing one.": "كتابة ( [ { أو علامة اقتباس تضيف المقابل لها.", "Cursor": "المؤشر", "Line": "خط",
    "Thick line": "خط سميك", "Block": "كتلة", "Blinking cursor": "مؤشر وامض", "Line spacing": "تباعد الأسطر", "Tight": "ضيق", "Normal": "عادي",
    "Relaxed": "مريح", "Airy": "واسع", "Saving files": "حفظ الملفات", "Remove trailing spaces when saving": "حذف المسافات الزائدة عند الحفظ",
    "End files with a new line": "إنهاء الملفات بسطر جديد", "Squircle": "منحنية", "Pill": "كبسولة", "Theme": "السمة",
    "Continued where you left off (unsaved changes included)": "أكملنا من حيث توقفت (مع التغييرات غير المحفوظة)",
    "Start in full screen": "ابدأ بملء الشاشة", "Recent": "الأخيرة",
})


STR_AR.update({"Python is needed to run Python files. Install it from python.org, then press Run again.":
               "تحتاج بايثون لتشغيل ملفات بايثون. ثبّته من python.org ثم اضغط تشغيل مجددًا.", "Python is not installed": "بايثون غير مثبت",
               "Download": "تحميل"})


STR_AR.update({"Type a command…": "اكتب أمرًا…"})
STR_AR.update({"Go to Symbol…": "الانتقال إلى دالة أو كلاس…", "Go to Symbol": "الانتقال إلى دالة أو كلاس",
               "Type a function or class name…": "اكتب اسم دالة أو كلاس…", "No matching symbols": "ما فيه نتائج مطابقة",
               "No functions or classes in this file": "ما فيه دوال أو كلاسات في هذا الملف",
               "↑ ↓ to choose · Enter to jump · Esc to close": "↑ ↓ للاختيار · Enter للانتقال · Esc للإغلاق",
               "sym:function": "دالة", "sym:class": "كلاس", "sym:line": "سطر"})
STR_AR.update({"Legend Code was updated. Restart it to use the new version.": "تم تحديث Legend Code. أعد فتحه عشان تشتغل النسخة الجديدة.",
               "Automatic updates": "التحديث التلقائي", "Downloads new versions quietly; they apply the next time you open the app.": "ينزّل النسخ الجديدة بهدوء، وتشتغل في المرة الجاية اللي تفتح فيها البرنامج."})
STR_AR.update({"Review AI changes": "راجع تعديلات المساعد", "Apply": "طبّق", "Cancel": "إلغاء", "No changes: the code is already the same": "ما فيه تغيير: الكود نفسه"})
STR_AR.update({"Tools": "أدوات", "Sort lines": "ترتيب الأسطر", "Remove duplicate lines": "حذف الأسطر المكررة", "Trim trailing spaces": "حذف المسافات الزائدة",
               "Tabs to spaces": "تحويل Tab إلى مسافات", "UPPER CASE": "أحرف كبيرة", "lower case": "أحرف صغيرة", "Format JSON": "تنسيق JSON",
               "Insert date and time": "إدراج التاريخ والوقت", "File statistics": "إحصائيات الملف", "Open file location": "فتح مكان الملف",
               "Could not do that": "ما قدرت أسويها", "Nothing to change": "ما فيه شي يتغير", "Lines": "الأسطر", "Words": "الكلمات", "Characters": "الحروف",
               "Save the file first": "احفظ الملف أول", "Expressive (strongest)": "قوية (الأقوى)"})
STR_AR.update({"Custom colour…": "لون مخصص…", "Custom colour": "لون مخصص"})
STR_AR.update({"Output": "المخرجات", "FileSystem": "الملفات", "+ Add node": "+ إضافة عنصر", "Library": "المكتبة", "Fit view": "ملء العرض",
               "Undo": "تراجع", "Redo": "إعادة", "Save script": "حفظ السكربت", "Open in code editor": "افتح في محرر الأكواد",
               "No script open - pick a node and press 'Add script'": "ما فيه سكربت مفتوح - اختر عنصر واضغط 'إضافة سكربت'",
               "Script saved": "انحفظ السكربت", "Nothing matches": "ما فيه نتائج", "%s added to the scene": "انضاف %s للمشهد", "All": "الكل",
               "Ground": "أرضيات", "Walls": "جدران", "Characters": "شخصيات", "Enemies": "أعداء", "Items": "أغراض", "Hazards": "مخاطر",
               "Interactive": "تفاعلي", "Decor": "زينة"})
STR_AR.update({"Game Engine": "محرك الألعاب", "Back to code": "رجوع للكود", "Play": "تشغيل", "Open…": "فتح…", "New game": "لعبة جديدة",
               "Save": "حفظ", "Add": "إضافة", "Scene": "المشهد", "Game": "اللعبة", "properties": "الخصائص", "Behaviour": "السلوك", "Script": "السكربت",
               "Edit script": "تعديل السكربت", "Add script": "إضافة سكربت", "Name": "الاسم", "Width": "العرض", "Height": "الارتفاع",
               "Background": "الخلفية", "Gravity": "الجاذبية", "Color": "اللون", "Image": "الصورة", "Layer (z)": "الطبقة (z)",
               "Start from": "ابدأ من", "Game saved": "انحفظت اللعبة", "Starting the engine…": "تشغيل المحرك…", "Loading your project…": "تحميل مشروعك…",
               "Preparing the scene…": "تجهيز المشهد…", "Ready": "جاهز", "Playing": "تشتغل", "to quit": "للخروج", "shows hitboxes": "يوري التصادمات",
               "Game closed": "انقفلت اللعبة", "Installing pygame (one time)…": "تثبيت pygame (مرة وحدة)…",
               "Script opened - press 'Game Engine' to go back to your scene": "انفتح السكربت - اضغط 'محرك الألعاب' عشان ترجع للمشهد",
               "Click a thing in the scene to edit it.\nWheel = zoom · right-drag = move the view\nDelete · Ctrl+D copy · Ctrl+Z undo · F5 play": "اضغط على أي عنصر في المشهد عشان تعدّله.\nالعجلة = تكبير · سحب بالزر اليمين = تحريك العرض\nDelete حذف · Ctrl+D نسخ · Ctrl+Z تراجع · F5 تشغيل",
               "Snap: on": "مغناطيس: شغال", "Snap: off": "مغناطيس: طافي", "screen": "الشاشة", "That value doesn't fit here": "هالقيمة ما تنفع هنا",
               "New project: %s": "مشروع جديد: %s", "Could not open the project": "ما قدرت أفتح المشروع", "Choose an image": "اختر صورة"})
STR_AR.update({"Legend Academy": "أكاديمية ليجيند", "Level": "المستوى", "Round %d / %d": "الجولة %d / %d", "Certificate": "الشهادة",
               "New exercise (AI)": "تمرين جديد (AI)", "Skip": "تخطي", "Accuracy %d%%   Speed %d WPM": "الدقة %d%%   السرعة %d كلمة/دقيقة",
               "Type the code over the faint copy. Each round hides more words - write them from memory.": "اكتب الكود فوق النسخة الباهتة. كل جولة تختفي كلمات أكثر - اكتبها من ذاكرتك.",
               "Level up! You are now level %d": "ترقيت! صرت في المستوى %d", "You finished the academy - your certificate is ready": "خلصت الأكاديمية - شهادتك جاهزة",
               "Under 90%% accuracy - this exercise doesn't count yet, try another": "الدقة أقل من 90%% - هذا التمرين ما ينحسب، جرّب غيره",
               "The assistant is writing a new exercise…": "المساعد يكتب تمرين جديد…",
               "Certificate saved in Documents - print it or save as PDF from the browser": "انحفظت الشهادة في المستندات - اطبعها أو احفظها PDF من المتصفح"})
STR_AR.update({"About Legend Code": "عن Legend Code", "OK": "تمام"})
STR_AR.update({"What's New": "وش الجديد", "What's new in build %d": "وش الجديد في النسخة %d",
               "Legend Code updated to build %d": "تحدّث Legend Code للنسخة %d", "See what's new": "شوف الجديد"})

# Shown once after the app updated itself, and any time from Help > What's New. Keep it short: one line per change.
WHATS_NEW = {
    "en": ["Go to Symbol (Ctrl+Shift+R): jump to any function or class in the open file by typing part of its name. Works for Python, C and C++.",
           "After each update, Legend Code now tells you what changed (also in Help > What's New).",
           "The Help menu no longer shows 'About Legend Code' twice.",
           "Every update is now started and checked on Windows, Mac and Linux before it reaches you."],
    "ar": ["الانتقال إلى دالة أو كلاس (Ctrl+Shift+R): اكتب جزء من الاسم وتنتقل له في الملف المفتوح. يشتغل مع بايثون و C و C++.",
           "بعد كل تحديث، Legend Code يقول لك وش تغيّر (وتلقاها بعد في مساعدة > وش الجديد).",
           "قائمة مساعدة ما عادت تعرض «عن Legend Code» مرتين.",
           "كل تحديث صار ينفتح ويتجرّب على ويندوز وماك ولينكس قبل ما يوصلك."],
}
STR_AR.update({"Your Python is too new for %s - using Legend Code's built-in Python 3.12 (Settings > Python to change)": "نسخة بايثون عندك أجدد من اللي يدعمها %s - صرت أستخدم بايثون 3.12 اللي داخل Legend Code (تقدر تغيّره من الإعدادات > Python)",
               "Install": "ثبّت", "Package '%s' is missing": "المكتبة '%s' مو مثبتة", "Installing %s…": "جاري تثبيت %s…",
               "Could not install %s": "ما قدرت أثبّت %s", "%s installed - running again": "تم تثبيت %s - أشغّل الكود من جديد",
               "No C/C++ compiler yet - install it with one click": "ما فيه مترجم C/C++ - ثبّته بضغطة وحدة",
               "Finding the latest C++ compiler…": "أدور على آخر نسخة من مترجم C++…", "Downloading C++ compiler… %d%%": "تحميل مترجم C++… %d%%",
               "Unpacking C++ compiler…": "فك ضغط مترجم C++…", "Compiler install failed": "فشل تثبيت المترجم", "Download page": "صفحة التحميل",
               "C/C++ is ready - running your code": "C/C++ جاهز - أشغّل الكود", "Installing the C/C++ compiler (about 250 MB, one time only)…": "جاري تثبيت مترجم C/C++ (حوالي 250 ميقا، مرة وحدة بس)…"})
STR_AR.update({"Welcome to Legend Code": "أهلًا بك في Legend Code", "What's your name?": "وش اسمك؟", "Please type your name": "اكتب اسمك لو سمحت",
               "Continue": "متابعة", "Later": "لاحقًا", "Your name": "اسمك", "Used in the welcome message and by the assistant.": "يظهر في رسالة الترحيب ويعرفه المساعد."})


STR_AR.update({"Downloading the free local assistant…": "جاري تنزيل المساعد المحلي المجاني…", "Installing…": "جاري التثبيت…",
    "Downloading the model (one time)…": "جاري تنزيل النموذج (مرة واحدة)…", "Setting up the assistant": "إعداد المساعد",
    "The assistant is ready - free, private, works offline": "المساعد جاهز - مجاني وخاص ويعمل بدون إنترنت", "Setup failed: ": "فشل الإعداد: ",
    "The free online service is not answering. Press 'Set up local AI' above: it installs a free assistant on this PC (no account) in one step.":
    "الخدمة المجانية عبر الإنترنت لا ترد. اضغط «إعداد المساعد المحلي» بالأعلى: يثبّت مساعدًا مجانيًا على جهازك (بدون حساب) بخطوة واحدة.",
    "Set up the free local assistant?": "تبي تعدّ المساعد المحلي المجاني؟", "Set up": "إعداد"})


class TLabel(tk.Label):
    """tk.Label that translates its text when the interface language is not English."""

    def __init__(self, master=None, **kw):
        if isinstance(kw.get("text"), str):
            kw["text"] = visual(tr(kw["text"]))
        super().__init__(master, **kw)

    def configure(self, cnf=None, **kw):
        if isinstance(kw.get("text"), str):
            kw["text"] = visual(tr(kw["text"]))
        return super().configure(cnf, **kw)
    config = configure



# ----------------------------------------------------------------------------
#  Colour helpers + themes
# ----------------------------------------------------------------------------
def _rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Blend colour a towards colour b by t (0..1)."""
    ra, rb = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(x + (y - x) * t))) for x, y in zip(ra, rb))


def is_dark(c):
    r, g, b = _rgb(c)
    return (r * 299 + g * 587 + b * 114) / 1000 < 140


def finish_theme(th):
    """Fill the UI-chrome colours a theme did not set explicitly."""
    dark = is_dark(th["bg"])
    th.setdefault("act", mix(th["bg"], "#000000", .45 if dark else .07))
    th.setdefault("bar", th["act"])
    th.setdefault("side", th["panel"])
    th.setdefault("hover", mix(th["panel2"], th["fg"], .06))
    th.setdefault("accent_fg", "#ffffff" if is_dark(th["accent"]) else "#14110a")
    th.setdefault("dim", mix(th["bg"], th["fg"], .30))
    th.setdefault("pop", mix(th["panel"], th["fg"], .04) if dark else "#ffffff")
    th["dark"] = dark
    return th


THEMES = {
    "Legend Dark": finish_theme(dict(
        bg="#161a22", fg="#d7dce6", panel="#12151c", panel2="#1e232e", border="#262d3a",
        sel="#2d3b5c", cur="#1b212c", ln_fg="#454e60", ln_cur="#aab3c5", accent="#f2b84b",
        green="#52d49a", red="#ff6b7f", yellow="#ffd27a", cyan="#62d2ea", muted="#7d8799",
        kw="#b99cf7", bi="#7fb2ff", st="#a3d38b", cm="#576377", nu="#ff9f7a", fn="#7fb2ff",
        dc="#f2b84b", ty="#58d6c4", pp="#78cfff", sf="#ff8196", err="#3b202a", match="#4a3f1f",
        bracket="#34476f", side="#12151c", act="#0d1016", bar="#0d1016")),
    "Midnight": finish_theme(dict(
        bg="#14161f", fg="#d6dae8", panel="#1b1e2b", panel2="#242839", border="#2c3047",
        sel="#34407f", cur="#1b1f2e", ln_fg="#4f5575", ln_cur="#b3b9da", accent="#7c6cff",
        green="#3ddc97", red="#ff5c7a", yellow="#ffcc66", cyan="#5ad1e6", muted="#8087a8",
        kw="#c792ea", bi="#82aaff", st="#c3e88d", cm="#5c6482", nu="#f78c6c", fn="#82aaff",
        dc="#ffcb6b", ty="#ffcb6b", pp="#89ddff", sf="#f07178", err="#43202c", match="#4b4220",
        bracket="#3b4a7a", act="#0e1018", bar="#0e1018")),
    "Light": finish_theme(dict(
        bg="#fbfbfe", fg="#2b2f3a", panel="#f0f1f8", panel2="#e6e8f3", border="#d8dbea",
        sel="#cfd6ff", cur="#f1f3fb", ln_fg="#a3a8c0", ln_cur="#4a4f6a", accent="#5b4bff",
        green="#0f9d63", red="#d6304f", yellow="#b87400", cyan="#0a7e96", muted="#6a6f8f",
        kw="#8b3fd1", bi="#1c64d6", st="#2f8a2f", cm="#8e94ad", nu="#d2561f", fn="#1c64d6",
        dc="#a9740a", ty="#a9740a", pp="#0a7e96", sf="#c93b44", err="#fde1e7", match="#fff0b3",
        bracket="#d4dbff", act="#e4e6f2", bar="#eceef7", hover="#dfe2f2")),
    "Matrix": finish_theme(dict(
        bg="#050805", fg="#b6f5b6", panel="#0a110a", panel2="#101c10", border="#1a2e1a",
        sel="#17421f", cur="#0a140a", ln_fg="#2b5a2b", ln_cur="#7dff7d", accent="#25d366",
        green="#3dff7a", red="#ff5370", yellow="#e5ff6a", cyan="#4dffe0", muted="#4f8f4f",
        kw="#25d366", bi="#4dffe0", st="#e5ff6a", cm="#3a6f3a", nu="#ffb86c", fn="#4dffe0",
        dc="#e5ff6a", ty="#9cff9c", pp="#4dffe0", sf="#ff79c6", err="#3a1219", match="#36421a",
        bracket="#1d5a2a", act="#020402", bar="#020402", accent_fg="#03140a")),
}


def _mk_theme(bg, fg, accent, kw, bi, st, cm, nu, fn, ty):
    """A full theme from a 10-colour palette (the other colours are derived)."""
    dark = is_dark(bg)
    red, green, yellow, cyan = ("#ff6b7f", "#4fd69c", "#ffd27a", "#62d2ea") if dark else ("#d6304f", "#15803d", "#b87400", "#0a7e96")
    t = dict(bg=bg, fg=fg, accent=accent, kw=kw, bi=bi, st=st, cm=cm, nu=nu, fn=fn, ty=ty, dc=ty, pp=bi,
             sf="#ff8196" if dark else "#c93b44", red=red, green=green, yellow=yellow, cyan=cyan)
    if dark:
        t.update(panel=mix(bg, "#000000", .22), panel2=mix(bg, fg, .08), border=mix(bg, fg, .14), sel=mix(bg, accent, .32),
                 cur=mix(bg, fg, .045), ln_fg=mix(bg, fg, .32), ln_cur=mix(bg, fg, .72), muted=mix(bg, fg, .56))
    else:
        t.update(panel=mix(bg, "#000000", .035), panel2=mix(bg, "#000000", .07), border=mix(bg, "#000000", .13), sel=mix(bg, accent, .25),
                 cur=mix(bg, "#000000", .035), ln_fg=mix(bg, fg, .40), ln_cur=mix(bg, fg, .85), muted=mix(bg, fg, .62))
    t.update(err=mix(bg, red, .18 if dark else .14), match=mix(bg, yellow, .28), bracket=mix(bg, accent, .30))
    return finish_theme(t)


for _n, _p in (
        ("Graphite", ("#1c1c1e", "#e5e5ea", "#0a84ff", "#bf5af2", "#64d2ff", "#30d158", "#6e6e73", "#ff9f0a", "#64d2ff", "#ffd60a")),
        ("Apple Dark", ("#1f1f24", "#dfdfe0", "#0a84ff", "#fc5fa3", "#5dd8ff", "#fc6a5d", "#6c7986", "#d0bf69", "#67b7a4", "#5dd8ff")),
        ("Apple Light", ("#ffffff", "#1d1d1f", "#0071e3", "#ad3da4", "#0f68a0", "#d12f1b", "#707f8c", "#272ad8", "#4b21b0", "#3e8087")),
        ("Aurora", ("#0f1b1e", "#d6ebe8", "#38e0b4", "#7ee0ff", "#5fd0c2", "#b8e986", "#4f6b6e", "#ffb86b", "#5ee6c5", "#ffd36e")),
        ("Ocean", ("#0c1824", "#d4e4f2", "#4aa8ff", "#79b8ff", "#56d4dd", "#9ee493", "#4d6680", "#ffab70", "#82cfff", "#f9c97c")),
        ("Sunset", ("#1d1520", "#f1e0e0", "#ff7a59", "#ff9ecb", "#ffb86b", "#ffd37a", "#7a5f73", "#ff7a59", "#7fd1ff", "#c4a1ff")),
        ("Forest", ("#121c14", "#d8e6d2", "#7bd45a", "#c5e478", "#6fd3b0", "#e6c86e", "#5a7258", "#f0a05a", "#7fd1f0", "#e6c86e")),
        ("Dracula", ("#282a36", "#f8f8f2", "#bd93f9", "#ff79c6", "#8be9fd", "#f1fa8c", "#6272a4", "#bd93f9", "#50fa7b", "#8be9fd")),
        ("Nord", ("#2e3440", "#d8dee9", "#88c0d0", "#81a1c1", "#8fbcbb", "#a3be8c", "#616e88", "#b48ead", "#88c0d0", "#ebcb8b")),
        ("Monokai", ("#272822", "#f8f8f2", "#a6e22e", "#f92672", "#66d9ef", "#e6db74", "#75715e", "#ae81ff", "#a6e22e", "#66d9ef")),
        ("Solarized Dark", ("#002b36", "#93a1a1", "#b58900", "#859900", "#268bd2", "#2aa198", "#586e75", "#d33682", "#268bd2", "#b58900")),
        ("Amoled", ("#000000", "#e6e6e6", "#00e5a0", "#c792ea", "#82aaff", "#c3e88d", "#555b66", "#f78c6c", "#82aaff", "#ffcb6b")),
        ("Solarized Light", ("#fdf6e3", "#586e75", "#268bd2", "#859900", "#268bd2", "#2aa198", "#93a1a1", "#d33682", "#268bd2", "#b58900")),
        ("GitHub Light", ("#ffffff", "#24292f", "#0969da", "#cf222e", "#0550ae", "#0a3069", "#6e7781", "#0550ae", "#8250df", "#953800")),
        ("Paper", ("#f7f1e5", "#3b3226", "#c4572a", "#9c3d54", "#2f6f8f", "#4d7a3a", "#a39a86", "#b5651d", "#2f6f8f", "#8a6d1f")),
        ("Sakura", ("#fff5f7", "#4a3340", "#e5517f", "#b83280", "#3182ce", "#2f855a", "#b08a9b", "#dd6b20", "#6b46c1", "#b7791f")),
        ("Lavender", ("#f6f3ff", "#2d2745", "#7c5cff", "#a23be0", "#2563eb", "#15803d", "#9a94b5", "#c2410c", "#2563eb", "#a16207")),
        ("Obsidian Gold", ("#0e0e10", "#e8e4da", "#d4a54a", "#e0b25c", "#8fb7d9", "#a9c98a", "#5c5a55", "#e08a5a", "#f0d28a", "#9fd3c7")),
        ("Tokyo Night", ("#1a1b26", "#c0caf5", "#7aa2f7", "#bb9af7", "#7dcfff", "#9ece6a", "#565f89", "#ff9e64", "#7aa2f7", "#2ac3de")),
        ("Catppuccin", ("#1e1e2e", "#cdd6f4", "#cba6f7", "#cba6f7", "#89b4fa", "#a6e3a1", "#6c7086", "#fab387", "#89b4fa", "#f9e2af")),
        ("Rose Pine", ("#191724", "#e0def4", "#ebbcba", "#c4a7e7", "#9ccfd8", "#f6c177", "#6e6a86", "#eb6f92", "#9ccfd8", "#ebbcba")),
        ("Desert Night", ("#1b1611", "#eadfcf", "#e8a33d", "#e07a5f", "#81b29a", "#f2cc8f", "#6f6152", "#e07a5f", "#8ecae6", "#f2cc8f")),
        ("Neon", ("#0b0a12", "#e6e6ff", "#ff2bd6", "#ff2bd6", "#00e5ff", "#b4ff39", "#4f4a6b", "#ffb000", "#00e5ff", "#b4ff39")),
        ("Mint Light", ("#f4fbf8", "#1f3a33", "#0e9f6e", "#7c3aed", "#0369a1", "#15803d", "#8aa69c", "#c2410c", "#0369a1", "#a16207"))):
    THEMES[_n] = _mk_theme(*_p)
THEME_ORDER = ["Legend Dark", "Midnight", "Light", "Matrix", "Graphite", "Apple Dark", "Apple Light", "Aurora", "Ocean", "Sunset", "Forest",
               "Dracula", "Nord", "Monokai", "Solarized Dark", "Amoled", "Solarized Light", "GitHub Light", "Paper", "Sakura", "Lavender",
               "Obsidian Gold", "Tokyo Night", "Catppuccin", "Rose Pine", "Desert Night", "Neon", "Mint Light"]
THEME_ALIAS = {"Daylight": "Light"}
TAGS = ("kw", "bi", "st", "cm", "nu", "fn", "dc", "ty", "pp", "sf")

# ----------------------------------------------------------------------------
#  Settings (same file as v1; new keys are simply added)
# ----------------------------------------------------------------------------
DEFAULTS = dict(
    # general
    theme="Legend Dark", animations=True, lite=False, fullscreen_start=False, hot_exit=True, new_lang="python", smooth_scroll=not IS_MAC, scroll_lines=3, cursor_style="line", cursor_blink=True,
    line_spacing=1, auto_pair=True, trim_ws=False, final_newline=False, show_status=True, show_activity=True, anim_level="expressive", accent="auto", colorful=False, shape="soft", glass=False, opacity=100,
    ui_lang="en", greeting=True, tips=True, shortcut_offered=False, font_size=14 if IS_MAC else 13, font_family="", autosave=True, autosave_secs=15, confirm_exit=False, user_name="", cfg_v=24,
    startup="restore", geometry="1360x840", maximized=False,
    # layout memory
    sidebar_open=True, sidebar_view="explorer", sidebar_w=260, panel_open=False, panel_h=220, panel_tab="Terminal",
    ai_open=False, ai_w=410, folder="", files=[], active=0, recent_files=[], recent_folders=[],
    # editor
    tab_size=4, word_wrap=False, line_numbers=True, highlight_line=True, autocomplete=True, bracket_match=True,
    # python / c++ / run
    python="", cxx="", cxxflags="-std=c++17 -O2 -Wall", cflags="-std=c17 -O2 -Wall", unbuffered=True,
    autosave_on_run=True, clear_on_run=True, run_args="",
    # ai  (provider: auto | free | ollama | anthropic)
    ai_provider="auto", ai_key="", ai_model="claude-sonnet-5-5", ollama_url="http://localhost:11434",
    ollama_model="qwen2.5-coder:7b", free_url="", free_model="", ai_reply="Arabic", ai_notice_seen=False,
)


ACCENTS = {"amber": "#F2B84B", "orange": "#FF8A3D", "rose": "#FF6B8B", "violet": "#9B8CFF", "blue": "#4DA3FF",
           "cyan": "#38C8E0", "green": "#43D18B", "lime": "#A6D94A"}
HUES = dict(files="#F2B84B", search="#5AB0FF", run="#43D18B", ai="#B497FF", gear="#FF7B95", home="#38C8E0")   # 'colorful' mode
BOOT_PATH = os.path.join(HOME, ".legend_code_boot")


def _clamp(v, lo, hi, d):
    try:
        v = int(v)
    except Exception:
        return d
    return max(lo, min(hi, v))


def sanitize_config(cfg):
    """Settings from an old or damaged file must never be able to stop the app from opening."""
    for k, lo, hi in (("scroll_lines", 1, 12), ("line_spacing", 0, 8), ("font_size", 8, 40), ("sidebar_w", 180, 700), ("ai_w", 300, 800), ("panel_h", 90, 700),
                      ("autosave_secs", 5, 3600), ("opacity", 60, 100), ("active", 0, 9999)):
        cfg[k] = _clamp(cfg.get(k), lo, hi, DEFAULTS[k])
    if cfg.get("tab_size") not in (2, 4, 8):
        cfg["tab_size"] = 4
    for k in ("files", "recent_files", "recent_folders"):
        v = cfg.get(k)
        cfg[k] = [p for p in v if isinstance(p, str)][:40] if isinstance(v, list) else []
    if IS_MAC and _clamp(cfg.get("cfg_v"), 0, 999, 0) < 24:      # v24: Mac scrolls natively (the eased scroll ran at ~14 fps there)
        cfg["smooth_scroll"] = False
    if _clamp(cfg.get("cfg_v"), 0, 999, 0) < 18:               # v18: the new Expressive motion is the default
        if cfg.get("anim_level") in (None, "smooth"):
            cfg["anim_level"] = "expressive"
    if _clamp(cfg.get("cfg_v"), 0, 999, 0) < 13:          # v13: autosave on by default, forget the dead free model
        cfg["autosave"], cfg["autosave_secs"] = True, 15
        cfg["free_ok_url"] = cfg["free_ok_model"] = None
        if cfg.get("free_model") in ("qwen-coder",):
            cfg["free_model"] = ""
    cfg["cfg_v"] = 24
    for k in ("folder", "geometry", "python", "cxx", "cxxflags", "cflags", "run_args", "font_family", "user_name"):
        if not isinstance(cfg.get(k), str):
            cfg[k] = DEFAULTS.get(k, "")
    for k, v in DEFAULTS.items():
        if isinstance(v, bool):
            cfg[k] = bool(cfg.get(k, v))
    for k, opts in (("ui_lang", ("en", "ar", "es", "fr")), ("new_lang", ("python", "cpp", "c")), ("cursor_style", ("line", "thick", "block")), ("shape", ("sharp", "soft", "round", "squircle", "pill")), ("anim_level", ("subtle", "smooth", "expressive")),
                    ("startup", ("restore", "welcome", "new")), ("sidebar_view", ("explorer", "search", "run")),
                    ("panel_tab", ("Terminal", "Output", "Problems", "Debug Console"))):
        if cfg.get(k) not in opts:
            cfg[k] = DEFAULTS[k]
    if cfg.get("accent") != "auto" and cfg.get("accent") not in ACCENTS and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(cfg.get("accent"))):
        cfg["accent"] = "auto"
    return cfg


def sane_geometry(geo, sw, sh):
    """A window saved off-screen (closed while minimised = -32000,-32000, or on a monitor that is gone) would look like
    'the app does not start'. Always bring it back on screen."""
    m = re.match(r"^\s*(\d+)x(\d+)(?:\+(-?\d+)\+(-?\d+))?", geo or "")
    w, h = (int(m.group(1)), int(m.group(2))) if m else (1360, 840)
    w, h = max(980, min(w, sw - 20)), max(560, min(h, sh - 80))
    x = y = None
    if m and m.group(3) is not None:
        x, y = int(m.group(3)), int(m.group(4))
    if x is None or x < -10 or y < -10 or x > sw - 160 or y > sh - 120:
        x, y = max(0, (sw - w) // 2), max(10, (sh - h) // 3)
    return "%dx%d+%d+%d" % (w, h, x, y)


CHAT_PATH = os.path.join(HOME, ".legend_code_chat.json")


def load_chat():
    try:
        with open(CHAT_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [dict(role=m["role"], content=m["content"]) for m in data if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                and isinstance(m.get("content"), str)][-40:]
    except Exception:
        return []


def save_chat(msgs):
    try:
        with open(CHAT_PATH + ".tmp", "w", encoding="utf-8") as f:
            json.dump([dict(role=m["role"], content=m["content"]) for m in msgs if m.get("content")][-40:], f, ensure_ascii=False)
        os.replace(CHAT_PATH + ".tmp", CHAT_PATH)
    except Exception:
        pass


def boot_begin():
    """True if the previous start never finished (hang / crash / killed) -> this start runs in safe mode."""
    bad = os.path.exists(BOOT_PATH)
    try:
        with open(BOOT_PATH, "w") as f:
            f.write(str(time.time()))
    except Exception:
        pass
    return bad


def boot_end():
    try:
        os.remove(BOOT_PATH)
    except OSError:
        pass


def start_watchdog(seconds=12):
    """If the UI thread has not finished starting after `seconds`, write where it is stuck to the crash log."""
    done = threading.Event()

    def run():
        if done.wait(seconds):
            return
        try:
            fr = sys._current_frames().get(threading.main_thread().ident)
            with open(CRASH_LOG, "a", encoding="utf-8") as f:
                f.write("\n--- startup is taking too long (%s) ---\n%s" % (time.ctime(), "".join(traceback.format_stack(fr)) if fr else "?"))
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()
    return done


def load_config():
    cfg = json.loads(json.dumps(DEFAULTS))
    saved = {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            saved = loaded
            cfg.update(saved)
    except Exception:
        pass
    cfg["theme"] = THEME_ALIAS.get(cfg.get("theme"), cfg.get("theme"))
    if cfg["theme"] not in THEMES:
        cfg["theme"] = "Legend Dark"
    # v1 defaulted to "anthropic" even without a key -> make it work out of the box now
    if cfg.get("ai_provider") == "anthropic" and not (cfg.get("ai_key") or "").strip():
        cfg["ai_provider"] = "auto"
    if cfg.get("ai_provider") not in ("auto", "free", "ollama", "anthropic"):
        cfg["ai_provider"] = "auto"
    if "explorer" in saved and "sidebar_open" not in saved:
        cfg["sidebar_open"] = bool(saved.get("explorer"))
    if not cfg.get("liquid_glass_on"):                 # build 32: Liquid Glass is the new look; switch it on once
        cfg["liquid_glass_on"] = True
        cfg["glass"] = True
        cfg["opacity"] = 100
    return sanitize_config(cfg)


def save_config(cfg):
    try:
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
        os.replace(tmp, CONFIG_PATH)
    except Exception:
        pass


def push_recent(cfg, key, path, limit=8):
    lst = [p for p in cfg.get(key, []) if p != path]
    lst.insert(0, path)
    cfg[key] = lst[:limit]


# ----------------------------------------------------------------------------
#  Language knowledge (snippets, templates, keywords)
# ----------------------------------------------------------------------------

# Legend Code window / taskbar icon (PNG, 32 / 64 / 128 px) - embedded so the app stays a single file
LOGO_ICON_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAECUlEQVR4nO2Xz4+TRRjHP8/MtN3+gO4PQZASAn+A/gfGePDAwR/x4kkvhnjAE54IetIrJyGS6MmDMSZAiNFEBUXJxptkD2JWEsOyxcBSurvtltK+8zwe2i5laXfZlqPfZN6kfeed72eeeeaZjPCoPBB7P4rFA5O2IzrGkNScrawsVId5yMYXMzP7nzNv74rIK4IcNLOwod92ZAgqyKKaXXKqn9+9W/67H6I3sAfi9HTpDTxnnPO7Wq0WSRJHt96gTDqNiDRM47Fq5dZnPU/h4cxfw3MeIElie++zM35nsSAWFWR0CjMjeG/lf+9ord4IIaRINB5dXlo8BXgBZPfug7sTa18DmfRe9F511X/x6Qneeft16tUVvPfjmLNSW+PFw0co31rSdDplZiaWyPPV6s0/HWCJtt8T56bAEpDR3AZI1UjvyPH9j7PMX19gYiLjzMzEOYfXDwBzAIYdxsyAsTJ+o0RAW22+OX+REAJgAN7UTJCXS6VS1k0dOlQU5IAZ8jQBVI1sLsvc3DxXfr9KIZ8lRu2+NUFsz/37/oBLms0w2NiGNrOtW4wRl0nx9bmfWK2tEcJjKyuq6oM4ZwOnIAFcutse/TiIITL4MwAzyGTS1CorXPjuV3K5/tn3WYhYGDyEQGsZGmWsUcP6doGIUWunaUU/dHfGqOR3Frjw7S9c/2eR4s78QACAxwFMwU+g5R9g7g9iLQHXcYpqFAue42du8+WlZaYKnqhDAuiEer1BPjcx1HwwwBYSEeprDSqVZbQVhgIAeO9wIgzvMQJAZ2BPSAVSqYDbBACzTc1HBtiY8ePoqRae/wFG0Ug5IHTqfK89iYalykgAUY0kMdqJbboN180B76RXTsYDMIN81jNTDEwVNq8D6+YiNB5Emi17LGLbAvBOWLsfOf7WXo69uWfL8HfModk2Xv1onht3WmRS8shyjByBHbmt+0Y1CoXA2csV5hebTA6I2Mg5EJ+g/kQ1Ylv56ud7Q/t0j+MnyKQ+yfpjuNQgP+H5a6HJ5bkahezgg8utLCwsg93qnhnj1dV+ADXSGeHslXtUVhNSoZ9YMFgSWbvpuqYXERFg+Lm5TaWCUKtHzs1WyWYEfTj7KE4Mk9lKpVJzAMH506b6gE5gx4aIauQmPJeurnLtRpNs2vUWufs0welJuoYeiFPP7DvivD+DqSXR4p7plC/mQz/5tuSdcLvaplpPCE6wzlVMnHM+avy4ulT+kO7FhB7E9K7SUeCkcy7VaitJVMa5FqaCI/jOhMUJmKGmn1SXyifou5qtQwNxcte+FwT3vhN7CdjX/X/bEjo1wzAFuQ0yq8bp5bs3f6NzCGqvX7/Wb62lUinbbOp+DSHQGgWhCyKiUC9XKpXaRg+A/wCB9gwxHhKXbQAAAABJRU5ErkJggg==",
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAJD0lEQVR4nO2be4xcVR3Hv79zz7137p3Zmel2y0MarFtMKhVKXFRK09wGqBiLEqPTiGmTkhhQkIc0Mcof4sYY/EPFpGh4yB+ISN0trW6ssdDQTloppW6BhW5fulihJdvHPud97zk//5jZdlt3tzM7s4+J/STnj3mck3O+53d/53fPOT+gfAiJhOF5ngQgKqg3XRA8TyYSCQMAlV+pHBIJA+3tavRXTz/9D7Oj47nIYGWdrDkxAM3NizJPPvlwnpnP/VDsswbA49UFLi6AKDXAzCyu++zK5dn00Bf9fG6p0sHVrFUcTGWrPSUQmEgMCUMetyx7nxtq2PaZO9fueL717lzxD48JoFWPX31cEgbQrkgIfOq65etSqf6HC/nsEhX4UEqBedw2ZwQigjAkpCFh2s6RcDj21MoVid9s2PBQfmQsY9Yb60vP82QymQxu8r58Te+J489mM0MrCoUcWGsNIk1EVKo7s7N/jhErZTALEAnLCiHkRN6Jz7v8nnfeeOXNkTFdWPF/B+B5EslksLjl1hVDfb0vZ9KDjUqpQAghMDud31ho1lqTEDLkRvPR2Lx1h7qSG8cS4XwBSs7u0zfc5vX3H/9rJj3oAhQQkZzW7tcOpbU2XLcB0Tnz7jrUtXvjhQ59lACPCaCVP7c8seDEB91vpVP9MSKhABgz0PFaorXWCIdjmHvl/Ju79r66d7QI55k0M6P3o6MvZDNDMSIKUP+DBwAhhOBsdkgMnOr9w8qV68Nob2eUJr8ogOdJoFVfu2TFmnw2tUwpFQB1a/ZjYTBzkMummo8df/0RABqeZwBFAQjJpGprYyM13PeDQiHHQojZ4t1rBpEQvp/nTHrwwdsS98RQdIYkkEgIAPyTn916s1/IXcusGRWaPhHBMMS0F1FZDCYA1r6fbzpx8OAdAOB5niFbenpEJ6Ay6aE7lAoYII0KljsiQj5fQL7goxgeTBh51ggCM8OUEo5j47wQeKJaRKyUz+nc8FcAvJhMArKzs1MBBN8vLNU6oFKQU26D8P0AC5vnY8HHr4LyA0xHYMwMGKZEb+9pdB96H6YpyxSBhNaagqDQ0tbGxurVFEgAescOLdesW3x1qZGyh2AYAmf60vjm12/H9x+9H2pwAIac+oVDKwURjeKB+36Mffu70TgnBqXGjHQvhJgZrNQVv3jqriYAvRIAfvj4t6KsdYyZUYkFAEUrKBR86EIGqXQGcooFYAYsy8TxA0ewqeM1NERcaF3W4EdagGYOB9m+ORgRQJpWVQ8uEUEIcbZMJUGgYEVcbOp4Db0n+zCvKY4gqESAIkTEQP3E9mcxpYHM4DDat2yHE7KhdXVvpXUlgFIaoYiL5O796DrwT7huCFpXt+rUlQAAA0R4adM2KK1Robsak7oRQGtGyAmh5+gxvLJjLyLhSp3f2NSRABrSCeGPW7bj5Ol+WJZEmfHPhNTohYcvKOOjFIPBFW0lMQNCEIb7BtG2ZTvcUKhq5zdCbQQgCQi7VCaOAyIREzCosohZKcCJYuvmv+DAoR7EYw3lBj4XpToBmEGGDT69DzjwK6iBPMiYeG5/tCWNE30KlgSYy7MDzRqmbWPvm12wLbNmsw9UbQEMkATnTgH974IHFfgiArS9/B4Ov5+BGRKoZAVjzXDdEGzbKvvlpxxq8AgwQCYgXUAGRfOegHg8imijCceuTABC0RHqGg4eqKUTZF0qEwuglEKgFJTiigSYKupmGZwqLgkw0x2YaS4JMNMdmGkuCTDTHZhpLgkw0x2Yaab9/E8IwBAEQxCoykiQufpoctoFSGU1htMB/KCyd4HzITAYpkFwbFHVxsi0C7BscQTzmyzYJk2648yAlITePh/d/8nClJNva9oF+PV3F0CU9kMmu6UZaIYdkbj/5z3YdySNxgYJNUkFpl2ATL66zQxmhmUKHO3JYPPf+9HgiKq2xqffCVa5kx1owHUENu/ux8n+AE0xiUBNXoC6WwZNgzCcUti0qw8hi/6/DkaUZriOgWTXMN59Pwu3wm21sagrAQCACNi48wyUZlAN7mnWjQCaAcc2cPSDHLa/NYRIlc5vhPoRQDNsm9C+qw+nBgJYUtTkMo4EgMAvVHXvVzMQKC6a5RRckWEGBBEGhgJs2tUHx67e+XHpUEICwO1Lv5d69vCeYSKKocIYhRlwLAEZk2hkQFxkW3xSndUMikh0bD+NA8eyiIcl1KQFIBBR1g43DhU/AUREPP8Ti/dkUoM3MXPZ12MFAbkC44aFLpZc46JQqM2R9YUwMyxL4I3uFA5/mKsmjNYAhONGj6169HeffObeG33Z0tIiOzs7fSmtfUIYn1fK53INQDNgW4T9/0rj9e7UlN4QYwbckKjqHQKAJiFImuY7z9x7ow/AkJ3NzRqdnXAj0a3Z9NADQVAQlcwiM+BaApFQVR27KERFR1jNo8+sIQ2bHKdhKwB4nkeilFdDtyz76k5phf5duiVWUcA+2glOVQmqP0liAIaU1vCcKxb8CQCSyaQq5gR5nrFhw0P5cDj+hGmGiLmGx6+zBGZWUtrkhKPP7Xn19yeLaTTgYhyQTCoA4vqvPfiUHQofIBISQG0O4GcHGmDDDrmn5l/W/FMAAmjXwLlAiIEEtbeuLsQv/9hax23wtdYVPwqzFNZaaceNUnzuvLuTyZdOI5E4e6l5VCTYrpBIGF17/vZWNNa01nUbREmEerYErbXSIadBRiKNj7zXuXPrBCkzJUpJU4uu974xNND7QjY7LMEcEImKMjJnGC7FM9JxI4hE564/8t7rvxwZ2+g/Tpg2t6Rl5bL+gZO/zWWGF/l+DgBUKWNuNqXMjVBKndMMhpSmDdsJn2hobLrvYOfOPwOeBMpJmztLMdlwzZr14Tff3rM+kx78tp/PXRkoH1opTE9eQCUQhDBgSAnTsvtdN/5801ULHy96fBgY51G+yCyey7hcteo7c3o+fHdVLpv5kl/I36hVcKVmHZkNhiCIMmQYvaa037ZD7rbLrlrQsWvbix8Vfx0/axQor/cEJMToRtqYjSe+sHZukD0TBwAuOstpp+ALtm0boXB4+Jab7jzT2rq6cO7XhFFa6mpmqlRKnZ/NqXQVp/f/F/P2VfIgzgibAAAAAElFTkSuQmCC",
    "iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAAQlElEQVR4nO2deWwc133Hv++9OffgTUpKbBdI0SBRJNuIzdhu7G6rRJZay4CBYFIgSA//kRR14/5TJGiKOgyB/tEWLdo0SNEzCNq6cjRuXSmWLCk+tI5iSaZsy5YrX6p80ZYoiVwee8689379Y3d5yNTBY5dD7nyAJbTL0cxwft/3O9777QwQ09KwFjtu1KGVPoFGwABPZDIZA54nAPCVPqEIw+vXyqteq4YPlEYdgHmexwHA93116S8HiPjxHQ+0540iKRm2tDcQhklKJtiGhFP2/b8pfXSLAZ7JHOLZbFahAR5iuS8+8zyPzzb6jh1fT5ydOL9JBaU7wiC4WZO+QYXheq3VBhDFwYAAMAYGNmVY9mlGmBCm/YJhWUfttPvS0YP+WH1Tz/OE7/sEQC/X4Zfr8s8x/PbtD9ojuTPbgrB0nwyDLwTl4g1ShpBhBUpJaK2glARjDGs07C0IIoBzDiFMMM5hWjYMw4JpOaOW5Rw2LGe3k2zfd+zpR0aAaSFoLMPFW7IAaiejAOC22+5dV9bB71cqhd+slIufKhfzCIISlJIEgmKMAaz6s2b9mBmIiAggEBGBwLkQ3LRsOE4KtpMccZzkTywr9b3jRx57FZh77RfLkoyQyWSMbDYrN3qeZb4z+a1KufhgsTjZV8jnoMJQgzHNOecAqyV+8Wi/dhiqmtCatAYXQriJdrip9sB1Ug9z03ro5aN7PwAGODBIWOTFXawAWO2lb7xj2zZZKv91fmr8M4WpMUgZSsEFB+M8NvhyURWD1koxxo1Esh2pdOf5hJv+s5eG9n8fAOB5AovwBosRAEctCbmpf9t3C4XxgYnceQSVkhRCCICz2PCNoiYEJRUXhtHRtR7JVPsuh+OBoaGnRhcTEhZUkw8MDHAAevOd93RuuuUL+yfGzw9cHHlfy7CihWEaAIuN31AIABgXpgEQjV4YlmOjZ79cCNSRm2/d3u/7vspkMsZC9njNHmBgYIAPDg7qzXd+pVMVPjwwMTbSn5/KhUIY5kL/jJjlgkGpUFp2wujqWZ9zU13bThx5fKiem13bHq6N2sivGj938Wx/sTARCmGa8YhfaRi0lsowLNHdd33OTXVsO3Hk8aFrDQfXEgIYAOrvv697lvFlbPyoQODcEFKGevT8+52l/PiBm26/+3O+76tayL4iV92gNqVLRTXxyMTYSH3kG7HxowSBc8GlDNXYheHOSqn0k9u23LtucHCQcBUbX/GXmUzG8H1fbe7f+t3i1PgXqzE/HvnRpDpzFAYVOZm70Jcfz/979XPvimH+sgLwPE9ks1l58+33fLFcmPxObmxEVRO+2PjRhcCFYRTy47I4Nb71xlvv/g7gq9rK4rxcTh0MGGAbvVMGvXnu5MXzw5+UYUUzxuOl3NUBERH19F2v2jv6Nh9/bs8b9Sru0g3nNWg17g9q8U7um8X8xCeDSkkyJmLjrx4YEdHU5KhZLE3+HQAMDl5mw8t9dktmR3d+LPfGxZH3OonoctvGRJZqedjTd71IdvZsefm5fc/MVxp+ZFRnMhkBgMJC8Afl4lSXlKGqzvDFrC4IAEN+KoewVHwIAHx/40cSuEsFwLLZrLrd89xKJf/bhfw4CWHEizqrFM6FKJfyVC7l7+r/tXs/AwzqS+cG5ryp1/zhcGFLUCl/QoYhzSzlxqw+CABUUC4axcni/QBw6NChywugTrlc8srFPIExHY/+1Q3ngpdLeYSV4o7t2x+0a72FM7+f9W/m+766cetXk2FY3hoEZcY5v2z9GLNaYFzKkJQMf2lk8t3NAGh2GJheOhwYGGCDg4NkFyY/PRVU1ikVEudGU5d3DSFaqtZQSqNWYTWQWhiolA0dFO8EcLwWBjQwSwD1Dyth6ZelDAQACdCC1paXdJpEuDg2Xrsga71ZlIGI0JZOwjSNhouAMcbCoIxAhncB+NtsNjt9wGkD1z+UYdgvg6BpPZuMMSilkXBtfONrHlzXgdbL1vUcSYgIlmXiYX8/zrz9AWzbaqgIGONMygAyDDbd7nnuUd8vozbKZo9wAgCt1ceVkmhm7a+1huPY+JM/uh9OdwcQhmu3+NAasGxceOd9fP8fd8EwmpJmMa0VSKt1KcACUEIt2NYFwADQ7Z7njr02vE5rVf+sadRDQDcRwlCu2a5xKRXaezrx9//6Xxj+YAR9fV2Qckmd3ddEtb9YWaMjhY8BmKjnfHM9wARcpeT1WodgjDfdAoYQMAwBIlqzAjBNgcLEJHbvyyKZdJsU7hgjTVpr7XJF1wF47dSpUwy4ZB7AME1iYGFLpeJNRCoNJ51C9vCLePW1M0gkXGjd7GSXh3PezbNFbP0GIRigwhD/8m+7axnWClQ6RHPsu0YzreihtYaddHHylTeR/fmLSCUTUGrlq51YAE1Ca4KwLex67ElMTuablf1flVgATYCIYFsmxs5dxGN7s0hGZPQDsQCaglIaViqBA08dxekz78Nx7CZMAV8bsQCagOAMKpTY+ehB8IjdEyEWQIOZSf7ewM+OvIRUKjruH4gF0HCimvzViQXQQKKc/NWJBdBAlNKw0slIJn91YgE0EMEZZKWC/3z0QOSSvzqxABqEUhpOKomh50/i6exxpNOpyLl/IBZAwyAicNPAzv/+KSqVAEJEc4klFkADICI4joVz753F3gOHkUy6kRz9wKyWsEhAeua1TIuSmqo3YmwarNr04bal8PjBvXjnvbPo6e5oStPHYoiQABhgJgEzBUAuW0da0kLVz9V7TRtNXW2cYeejB2GZZuQy/9lEQwCMARRCDx+AziegpVpyRxARYHDC0EgHxkoWDNYcI2hNsF0bb7zxNl448TqSiei6fyASAqgNTR1UBTApoCUt2QFoDbgux7f/9DSeGppEMmlANbP7hgEJ1wFFsPSbTQQEUKceAgyALcNdxDUAkyORSMJJSaSaLQBgVbS3R0gAmJUELoOhanfP1VrPekV7NK4EcRnY4sQCaHFiAbQ4sQBanFgALU4sgBYnFkCLEwugxYkF0OLEAmhxYgG0OLEAWpxYAC1OLIAWJxZAixMLoMWJBdDixAJocWIBtDixAFqcWAAtTiyAFicWQIsTC6DFiQXQ4kTrm0ENQHAGQ1RfUbsDvdLU3K+uz8OaFgBjwHhBojgRIpCAitB39YiAtoSAabAVFcGaFQBjQCAJ99/di1/ZlIZjcUTlq4GkCZbJsfOZUZw5V4FtrpwI1rYAQsLvbu0BDFb7wmkEYgARYHGc/bCMH+wZgbHCWdiaFQAwEwJWOs7ORipCd7uJf9h7AcMXA/R1mJBq5U5wTQsAqCaBUcIUHBN5iT1Hckg6HCudlsRlYBNRmpBKcDx7cgr/+24JCZtDr7B7igXQRBgYQkn44YGLtWxk5b1TLIAmoTUh4XC8cqaIZ09OIuWKpt+yZj5iATQJTYBpcfg/G8NkQcGIyJ1DYwE0ASLANjkujAXY/dw4kk40Rj8QC6ApKE1IuAIHXpjE6Q/LcGwemdI0FkAT4IwhDDV+nB0Fj9hd42MBNJjZyd/hV/ORSf7qxAJoMLOTv4mCjEzyVycWQAO5NPlLRSj5qxMLoIFEOfmrEwuggXDOUAk0HjkUveSvTiyABqE0IeUKPP96Hs+cmEQ6ET33D8wvgOid5SqECBAC+HF2DJVQR2dVks19cMIcAcgwZARa80vEjYYIcCyO4fMB9j0frZk/xea2AMx+w7hTCTkX44zxNqLmt9AoTdOvqDVwLgSpCOmkiX3PT+Dd8wF62owVbfoAAFZ9BEtoajEOABs3biRgRgAEgD+3Z8/Up26864wQ5g1hWKGlPrZlYSdYbZJMJY1leWLIilGzM2PAI9lRWKLJD62aFyLGGTMMs5jo7TwNAIODg3MEANRHO2fjjDc3N2QMCCXhmZen0J4QkGr1CkATwbUFXn+vhBffKiAZkZk/xjgY41MhiTmPL5sWQCaTYdlsFqZhDVmWfV+lXCDGGv+ka6Jq21a+rPHVP/+/NZWBJiJS9xORNk1bcMM69dyeH06hmvtpYJYA+vr6qi7BNI4JwyQQeNUpNOcvYACSDo9Ck8yysdL9fnWINBmmBcs0jwJAJpPh2Wx2rgB839cAYKfTL5kTuXEuRGeze6l17Tk/McsJAwjcshMwLSsLzAx2YG4ZSAD40YN+zjSdI6ZpExFFRMMxi4eIC8EN0zzLkqkXgJnBDlwyD5DJZDgAMi3Hd9wUo6j4sJhFo7VWtpOEaTpPvvCkP+F5nsAsPztHANlsVgEAs9v2Wo57kQvBETvlVQwDiLjjJslx3R/Nt8Wl9R55nidOHPYv2HZydyLZxrRW0XzqccxVIdLatB1mO4nX09bnngXAfN+fY8+PFPy1GSJm2+5fJZJtFVadFIi9wKqDQWtF6XQXcxKpv8hmB6XneR+x97wZvud5wvd9temWLT/KjZ77ncJUTnIu4jWCVQQRacMwWc+6G94MNyRuOr1/f4jp56nOMO+Un+/7BIC5KeePk8n2HOdG7AVWFQykNbV19DLLTvzh6f37K57nzTupc7k5X+15Hh/K7jvnJtse6ujq40pJtaZmadYsDEqFMtXWKRLJtP/y8/sP1j36/FtfgUwmY2SzWbnps1seHR8796WpyTEphGnEziC6EGltmDbr6bv+beY6/aeOHhzHPK6/zhVXfWplIWMJ92vpjt63bTthaB17gqhSW8JHZ9d6mE7qK6eOHhwDBoArjNirLfvRwMAAO3l4b84xE1/u7FmfMwxLaK10LIJoQVV0d+913E6kf++VY/uOVSd9Bq84m3dNVqzHkJvv2NFfyo8fGD3/fqeUoeJciDgcrDx14/f0XSeSbd1ff/nYE/9cD99X+7/XPIzrO5wWwYXhzjCoSCGMOCdYMRhIKwUG3t17HVuo8at7WADTIrh1e38lLO6eyJ3fUMiPSyEMsdB9xSwdraQ0bdfo7Fov7UT6gZNDBxdkfGCBbeHZbFZ6nidOHN8/lGjrvqWr9+MHOrs3GESaaa3j5LAZMAYirZWSOtnWbfT23fCWm+741cUYH1isxTxPoFZXbu7f+t1yMf/tqYmLVrmU1wyMGBccoFgNywljIK211oosyxFtHb1IJNsfCXnqG68P/c/olWr9K+52CadUnx2kW++4Z1OpUv7LSmnq1/NTOZRLeQCQnHMOcB7nCIuFoVrZawXSwrRdlkp3wU2kX7Vs91snjj3xBDCTpC/2CEti9sFv+fy9W8ul4jdLxYktQbkoSsU8lAoJBMU4Y9XW5Hq752pt+2wUVP9BRJqIiEDgXAhuO0k4bgqOm3rFsd3vVX4h/R+nfD8ABjgwuKQ+quUywrQ3AIDb7vzSjcXS5G8FleJvSBlsrFRKCIMyVBhAaQWAQFrHcwnTULVxn3HGOYdhmDBMB7btwjDtYdN2f+q4iZ2f+Jjz9PRInxWGl8LyWqB6Uho1IXjeLvH28M7PhmHh86EM7lIy+LRSar1Sso1Ii2Y2nUYfBsMwc4yxvGHZr3FhHLGtxLNOb+9QrZMXwLTHnb7GSz9qQxjgmcwhfmlGumvXLvGDh3+ensy9u8GUer2SsgXuVXoVJADDACOdT/b94ltpVQoef/yfirM3qbVxYTkN3ywYPE9kMhkD8Br/JYM1Q/Wa1Qzf0DjZ7CBcO94A87xTzAfgNfkEokb9Gvg+AEx3666qUR6zivl/QebvKAyQTSoAAAAASUVORK5CYII=",
)
# ----------------------------------------------------------------------------
#  Language knowledge
# ----------------------------------------------------------------------------
PY_BI = {n for n in dir(builtins) if not n.startswith("_") and not n[0].isupper() and n not in keyword.kwlist}
PY_EXC = {n for n in dir(builtins) if n[0].isupper() and n not in ("True", "False", "None")}
PY_WORDS = sorted(set(keyword.kwlist) | PY_BI | PY_EXC | {"self", "cls", "__init__", "__name__", "__main__"})

CPP_KW = set("""alignas alignof and and_eq asm break case catch class compl concept const consteval constexpr
constinit const_cast continue co_await co_return co_yield decltype default delete do dynamic_cast else enum
explicit export extern false final for friend goto if inline mutable namespace new noexcept not not_eq nullptr
operator or or_eq override private protected public register reinterpret_cast requires return sizeof static
static_assert static_cast struct switch template this thread_local throw true try typedef typeid typename union
using virtual volatile while xor xor_eq NULL""".split())
CPP_TY = set("""bool char char8_t char16_t char32_t double float int long short signed unsigned void auto wchar_t
size_t ssize_t int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t string vector map set unordered_map
unordered_set multiset multimap pair queue stack deque priority_queue array bitset list tuple optional variant
string_view std istream ostream ifstream ofstream stringstream istringstream ostringstream mt19937 function
shared_ptr unique_ptr""".split())
STD_NAMES = sorted("""cout cin cerr endl getline string vector map set unordered_map unordered_set pair make_pair
queue stack deque priority_queue array bitset list tuple make_tuple sort reverse min max swap abs sqrt pow floor
ceil accumulate iota fill lower_bound upper_bound binary_search unique next_permutation prev_permutation
to_string stoi stoll stod move forward ios_base ifstream ofstream stringstream sort_heap make_heap count find
max_element min_element for_each transform copy remove erase mt19937 random_device uniform_int_distribution
chrono unique_ptr shared_ptr make_unique make_shared optional string_view function cbegin cend begin end
numeric_limits gcd lcm""".split())
CPP_MEMBERS = sorted("""push_back pop_back emplace_back emplace push pop top front back size empty clear begin end
rbegin rend insert erase find count at resize reserve capacity substr length append c_str first second
lower_bound upper_bound swap assign data sort""".split())
CPP_WORDS = sorted(CPP_KW | CPP_TY | set(STD_NAMES) | {"include", "define", "main", "return", "iostream",
                                                        "bits/stdc++.h", "ios_base"})

PY_SNIPS = {
    "main": 'def main():\n    $0\n\n\nif __name__ == "__main__":\n    main()',
    "for": "for i in range($0):\n    ",
    "def": "def $0():\n    ",
    "cls": "class $0:\n    def __init__(self):\n        ",
    "try": "try:\n    $0\nexcept Exception as e:\n    print(e)",
    "ifm": 'if __name__ == "__main__":\n    $0',
    "inp": "n = int(input())$0",
    "arr": "arr = list(map(int, input().split()))$0",
}
CPP_SNIPS = {
    "main": "#include <iostream>\nusing namespace std;\n\nint main() {\n    $0\n    return 0;\n}",
    "cp": ("#include <bits/stdc++.h>\nusing namespace std;\n\nint main() {\n    ios_base::sync_with_stdio(false);\n"
           "    cin.tie(nullptr);\n    $0\n    return 0;\n}"),
    "for": "for (int i = 0; i < $0; i++) {\n    \n}",
    "fori": "for (int i = 0; i < $0; i++) {\n    \n}",
    "vec": "vector<int> $0;",
    "inc": "#include <$0>",
}

GAME_SNAKE = """# Snake - arrows to move, eat the red squares. Needs pygame (Legend Code installs it for you).
import random
import pygame

CELL, W, H = 24, 26, 20
pygame.init()
screen = pygame.display.set_mode((CELL * W, CELL * H))
pygame.display.set_caption("Snake")
clock, font = pygame.time.Clock(), pygame.font.SysFont(None, 32)


def new_food(snake):
    while True:
        p = (random.randrange(W), random.randrange(H))
        if p not in snake:
            return p


snake, direction = [(W // 2, H // 2)], (1, 0)
food, score, alive = new_food(snake), 0, True
while True:
    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            pygame.quit()
            raise SystemExit
        if e.type == pygame.KEYDOWN:
            keys = {pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1), pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0)}
            d = keys.get(e.key)
            if d and (d[0] != -direction[0] or d[1] != -direction[1]):
                direction = d
            if e.key == pygame.K_SPACE and not alive:
                snake, direction, food, score, alive = [(W // 2, H // 2)], (1, 0), new_food([]), 0, True
    if alive:
        head = ((snake[0][0] + direction[0]) % W, (snake[0][1] + direction[1]) % H)
        if head in snake:
            alive = False
        else:
            snake.insert(0, head)
            if head == food:
                score += 1
                food = new_food(snake)
            else:
                snake.pop()
    screen.fill((18, 20, 26))
    pygame.draw.rect(screen, (235, 80, 80), (food[0] * CELL, food[1] * CELL, CELL, CELL), border_radius=6)
    for i, (x, y) in enumerate(snake):
        pygame.draw.rect(screen, (242, 184, 75) if i == 0 else (120, 200, 120), (x * CELL + 1, y * CELL + 1, CELL - 2, CELL - 2), border_radius=6)
    screen.blit(font.render("Score: %d" % score if alive else "Game over - SPACE to play again", True, (235, 235, 240)), (10, 8))
    pygame.display.flip()
    clock.tick(10 + score // 3)
"""

GAME_PLATFORMER = """# Platformer - arrows / A D to move, SPACE to jump. Needs pygame (installed for you).
import pygame

pygame.init()
W, H = 900, 520
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Platformer")
clock = pygame.time.Clock()
font = pygame.font.SysFont(None, 30)

platforms = [pygame.Rect(0, 480, 900, 40), pygame.Rect(150, 380, 160, 18), pygame.Rect(380, 300, 160, 18),
             pygame.Rect(620, 220, 160, 18), pygame.Rect(420, 140, 120, 18)]
coins = [pygame.Rect(210, 340, 16, 16), pygame.Rect(450, 260, 16, 16), pygame.Rect(690, 180, 16, 16), pygame.Rect(470, 100, 16, 16)]
player = pygame.Rect(60, 400, 34, 46)
vx = vy = 0.0
on_ground, score = False, 0

while True:
    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            pygame.quit()
            raise SystemExit
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_SPACE, pygame.K_UP, pygame.K_w) and on_ground:
            vy = -13
    k = pygame.key.get_pressed()
    vx = (k[pygame.K_RIGHT] or k[pygame.K_d]) * 5 - (k[pygame.K_LEFT] or k[pygame.K_a]) * 5
    vy = min(vy + 0.6, 14)
    player.x += int(vx)
    for p in platforms:
        if player.colliderect(p):
            player.right = p.left if vx > 0 else player.right
            player.left = p.right if vx < 0 else player.left
    player.y += int(vy)
    on_ground = False
    for p in platforms:
        if player.colliderect(p):
            if vy > 0:
                player.bottom, vy, on_ground = p.top, 0, True
            elif vy < 0:
                player.top, vy = p.bottom, 0
    player.clamp_ip(screen.get_rect())
    for c in coins[:]:
        if player.colliderect(c):
            coins.remove(c)
            score += 1
    screen.fill((24, 28, 40))
    for p in platforms:
        pygame.draw.rect(screen, (70, 80, 110), p, border_radius=6)
    for c in coins:
        pygame.draw.ellipse(screen, (242, 184, 75), c)
    pygame.draw.rect(screen, (120, 200, 255), player, border_radius=8)
    msg = "Coins: %d" % score if coins else "You collected everything!"
    screen.blit(font.render(msg, True, (235, 235, 240)), (12, 10))
    pygame.display.flip()
    clock.tick(60)
"""

GAME_SHOOTER = """# Space shooter - arrows to move, SPACE to shoot. Needs pygame (installed for you).
import random
import pygame

pygame.init()
W, H = 600, 700
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Space Shooter")
clock, font = pygame.time.Clock(), pygame.font.SysFont(None, 30)
ship = pygame.Rect(W // 2 - 20, H - 70, 40, 40)
bullets, enemies, stars = [], [], [[random.randrange(W), random.randrange(H)] for _ in range(80)]
score, lives, spawn = 0, 3, 0

while True:
    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            pygame.quit()
            raise SystemExit
        if e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE:
            if lives > 0:
                bullets.append(pygame.Rect(ship.centerx - 3, ship.top - 12, 6, 14))
            else:
                score, lives, enemies = 0, 3, []
    k = pygame.key.get_pressed()
    ship.x += (k[pygame.K_RIGHT] - k[pygame.K_LEFT]) * 7
    ship.clamp_ip(screen.get_rect())
    if lives > 0:
        spawn += 1
        if spawn > max(12, 40 - score):
            spawn = 0
            enemies.append(pygame.Rect(random.randrange(W - 36), -36, 36, 30))
        for b in bullets[:]:
            b.y -= 12
            if b.bottom < 0:
                bullets.remove(b)
        for en in enemies[:]:
            en.y += 3 + score // 10
            if en.colliderect(ship) or en.top > H:
                enemies.remove(en)
                lives -= 1
                continue
            for b in bullets[:]:
                if en.colliderect(b):
                    enemies.remove(en)
                    bullets.remove(b)
                    score += 1
                    break
    screen.fill((8, 10, 20))
    for st in stars:
        st[1] = (st[1] + 2) % H
        screen.fill((150, 150, 180), (st[0], st[1], 2, 2))
    pygame.draw.polygon(screen, (242, 184, 75), [(ship.centerx, ship.top), (ship.left, ship.bottom), (ship.right, ship.bottom)])
    for b in bullets:
        pygame.draw.rect(screen, (120, 220, 255), b, border_radius=3)
    for en in enemies:
        pygame.draw.rect(screen, (235, 80, 100), en, border_radius=8)
    text = "Score %d   Lives %d" % (score, lives) if lives > 0 else "Game over (%d) - SPACE to restart" % score
    screen.blit(font.render(text, True, (235, 235, 240)), (12, 10))
    pygame.display.flip()
    clock.tick(60)
"""

TEMPLATES = {
    "Game — Snake (pygame)": ("python", GAME_SNAKE),
    "Game — Platformer (pygame)": ("python", GAME_PLATFORMER),
    "Game — Space shooter (pygame)": ("python", GAME_SHOOTER),
    "Python — Hello": ("python", '# Python — press F5 to run\nname = input("Your name? ")\nprint(f"Hello, {name}! 👋")\n'),
    "Python — Class demo": ("python", (
        "class Student:\n    def __init__(self, name, grade):\n        self.name = name\n        self.grade = grade\n\n"
        "    def __str__(self):\n        return f\"{self.name}: {self.grade}\"\n\n\n"
        "students = [Student(\"Ali\", 95), Student(\"Sara\", 88)]\n"
        "for s in sorted(students, key=lambda s: -s.grade):\n    print(s)\n")),
    "C++ — Hello": ("cpp", '#include <iostream>\nusing namespace std;\n\nint main() {\n    string name;\n'
                            '    cout << "Your name? ";\n    cin >> name;\n    cout << "Hello, " << name << "!" << endl;\n'
                            '    return 0;\n}\n'),
    "C++ — Competitive template": ("cpp", (
        "#include <bits/stdc++.h>\nusing namespace std;\n\nusing ll = long long;\n\n"
        "void solve() {\n    int n;\n    cin >> n;\n    vector<int> a(n);\n    for (auto &x : a) cin >> x;\n"
        "    sort(a.begin(), a.end());\n    for (int x : a) cout << x << ' ';\n    cout << '\\n';\n}\n\n"
        "int main() {\n    ios_base::sync_with_stdio(false);\n    cin.tie(nullptr);\n    int t = 1;\n"
        "    // cin >> t;\n    while (t--) solve();\n    return 0;\n}\n")),
    "C — Hello": ("c", '#include <stdio.h>\n\nint main(void) {\n    char name[64];\n    printf("Your name? ");\n'
                       '    scanf("%63s", name);\n    printf("Hello, %s!\\n", name);\n    return 0;\n}\n'),
}



LANG_LABEL = {"python": "Python", "cpp": "C++", "c": "C", "text": "Text"}
LANG_EXT = {"python": ".py", "cpp": ".cpp", "c": ".c", "text": ".txt"}


def detect_lang(path):
    if not path:
        return "python"
    e = os.path.splitext(path)[1].lower()
    if e in (".py", ".pyw"):
        return "python"
    if e in (".cpp", ".cc", ".cxx", ".c++", ".hpp", ".hh", ".hxx", ".h"):
        return "cpp"
    if e == ".c":
        return "c"
    return "text"


# ----------------------------------------------------------------------------
#  Pure logic (kept separate so it is easy to test)
# ----------------------------------------------------------------------------
PY_RE = re.compile(
    r'(?P<comment>\#[^\n]*)'
    r'|(?P<string>(?:[rRbBuUfF]{1,2})?(?:"""[\s\S]*?(?:"""|\Z)|' + "'''" + r'[\s\S]*?(?:' + "'''" + r'|\Z)'
    r'|"(?:\\.|[^"\\\n])*"?|\'(?:\\.|[^\'\\\n])*\'?))'
    r'|(?P<decor>^[ \t]*@[\w.]+)'
    r'|(?P<defn>\b(?:def|class)\b[ \t]+)(?P<fname>[A-Za-z_]\w*)'
    r'|(?P<number>\b0[xX][0-9a-fA-F_]+\b|\b0[bB][01_]+\b|\b0[oO][0-7_]+\b'
    r'|(?:\b\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:[eE][+-]?\d+)?[jJ]?\b)'
    r'|(?P<word>[A-Za-z_]\w*)', re.M)

CPP_RE = re.compile(
    r'(?P<comment>//[^\n]*|/\*[\s\S]*?(?:\*/|\Z))'
    r'|(?P<string>(?:u8|[uUL])?"(?:\\.|[^"\\\n])*"?|\'(?:\\.|[^\'\\\n])*\'?)'
    r'|(?P<inc>^[ \t]*\#[ \t]*include[ \t]*)(?P<hdr><[^>\n]*>)'
    r'|(?P<pp>^[ \t]*\#[ \t]*\w+)'
    r'|(?P<defn>\b(?:class|struct|enum|union|namespace)\b[ \t]+)(?P<fname>[A-Za-z_]\w*)'
    r'|(?P<number>\b(?:0[xX][0-9a-fA-F\']+|0[bB][01\']+|\d[\d\']*\.?[\d\']*(?:[eE][+-]?\d+)?)[uUlLfF]*\b)'
    r'|(?P<word>[A-Za-z_]\w*)', re.M)


def compute_ranges(s, lang):
    """Return {tag: [(start, end), ...]} character ranges for syntax colouring."""
    out = {k: [] for k in TAGS}
    if lang == "python":
        for m in PY_RE.finditer(s):
            g = m.lastgroup
            if g == "comment":
                out["cm"].append((m.start(), m.end()))
            elif g == "string":
                out["st"].append((m.start(), m.end()))
            elif g == "decor":
                out["dc"].append((m.start(), m.end()))
            elif g == "fname":
                d = m.group("defn")
                out["kw"].append((m.start("defn"), m.start("defn") + len(d.rstrip())))
                out["fn" if d.startswith("def") else "ty"].append((m.start("fname"), m.end("fname")))
            elif g == "number":
                out["nu"].append((m.start(), m.end()))
            elif g == "word":
                w = m.group()
                nxt = s[m.end():m.end() + 1]
                if w in keyword.kwlist:
                    out["kw"].append((m.start(), m.end()))
                elif w in ("self", "cls"):
                    out["sf"].append((m.start(), m.end()))
                elif w in PY_BI:
                    out["bi"].append((m.start(), m.end()))
                elif w in PY_EXC or (nxt == "(" and w[0].isupper()):
                    out["ty"].append((m.start(), m.end()))
                elif nxt == "(":
                    out["fn"].append((m.start(), m.end()))
    elif lang in ("cpp", "c"):
        for m in CPP_RE.finditer(s):
            g = m.lastgroup
            if g == "comment":
                out["cm"].append((m.start(), m.end()))
            elif g == "string":
                out["st"].append((m.start(), m.end()))
            elif g == "hdr":
                out["pp"].append((m.start("inc"), m.start("inc") + len(m.group("inc").rstrip())))
                out["st"].append((m.start("hdr"), m.end("hdr")))
            elif g == "pp":
                out["pp"].append((m.start(), m.end()))
            elif g == "fname":
                d = m.group("defn")
                out["kw"].append((m.start("defn"), m.start("defn") + len(d.rstrip())))
                out["ty"].append((m.start("fname"), m.end("fname")))
            elif g == "number":
                out["nu"].append((m.start(), m.end()))
            elif g == "word":
                w = m.group()
                if w in CPP_KW:
                    out["kw"].append((m.start(), m.end()))
                elif w in CPP_TY:
                    out["ty"].append((m.start(), m.end()))
                elif s[m.end():m.end() + 1] == "(":
                    out["fn"].append((m.start(), m.end()))
    return out


def line_starts(s):
    starts = [0]
    for m in re.finditer("\n", s):
        starts.append(m.end())
    return starts


def off2idx(starts, off):
    ln = bisect.bisect_right(starts, off) - 1
    return "%d.%d" % (ln + 1, off - starts[ln])


def strip_py_comment(code):
    q = None
    i = 0
    while i < len(code):
        c = code[i]
        if q:
            if c == "\\":
                i += 1
            elif c == q:
                q = None
        elif c in "\"'":
            q = c
        elif c == "#":
            return code[:i].rstrip()
        i += 1
    return code.rstrip()


def newline_indent(before, after, lang, tab=TAB):
    """Text to insert when Enter is pressed, and how many chars to move the cursor back."""
    base = re.match(r"[ \t]*", before).group()
    code = before.rstrip()
    extra = ""
    last = ""
    if lang == "python":
        code = strip_py_comment(code)
        last = code[-1:]
        if last == ":" or (last and last in "([{"):
            extra = tab
        elif re.match(r"\s*(return|break|continue|pass|raise)\b", code) and base.endswith(tab):
            base = base[:-len(tab)]
    elif lang in ("cpp", "c"):
        last = code[-1:]
        if last and last in "{([":
            extra = tab
    closer = after.lstrip()[:1]
    if extra and last and closer and {"(": ")", "[": "]", "{": "}"}.get(last) == closer:
        return "\n" + base + extra + "\n" + base, len("\n" + base)
    return "\n" + base + extra, 0


def toggle_comment(lines, token):
    tok = token.rstrip()
    nonempty = [l for l in lines if l.strip()]
    if not nonempty:
        return list(lines)
    if all(l.lstrip().startswith(tok) for l in nonempty):
        out = []
        for l in lines:
            if l.strip():
                i = len(l) - len(l.lstrip())
                rest = l[i + len(tok):]
                if rest.startswith(" "):
                    rest = rest[1:]
                out.append(l[:i] + rest)
            else:
                out.append(l)
        return out
    ind = min(len(l) - len(l.lstrip()) for l in nonempty)
    return [(l[:ind] + token + l[ind:]) if l.strip() else l for l in lines]


def indent_lines(lines, tab=TAB):
    return [(tab + l) if l.strip() else l for l in lines]


def dedent_lines(lines, tab=TAB):
    out = []
    for l in lines:
        if l.startswith("\t"):
            out.append(l[1:])
        else:
            n = len(l) - len(l.lstrip(" "))
            out.append(l[min(n, len(tab)):])
    return out


PAIRS = {"(": ")", "[": "]", "{": "}"}
REV = {v: k for k, v in PAIRS.items()}


def match_bracket(s, i):
    """Return (a, b) offsets of a bracket pair touching position i, or None."""
    for pos in (i, i - 1):
        if 0 <= pos < len(s):
            c = s[pos]
            if c in PAIRS:
                depth = 0
                for j in range(pos, len(s)):
                    if s[j] == c:
                        depth += 1
                    elif s[j] == PAIRS[c]:
                        depth -= 1
                        if depth == 0:
                            return pos, j
                return None
            if c in REV:
                depth = 0
                for j in range(pos, -1, -1):
                    if s[j] == c:
                        depth += 1
                    elif s[j] == REV[c]:
                        depth -= 1
                        if depth == 0:
                            return j, pos
                return None
    return None


def can_pair_quote(before, after, ch):
    if after[:1].isalnum() or after[:1] == "_":
        return False
    if before[-1:] == ch:
        return False
    if before[-1:].isalnum() or before[-1:] == "_":
        return bool(re.search(r"(?<![A-Za-z0-9_])[rRbBuUfF]{1,2}$", before)) and ch in "\"'"
    return True


SAFE_BLOCK = {"antigravity", "this", "idlelib", "turtledemo", "tkinter", "lib2to3", "__main__", "__phello__"}
FALLBACK_STD = {"os", "sys", "math", "random", "re", "json", "time", "datetime", "collections", "itertools",
                "functools", "string", "heapq", "bisect", "statistics", "pathlib", "subprocess", "threading",
                "typing", "decimal", "fractions", "copy", "operator", "csv", "io", "textwrap", "shutil"}
_resolve_cache = {}


def _is_std(root):
    if root in SAFE_BLOCK:
        return False
    std = getattr(sys, "stdlib_module_names", None)
    return (root in std) if std is not None else (root in FALLBACK_STD)


def resolve_dotted(path):
    """Resolve 'os.path' / 'collections.deque' safely (stdlib only)."""
    if path in _resolve_cache:
        return _resolve_cache[path]
    parts = path.split(".")
    obj = None
    if _is_std(parts[0]):
        try:
            obj = importlib.import_module(parts[0])
            for i, p in enumerate(parts[1:], 1):
                nxt = getattr(obj, p, None)
                if nxt is None:
                    nxt = importlib.import_module(".".join(parts[:i + 1]))
                obj = nxt
        except Exception:
            obj = None
    _resolve_cache[path] = obj
    return obj


def py_imports(doc):
    mp = {}
    for m in re.finditer(r"^[ \t]*import[ \t]+(.+)$", doc, re.M):
        for part in m.group(1).split(","):
            part = part.split("#")[0].strip()
            if not part:
                continue
            if " as " in part:
                mod, al = [x.strip() for x in part.split(" as ", 1)]
                mp[al] = mod
            else:
                mp[part.split(".")[0]] = part.split(".")[0]
    for m in re.finditer(r"^[ \t]*from[ \t]+([\w.]+)[ \t]+import[ \t]+(.+)$", doc, re.M):
        for part in m.group(2).replace("(", "").replace(")", "").split(","):
            part = part.split("#")[0].strip()
            if not part or part == "*":
                continue
            name, al = (part.split(" as ", 1) + [None])[:2] if " as " in part else (part, None)
            mp[(al or name).strip()] = m.group(1) + "." + name.strip()
    return mp


def infer_type(name, doc):
    last = None
    for m in re.finditer(r"^[ \t]*%s[ \t]*=[ \t]*(.*)$" % re.escape(name), doc, re.M):
        last = m.group(1).strip()
    if last is None:
        return None
    if last.startswith(("'", '"', "f'", 'f"', "str(", "input(")):
        return str
    if last.startswith(("[", "list(", "sorted(")):
        return list
    if last.startswith(("{",)) and ":" in last:
        return dict
    if last.startswith(("{", "set(")):
        return set
    if last.startswith("dict("):
        return dict
    if last.startswith("int("):
        return int
    if last.startswith("float("):
        return float
    return None


def py_members(chain, doc):
    root = chain.split(".")[0]
    if chain == "self":
        names = set(re.findall(r"self\.(\w+)", doc)) | set(re.findall(r"^[ \t]+def[ \t]+(\w+)", doc, re.M))
        return sorted(n for n in names if not n.startswith("__"))
    obj = None
    imps = py_imports(doc)
    if root in imps:
        full = imps[root] + chain[len(root):]
        obj = resolve_dotted(full)
    elif root in ("str", "list", "dict", "set", "tuple", "int", "float"):
        obj = getattr(builtins, root)
    else:
        t = infer_type(root, doc)
        if t is not None and "." not in chain:
            obj = t
    if obj is None:
        return []
    try:
        return sorted(n for n in dir(obj) if not n.startswith("_"))
    except Exception:
        return []


KIND_LABEL = {"v": "variable", "f": "function", "c": "class", "m": "module", "s": "snippet", "k": "keyword",
              "b": "builtin", "t": "type", "p": "member", "w": "word"}
KIND_RANK = {"v": 1, "f": 1, "c": 1, "m": 1, "p": 1, "s": 2, "k": 3, "t": 3, "b": 4, "w": 6}
PY_NOT_NAMES = set(keyword.kwlist) | {"self", "cls"}
CPP_CTRL = {"return", "else", "delete", "new", "throw", "case", "goto", "using", "typedef", "namespace", "if",
            "while", "for", "switch", "sizeof", "do", "co_return", "co_await", "co_yield"}
_ID = r"[A-Za-z_]\w*"


def _indent(line):
    return len(line) - len(line.lstrip())


def py_symbols(doc, cur_line):
    """Names defined in a Python file: {name: (kind, line, is_local)}."""
    syms = {}
    lines = doc.split("\n")

    # which functions enclose the cursor?
    enclosing = []
    if 1 <= cur_line <= len(lines):
        cur = lines[cur_line - 1]
        ind = _indent(cur) if cur.strip() else 10 ** 6
        for j in range(cur_line - 2, -1, -1):
            ln = lines[j]
            if not ln.strip():
                continue
            if _indent(ln) < ind:
                if re.match(r"\s*(?:async\s+)?def\s+" + _ID, ln):
                    enclosing.append(j + 1)
                ind = _indent(ln)
                if ind == 0:
                    break
    inner = enclosing[0] if enclosing else None

    def add(name, kind, ln, local=False):
        if not name or name in PY_NOT_NAMES or (name.startswith("__") and name.endswith("__")):
            return
        old = syms.get(name)
        if old is None or (local and not old[2]) or (old[0] == "v" and kind in "fcm" and not old[2]):
            syms[name] = (kind, ln, local)

    assign = re.compile(r"\s*((?:\*?" + _ID + r"\s*,\s*)*\*?" + _ID + r")\s*(?::[^=]+)?"
                        r"(?:=|[-+*/%&|^@]=|//=|\*\*=|>>=|<<=)(?!=)")
    for i, raw in enumerate(lines, 1):
        code = strip_py_comment(raw)
        if not code.strip():
            continue
        loc = inner is not None and inner <= i <= cur_line
        m = re.match(r"\s*(?:async\s+)?def\s+(" + _ID + r")\s*\((.*)", code)
        if m:
            add(m.group(1), "f", i)
            if i in enclosing:
                params = m.group(2)
                if ")" in params:
                    params = params[:params.rfind(")")]
                for p in params.split(","):
                    pm = re.match(r"\s*\*{0,2}(" + _ID + ")", p)
                    if pm:
                        add(pm.group(1), "v", i, True)
            continue
        m = re.match(r"\s*class\s+(" + _ID + ")", code)
        if m:
            add(m.group(1), "c", i)
            continue
        m = re.match(r"\s*import\s+(.+)", code)
        if m:
            for part in m.group(1).split(","):
                part = part.strip()
                name = part.split(" as ")[-1].strip() if " as " in part else part.split(".")[0]
                add(name, "m", i)
            continue
        m = re.match(r"\s*from\s+[\w.]+\s+import\s+(.+)", code)
        if m:
            for part in m.group(1).replace("(", "").replace(")", "").split(","):
                part = part.strip()
                if part and part != "*":
                    add(part.split(" as ")[-1].strip(), "m", i)
            continue
        m = assign.match(code)
        if m:
            for n in re.findall(_ID, m.group(1)):
                add(n, "v", i, loc)
        for fm in re.finditer(r"\bfor\s+(.+?)\s+in\b", code):
            for n in re.findall(_ID, fm.group(1)):
                add(n, "v", i, loc)
        for am in re.finditer(r"\bas\s+(" + _ID + ")", code):
            add(am.group(1), "v", i, loc)
        for wm in re.finditer(r"\b(" + _ID + r")\s*:=", code):
            add(wm.group(1), "v", i, loc)
    return syms


def cpp_symbols(doc, cur_line):
    """Names defined in a C/C++ file: {name: (kind, line, is_local)}."""
    syms = {}
    types = set(CPP_TY)
    starts = line_starts(doc)
    lineno = lambda off: bisect.bisect_right(starts, off)

    def add(name, kind, ln, local=False):
        if not name or name in CPP_KW or name in CPP_TY:
            return
        old = syms.get(name)
        if old is not None and old[0] in "fc" and kind == "v":
            return
        if old is None or (local and not old[2]):
            syms[name] = (kind, ln, local)

    for m in re.finditer(r"\b(?:class|struct|union|enum(?:\s+class|\s+struct)?)\s+(" + _ID + ")", doc):
        add(m.group(1), "c", lineno(m.start()))
        types.add(m.group(1))
    for m in re.finditer(r"\busing\s+(" + _ID + r")\s*=", doc):
        add(m.group(1), "c", lineno(m.start()))
        types.add(m.group(1))
    for m in re.finditer(r"\btypedef\b[^;]*?\b(" + _ID + r")\s*;", doc):
        add(m.group(1), "c", lineno(m.start()))
        types.add(m.group(1))
    for m in re.finditer(r"^[ \t]*#[ \t]*define[ \t]+(" + _ID + ")", doc, re.M):
        add(m.group(1), "v", lineno(m.start()))

    fn_re = re.compile(r"^[ \t]*(?:template\s*<[^>]*>\s*)?((?:[A-Za-z_][\w:]*(?:<[^;(){}]*?>)?[\s\*&]+)+)(" + _ID +
                       r")\s*\(([^()]*)\)\s*(?:const\s*)?(?:noexcept\s*)?(?:override\s*)?(?:\{|$)", re.M)
    fns = []
    for m in fn_re.finditer(doc):
        first = re.match(_ID, m.group(1)).group()
        if first in CPP_CTRL:
            continue
        fns.append((lineno(m.start()), m.group(2), m.group(3)))
    enclosing = None
    for ln, name, params in fns:
        add(name, "f", ln)
        if ln <= cur_line:
            enclosing = (ln, params)
    inner_line = enclosing[0] if enclosing else None
    if enclosing:
        for p in enclosing[1].split(","):
            pm = re.search(r"(" + _ID + r")\s*(?:\[[^\]]*\])?\s*(?:=.*)?$", p.strip())
            if pm:
                add(pm.group(1), "v", enclosing[0], True)

    tyalt = r"(?:(?:const|static|constexpr|unsigned|signed|register|volatile|extern|inline|mutable)\s+)*"
    var_re = re.compile(r"(?:^|[;{(])\s*" + tyalt + r"((?:" + _ID + r"::)*(" + _ID + r")(?:\s*<[^;{}]*?>)?"
                        r"(?:\s+(?:long|int|double|char|short))*)(?:\s+[\*&]*\s*|\s*[\*&]+\s*)(" + _ID + r")"
                        r"\s*(?=[=;,\[{:)]|$)")
    for i, raw in enumerate(doc.split("\n"), 1):
        code = re.sub(r"//.*$", "", raw)
        if not code.strip():
            continue
        loc = inner_line is not None and inner_line <= i <= cur_line
        for m in var_re.finditer(code):
            base = m.group(2)
            if not (base in types or base.endswith("_t") or "<" in m.group(1)):
                continue
            add(m.group(3), "v", i, loc)
            rest = code[m.end():]
            if "(" not in rest:
                for rm in re.finditer(r",\s*[\*&]*(" + _ID + r")\s*(?=[=;,\[])", rest):
                    add(rm.group(1), "v", i, loc)
    return syms


def _fuzzy(prefix, name):
    """Subsequence match anchored on the first letter (gn -> get_name)."""
    if not prefix or prefix[0].lower() != name[:1].lower():
        return False
    it = iter(name.lower())
    return all(c in it for c in prefix.lower())


def completions(lang, line_before, doc, force=False, cur_line=1):
    """Return ([(name, kind), ...], prefix) ranked like an IDE: locals first, then project symbols."""
    m = re.search(r"([A-Za-z_]\w*)$", line_before)
    prefix = m.group(1) if m else ""
    head = line_before[:len(line_before) - len(prefix)]
    if lang not in ("python", "cpp", "c"):
        return [], prefix
    py = lang == "python"
    member = False
    pool = {}      # (name, kind) -> (dist, local)
    names = set()
    names_ns = set()

    def put(name, kind, dist=0, local=False):
        if name == prefix or (kind != "s" and name in names_ns):
            return
        pool[(name, kind)] = (dist, local)
        names.add(name)
        if kind != "s":
            names_ns.add(name)

    if py:
        mm = re.search(r"([A-Za-z_][\w.]*)\.$", head)
        if mm:
            member = True
            for n in py_members(mm.group(1), doc):
                put(n, "p")
    else:
        if head.endswith("std::"):
            member = True
            for n in STD_NAMES:
                put(n, "f")
        elif head.endswith(".") or head.endswith("->"):
            member = True
            for n in CPP_MEMBERS:
                put(n, "p")
    if not member:
        if not prefix and not force:
            return [], prefix
        syms = (py_symbols if py else cpp_symbols)(doc, cur_line)
        for n, (k, ln, loc) in syms.items():
            put(n, k, abs(cur_line - ln) if ln <= cur_line else 5000 + ln, loc)
        if py:
            for n in keyword.kwlist:
                put(n, "k")
            for n in PY_BI:
                put(n, "b")
            for n in PY_EXC:
                put(n, "t")
            snips = PY_SNIPS
        else:
            for n in CPP_KW:
                put(n, "k")
            for n in CPP_TY:
                put(n, "t")
            for n in STD_NAMES:
                put(n, "b")
            snips = CPP_SNIPS
        for n in snips:
            put(n, "s")
    elif not py or True:
        pass
    for w in set(re.findall(r"[A-Za-z_]\w{2,}", doc)):
        if w not in names and w != prefix and (not member or not py):
            put(w, "w")
    pl = prefix.lower()

    def key(item):
        (name, kind), (dist, local) = item
        rank = 0 if (local and kind == "v") else KIND_RANK[kind]
        return (rank, dist, name.lower())

    exact = sorted((i for i in pool.items() if i[0][0].startswith(prefix)), key=key)
    loose = sorted((i for i in pool.items() if not i[0][0].startswith(prefix) and i[0][0].lower().startswith(pl)), key=key)
    fuzzy = []
    if len(prefix) >= 2 and not member:
        fuzzy = sorted((i for i in pool.items() if not i[0][0].lower().startswith(pl) and i[0][1] in "vfcm"
                        and _fuzzy(prefix, i[0][0])), key=key)[:12]
    out = [i[0] for i in exact + loose + fuzzy]
    return out[:80], prefix


GCC_RE = re.compile(r"^(.+?):(\d+):(?:(\d+):)?\s*(fatal error|error|warning|note)", re.I)
PYTB_RE = re.compile(r'^\s*File "(.+?)", line (\d+)')


def parse_error_line(line):
    """Return (path, line, col, kind) for compiler / traceback lines, or None."""
    m = PYTB_RE.match(line)
    if m:
        return m.group(1), int(m.group(2)), 1, "error"
    m = GCC_RE.match(line)
    if m:
        return m.group(1), int(m.group(2)), int(m.group(3) or 1), m.group(4).lower()
    return None


# ----------------------------------------------------------------------------
#  Tool discovery
# ----------------------------------------------------------------------------
FROZEN = bool(getattr(sys, "frozen", False)) or os.path.basename(sys.executable or "").lower().startswith("legend")
# ^ True inside the packaged app: "Legend Code.exe" hosts Python itself, so sys.executable is the app, not python.exe


def bundled_python():
    """runtime/python.exe shipped next to Legend Code.exe (used when this PC has no Python of its own)."""
    p = os.path.join(os.path.dirname(os.path.abspath(sys.executable or "")), "runtime", "python.exe")
    return p if os.path.exists(p) else None
_TOOLS = {}


def find_python(cfg):
    """The Python that runs the USER's programs. Inside the packaged .exe, sys.executable is Legend Code itself,
    so a real Python must be found on this PC."""
    if cfg.get("python"):
        return cfg["python"]
    if not FROZEN:
        exe = sys.executable or "python"
        if os.path.basename(exe).lower() == "pythonw.exe":
            cand = os.path.join(os.path.dirname(exe), "python.exe")
            if os.path.exists(cand):
                return cand
        return exe
    c = _TOOLS.get("py")
    if c:
        return c
    found = None
    for name in ("python", "python3", "py"):
        p = shutil.which(name)
        if p and "WindowsApps" not in p:                  # the Microsoft Store stub only opens the Store
            found = p
            break
    if not found and IS_WIN:
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python")
        try:
            vers = sorted((d for d in os.listdir(base) if d.lower().startswith("python3")), reverse=True)
        except OSError:
            vers = []
        for d in vers:
            cand = os.path.join(base, d, "python.exe")
            if os.path.exists(cand):
                found = cand
                break
    found = found or bundled_python() or "python"
    _TOOLS["py"] = found
    return found


_CLT = {}


def ico_bytes():
    """A Windows .ico built from the embedded PNG icons (PNG-compressed entries are supported since Windows Vista)."""
    imgs = []
    for b in LOGO_ICON_B64:
        d = base64.b64decode(b)
        imgs.append((struct.unpack(">I", d[16:20])[0], struct.unpack(">I", d[20:24])[0], d))
    head = struct.pack("<HHH", 0, 1, len(imgs))
    off = 6 + 16 * len(imgs)
    ent, blob = b"", b""
    for w, h, d in imgs:
        ent += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(d), off + len(blob))
        blob += d
    return head + ent + blob


def app_data_dir():
    return os.path.join(os.environ.get("LOCALAPPDATA") or HOME, "LegendCode")


def gui_python():
    """pythonw.exe (no black console window) next to the interpreter that runs the IDE (or the .exe itself when packaged)."""
    if getattr(sys, "frozen", False):
        return sys.executable
    exe = sys.executable
    if IS_WIN and os.path.basename(exe).lower() == "python.exe":
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(w):
            return w
    return exe


def mac_dev_tools_ok():
    """Without Xcode's command line tools /usr/bin/g++ is only a stub that pops up an installer - don't trust it."""
    if "ok" not in _CLT:
        try:
            _CLT["ok"] = subprocess.run(["xcode-select", "-p"], capture_output=True, timeout=5).returncode == 0
        except Exception:
            _CLT["ok"] = False
    return _CLT["ok"]


MAC_BIN_DIRS = ["/opt/homebrew/bin", "/usr/local/bin"]      # Finder-launched apps don't inherit the shell PATH


def find_tool(names, extra=()):
    for n in names:
        p = shutil.which(n)
        if p and IS_MAC and p.startswith("/usr/bin/") and not mac_dev_tools_ok():
            p = None
        if p:
            return p
    if IS_MAC:
        for d in MAC_BIN_DIRS:
            for n in names:
                if os.path.exists(os.path.join(d, n)):
                    return os.path.join(d, n)
    for p in extra:
        if os.path.exists(p):
            return p
    return None


LC_TOOLS = os.path.join(os.environ.get("LOCALAPPDATA") or HOME, "LegendCode")
WIN_GXX = [os.path.join(LC_TOOLS, "mingw64", "bin", "g++.exe"), r"C:\msys64\ucrt64\bin\g++.exe", r"C:\msys64\mingw64\bin\g++.exe", r"C:\mingw64\bin\g++.exe",
           r"C:\MinGW\bin\g++.exe", r"C:\ProgramData\mingw64\mingw64\bin\g++.exe",
           r"C:\Program Files\mingw64\bin\g++.exe"]


def find_cxx(cfg):
    if cfg.get("cxx"):
        return cfg["cxx"]
    return find_tool(["g++", "clang++", "c++"], WIN_GXX if IS_WIN else ())


def find_cc(cfg):
    if cfg.get("cxx"):
        guess = re.sub(r"(g|clang)\+\+", lambda m: "gcc" if m.group(1) == "g" else "clang", cfg["cxx"])
        if os.path.exists(guess) or shutil.which(guess):
            return guess
    gx = find_cxx(cfg)
    if gx:
        guess = re.sub(r"g\+\+", "gcc", gx)
        if guess != gx and (os.path.exists(guess) or shutil.which(guess)):
            return guess
    return find_tool(["gcc", "clang", "cc"])




# ----------------------------------------------------------------------------
#  Process runner (compile + run, streaming output, live stdin)
# ----------------------------------------------------------------------------
class Runner:
    """Runs build / run steps on a worker thread; everything the UI needs arrives through self.q."""

    def __init__(self):
        self.q = queue.Queue()
        self.proc = None
        self.gen = 0
        self.running = False

    def _flags(self):
        return subprocess.CREATE_NO_WINDOW if IS_WIN else 0

    @staticmethod
    def kill_tree(p):
        """Kill a process and its children (a program that started helpers must not be left running)."""
        if p is None or p.poll() is not None:
            return
        if IS_WIN:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=4,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            except Exception:
                pass
        try:
            p.kill()
        except Exception:
            pass

    def start(self, steps):
        """steps: list of (kind, argv, cwd) where kind is 'compile' or 'run'."""
        self.stop()
        self.gen += 1
        self.running = True
        threading.Thread(target=self._work, args=(self.gen, steps), daemon=True).start()

    def stop(self, wait=False):
        p = self.proc
        if self.running:
            self.gen += 1
        self.running = False
        if p is not None and p.poll() is None:
            if wait:
                self.kill_tree(p)
            else:
                threading.Thread(target=self.kill_tree, args=(p,), daemon=True).start()

    def send(self, text):
        p = self.proc
        if not (p and p.poll() is None and p.stdin):
            return False
        try:
            p.stdin.write(text.encode("utf-8"))
            p.stdin.flush()
            return True
        except Exception:
            return False

    def close_stdin(self):
        p = self.proc
        if p and p.stdin:
            try:
                p.stdin.close()
            except Exception:
                pass

    def _put(self, gen, *item):
        self.q.put((gen,) + item)

    def _work(self, gen, steps):
        t0 = time.time()
        rc = 0
        try:
            for kind, cmd, cwd in steps:
                if gen != self.gen:
                    return
                env = dict(os.environ)
                mg = os.path.join(LC_TOOLS, "mingw64", "bin")
                if IS_WIN and os.path.isdir(mg):           # our GCC and the DLLs its programs need (libstdc++, winpthread)
                    env["PATH"] = mg + os.pathsep + env.get("PATH", "")
                if kind == "compile":
                    env["LC_ALL"] = "C"
                    self._put(gen, "info", "$ " + " ".join(shlex.quote(c) if not IS_WIN else ('"%s"' % c if " " in c else c) for c in cmd) + "\n")
                    t1 = time.time()
                    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, env=env, creationflags=self._flags())
                    self.proc = p
                    data = p.stdout.read()
                    rc = p.wait()
                    text = data.decode("utf-8", "replace")
                    if text.strip():
                        self._put(gen, "out", text if text.endswith("\n") else text + "\n", "err" if rc else "warn")
                    if rc != 0:
                        self._put(gen, "info", "\n✖ Build failed (exit code %d)\n" % rc)
                        break
                    self._put(gen, "info", "✔ Build OK in %.2fs\n\n" % (time.time() - t1))
                else:
                    for k in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONNOUSERSITE"):
                        env.pop(k, None)
                    env["PYTHONUNBUFFERED"] = "1"
                    env["PYTHONIOENCODING"] = "utf-8"
                    env["PYTHONUTF8"] = "1"
                    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, env=env, creationflags=self._flags())
                    self.proc = p
                    self._put(gen, "started")
                    ths = []
                    for stream, tag in ((p.stdout, "out"), (p.stderr, "err")):
                        th = threading.Thread(target=self._reader, args=(gen, stream, tag), daemon=True)
                        th.start()
                        ths.append(th)
                    rc = p.wait()
                    for th in ths:
                        th.join(timeout=2)
        except FileNotFoundError as e:
            self._put(gen, "missing", str(e))
            rc = -1
        except Exception as e:  # pragma: no cover
            self._put(gen, "out", "Runner error: %s\n" % e, "err")
            rc = -1
        finally:
            self._put(gen, "done", rc, time.time() - t0)       # first the event ...
            if gen == self.gen:
                self.running = False                           # ... then the flag, so the UI never misses the event

    def _reader(self, gen, stream, tag):
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        try:
            while True:
                b = stream.read1(65536) if hasattr(stream, "read1") else stream.read(1)
                if not b:
                    break
                s = dec.decode(b)
                if s:
                    self._put(gen, "out", s, tag)
        except Exception:
            pass


# ----------------------------------------------------------------------------
#  AI assistant (Claude API or local Ollama) - pure helpers + streaming client
# ----------------------------------------------------------------------------
AI_SYSTEM = """You are the Assistant, an expert pair-programmer built into Legend Code (Python and C/C++).
Answer fast: be brief and to the point, practical and correct. Never invent APIs or libraries.
When you change or write code, return the COMPLETE updated code in ONE fenced code block that has a language tag, so the user can apply it with one click. Put short explanations outside the block.
Prefer clean, readable, beginner-friendly code with helpful comments.
{lang_rule}"""
AI_INLINE_SYSTEM = """You are a precise {lang} code generator inside an IDE.
Output ONLY the code to insert (or the full replacement for the selected code): no explanations, no markdown fences.
Match the surrounding style and indentation. Do not repeat code that already exists around the cursor."""
AI_LANG_RULE = {
    "Arabic": "Reply in simple, friendly Arabic, but keep all code, identifiers and technical terms in English.",
    "English": "Reply in English.",
    "Same as me": "Reply in the same language the user writes in.",
}
AI_PROMPTS = {
    "explain": "Explain this code clearly and simply, step by step. Mention anything risky or confusing.",
    "fix": ("Find the bugs and errors in this code (use the program output if it is provided) and fix them. "
            "Briefly explain what was wrong, then give the full corrected code."),
    "improve": ("Improve this code: readability, naming, performance and best practices, without changing its behavior. "
                "Give the full improved code and briefly list what you changed."),
    "comment": "Add clear, helpful comments (and docstrings where suitable). Return the full commented code.",
    "tests": "Write useful test cases for this code: give sample inputs with the expected outputs, including edge cases.",
    "refactor": ("Refactor this code for clarity and maintainability: split long functions, remove duplication, use clear names. "
                 "Keep the behavior identical. Return the full refactored code and briefly list the changes."),
}


def extract_code(text):
    """First fenced code block of a reply (or the text itself if it has no fences)."""
    m = re.search(r"```[^\n]*\n(.*?)(?:```|\Z)", text, re.S)
    return (m.group(1) if m else text).strip("\n")


def split_blocks(text):
    """Split a markdown reply into ('text', s) and ('code', lang, code, closed) parts."""
    out, pos = [], 0
    for m in re.finditer(r"```([\w+#.-]*)[ \t]*\n(.*?)(```|\Z)", text, re.S):
        if m.start() > pos:
            out.append(("text", text[pos:m.start()]))
        out.append(("code", m.group(1), m.group(2).rstrip("\n"), m.group(3) == "```"))
        pos = m.end()
    if pos < len(text):
        out.append(("text", text[pos:]))
    return out




# ----------------------------------------------------------------------------
#  Completion popup
# ----------------------------------------------------------------------------
def in_string(before):
    """True if the end of `before` sits inside an unterminated string literal."""
    q = None
    i = 0
    while i < len(before):
        c = before[i]
        if q:
            if c == "\\":
                i += 1
            elif c == q:
                q = None
        elif c in "\"'":
            q = c
        i += 1
    return q is not None





# ----------------------------------------------------------------------------
#  Offline error helper: explains the most common Python / C / C++ errors with no internet, no account, no AI model
# ----------------------------------------------------------------------------
# (regex, English title, English explanation, Arabic title, Arabic explanation)   <1> <2> <3> = regex groups
ERROR_RULES = [
    (r"SyntaxError: '([(\[{])' was never closed",
     "A bracket was never closed", "You opened '<1>' but never closed it. Look at the reported line and the line just above it, then add the matching closing bracket.",
     "قوس لم يُغلق", "فتحت القوس '<1>' ولم تُغلقه. افحص السطر المذكور والسطر الذي فوقه ثم أضف القوس المقابل."),
    (r"SyntaxError: expected ':'",
     "A ':' is missing", "Lines that start with if / elif / else / for / while / def / class / try / except must end with a colon ':'.",
     "نقص النقطتان ':'", "الأسطر التي تبدأ بـ if أو elif أو else أو for أو while أو def أو class أو try أو except يجب أن تنتهي بنقطتين ':'."),
    (r"SyntaxError: (?:unterminated string literal|unterminated triple-quoted|EOL while scanning)",
     "A quote is missing", "A text value starts with a quote but never ends. Add the closing quote (the same kind) at the end of the text.",
     "علامة اقتباس ناقصة", "بدأ النص بعلامة اقتباس ولم يُغلق. أضف علامة الاقتباس الختامية (من نفس النوع) في نهاية النص."),
    (r"IndentationError: (?:unexpected indent|expected an indented block|unindent does not match)",
     "Indentation problem", "Python groups code by the spaces at the start of each line. Every line in the same block needs the same number of spaces (4 is standard), and tabs must not be mixed with spaces.",
     "مشكلة في المسافات البادئة", "بايثون يجمّع الكود حسب المسافات في بداية السطر. كل سطر في نفس الكتلة يحتاج نفس عدد المسافات (4 هو المعتاد)، ولا تخلط بين Tab والمسافات."),
    (r"SyntaxError: invalid syntax",
     "Python can't understand this line", "Check the reported line and the one before it: a missing operator, comma or bracket, or a misspelled keyword is the usual cause.",
     "بايثون لا يفهم هذا السطر", "افحص السطر المذكور والسطر الذي قبله: السبب المعتاد هو نقص رمز أو فاصلة أو قوس أو كلمة محجوزة مكتوبة بشكل خاطئ."),
    (r"NameError: name '(\w+)' is not defined",
     "'<1>' is not defined", "You used '<1>' before creating it, or it is spelled differently (Python is case-sensitive). Create it first, fix the spelling, or import it.",
     "'<1>' غير معرّف", "استخدمت '<1>' قبل إنشائه أو كتبته بشكل مختلف (بايثون يفرّق بين الحروف الكبيرة والصغيرة). عرّفه أولًا أو صحّح الاسم أو استورده."),
    (r"TypeError: can only concatenate str",
     "Mixing text and numbers", "You joined a text with a number. Convert the number first: str(number) to join text, or int(text) to calculate.",
     "خلط بين نص ورقم", "جمعت نصًا مع رقم. حوّل الرقم أولًا: str(الرقم) للدمج مع النص، أو int(النص) للحساب."),
    (r"TypeError: unsupported operand type\(s\) for ([^:]+): '(\w+)' and '(\w+)'",
     "Can't use '<1>' between <2> and <3>", "These two values have types that don't work together. Convert one of them with int(...), float(...) or str(...). Note: input() always returns text.",
     "لا يمكن استخدام '<1>' بين <2> و <3>", "نوعا القيمتين لا يعملان معًا. حوّل إحداهما بـ int(...) أو float(...) أو str(...). تذكّر أن input() يُرجع نصًا دائمًا."),
    (r"TypeError: '(\w+)' object is not callable",
     "'<1>' is not a function", "You put () after something that isn't a function. Often a variable has the same name as a function (like sum or list), or an operator is missing before a bracket.",
     "'<1>' ليست دالة", "وضعت () بعد شيء ليس دالة. غالبًا يوجد متغير بنفس اسم دالة (مثل sum أو list)، أو ينقص رمز قبل القوس."),
    (r"TypeError: (\w+)\(\) missing (\d+) required positional argument",
     "<1>() needs more values", "The function needs <2> more value(s) than you gave. Add the missing argument(s) when you call it.",
     "الدالة <1>() تحتاج قيمًا أكثر", "الدالة تحتاج <2> قيمة (قيم) إضافية. أضف القيم الناقصة عند استدعائها."),
    (r"TypeError: (\w+)\(\) takes (\d+) positional arguments? but (\d+) (?:was|were) given",
     "Too many values for <1>()", "<1> accepts <2> value(s) but you passed <3>. Inside a class the first parameter must be self.",
     "قيم زائدة للدالة <1>()", "الدالة <1> تقبل <2> قيمة (قيم) لكنك مررت <3>. داخل الكلاس يجب أن يكون أول معامل self."),
    (r"TypeError: '(\w+)' object is not subscriptable",
     "Can't use [ ] on <1>", "You used [ ] on a value that isn't a list, string or dictionary (it may be None, a number or a function). Print the value to see what it really is.",
     "لا يمكن استخدام [ ] مع <1>", "استخدمت [ ] على قيمة ليست قائمة أو نصًا أو قاموسًا (ربما None أو رقم أو دالة). اطبع القيمة لترى ما هي فعلًا."),
    (r"ValueError: invalid literal for int\(\) with base 10: (.*)",
     "Can't turn <1> into a whole number", "int() only accepts text made of digits. Remove spaces and letters, or handle bad input with try / except ValueError.",
     "لا يمكن تحويل <1> إلى رقم صحيح", "الدالة int() تقبل نصًا من أرقام فقط. احذف المسافات والحروف، أو تعامل مع الإدخال الخاطئ بـ try / except ValueError."),
    (r"ValueError: could not convert string to float: (.*)",
     "Can't turn <1> into a number", "float() needs text like 3.14. Check the input for letters, commas or spaces.",
     "لا يمكن تحويل <1> إلى رقم", "الدالة float() تحتاج نصًا مثل 3.14. افحص الإدخال: قد يحتوي حروفًا أو فواصل أو مسافات."),
    (r"ValueError: (?:not enough|too many) values to unpack",
     "Wrong number of values to unpack", "You tried to split a list/tuple into a different number of variables than it holds. Make the counts equal.",
     "عدد القيم لا يطابق المتغيرات", "حاولت توزيع قائمة على عدد متغيرات مختلف عن عدد عناصرها. اجعل العددين متساويين."),
    (r"IndexError: (?:list|string|tuple) index out of range",
     "That position doesn't exist", "The sequence is shorter than the position you asked for. Counting starts at 0, so the last item is len(x) - 1. Check your loop range.",
     "هذا الموضع غير موجود", "القائمة أقصر من الموضع المطلوب. العدّ يبدأ من 0 لذلك آخر عنصر هو len(x) - 1. افحص نطاق الحلقة."),
    (r"KeyError: (.+)",
     "Key <1> not found", "The dictionary has no key <1>. Use d.get(key) to avoid the error, or check 'key in d' first.",
     "المفتاح <1> غير موجود", "القاموس لا يحتوي المفتاح <1>. استخدم d.get(key) لتجنب الخطأ، أو افحص 'key in d' أولًا."),
    (r"AttributeError: 'NoneType' object has no attribute '(\w+)'",
     "A value is None", "Something returned None (a function with no return, or a search that found nothing) and you used it as an object. Check the function's return and test for None first.",
     "القيمة هي None", "شيء ما أرجع None (دالة بدون return أو بحث لم يجد شيئًا) واستخدمته ككائن. افحص return في الدالة واختبر None قبل الاستخدام."),
    (r"AttributeError: '(\w+)' object has no attribute '(\w+)'",
     "<1> has no '<2>'", "Check the spelling and capital letters of '<2>', and whether the value really is the type you expect.",
     "<1> لا يحتوي '<2>'", "افحص إملاء '<2>' والحروف الكبيرة، وتأكد أن القيمة من النوع الذي تتوقعه."),
    (r"ZeroDivisionError",
     "Division by zero", "The divisor is 0. Check it before dividing, for example: if b != 0: ...",
     "قسمة على صفر", "المقسوم عليه يساوي 0. افحصه قبل القسمة، مثلًا: if b != 0: ..."),
    (r"ModuleNotFoundError: No module named '([\w.]+)'",
     "Package '<1>' is not installed", "Open a terminal and run: pip install <1>  (the install name can differ from the import name). Also check the spelling of the import.",
     "الحزمة '<1>' غير مثبتة", "افتح الطرفية ونفّذ: pip install <1>  (قد يختلف اسم التثبيت عن اسم الاستيراد). وتأكد من إملاء سطر import."),
    (r"FileNotFoundError",
     "File not found", "The path is wrong, or the file isn't in the folder the program runs from. Use the full path, or put the file next to your script.",
     "الملف غير موجود", "المسار خاطئ أو الملف ليس في مجلد تشغيل البرنامج. استخدم المسار الكامل أو ضع الملف بجانب السكربت."),
    (r"RecursionError",
     "A function calls itself forever", "Add a stopping condition (base case) to the recursive function, or use a loop instead.",
     "دالة تستدعي نفسها بلا نهاية", "أضف شرط توقف للدالة العودية، أو استخدم حلقة بدلًا منها."),
    (r"EOFError",
     "The program asked for input but none arrived", "Type the value in the Input box under the terminal and press Enter. Don't close input (EOF) before the program has read what it needs.",
     "البرنامج طلب إدخالًا ولم يصله", "اكتب القيمة في خانة الإدخال أسفل الطرفية واضغط Enter. لا تُغلق الإدخال (EOF) قبل أن يقرأ البرنامج ما يحتاجه."),
    (r"UnboundLocalError",
     "Variable used before it has a value", "A variable that is assigned inside a function is local to it. Give it a value before using it, or write 'global name' if you mean the outer one.",
     "متغير استُخدم قبل أن يأخذ قيمة", "المتغير الذي تُسند له قيمة داخل الدالة يصبح محليًا. أعطه قيمة قبل استخدامه أو اكتب 'global اسم' إن كنت تقصد الخارجي."),
    (r"PermissionError",
     "Not allowed to use this file", "Close the file in other programs, or choose a folder you are allowed to write to.",
     "غير مسموح باستخدام هذا الملف", "أغلق الملف في البرامج الأخرى أو اختر مجلدًا يُسمح لك بالكتابة فيه."),
    (r"Unicode(?:Decode|Encode)Error",
     "Text encoding problem", "Open files with the right encoding, for example open(path, encoding='utf-8').",
     "مشكلة في ترميز النص", "افتح الملفات بالترميز الصحيح، مثلًا open(path, encoding='utf-8')."),
    # ---- C / C++
    (r"error: expected '[;)}]' (?:before|at end)|error: expected ';'",
     "Missing ';' (or a bracket)", "A statement is missing its ending ';' - usually on the line ABOVE the one reported. Also remember ';' after a class or struct's closing '}'.",
     "نقص ';' (أو قوس)", "هناك جملة تنقصها الفاصلة المنقوطة ';' غالبًا في السطر الذي فوق السطر المذكور. وتذكّر ';' بعد قوس الإغلاق '}' للكلاس أو struct."),
    (r"error: '(\w+)' was not declared in this scope",
     "'<1>' is not declared", "Check the spelling and capital letters, declare it before use, or add the missing #include. For cout / cin / vector / string you also need: using namespace std;",
     "'<1>' غير معرّف", "افحص الإملاء والحروف الكبيرة، وعرّفه قبل الاستخدام، أو أضف #include الناقص. ومع cout وcin وvector وstring تحتاج أيضًا: using namespace std;"),
    (r"undefined reference to [`'\"]?([^'`\"\n]+)",
     "Linker: '<1>' has no body", "The function is declared but never written, its file isn't part of the build, or main() is missing or misspelled. For a single file, make sure the function body exists.",
     "المُرتبِط: '<1>' بلا تنفيذ", "الدالة معلنة لكن لم تُكتب، أو ملفها ليس ضمن البناء، أو دالة main() ناقصة أو مكتوبة خطأ. في ملف واحد تأكد من وجود جسم الدالة."),
    (r"fatal error: ([^:\n]+): No such file or directory",
     "Header '<1>' not found", "Check the name. Use <...> for system headers and \"...\" for your own files placed next to the code.",
     "ملف الترويسة '<1>' غير موجود", "افحص الاسم. استخدم <...> لترويسات النظام و \"...\" لملفاتك الموضوعة بجانب الكود."),
    (r"expected '\}' at end of input|expected declaration before '\}' token",
     "Brackets don't match", "There is one '{' without its '}' (or an extra '}'). Indent consistently so the mismatch is easy to spot.",
     "الأقواس غير متطابقة", "يوجد '{' بدون '}' المقابل (أو '}' زائد). حافظ على مسافات بادئة منتظمة لتكتشف الخلل بسهولة."),
    (r"error: (?:invalid conversion from|cannot convert) '([^']+)' to '([^']+)'",
     "Can't convert <1> to <2>", "Use an explicit conversion such as static_cast<...>(value), or change the variable's type.",
     "لا يمكن تحويل <1> إلى <2>", "استخدم تحويلًا صريحًا مثل static_cast<...>(value) أو غيّر نوع المتغير."),
    (r"error: no matching function for call to '([^']+)'",
     "No <1> accepts these values", "Compare the number and types of your arguments with the function's declaration.",
     "لا توجد <1> تقبل هذه القيم", "قارن عدد وأنواع القيم التي مررتها مع تعريف الدالة."),
    (r"missing terminating (?:\"|') character",
     "A quote is not closed", "A text or character starts with a quote but doesn't end. Add the closing quote.",
     "علامة اقتباس غير مغلقة", "بدأ نص أو حرف بعلامة اقتباس ولم ينتهِ. أضف علامة الاقتباس الختامية."),
    (r"error: '(\w+)' does not name a type",
     "'<1>' is not a type", "A missing #include / using, a typo in a type name, or code written outside a function.",
     "'<1>' ليس نوعًا", "قد يكون #include أو using ناقصًا، أو خطأ إملائي في اسم النوع، أو كود مكتوب خارج الدالة."),
    (r"error: redefinition of",
     "Defined twice", "The same function, variable or class is written twice. Remove one copy.",
     "معرّف مرتين", "الدالة أو المتغير أو الكلاس مكتوب مرتين. احذف إحدى النسختين."),
    (r"error: expected primary-expression before",
     "Something is missing before this symbol", "Often an extra or missing operator, comma or parenthesis near the reported position.",
     "شيء ناقص قبل هذا الرمز", "غالبًا يوجد رمز أو فاصلة أو قوس زائد أو ناقص قرب الموضع المذكور."),
    (r"warning: control reaches end of non-void function",
     "A function may end without returning", "Add a return statement on every path through the function.",
     "قد تنتهي الدالة بدون return", "أضف return في كل مسار من مسارات الدالة."),
    (r"warning: unused variable '(\w+)'",
     "Variable '<1>' is never used", "Harmless. Remove it or use it.",
     "المتغير '<1>' غير مستخدم", "غير مؤذٍ. احذفه أو استخدمه."),
    (r"warning: comparison of integer expressions of different signedness",
     "Comparing signed and unsigned numbers", "Use the same kind on both sides (for example size_t for sizes) or cast one side.",
     "مقارنة بين رقم بإشارة وآخر بدون إشارة", "استخدم نفس النوع في الطرفين (مثل size_t للأحجام) أو حوّل أحدهما."),
    (r"exit code (?:-1073741819|3221225477)",
     "Crash: invalid memory access", "Typical causes: an array index out of range, an uninitialised or null pointer, using deleted memory. Check every index and pointer.",
     "انهيار: وصول خاطئ للذاكرة", "الأسباب المعتادة: فهرس مصفوفة خارج النطاق، أو مؤشر غير مهيّأ أو null، أو استخدام ذاكرة محذوفة. افحص كل فهرس ومؤشر."),
    (r"exit code (?:-1073741571|3221225725)",
     "Stack overflow", "Recursion that goes too deep, or very large local arrays. Add a stopping condition, or make big arrays global / use std::vector.",
     "امتلاء المكدّس (Stack overflow)", "عودية عميقة جدًا أو مصفوفات محلية ضخمة. أضف شرط توقف، أو اجعل المصفوفة الكبيرة عامة / استخدم std::vector."),
    (r"exit code (?:-1073741676|3221225620)",
     "Division by zero", "An integer was divided by 0. Check the divisor first.",
     "قسمة على صفر", "تمت قسمة عدد صحيح على 0. افحص المقسوم عليه أولًا."),
    (r"stray '\\(\d+)' in program",
     "Strange character in the code", "Usually caused by copy-paste (curly quotes or invisible characters). Retype the reported line.",
     "رمز غريب في الكود", "غالبًا بسبب النسخ واللصق (علامات اقتباس منحنية أو رموز غير مرئية). أعد كتابة السطر المذكور."),
]
ERROR_GENERIC = {r"SyntaxError: invalid syntax"}


def explain_error(text, ar=False, limit=3):
    """Plain-language help for the common errors found in `text`. Instant, offline, free."""
    out, seen = [], 0
    for pat, te, be, ta, ba in ERROR_RULES:
        m = re.search(pat, text or "")
        if not m:
            continue
        if pat in ERROR_GENERIC and out:
            continue
        title, body = (ta, ba) if ar else (te, be)
        for i, g in enumerate(m.groups(), 1):
            title, body = title.replace("<%d>" % i, (g or "").strip()), body.replace("<%d>" % i, (g or "").strip())
        out.append("• " + title + "\n" + body)
        if len(out) >= limit:
            break
    return "\n\n".join(out)


# ----------------------------------------------------------------------------
#  Legend AI  -  no sign-up, no key, no cost by default
# ----------------------------------------------------------------------------
# Free online endpoints that speak the OpenAI chat protocol and need no key.
# They can change or get rate-limited, so the URL/model are editable in Settings > AI.
LLM7 = "https://api.llm7.io/v1/chat/completions"
# (Pollinations' keyless API broke in Dec 2026: bad model alias errors and 20 s hangs - so it's not tried any more.)
FREE_CANDS = [(LLM7, "default", {"Authorization": "Bearer unused"})]        # anonymous: small shared allowance
FREE_URLS = [c[0] for c in FREE_CANDS]
FREE_MODELS = ["default"]
CHAT_FREE = (LLM7, "default")
# Services that give a FREE personal key (much faster and no shared limits). Settings > AI fills these in.
KEY_PRESETS = [("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "https://aistudio.google.com/apikey",
                ("flash", "gemini")),
               ("Groq", "https://api.groq.com/openai/v1/chat/completions", "https://console.groq.com/keys", ("llama-3.3-70b", "70b", "llama")),
               ("OpenRouter", "https://openrouter.ai/api/v1/chat/completions", "https://openrouter.ai/keys", (":free",))]
_FREE_COOL = {}                   # (url, model) -> time when it can be tried again


def _retry_secs(text):
    """How long a rate-limited free service asks us to wait (from its error text), in seconds."""
    m = re.search(r'"retry_after"\s*:\s*(\d+)', text) or re.search(r"(?:retry|wait)\D{0,20}?(\d+)\s*s", text, re.I)
    return int(m.group(1)) if m else 60

_WORK_WORDS = ("code", "كود", "error", "خطأ", "غلط", "مشكلة", "bug", "fix", "صلح", "صحح", "اكتب", "write", "function", "دالة", "def ",
               "class", "كلاس", "loop", "لوب", "python", "بايثون", "c++", "cpp", "برنامج", "program", "run", "شغل", "file", "ملف",
               "explain", "اشرح", "شرح", "refactor", "حسن", "optimi", "test", "اختبار", "سطر", "line", "variable", "متغير",
               "هذا", "هذي", "هذه", "فيه", "this", "it ", "import", "compile", "traceback", "exception", "api", "sql", "html", "json")


def is_small_talk(text):
    """Greetings and chit-chat go to the light model; anything that smells like work goes to the strong one."""
    t = (text or "").strip().lower()
    if not t or len(t) > 140 or "\n" in t:
        return False
    if any(ch in t for ch in "()[]{}=<>;_`#/\\"):
        return False
    return not any(w in t for w in _WORK_WORDS)
UA = "LegendIDE/2.0 (+python-urllib)"


def total_ram_gb():
    """Best-effort physical RAM in GB (used to recommend a local model size)."""
    try:
        if IS_WIN:
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("m", ctypes.c_ulong), ("tp", ctypes.c_ulonglong),
                            ("ap", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
            s = MS()
            s.l = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
            return s.tp / 2 ** 30
        if IS_MAC:
            return int(subprocess.check_output(["sysctl", "-n", "hw.memsize"]).strip()) / 2 ** 30
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal"):
                    return int(line.split()[1]) / 2 ** 20
    except Exception:
        pass
    return 8.0


def recommended_local_model():
    gb = total_ram_gb()
    return "qwen2.5-coder:7b" if gb >= 15 else "qwen2.5-coder:3b" if gb >= 7 else "qwen2.5-coder:1.5b"


def ollama_models(url, timeout=0.9):
    """List of installed Ollama model names, or None when the server is not reachable."""
    try:
        req = urllib.request.Request(url.rstrip("/") + "/api/tags", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        return None


def ollama_pull(url, model, cb, cancel):
    """Download a model through the local Ollama server. cb(status, done, total). Returns True on success."""
    body = json.dumps({"name": model, "model": model, "stream": True}).encode("utf-8")
    req = urllib.request.Request(url.rstrip("/") + "/api/pull", data=body, method="POST",
                                 headers={"content-type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as resp:
        for raw in resp:
            if cancel.is_set():
                return False
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            ev = json.loads(line)
            if ev.get("error"):
                raise RuntimeError(str(ev["error"]))
            cb(ev.get("status", ""), int(ev.get("completed") or 0), int(ev.get("total") or 0))
            if ev.get("status") == "success":
                return True
    return True


class AIClient:
    """Streams a chat answer. Providers: 'auto' (local Ollama -> Claude key -> free online), 'free', 'ollama',
    'anthropic'. Nothing here needs an account unless the user chooses Claude."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._probe_t = 0.0
        self._probe = None          # list of local models, [] (running but empty) or None (not running)
        self._probing = False

    # ---- provider resolution ------------------------------------------
    def api_key(self):
        return (self.cfg.get("ai_key") or os.environ.get("ANTHROPIC_API_KEY", "")).strip()

    def refresh_probe(self, force=False):
        """Check the local Ollama server in the background (never blocks the UI)."""
        if self._probing or (not force and time.time() - self._probe_t < 15):
            return
        self._probing = True

        def work():
            try:
                self._probe = ollama_models(self.cfg.get("ollama_url", "http://localhost:11434"))
                self._probe_t = time.time()
            finally:
                self._probing = False
        threading.Thread(target=work, daemon=True).start()

    def local_models(self, fresh=False):
        if fresh:                       # only call from a worker thread
            self._probe = ollama_models(self.cfg.get("ollama_url", "http://localhost:11434"))
            self._probe_t = time.time()
        return self._probe

    def provider(self, fresh=False):
        p = self.cfg.get("ai_provider", "auto")
        if p == "anthropic" and self.api_key():
            return "anthropic"
        if p in ("ollama", "free"):
            return p
        models = self.local_models(fresh)
        if models:
            return "ollama"
        if self.api_key():
            return "anthropic"
        return "free"

    def ollama_model(self, fresh=False):
        want = self.cfg.get("ollama_model", "qwen2.5-coder:7b")
        have = self.local_models(fresh) or []
        if not have or want in have:
            return want
        base = [m for m in have if m.split(":")[0] == want.split(":")[0]]
        coder = [m for m in have if "coder" in m]
        return (base or coder or have)[0]

    def ready(self):
        return True

    def describe(self):
        p = self.provider()
        if p == "ollama":
            return "Local · " + self.ollama_model()
        if p == "anthropic":
            return "Claude · " + self.cfg.get("ai_model", "")
        return "Free · built-in"

    def private(self):
        return self.provider() == "ollama"

    def system_prompt(self):
        rule = AI_LANG_RULE.get(self.cfg.get("ai_reply", "Arabic"), AI_LANG_RULE["Arabic"])
        name = (self.cfg.get("user_name") or "").strip()
        return AI_SYSTEM.format(lang_rule=rule) + ("\nThe user's name is %s." % name[:40] if name else "")

    # ---- running a request ----------------------------------------------
    def start(self, system, messages, q, rid, cancel, max_tokens=4096, chat=False):
        threading.Thread(target=self._run, args=(system, messages, q, rid, cancel, max_tokens, chat), daemon=True).start()

    def _run(self, system, messages, q, rid, cancel, max_tokens, chat=False):
        gen = None
        try:
            prov = self.provider(fresh=self.cfg.get("ai_provider", "auto") == "auto")
            if prov == "ollama":
                gen = self._ollama(system, messages, cancel)
            elif prov == "anthropic":
                gen = self._anthropic(system, messages, cancel, max_tokens)
            else:
                gen = self._free(system, messages, cancel, max_tokens, chat)
            for piece in gen:
                if cancel.is_set():
                    break
                q.put((rid, "delta", piece))
            q.put((rid, "done", None))
        except Exception as e:
            q.put((rid, "error", self.friendly(e)))
        finally:
            if gen is not None:
                try:
                    gen.close()
                except Exception:
                    pass

    def _openai_stream(self, url, model, system, messages, cancel, max_tokens, headers=None):
        body = json.dumps({"model": model, "stream": True, "max_tokens": max_tokens,
                           "messages": [{"role": "system", "content": system}] + messages}).encode("utf-8")
        h = {"content-type": "application/json", "accept": "text/event-stream", "User-Agent": UA}
        h.update(headers or {})
        req = urllib.request.Request(url, data=body, method="POST", headers=h)
        plain = []
        got = False
        with urllib.request.urlopen(req, timeout=20) as resp:
            for raw in resp:
                if cancel.is_set():
                    return
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                if not line.startswith("data:"):
                    plain.append(line)
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                try:
                    ev = json.loads(data)
                except ValueError:
                    continue
                if isinstance(ev, dict) and ev.get("error"):
                    err = ev["error"]
                    raise RuntimeError(err.get("message", "AI error") if isinstance(err, dict) else str(err))
                for ch in (ev.get("choices") or []) if isinstance(ev, dict) else []:
                    piece = (ch.get("delta") or {}).get("content") or (ch.get("message") or {}).get("content")
                    if piece:
                        got = True
                        yield piece
        if not got and plain:                       # server ignored stream=true: plain JSON or plain text
            text = "\n".join(plain)
            try:
                ev = json.loads(text)
                piece = ((ev.get("choices") or [{}])[0].get("message") or {}).get("content")
                if not piece and isinstance(ev, dict) and ev.get("error"):
                    raise RuntimeError(str(ev["error"]))
            except ValueError:
                piece = text
            if piece:
                yield piece

    def _free_get(self, system, messages, cancel):
        """Last resort: the simple GET text endpoint (works for anonymous users when the chat endpoint is refused)."""
        import urllib.parse
        last = messages[-1]["content"] if messages else ""
        prompt = (last[-6000:])
        url = "https://text.pollinations.ai/" + urllib.parse.quote(prompt, safe="") + "?" + urllib.parse.urlencode(
            {"system": system[:1500], "model": "openai"})
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8", "replace").strip()
        if not text:
            raise RuntimeError("The free AI service sent an empty answer.")
        yield text

    def _free(self, system, messages, cancel, max_tokens, chat=False):
        """Free online models, tried ONE at a time (parallel requests only burn the per-IP limits).
        The last one that worked goes first next time."""
        custom = (self.cfg.get("free_url") or "").strip()
        if custom:
            key = (self.cfg.get("free_key") or "").strip()
            hdr = {"Authorization": "Bearer " + key} if key else {}
            model = (self.cfg.get("free_model") or "").strip() or self._pick_model(custom, hdr) or "default"
            cands = [(custom, model, hdr)]
        else:
            cands = list(FREE_CANDS)
            ok = (self.cfg.get("free_ok_url"), self.cfg.get("free_ok_model"))
            if chat:                                   # small talk: light model first, strong ones still behind it
                ok = CHAT_FREE
            for i, c in enumerate(cands):
                if (c[0], c[1]) == ok:
                    cands.insert(0, cands.pop(i))
                    break
        err = None
        now = time.time()
        if not custom:
            ready = [c for c in cands if _FREE_COOL.get((c[0], c[1]), 0) <= now]
            if not ready:                                   # every free service asked us to wait
                wait = min(_FREE_COOL.get((c[0], c[1]), 0) for c in cands) - now
                if wait > 25:
                    raise RuntimeError("FREE_BUSY:%d" % wait)
                while wait > 0 and not cancel.is_set():   # a short wait: just wait it out instead of failing
                    time.sleep(0.5)
                    wait -= 0.5
                ready = cands
            cands = ready
        for url, model, hdr in cands:
            if cancel.is_set():
                return
            got = False
            try:
                for piece in self._openai_stream(url, model, system, messages, cancel, max_tokens, headers=hdr):
                    if not got:
                        got = True
                        if not chat:
                            self.cfg["free_ok_url"], self.cfg["free_ok_model"] = url, model
                    yield piece
                if got:
                    return
                err = RuntimeError("The free AI service sent an empty answer.")
            except Exception as e:
                if got:                       # failed in the middle of an answer: say so, do not restart silently
                    raise
                if isinstance(e, urllib.error.HTTPError) and e.code in (402, 429):
                    try:
                        body = e.read().decode("utf-8", "replace")
                    except Exception:
                        body = ""
                    secs = _retry_secs(body)
                    _FREE_COOL[(url, model)] = time.time() + min(secs, 6 * 3600)
                    e = RuntimeError("FREE_BUSY:%d" % min(secs, 6 * 3600))
                err = e
        if cancel.is_set():
            return
        if custom:
            raise err or RuntimeError("The AI service sent an empty answer.")
        busy = [_FREE_COOL[(c[0], c[1])] - time.time() for c in FREE_CANDS if _FREE_COOL.get((c[0], c[1]), 0) > time.time()]
        raise RuntimeError("FREE_BUSY:%d" % min(busy)) if busy and len(busy) == len(FREE_CANDS) else (err or RuntimeError("No free AI service answered."))

    def _pick_model(self, url, hdr):
        """With a personal key and no model name: ask the service for its models and pick a good one (remembered)."""
        if self.cfg.get("free_auto_url") == url and self.cfg.get("free_auto_model"):
            return self.cfg["free_auto_model"]
        try:
            base = url.rsplit("/chat/completions", 1)[0]
            with urllib.request.urlopen(urllib.request.Request(base + "/models", headers=dict({"User-Agent": UA}, **hdr)), timeout=15) as r:
                ids = [m.get("id", "") for m in (json.loads(r.read()).get("data") or [])]
        except Exception:
            return None
        ids = [i.split("/", 1)[1] if i.startswith("models/") else i for i in ids]
        ids = [i for i in ids if not any(b in i.lower() for b in ("embed", "whisper", "tts", "image", "vision", "guard", "audio", "lite"))] or ids
        prefs = next((p[3] for p in KEY_PRESETS if p[1] == url), ())
        pick = None
        for want in prefs:
            hits = sorted([i for i in ids if want in i.lower()], reverse=True)
            if hits:
                pick = hits[0]
                break
        pick = pick or (ids[0] if ids else None)
        if pick:
            self.cfg["free_auto_url"], self.cfg["free_auto_model"] = url, pick
        return pick

    def _anthropic(self, system, messages, cancel, max_tokens):
        base = self.cfg.get("anthropic_url", "https://api.anthropic.com").rstrip("/")
        body = json.dumps({"model": self.cfg.get("ai_model", "claude-sonnet-5-5"), "max_tokens": max_tokens,
                           "system": system, "messages": messages, "stream": True}).encode("utf-8")
        req = urllib.request.Request(base + "/v1/messages", data=body, method="POST", headers={
            "content-type": "application/json", "x-api-key": self.api_key(), "anthropic-version": "2023-06-01",
            "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as resp:
            for raw in resp:
                if cancel.is_set():
                    return
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                ev = json.loads(data)
                t = ev.get("type")
                if t == "content_block_delta":
                    d = ev.get("delta", {})
                    if d.get("type") == "text_delta" and d.get("text"):
                        yield d["text"]
                elif t == "error":
                    raise RuntimeError((ev.get("error") or {}).get("message", "API error"))
                elif t == "message_stop":
                    return

    def _ollama(self, system, messages, cancel):
        base = self.cfg.get("ollama_url", "http://localhost:11434").rstrip("/")
        body = json.dumps({"model": self.ollama_model(), "stream": True,
                           "messages": [{"role": "system", "content": system}] + messages}).encode("utf-8")
        req = urllib.request.Request(base + "/api/chat", data=body, method="POST",
                                     headers={"content-type": "application/json", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=300) as resp:
            for raw in resp:
                if cancel.is_set():
                    return
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                ev = json.loads(line)
                if ev.get("error"):
                    raise RuntimeError(str(ev["error"]))
                piece = (ev.get("message") or {}).get("content")
                if piece:
                    yield piece
                if ev.get("done"):
                    return

    def friendly(self, e):
        prov = self.provider()
        m = re.match(r"FREE_BUSY:(\d+)", str(e))
        if m:
            secs = int(m.group(1))
            when = ("%d s" % secs) if secs < 120 else ("%d min" % (secs // 60)) if secs < 7200 else ("%d h" % (secs // 3600))
            return _A("The free AI is busy (its shared limit is used up). Try again in about %s - or for fast, unlimited answers "
                      "add a free key (Gemini / Groq) or a local model in Settings > AI.",
                      "الذكاء المجاني مزحوم (خلص الحد المشترك). جرب بعد %s تقريبًا - أو للسرعة وبدون حد: حط مفتاح مجاني (Gemini / Groq) "
                      "أو نموذج محلي من الإعدادات > الذكاء الاصطناعي.") % when
        if isinstance(e, urllib.error.HTTPError):
            try:
                detail = json.loads(e.read().decode("utf-8", "replace"))
                detail = (detail.get("error") or {}).get("message") if isinstance(detail.get("error"), dict) \
                    else detail.get("error")
            except Exception:
                detail = None
            c = e.code
            if prov == "free":
                if c in (402, 429):
                    return ("The free AI service is busy right now (rate limit). Wait a minute and try again, "
                            "or set up a local model in Settings > AI for unlimited use.")
                return "The free AI service answered with an error (%d). Try again, or set up a local model." % c
            if c == 401:
                return "Invalid API key (401). Check it in Settings > AI."
            if c == 403:
                return "Access denied (403). Your key may not have access to this model."
            if c == 404:
                return "Model not found (404): %s. Check the model name in Settings > AI%s." % (
                    self.ollama_model() if prov == "ollama" else self.cfg.get("ai_model"),
                    " - or run: ollama pull " + self.cfg.get("ollama_model", "") if prov == "ollama" else "")
            if c == 429:
                return "Rate limit reached (429). Wait a moment and try again."
            if c in (500, 502, 503, 529):
                return "The AI service is busy right now (%d). Try again shortly." % c
            return "AI error %d: %s" % (c, detail or e.reason)
        if isinstance(e, urllib.error.URLError) or isinstance(e, ConnectionError):
            if prov == "ollama":
                return ("Can't reach the local model at %s. Is Ollama running? (Settings > AI can set it up)"
                        % self.cfg.get("ollama_url"))
            r = str(getattr(e, "reason", e))
            if "CERTIFICATE" in r.upper():
                return "SSL certificate error. On macOS run 'Install Certificates.command' from your Python folder."
            if prov == "free":
                return ("Can't reach the free AI service - check your internet connection. "
                        "A local model (Settings > AI) works offline.")
            return "No internet connection to the AI service (%s)." % r
        if isinstance(e, TimeoutError) or "timed out" in str(e):
            return "The AI took too long to answer (timeout)."
        return "AI error: %s" % e




# ----------------------------------------------------------------------------
#  UI primitives: theme holder, vector icons, buttons, tooltips, menus, toasts
# ----------------------------------------------------------------------------
_CUR = {"theme": THEMES["Legend Dark"]}


def T():
    """The theme currently in use (primitives read it at paint time, so a theme switch is instant)."""
    return _CUR["theme"]


# ---- animation engine -------------------------------------------------------------------



class Anim:
    """ONE shared clock for every animation (~120 Hz while something moves, zero wake-ups while idle).
    Progress is time based, so motion keeps its speed on a slow machine (it just gets less fine-grained)."""
    TICK = 8

    def __init__(self, root, cfg, on_error=None):
        self.root, self.cfg, self.on_error = root, cfg, on_error
        self.jobs = {}
        self._after = None
        self._hires = False
        self.force_off = False
        self._tick_ms = 8.0
        self._ticking = False

    @property
    def on(self):
        return bool(self.cfg.get("animations", True)) and not self.cfg.get("lite") and not self.force_off

    def _hi_res(self, on):
        """Windows' default timer ticks every 15.6 ms; ask for 1 ms only while animating (then give it back)."""
        if IS_WIN and on != self._hires:
            try:
                import ctypes
                (ctypes.windll.winmm.timeBeginPeriod if on else ctypes.windll.winmm.timeEndPeriod)(1)
                self._hires = on
            except Exception:
                self._hires = on

    def run(self, key, ms, step, done=None, ease=ease_out, delay=0):
        """Call step(p) with eased progress 0..1 for `ms` ms. Re-using a key replaces the running animation."""
        if not self.on or ms <= 0:
            self.jobs.pop(key, None)
            step(1.0)
            if done:
                done()
            return
        lvl = self.cfg.get("anim_level")
        ms *= 0.65 if lvl == "subtle" else 1.3 if lvl == "expressive" else 1.0
        self.jobs[key] = [time.perf_counter() + delay / 1000.0, ms / 1000.0, step, done, ease]
        if self._after is None and not self._ticking:          # ONE clock only: a tween started inside a frame joins it
            self._hi_res(True)
            self._after = self.root.after(1, self._tick)

    def cancel(self, key):
        self.jobs.pop(key, None)

    def _tick(self):
        self._after = None
        self._ticking = True
        try:
            self._frame()
        finally:
            self._ticking = False
        if self.jobs:
            if self._after is None:
                self._after = self.root.after(int(self._tick_ms), self._tick)
        else:
            self._hi_res(False)

    def _frame(self):
        now = time.perf_counter()
        finished = []
        for key, job in list(self.jobs.items()):
            t0, dur, step, done, ease = job
            if now < t0 or self.jobs.get(key) is not job:
                continue
            p = min(1.0, (now - t0) / dur)
            try:
                step(ease(p))
            except tk.TclError:                         # the widget was destroyed mid-animation: just drop it
                finished.append((key, job, False))
                continue
            except Exception:
                finished.append((key, job, False))
                if self.on_error:
                    self.on_error(*sys.exc_info())
                continue
            if p >= 1.0:
                finished.append((key, job, True))
        for key, job, ok in finished:
            if self.jobs.get(key) is job:
                del self.jobs[key]
            if ok and job[3]:
                try:
                    job[3]()
                except tk.TclError:
                    pass
        try:
            self.root.update_idletasks()               # draw this frame NOW (otherwise Tk batches frames and motion stutters)
        except tk.TclError:
            pass
        work = (time.perf_counter() - now) * 1000.0
        self._tick_ms = max(8.0, min(33.0, 0.7 * self._tick_ms + 0.3 * (work * 1.15)))   # expensive frames -> fewer, steadier frames


ANIM = [None]


def py_lint(src):
    """Live checks for Python from the AST alone (no extra packages): names used but never defined anywhere
    (typos like `pritn`) and imports that are never used. Returns [(line, col, end_col, kind, message)]."""
    import ast
    import builtins
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError, RecursionError):
        return []
    bound = set(dir(builtins)) | {"__name__", "__file__", "__doc__", "__builtins__", "__spec__", "__loader__", "__package__",
                                 "__annotations__", "__dict__", "__class__", "__debug__", "self", "cls", "__path__", "reveal_type"}
    imported, used, star = {}, set(), False
    all_names = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            a = node.args
            for x in getattr(a, "posonlyargs", []) + a.args + a.kwonlyargs + [a.vararg, a.kwarg]:
                if x is not None:
                    bound.add(x.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for al in node.names:
                if al.name == "*":
                    star = True
                    continue
                nm = (al.asname or al.name).split(".")[0]
                bound.add(nm)
                if not (isinstance(node, ast.ImportFrom) and node.module == "__future__"):
                    imported.setdefault(nm, (node.lineno, node.col_offset))
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                bound.add(node.id)
            else:
                used.add(node.id)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bound.update(node.names)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.Attribute):
            pass
        elif hasattr(ast, "MatchAs") and isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            bound.add(node.name)
        elif hasattr(ast, "MatchMapping") and isinstance(node, ast.MatchMapping) and node.rest:
            bound.add(node.rest)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 60:
            all_names.add(node.value)                  # names listed in __all__ / strings count as used
        elif hasattr(ast, "TypeVar") and isinstance(node, getattr(ast, "TypeVar")):
            bound.add(node.name)
    out = []
    if not star:
        seen = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in bound:
                key = (node.lineno, node.col_offset)
                if key in seen:
                    continue
                seen.add(key)
                out.append((node.lineno, node.col_offset, node.col_offset + len(node.id), "warning",
                            tr("'%s' is not defined - a typo, or it is used before it gets a value?") % node.id))
    for nm, (ln, col) in imported.items():
        if nm not in used and nm not in all_names:
            out.append((ln, col, col + 6, "hint", tr("'%s' is imported but never used") % nm))
    out.sort()
    return out[:200]


def cpp_check(src, compiler):
    """Compile-check C/C++ text without building it (g++ -fsyntax-only). Returns [(line, col, end, kind, msg)]."""
    try:
        cp = subprocess.run([compiler, "-fsyntax-only", "-x", "c++", "-std=c++17", "-fdiagnostics-color=never", "-"],
                            input=src, capture_output=True, text=True, timeout=12,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    out = []
    for m in re.finditer(r"^<stdin>:(\d+):(\d+):\s*(fatal error|error|warning):\s*(.+)$", cp.stderr, re.M):
        ln, col = int(m.group(1)), max(0, int(m.group(2)) - 1)
        out.append((ln, col, col + 1, "error" if "error" in m.group(3) else "warning", m.group(4).strip()))
    return out[:100]


HISTORY_DIR = os.path.join(HOME, ".legend_history")
BETA_BASE = "https://github.com/MATRIX5578/legend-code/releases/download/beta/"


def history_dir(path):
    return os.path.join(HISTORY_DIR, hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode("utf-8")).hexdigest()[:16])


def history_add(path, text):
    """Keep a copy of a saved file (one per save, newest 60, nothing older than 30 days)."""
    try:
        d = history_dir(path)
        os.makedirs(d, exist_ok=True)
        vs = sorted(f for f in os.listdir(d) if f.endswith(".txt"))
        if vs:
            with open(os.path.join(d, vs[-1]), encoding="utf-8") as f:
                if f.read() == text:
                    return
        name = time.strftime("%Y%m%d-%H%M%S") + "-%03d.txt" % (int(time.time() * 1000) % 1000)
        with open(os.path.join(d, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        with open(os.path.join(d, "path.txt"), "w", encoding="utf-8") as f:
            f.write(os.path.abspath(path))
        vs.append(name)
        old = time.time() - 30 * 86400
        for i, v in enumerate(vs):
            p = os.path.join(d, v)
            if i < len(vs) - 60 or os.path.getmtime(p) < old:
                os.remove(p)
    except (OSError, UnicodeError):
        pass


def history_list(path):
    d = history_dir(path)
    try:
        vs = sorted((f for f in os.listdir(d) if f.endswith(".txt") and f != "path.txt"), reverse=True)
    except OSError:
        return []
    return [os.path.join(d, v) for v in vs]


def md_to_html(md):
    """Small Markdown renderer for the live preview: headings, emphasis, code, lists, quotes, links, images, tables, rules."""
    import html as H
    out, lines, i = [], md.replace("\r\n", "\n").split("\n"), 0

    def inline(s):
        s = H.escape(s, quote=False)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", r'<img alt="\1" src="\2">', s)
        s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
        s = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: "<b>%s</b>" % (m.group(1) or m.group(2)), s)
        s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)|(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", lambda m: "<i>%s</i>" % (m.group(1) or m.group(2)), s)
        s = re.sub(r"~~(.+?)~~", r"<s>\1</s>", s)
        return s
    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith("```"):
            lang = ln.strip()[3:].strip()
            buf = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            out.append('<pre><code class="%s">%s</code></pre>' % (H.escape(lang), H.escape("\n".join(buf))))
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if m:
            out.append("<h%d>%s</h%d>" % (len(m.group(1)), inline(m.group(2)), len(m.group(1))))
        elif re.match(r"^\s*([-*_])\s*\1\s*\1[\s\1]*$", ln):
            out.append("<hr>")
        elif ln.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(lines[i].lstrip(">").strip())
                i += 1
            out.append("<blockquote>%s</blockquote>" % inline(" ".join(buf)))
            continue
        elif "|" in ln and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            cells = lambda r: [c.strip() for c in r.strip().strip("|").split("|")]
            rows = ["<tr>%s</tr>" % "".join("<th>%s</th>" % inline(c) for c in cells(ln))]
            i += 2
            while i < len(lines) and "|" in lines[i]:
                rows.append("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in cells(lines[i])))
                i += 1
            out.append("<table>%s</table>" % "".join(rows))
            continue
        elif re.match(r"^\s*([-*+]|\d+[.)])\s+", ln):
            ordered = bool(re.match(r"^\s*\d", ln))
            items = []
            while i < len(lines) and re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i]):
                t = re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", lines[i])
                t = re.sub(r"^\[ \]\s*", "☐ ", re.sub(r"^\[[xX]\]\s*", "☑ ", t))
                items.append("<li>%s</li>" % inline(t))
                i += 1
            out.append("<%s>%s</%s>" % ("ol" if ordered else "ul", "".join(items), "ol" if ordered else "ul"))
            continue
        elif ln.strip():
            buf = [ln]
            while i + 1 < len(lines) and lines[i + 1].strip() and not re.match(r"^(#|```|>|\s*([-*+]|\d+[.)])\s)", lines[i + 1]):
                i += 1
                buf.append(lines[i])
            out.append("<p>%s</p>" % inline(" ".join(b.strip() for b in buf)))
        i += 1
    return "\n".join(out)


class LivePreview:
    """Live preview of HTML and Markdown in the system browser: a tiny local server shows the *unsaved* editor text
    and the page reloads itself a moment after you type."""

    def __init__(self, app):
        import http.server
        self.app, self.rev, self.ed = app, 0, None
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                p = urllib.parse.urlparse(self.path).path
                if p == "/__rev":
                    return self._send(200, str(me.rev).encode(), "text/plain")
                if p in ("/", "/__preview"):
                    return self._send(200, me.page().encode("utf-8"), "text/html; charset=utf-8")
                base = me.base_dir()                       # images, css and scripts next to the file
                fp = os.path.abspath(os.path.join(base, urllib.parse.unquote(p.lstrip("/"))))
                if base and fp.startswith(os.path.abspath(base) + os.sep) and os.path.isfile(fp):
                    import mimetypes
                    with open(fp, "rb") as f:
                        return self._send(200, f.read(), mimetypes.guess_type(fp)[0] or "application/octet-stream")
                self._send(404, b"not found", "text/plain")

            def _send(self, code, body, ctype):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def base_dir(self):
        ed = self.ed
        return os.path.dirname(ed.path) if ed is not None and getattr(ed, "path", None) else ""

    RELOAD = ("<script>(function(){var r=null;setInterval(function(){fetch('/__rev').then(function(x){return x.text()})"
              ".then(function(v){if(r===null)r=v;else if(v!==r)location.reload()}).catch(function(){})},600)})();</script>")

    def page(self):
        ed = self.ed
        try:
            text = ed.get_text() if ed is not None else ""
        except tk.TclError:
            text = ""
        name = (ed.title() if ed is not None else "") or ""
        if name.lower().endswith((".md", ".markdown")):
            th = self.app.theme
            css = ("body{font:16px/1.6 -apple-system,Segoe UI,Tahoma,sans-serif;max-width:860px;margin:40px auto;padding:0 24px;"
                   "background:%s;color:%s}a{color:%s}code{background:rgba(127,127,127,.18);padding:2px 5px;border-radius:5px;font-family:Consolas,Menlo,monospace}"
                   "pre{background:rgba(127,127,127,.14);padding:14px;border-radius:10px;overflow:auto}pre code{background:none;padding:0}"
                   "blockquote{border-left:4px solid %s;margin:0;padding:4px 16px;opacity:.85}table{border-collapse:collapse}"
                   "td,th{border:1px solid rgba(127,127,127,.35);padding:6px 10px}img{max-width:100%%}h1,h2{border-bottom:1px solid rgba(127,127,127,.25);padding-bottom:.3em}"
                   % (th["bg"], th["fg"], th["accent"], th["accent"]))
            return ('<!doctype html><html dir="auto"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body dir="auto">%s%s</body></html>'
                    % (name, css, md_to_html(text), self.RELOAD))
        low = text.lower()
        if "</body>" in low:
            k = low.rfind("</body>")
            return text[:k] + self.RELOAD + text[k:]
        return text + self.RELOAD

    def show(self, ed):
        self.ed = ed
        self.rev += 1
        import webbrowser
        webbrowser.open("http://127.0.0.1:%d/" % self.port)

    def changed(self, ed):
        if ed is self.ed:
            self.rev += 1


def register_custom_themes(cfg):
    """Themes made in the theme editor (or installed from the community) join the built-in ones."""
    for name, d in (cfg.get("custom_themes") or {}).items():
        try:
            if isinstance(d, dict) and d.get("bg") and d.get("fg"):
                THEMES[name] = finish_theme({k: v for k, v in d.items() if k != "dark"})
                if name not in THEME_ORDER:
                    THEME_ORDER.append(name)
        except Exception:
            continue


THEME_KEYS = (("bg", "Editor background", "خلفية المحرر"), ("fg", "Text", "النص"), ("panel", "Panels", "اللوحات"),
              ("side", "Side bar", "الشريط الجانبي"), ("bar", "Top / status bar", "الشريط العلوي والسفلي"),
              ("border", "Borders", "الحدود"), ("accent", "Accent", "اللون الأساسي"), ("sel", "Selection", "التحديد"),
              ("cur", "Current line", "السطر الحالي"), ("muted", "Muted text", "النص الخافت"), ("kw", "Keywords", "الكلمات المحجوزة"),
              ("st", "Strings", "النصوص"), ("nu", "Numbers", "الأرقام"), ("cm", "Comments", "التعليقات"), ("fn", "Functions", "الدوال"),
              ("bi", "Built-ins", "الدوال الجاهزة"), ("ty", "Types", "الأنواع"), ("green", "Success", "النجاح"), ("red", "Errors", "الأخطاء"),
              ("yellow", "Warnings", "التحذيرات"))

# Daily challenges: read input, print output - the same tests work for Python and C++.
DAILY_BANK = [
    ("Add two numbers", "اجمع رقمين", "Read two whole numbers on one line and print their sum.", "اقرا رقمين صحيحين في سطر واحد واطبع مجموعهم.",
     [("3 5", "8"), ("-4 10", "6"), ("0 0", "0")]),
    ("Reverse it", "اعكسها", "Read a word and print it backwards.", "اقرا كلمة واطبعها بالعكس.", [("hello", "olleh"), ("abc", "cba"), ("x", "x")]),
    ("Even or odd", "زوجي ولا فردي", "Read a number and print even or odd.", "اقرا رقم واطبع even أو odd.", [("4", "even"), ("7", "odd"), ("0", "even")]),
    ("The biggest", "الأكبر", "First line: n. Second line: n numbers. Print the biggest.", "السطر الأول n، والثاني n أرقام. اطبع أكبرها.",
     [("4\n3 9 2 7", "9"), ("3\n-5 -2 -9", "-2"), ("1\n42", "42")]),
    ("Count the vowels", "عد الحروف المتحركة", "Read a line and print how many vowels (a e i o u) it has.", "اقرا سطر واطبع كم حرف متحرك (a e i o u) فيه.",
     [("hello world", "3"), ("Legend Code", "4"), ("xyz", "0")]),
    ("Factorial", "المضروب", "Read n and print n! (1*2*...*n). 0! is 1.", "اقرا n واطبع n! (1×2×...×n). و 0! تساوي 1.", [("5", "120"), ("0", "1"), ("10", "3628800")]),
    ("Fibonacci", "فيبوناتشي", "Read n and print the n-th Fibonacci number (F0=0, F1=1).", "اقرا n واطبع رقم فيبوناتشي رقم n (F0=0 و F1=1).",
     [("10", "55"), ("1", "1"), ("20", "6765")]),
    ("Palindrome", "يُقرأ بالعكس", "Read a word. Print yes if it reads the same backwards, else no.", "اقرا كلمة. اطبع yes إذا تنقرا نفسها بالعكس، وإلا no.",
     [("level", "yes"), ("code", "no"), ("a", "yes")]),
    ("Sum of digits", "مجموع الخانات", "Read a number and print the sum of its digits.", "اقرا رقم واطبع مجموع خاناته.", [("1234", "10"), ("9", "9"), ("1000", "1")]),
    ("FizzBuzz", "FizzBuzz", "Read n. For 1..n print Fizz (÷3), Buzz (÷5), FizzBuzz (÷15) or the number, one per line.",
     "اقرا n. من 1 إلى n اطبع Fizz إذا يقبل القسمة على 3، و Buzz على 5، و FizzBuzz على 15، وإلا الرقم - كل واحد في سطر.",
     [("5", "1\n2\nFizz\n4\nBuzz"), ("15", "1\n2\nFizz\n4\nBuzz\nFizz\n7\n8\nFizz\nBuzz\n11\nFizz\n13\n14\nFizzBuzz")]),
    ("Count the words", "عد الكلمات", "Read a line and print how many words it has.", "اقرا سطر واطبع كم كلمة فيه.", [("I love coding", "3"), ("one", "1"), ("a b c d e", "5")]),
    ("Prime?", "عدد أولي؟", "Read n. Print yes if it is prime, else no.", "اقرا n. اطبع yes إذا أولي، وإلا no.", [("7", "yes"), ("1", "no"), ("21", "no"), ("97", "yes")]),
    ("Greatest common divisor", "القاسم المشترك الأكبر", "Read two numbers and print their GCD.", "اقرا رقمين واطبع القاسم المشترك الأكبر.",
     [("12 18", "6"), ("7 13", "1"), ("100 75", "25")]),
    ("Times table", "جدول الضرب", "Read n and print 'n x i = r' for i from 1 to 10.", "اقرا n واطبع 'n x i = r' من 1 إلى 10.",
     [("3", "\n".join("3 x %d = %d" % (i, 3 * i) for i in range(1, 11)))]),
    ("Second biggest", "ثاني أكبر", "First line n, second line n numbers. Print the second biggest different value.",
     "السطر الأول n والثاني n أرقام. اطبع ثاني أكبر قيمة مختلفة.", [("5\n4 9 2 9 7", "7"), ("3\n1 2 3", "2")]),
    ("Capital Letters", "حروف كبيرة", "Read a line and print it with every word starting with a capital letter.", "اقرا سطر واطبعه وكل كلمة تبدأ بحرف كبير.",
     [("hello legend code", "Hello Legend Code"), ("a b", "A B")]),
    ("No repeats", "بدون تكرار", "Read words on one line; print them once each, in the order they first appear.", "اقرا كلمات في سطر؛ اطبع كل كلمة مرة وحدة بنفس ترتيب أول ظهور.",
     [("a b a c b", "a b c"), ("x x x", "x")]),
    ("Binary", "الثنائي", "Read n and print it in binary.", "اقرا n واطبعه بالنظام الثنائي.", [("5", "101"), ("8", "1000"), ("1", "1")]),
    ("Even sum", "مجموع الزوجي", "Read n and print the sum of even numbers from 1 to n.", "اقرا n واطبع مجموع الأرقام الزوجية من 1 إلى n.", [("10", "30"), ("1", "0"), ("7", "12")]),
    ("Leap year", "سنة كبيسة", "Read a year. Print yes if it is a leap year, else no.", "اقرا سنة. اطبع yes إذا كبيسة، وإلا no.",
     [("2024", "yes"), ("1900", "no"), ("2000", "yes"), ("2023", "no")]),
    ("Star triangle", "مثلث نجوم", "Read n and print n lines: 1 star, 2 stars, ... n stars.", "اقرا n واطبع n أسطر: نجمة، نجمتين، ... n نجوم.",
     [("3", "*\n**\n***"), ("1", "*")]),
    ("Count a letter", "عد حرف", "First line: a word. Second line: a letter. Print how many times it appears.", "السطر الأول كلمة والثاني حرف. اطبع كم مرة يتكرر.",
     [("banana\na", "3"), ("code\nz", "0")]),
    ("Seconds to time", "ثواني إلى وقت", "Read seconds and print h:mm:ss.", "اقرا ثواني واطبعها بصيغة h:mm:ss.", [("3661", "1:01:01"), ("59", "0:00:59")]),
    ("Average", "المتوسط", "First line n, second line n numbers. Print the average with 2 decimals.", "السطر الأول n والثاني n أرقام. اطبع المتوسط بخانتين عشريتين.",
     [("3\n1 2 4", "2.33"), ("2\n10 20", "15.00")]),
]


def daily_today():
    return time.strftime("%Y-%m-%d")


def daily_pick(day):
    n = int(hashlib.sha1(day.encode()).hexdigest()[:8], 16)
    return n % len(DAILY_BANK)


def daily_check(code, lang, tests, cfg):
    """Run the solution on every test (input -> expected output). Returns [(ok, input, expected, got)] or an error string."""
    import tempfile
    d = tempfile.mkdtemp(prefix="lc_daily_")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        if lang == "cpp":
            cc = find_cxx(cfg)
            if not cc:
                return tr("No C++ compiler found - install it from Run & Build first.")
            src, exe = os.path.join(d, "main.cpp"), os.path.join(d, "main.exe" if IS_WIN else "main")
            with open(src, "w", encoding="utf-8") as f:
                f.write(code)
            cp = subprocess.run([cc, "-O1", "-std=c++17", src, "-o", exe], capture_output=True, text=True, timeout=60, creationflags=flags)
            if cp.returncode:
                return (cp.stderr or cp.stdout)[-1500:]
            cmd = [exe]
        else:
            src = os.path.join(d, "main.py")
            with open(src, "w", encoding="utf-8") as f:
                f.write(code)
            cmd = [find_python(cfg) or sys.executable, "-I", src]
        norm = lambda s: "\n".join(l.rstrip() for l in s.replace("\r\n", "\n").strip("\n").split("\n")).strip()
        out = []
        for inp, exp in tests:
            try:
                r = subprocess.run(cmd, input=inp + "\n", capture_output=True, text=True, timeout=6, creationflags=flags)
                got = r.stdout if r.returncode == 0 else (r.stdout + r.stderr)
            except subprocess.TimeoutExpired:
                got = tr("(took too long - an endless loop?)")
            out.append((norm(got) == norm(exp), inp, exp, got.strip()[-400:]))
        return out
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def pack_game(path):
    """A game project as one JSON text: text files as text, images as base64 (for publishing)."""
    import base64
    files = {}
    total = 0
    for root, dirs, fs_ in os.walk(path):
        dirs[:] = [x for x in dirs if not x.startswith(".") and x not in ("__pycache__", "build", "dist")]
        for fn in fs_:
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, path).replace("\\", "/")
            if os.path.getsize(p) > 400_000:
                continue
            with open(p, "rb") as f:
                b = f.read()
            total += len(b)
            if total > 1_000_000:
                raise ValueError(tr("The game is too big to publish (max about 1 MB)"))
            try:
                files[rel] = {"t": b.decode("utf-8")} if not fn.lower().endswith((".png", ".jpg", ".gif", ".wav", ".ogg")) else {"b": base64.b64encode(b).decode()}
            except UnicodeDecodeError:
                files[rel] = {"b": base64.b64encode(b).decode()}
    if "project.lgame" not in files:
        raise ValueError(tr("This folder is not a Legend Engine game"))
    return json.dumps({"v": 1, "files": files})


def unpack_game(content, name):
    import base64
    data = json.loads(content)
    base = os.path.join(ENGINE_DIR, re.sub(r"[^\w\- ]", "", name).strip() or "Game")
    path, i = base, 2
    while os.path.exists(path):
        path, i = "%s %d" % (base, i), i + 1
    for rel, v in data.get("files", {}).items():
        if rel.startswith("/") or ".." in rel.split("/"):
            continue
        dst = os.path.join(path, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(v["t"].encode("utf-8") if "t" in v else base64.b64decode(v.get("b", "")))
    return path


PEER_COLORS = ("#ff6b9a", "#4fc3ff", "#7ee081", "#ffb347", "#c792ea", "#5ad1e6")


DBG_STUB = r'''
import bdb, sys, json, socket, os
port, target, bps = int(sys.argv[1]), os.path.abspath(sys.argv[2]), json.loads(sys.argv[3])
sock = socket.create_connection(("127.0.0.1", port))
chan = sock.makefile("rw", encoding="utf-8")


def rep(v):
    try:
        r = repr(v)
    except Exception:
        r = "<?>"
    return r if len(r) < 300 else r[:297] + "..."


class D(bdb.Bdb):
    first = True

    def user_line(self, frame):
        if os.path.abspath(frame.f_code.co_filename) != target:
            return
        if self.first:
            self.first = False
            if bps and frame.f_lineno not in bps:
                self.set_continue()
                return
        stack = [(f.f_code.co_name, ln) for f, ln in self.get_stack(frame, None)[0] if os.path.abspath(f.f_code.co_filename) == target]
        local = {k: rep(v) for k, v in list(frame.f_locals.items())[:80] if not k.startswith("__") and not callable(v) and type(v).__name__ != "module"}
        glob = {} if frame.f_globals is frame.f_locals else {k: rep(v) for k, v in list(frame.f_globals.items())[:80]
                                                             if not k.startswith("__") and not callable(v) and type(v).__name__ != "module"}
        chan.write(json.dumps({"ev": "stop", "line": frame.f_lineno, "locals": local, "globals": glob, "stack": stack}) + "\n")
        chan.flush()
        cmd = (chan.readline() or "q").strip()
        if cmd == "n":
            self.set_next(frame)
        elif cmd == "s":
            self.set_step()
        elif cmd == "r":
            self.set_return(frame)
        elif cmd == "q":
            self.set_quit()
        else:
            self.set_continue()


d = D()
for ln in bps:
    d.set_break(target, ln)
sys.argv = [target] + sys.argv[4:]
sys.path.insert(0, os.path.dirname(target))
g = {"__name__": "__main__", "__file__": target, "__builtins__": __builtins__}
try:
    with open(target, encoding="utf-8") as f:
        code = compile(f.read(), target, "exec")
    d.run(code, g)
except bdb.BdbQuit:
    pass
finally:
    try:
        chan.write('{"ev": "end"}\n')
        chan.flush()
    except Exception:
        pass
'''

KEYWORD_DOCS = {
    "if": ("Runs the block only when the condition is true.", "ينفّذ الكتلة إذا الشرط صحيح بس."),
    "elif": ("Another condition, checked when the ones above were false.", "شرط ثاني يُفحص إذا اللي فوقه كانت خطأ."),
    "else": ("Runs when no condition above was true.", "ينفّذ إذا ولا شرط فوق كان صحيح."),
    "for": ("Repeats the block for every item: for x in items:", "يكرر الكتلة لكل عنصر: for x in items:"),
    "while": ("Repeats while the condition stays true.", "يكرر دام الشرط صحيح."),
    "def": ("Defines a function: def name(params):", "يعرّف دالة: def name(params):"),
    "return": ("Ends the function and gives back a value.", "ينهي الدالة ويرجّع قيمة."),
    "class": ("Defines a class - a blueprint for objects.", "يعرّف كلاس - قالب للكائنات."),
    "import": ("Loads a module so you can use it.", "يستدعي مكتبة عشان تستخدمها."),
    "from": ("from module import name - takes one thing from a module.", "from module import name - ياخذ شي واحد من مكتبة."),
    "try": ("Tries code; errors jump to except instead of crashing.", "يجرب الكود؛ الأخطاء تروح لـ except بدل ما يطيح."),
    "except": ("Handles an error raised in try.", "يتعامل مع الخطأ اللي صار في try."),
    "break": ("Leaves the loop right now.", "يطلع من الحلقة الحين."),
    "continue": ("Skips to the next turn of the loop.", "يتخطى للفة الجاية من الحلقة."),
    "lambda": ("A tiny one-line function: lambda x: x * 2", "دالة صغيرة بسطر: lambda x: x * 2"),
    "with": ("Opens something and closes it by itself: with open(f) as x:", "يفتح شي ويقفله لحاله: with open(f) as x:"),
    "pass": ("Does nothing - a placeholder.", "ما يسوي شي - مكان فاضي مؤقت."),
    "in": ("Checks membership or loops over items.", "يفحص إذا العنصر موجود، أو يلف على العناصر."),
    "not": ("Reverses True/False.", "يعكس True و False."),
    "and": ("True only when both sides are true.", "صحيح إذا الطرفين صحيحين."),
    "or": ("True when either side is true.", "صحيح إذا واحد منهم صحيح."),
    "None": ("Means 'no value'.", "يعني 'ما فيه قيمة'."),
    "True": ("The boolean yes.", "القيمة المنطقية صح."),
    "False": ("The boolean no.", "القيمة المنطقية خطأ."),
    "global": ("Lets a function change a variable outside it.", "يخلي الدالة تغيّر متغير برّاها."),
    "yield": ("Gives back values one at a time (a generator).", "يرجّع قيم وحدة وحدة (generator)."),
    "assert": ("Stops with an error if the condition is false.", "يوقف بخطأ إذا الشرط خطأ."),
}
CPP_DOCS = {
    "cout": ("Prints to the screen: cout << x << endl;", "يطبع على الشاشة: cout << x << endl;"),
    "cin": ("Reads input: cin >> x;", "يقرا الإدخال: cin >> x;"),
    "endl": ("Ends the line (and flushes output).", "ينهي السطر."),
    "vector": ("A list that grows: vector<int> v; v.push_back(3);", "قائمة تكبر: vector<int> v; v.push_back(3);"),
    "string": ("Text: string s = \"hi\";", "نص: string s = \"hi\";"),
    "push_back": ("Adds an item at the end of a vector.", "يضيف عنصر آخر الـ vector."),
    "size": ("How many items there are.", "كم عنصر موجود."),
    "sort": ("Sorts a range: sort(v.begin(), v.end());", "يرتب: sort(v.begin(), v.end());"),
    "map": ("Key -> value table: map<string,int> m;", "جدول مفتاح -> قيمة: map<string,int> m;"),
    "getline": ("Reads a whole line: getline(cin, s);", "يقرا سطر كامل: getline(cin, s);"),
    "int": ("Whole number type.", "نوع الرقم الصحيح."),
    "double": ("Decimal number type.", "نوع الرقم العشري."),
    "bool": ("true / false type.", "نوع صح أو خطأ."),
    "for": ("for (int i = 0; i < n; i++) { ... } repeats n times.", "for (int i = 0; i < n; i++) { ... } يكرر n مرات."),
    "while": ("Repeats while the condition is true.", "يكرر دام الشرط صحيح."),
    "if": ("Runs the block only if the condition is true.", "ينفّذ الكتلة إذا الشرط صحيح."),
    "return": ("Ends the function and returns a value.", "ينهي الدالة ويرجّع قيمة."),
    "struct": ("Groups variables into one type.", "يجمع متغيرات في نوع واحد."),
    "class": ("A type with data and functions.", "نوع فيه بيانات ودوال."),
    "max": ("The bigger of two values.", "الأكبر من قيمتين."),
    "min": ("The smaller of two values.", "الأصغر من قيمتين."),
    "abs": ("Absolute value.", "القيمة المطلقة."),
    "swap": ("Swaps two variables.", "يبدّل متغيرين."),
}


def completion_doc(ed, name, kind):
    """One or two lines that explain a completion item: signature + first line of its docs."""
    lang = ed.lang
    if lang in ("cpp", "c"):
        d = CPP_DOCS.get(name)
        return _A(*d) if d else ""
    if kind == "k":
        d = KEYWORD_DOCS.get(name)
        return _A(*d) if d else ""
    try:
        line = ed.text.get("insert linestart", "insert")
    except tk.TclError:
        line = ""
    obj = None
    m = re.search(r"([A-Za-z_][\w.]*)\.\w*$", line)
    try:
        if m:
            chain = m.group(1)
            imps = py_imports(ed.get_text())
            root = chain.split(".")[0]
            if root in imps:
                obj = resolve_dotted(imps[root] + chain[len(root):] + "." + name)
            elif root in ("str", "list", "dict", "set", "tuple", "int", "float"):
                obj = getattr(getattr(builtins, root), name, None)
        elif kind in ("b", "t"):
            obj = getattr(builtins, name, None)
    except Exception:
        obj = None
    if obj is not None:
        import inspect
        sig = ""
        try:
            sig = name + str(inspect.signature(obj))
        except (TypeError, ValueError):
            sig = name + "(…)" if callable(obj) else name
        doc = (inspect.getdoc(obj) or "").strip().split("\n")[0]
        return (sig + ("\n" + doc if doc else ""))[:260]
    try:                                                    # a function or class defined in this file
        mm = re.search(r"^[ \t]*(def|class)[ \t]+%s\b([^\n:]*):[ \t]*\n(?:[ \t]*(?:\"\"\"|''')(.*?)(?:\"\"\"|'''|\n))?" % re.escape(name),
                       ed.get_text(), re.M | re.S)
        if mm:
            return ("%s %s%s" % (mm.group(1), name, mm.group(2)) + ("\n" + mm.group(3).strip() if mm.group(3) else ""))[:260]
    except re.error:
        pass
    return ""


def lc_tree_style(th):
    """Dark/light-aware look for ttk.Treeview (the default one is a white box)."""
    st = ttk.Style()
    panel = th.get("panel", th["bg"])
    try:
        st.configure("LC.Treeview", background=panel, fieldbackground=panel, foreground=th["fg"], rowheight=24, borderwidth=0)
        st.map("LC.Treeview", background=[("selected", mix(panel, th["accent"], .35))], foreground=[("selected", th["fg"])])
        st.configure("LC.Treeview.Heading", background=th.get("panel2", panel), foreground=th.get("muted", th["fg"]), relief="flat")
    except tk.TclError:
        pass
    return "LC.Treeview"


def make_join_code():
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return "".join(random.choice(alphabet) for _ in range(6))


STR_ES = {
    "File": "Archivo", "Edit": "Editar", "View": "Ver", "Run": "Ejecutar", "AI": "IA", "Help": "Ayuda", "Tools": "Herramientas", "Build": "Compilar",
    "Stop": "Detener", "Ask AI": "Preguntar a la IA", "Settings": "Ajustes", "Home": "Inicio", "Game Engine": "Motor de juegos",
    "New Python File": "Nuevo archivo Python", "New C++ File": "Nuevo archivo C++", "New C File": "Nuevo archivo C", "Open File…": "Abrir archivo…",
    "Open Folder…": "Abrir carpeta…", "Open Recent…": "Abrir reciente…", "Save": "Guardar", "Save As…": "Guardar como…", "Save All": "Guardar todo",
    "Close Tab": "Cerrar pestaña", "Exit": "Salir", "Undo": "Deshacer", "Redo": "Rehacer", "Cut": "Cortar", "Copy": "Copiar", "Paste": "Pegar",
    "Select All": "Seleccionar todo", "Find…": "Buscar…", "Replace…": "Reemplazar…", "Go to Line…": "Ir a la línea…", "Toggle Comment": "Comentar",
    "Format Document": "Formatear documento", "Toggle Sidebar": "Barra lateral", "Toggle Bottom Panel": "Panel inferior", "Full Screen": "Pantalla completa",
    "Home Page": "Página de inicio", "Explorer": "Explorador", "Search in Files": "Buscar en archivos", "Theme…": "Tema…", "Zoom In": "Acercar",
    "Zoom Out": "Alejar", "Reset Zoom": "Restablecer zoom", "Show Terminal": "Mostrar terminal", "Show Problems": "Mostrar problemas",
    "Explain this code": "Explicar este código", "Fix errors": "Corregir errores", "Improve this code": "Mejorar este código",
    "Keyboard Shortcuts": "Atajos de teclado", "Command Palette": "Paleta de comandos", "About Legend Code": "Acerca de Legend Code",
    "Terminal": "Terminal", "Output": "Salida", "Problems": "Problemas", "Debug Console": "Consola de depuración", "Ready": "Listo",
    "Running…": "Ejecutando…", "Finished": "Terminado", "General": "General", "Appearance": "Apariencia", "Editor": "Editor", "Advanced": "Avanzado",
    "Language": "Idioma", "Interface language": "Idioma de la interfaz", "Theme": "Tema", "Font size": "Tamaño de letra", "Autosave": "Guardado automático",
    "Account & friends": "Cuenta y amigos", "Code rooms": "Salas de código", "Community": "Comunidad", "Daily challenge": "Reto diario",
    "Theme editor": "Editor de temas", "Source control (Git)": "Control de versiones (Git)", "File history…": "Historial del archivo…",
    "Restart Legend Code": "Reiniciar Legend Code", "Legend Academy": "Academia Legend", "Classroom": "Aula", "Debug": "Depurar",
    "Split editor": "Dividir editor", "Toggle breakpoint": "Punto de interrupción", "Admin panel": "Panel de administración",
    "Live preview (HTML / Markdown)": "Vista previa (HTML / Markdown)", "Take the tour again": "Repetir el recorrido",
    "Recent files": "Archivos recientes", "Recent projects": "Proyectos recientes", "Open": "Abrir", "Close": "Cerrar", "Delete": "Eliminar",
    "Rename": "Renombrar", "Cancel": "Cancelar", "Create": "Crear", "Send": "Enviar", "Clear": "Limpiar", "Search": "Buscar",
    "New file": "Nuevo archivo", "New folder": "Nueva carpeta", "Open folder": "Abrir carpeta", "Run current file": "Ejecutar archivo actual",
    "Code. Build. Create.": "Programa. Construye. Crea.", "Assistant": "Asistente", "Play": "Jugar", "Back to code": "Volver al código",
    "Automatic updates": "Actualizaciones automáticas", "Beta updates": "Versiones beta", "Live error checking": "Errores en vivo",
}
STR_FR = {
    "File": "Fichier", "Edit": "Édition", "View": "Affichage", "Run": "Exécuter", "AI": "IA", "Help": "Aide", "Tools": "Outils", "Build": "Compiler",
    "Stop": "Arrêter", "Ask AI": "Demander à l'IA", "Settings": "Paramètres", "Home": "Accueil", "Game Engine": "Moteur de jeu",
    "New Python File": "Nouveau fichier Python", "New C++ File": "Nouveau fichier C++", "New C File": "Nouveau fichier C", "Open File…": "Ouvrir un fichier…",
    "Open Folder…": "Ouvrir un dossier…", "Open Recent…": "Ouvrir récent…", "Save": "Enregistrer", "Save As…": "Enregistrer sous…", "Save All": "Tout enregistrer",
    "Close Tab": "Fermer l'onglet", "Exit": "Quitter", "Undo": "Annuler", "Redo": "Rétablir", "Cut": "Couper", "Copy": "Copier", "Paste": "Coller",
    "Select All": "Tout sélectionner", "Find…": "Rechercher…", "Replace…": "Remplacer…", "Go to Line…": "Aller à la ligne…", "Toggle Comment": "Commenter",
    "Format Document": "Formater le document", "Toggle Sidebar": "Barre latérale", "Toggle Bottom Panel": "Panneau inférieur", "Full Screen": "Plein écran",
    "Home Page": "Page d'accueil", "Explorer": "Explorateur", "Search in Files": "Rechercher dans les fichiers", "Theme…": "Thème…", "Zoom In": "Zoom avant",
    "Zoom Out": "Zoom arrière", "Reset Zoom": "Zoom par défaut", "Show Terminal": "Afficher le terminal", "Show Problems": "Afficher les problèmes",
    "Explain this code": "Expliquer ce code", "Fix errors": "Corriger les erreurs", "Improve this code": "Améliorer ce code",
    "Keyboard Shortcuts": "Raccourcis clavier", "Command Palette": "Palette de commandes", "About Legend Code": "À propos de Legend Code",
    "Terminal": "Terminal", "Output": "Sortie", "Problems": "Problèmes", "Debug Console": "Console de débogage", "Ready": "Prêt",
    "Running…": "Exécution…", "Finished": "Terminé", "General": "Général", "Appearance": "Apparence", "Editor": "Éditeur", "Advanced": "Avancé",
    "Language": "Langue", "Interface language": "Langue de l'interface", "Theme": "Thème", "Font size": "Taille du texte", "Autosave": "Enregistrement auto",
    "Account & friends": "Compte et amis", "Code rooms": "Salles de code", "Community": "Communauté", "Daily challenge": "Défi du jour",
    "Theme editor": "Éditeur de thèmes", "Source control (Git)": "Contrôle de version (Git)", "File history…": "Historique du fichier…",
    "Restart Legend Code": "Redémarrer Legend Code", "Legend Academy": "Académie Legend", "Classroom": "Classe", "Debug": "Déboguer",
    "Split editor": "Diviser l'éditeur", "Toggle breakpoint": "Point d'arrêt", "Admin panel": "Panneau d'administration",
    "Live preview (HTML / Markdown)": "Aperçu en direct (HTML / Markdown)", "Take the tour again": "Refaire la visite",
    "Recent files": "Fichiers récents", "Recent projects": "Projets récents", "Open": "Ouvrir", "Close": "Fermer", "Delete": "Supprimer",
    "Rename": "Renommer", "Cancel": "Annuler", "Create": "Créer", "Send": "Envoyer", "Clear": "Effacer", "Search": "Rechercher",
    "New file": "Nouveau fichier", "New folder": "Nouveau dossier", "Open folder": "Ouvrir un dossier", "Run current file": "Exécuter le fichier",
    "Code. Build. Create.": "Code. Construis. Crée.", "Assistant": "Assistant", "Play": "Jouer", "Back to code": "Retour au code",
    "Automatic updates": "Mises à jour automatiques", "Beta updates": "Versions bêta", "Live error checking": "Erreurs en direct",
}


def build_app(py, name, source, out, data_dir=None, windowed=False, needs=(), data_as="project", progress=None):
    """Turn a Python program (or a Legend Engine game) into a stand-alone app with PyInstaller. Returns the app's path."""
    import tempfile
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    say = progress or (lambda m: None)
    tmp = tempfile.mkdtemp(prefix="lc_export_")
    main = os.path.join(tmp, re.sub(r"\W", "_", name) + ".py")
    with open(main, "w", encoding="utf-8") as f:
        f.write(source)
    r = subprocess.run([py, "-c", "import PyInstaller"], capture_output=True, creationflags=flags)
    if r.returncode != 0 or needs:
        say(_A("Getting the app builder (one time, needs internet)…", "يجهز أداة البناء (مرة وحدة، يحتاج إنترنت)…"))
        r = subprocess.run([py, "-m", "pip", "install", "--user", "--prefer-binary", "pyinstaller"] + list(needs), capture_output=True,
                           text=True, timeout=900, creationflags=flags)
        if r.returncode != 0:
            r = subprocess.run([py, "-m", "pip", "install", "--prefer-binary", "pyinstaller"] + list(needs), capture_output=True,
                               text=True, timeout=900, creationflags=flags)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1][:200] if (r.stderr or r.stdout).strip() else "pip failed")
    say(_A("Building %s - this takes a minute or two…", "يبني %s - ياخذ دقيقة أو دقيقتين…") % name)
    os.makedirs(out, exist_ok=True)
    cmd = [py, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--name", name, "--distpath", out,
           "--workpath", os.path.join(tmp, "build"), "--specpath", tmp]
    if windowed:
        cmd.append("--windowed")
    if data_dir and os.path.isdir(data_dir) and data_as:
        for fn in os.listdir(data_dir):
            if fn in (".legend", "__pycache__", "build", "dist") or fn.startswith("."):
                continue
            p = os.path.join(data_dir, fn)
            if os.path.isfile(p) and os.path.getsize(p) > 50_000_000:
                continue
            dest = data_as if os.path.isfile(p) else os.path.join(data_as, fn)
            cmd += ["--add-data", "%s%s%s" % (p, os.pathsep, dest)]
    cmd.append(main)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, cwd=tmp, creationflags=flags)
    shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode != 0:
        raise RuntimeError(((r.stderr or "") + (r.stdout or "")).strip().splitlines()[-1][:240])
    for cand in (name + ".app", name + ".exe", name):
        if os.path.exists(os.path.join(out, cand)):
            return os.path.join(out, cand)
    return out


def pane_shown(paned, w):
    """panes() gives Tcl objects (not str) on some Tk builds, so compare names as strings."""
    try:
        return str(w) in [str(p) for p in paned.panes()]
    except tk.TclError:
        return False


def tween(key, ms, step, done=None, ease=ease_out, delay=0):
    """Module-level shortcut: runs at once when no animation clock exists (e.g. in tests)."""
    a = ANIM[0]
    if a is None:
        step(1.0)
        if done:
            done()
        return
    a.run(key, ms, step, done, ease, delay)


MAC_POPUP_STYLE = "override"         # tested on a real Mac (Tk 9): borderless, no title bar
MAC_POPUP_FOCUS = "0"
MAC_FLUSH = "idle"


def mac_flush(w):
    """macOS (Tk 9) doesn't repaint a borderless window by itself: push each change to the screen."""
    if not IS_MAC:
        return
    mode = os.environ.get("LEGEND_MACFLUSH", MAC_FLUSH)
    try:
        if mode == "idle":
            w.update_idletasks()
        elif mode == "full":
            w.update_idletasks()
    except tk.TclError:
        pass


def borderless(w):
    """Frameless window. On macOS a plain override-redirect window can't take keyboard focus, so use the native style."""
    if IS_MAC:
        style = os.environ.get("LEGEND_MACSTYLE", MAC_POPUP_STYLE)
        try:
            if style == "override":
                w.wm_overrideredirect(True)
            elif style == "help":
                w.tk.call("::tk::unsupported::MacWindowStyle", "style", w._w, "help", "none")
            else:
                w.tk.call("::tk::unsupported::MacWindowStyle", "style", w._w, "plain", "none")
            return
        except tk.TclError:
            pass
    w.wm_overrideredirect(True)


def show_window(w, x, y, dy=-8, ms=150):
    """Show a withdrawn borderless window with a short fade + slide (or immediately when animations are off).
    Expressive style: a longer drop with a small spring at the end."""
    a = ANIM[0]
    try:
        ease = ease_out
        if a is not None and a.on and a.cfg.get("anim_level") == "expressive":
            dy, ease = dy * 2.2, ease_out_back
        if IS_MAC:
            # macOS (Tk 9) leaves a freshly shown borderless window blank until it is forced to draw once;
            # then it glides the last few pixels into place (moving a window is cheap there, fading it is not)
            sy = y + (int(dy) if (a is not None and a.on) else 0)
            w.geometry("+%d+%d" % (x, sy))
            w.deiconify()
            w.lift()
            w.update_idletasks()
            w.update()
            if sy != y:
                def mstep(p):
                    w.geometry("+%d+%d" % (x, int(round(sy + (y - sy) * ease_out_quint(p)))))
                tween(("win", str(w)), max(120, ms), mstep, lambda: w.geometry("+%d+%d" % (x, y)), ease=lambda p: p)
            return
        if a is not None and a.on:
            w.attributes("-alpha", 0.0)
            w.geometry("+%d+%d" % (x, y + dy))
            w.deiconify()
            w.lift()

            def step(p):
                w.attributes("-alpha", p)
                w.attributes("-alpha", max(0.0, min(1.0, p * 1.6)))
                w.geometry("+%d+%d" % (x, y + int(dy * (1 - ease(p)))))
            tween(("win", str(w)), ms, step, lambda: (w.attributes("-alpha", 1.0), w.geometry("+%d+%d" % (x, y))), ease=lambda p: p)
        else:
            w.geometry("+%d+%d" % (x, y))
            w.deiconify()
    except tk.TclError:
        pass


class SmoothWheel:
    """Eased mouse-wheel scrolling (inertia). kind 'text' scrolls in pixels, 'canvas' by fractions.
    Rides on the shared clock, so it costs nothing while you are not scrolling."""

    def __init__(self, w, kind="text", line_px=None, bind=True):
        self.w, self.kind, self.line_px = w, kind, line_px or (lambda: 40)
        self.pending = 0.0
        self.rem = 0.0
        self.last = 0.0
        self.key = ("wheel", id(w))
        if bind:
            w.bind("<MouseWheel>", self.on_wheel, add="+")
            w.bind("<Button-4>", lambda e: self.add_lines(-3), add="+")
            w.bind("<Button-5>", lambda e: self.add_lines(3), add="+")
            try:
                w.bind("<TouchpadScroll>", self.on_touchpad, add="+")
            except tk.TclError:                  # Tk 8.6 has no such event
                pass

    def on_wheel(self, e):
        if e.state & 0x0005:                    # Shift / Control are handled elsewhere (horizontal scroll, zoom)
            return None
        k = (ANIM[0].cfg.get("scroll_lines", 3) / 3.0) if ANIM[0] else 1.0
        d = e.delta
        if IS_MAC and abs(d) < 120:              # Tk 8.6 on Mac: small raw steps
            lines = -d
        else:                                    # Windows, Linux, and Tk 9 everywhere: 120 per notch (finer on precise wheels)
            lines = -(d / 120.0) * 3
        self.add_lines(lines * k)
        return "break"

    def on_touchpad(self, e):
        """Tk 9 trackpads (Mac/Windows precision pads) send <TouchpadScroll> instead of wheel events."""
        try:
            dy = int(self.w.tk.call("tk::PreciseScrollDeltas", e.delta)[1])
        except (tk.TclError, IndexError, ValueError):
            return None
        if dy:
            self.pending -= dy
            self._apply(self.pending)
            self.pending = 0.0
        return "break"

    def add_lines(self, lines):
        self.pending += lines * self.line_px()
        a = ANIM[0]
        if a is None or not a.on or not a.cfg.get("smooth_scroll", True):
            self._apply(self.pending)
            self.pending = 0.0
            return "break"
        now = time.perf_counter()
        if self.key in a.jobs and now - self.last > 0.3:     # the clock stalled: never leave the wheel dead
            a.cancel(self.key)
        if self.key not in a.jobs:
            self.last = now
            a.run(self.key, 600000, self._step)
        return "break"

    def _step(self, p):
        now = time.perf_counter()
        dt = min(now - self.last, 0.05)
        self.last = now
        move = self.pending if abs(self.pending) < 1.2 else self.pending * (1 - math.exp(-dt / 0.10))
        total = move + self.rem
        n = int(total)
        self.rem = total - n
        if n:
            self._apply(n)
        self.pending -= move
        if abs(self.pending) < 0.4 and abs(self.rem) < 1:
            self.pending = self.rem = 0.0
            ANIM[0].cancel(self.key)

    def _apply(self, n):
        n = int(round(n))
        if not n:
            return
        try:
            self._apply_px(n)
        except tk.TclError:                      # widget gone: stop quietly instead of breaking every later scroll
            self.pending = self.rem = 0.0
            if ANIM[0] is not None:
                ANIM[0].cancel(self.key)

    def _apply_px(self, n):
        if self.kind == "text":
            self.w.yview_scroll(n, "pixels")
        else:
            top, bottom = self.w.yview()
            span = bottom - top
            if span >= 0.999:
                return
            total_px = max(self.w.winfo_height(), 1) / span
            self.w.yview_moveto(max(0.0, min(1.0 - span, top + n / total_px)))



def rr_points(x1, y1, x2, y2, r):
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2,
            x1, y2 - r, x1, y1 + r, x1, y1]


def round_rect(c, x1, y1, x2, y2, r=6, **kw):
    if r < 1.5:
        return c.create_polygon(x1, y1, x2, y1, x2, y2, x1, y2, **kw)
    return c.create_polygon(rr_points(x1, y1, x2, y2, r), smooth=True, **kw)


def draw_icon(c, name, x, y, s, col, w=1.5):
    try:
        _draw_icon(c, name, x, y, s, col, w)
    except tk.TclError:
        pass


def _draw_icon(c, name, x, y, s, col, w=1.5):
    """Tiny vector icons drawn on a canvas (no image files). (x, y) = centre, s = half size."""
    ln = dict(fill=col, width=w, capstyle="round")
    if name == "files":
        c.create_polygon(x - s * .65, y - s, x + s * .15, y - s, x + s * .65, y - s * .45, x + s * .65, y + s,
                         x - s * .65, y + s, outline=col, fill="", width=w, joinstyle="round")
        c.create_line(x + s * .15, y - s, x + s * .15, y - s * .45, x + s * .65, y - s * .45, **ln)
        c.create_line(x - s * .3, y + s * .1, x + s * .3, y + s * .1, **ln)
        c.create_line(x - s * .3, y + s * .5, x + s * .3, y + s * .5, **ln)
    elif name == "search":
        c.create_oval(x - s, y - s, x + s * .35, y + s * .35, outline=col, width=w + .3)
        c.create_line(x + s * .25, y + s * .25, x + s, y + s, fill=col, width=w + .8, capstyle="round")
    elif name == "run":
        c.create_polygon(x - s * .55, y - s * .85, x + s * .85, y, x - s * .55, y + s * .85, fill=col, outline=col,
                         joinstyle="round", width=1)
    elif name == "stop":
        round_rect(c, x - s * .7, y - s * .7, x + s * .7, y + s * .7, 2, fill=col, outline=col)
    elif name == "build":
        c.create_line(x - s * .85, y + s * .85, x + s * .15, y - s * .15, fill=col, width=w + 1.2, capstyle="round")
        c.create_polygon(x - s * .05, y - s * .95, x + s * .95, y - s * .05, x + s * .55, y + s * .35,
                         x - s * .55, y - s * .65, outline=col, fill=col, joinstyle="round")
    elif name == "ai":
        def star(cx, cy, r):
            k = r * .26
            c.create_polygon(cx, cy - r, cx + k, cy - k, cx + r, cy, cx + k, cy + k, cx, cy + r, cx - k, cy + k,
                             cx - r, cy, cx - k, cy - k, fill=col, outline=col, joinstyle="round")
        star(x - s * .15, y + s * .1, s * .85)
        star(x + s * .72, y - s * .72, s * .38)
    elif name == "gear":
        import math
        for i in range(8):
            a = i * math.pi / 4
            c.create_line(x + math.cos(a) * s * .62, y + math.sin(a) * s * .62, x + math.cos(a) * s,
                          y + math.sin(a) * s, fill=col, width=w + 1.6, capstyle="butt")
        c.create_oval(x - s * .66, y - s * .66, x + s * .66, y + s * .66, outline=col, width=w)
        c.create_oval(x - s * .25, y - s * .25, x + s * .25, y + s * .25, outline=col, width=w)
    elif name == "plus":
        c.create_line(x - s * .8, y, x + s * .8, y, **ln)
        c.create_line(x, y - s * .8, x, y + s * .8, **ln)
    elif name == "close":
        c.create_line(x - s * .65, y - s * .65, x + s * .65, y + s * .65, **ln)
        c.create_line(x - s * .65, y + s * .65, x + s * .65, y - s * .65, **ln)
    elif name in ("folder", "openfolder"):
        c.create_polygon(x - s, y - s * .6, x - s * .35, y - s * .6, x - s * .05, y - s * .3, x + s, y - s * .3,
                         x + s, y + s * .75, x - s, y + s * .75, outline=col, fill="", width=w, joinstyle="round")
    elif name == "newfile":
        c.create_polygon(x - s * .65, y - s, x + s * .15, y - s, x + s * .65, y - s * .45, x + s * .65, y + s,
                         x - s * .65, y + s, outline=col, fill="", width=w, joinstyle="round")
        c.create_line(x - s * .2, y + s * .15, x + s * .2, y + s * .15, **ln)
        c.create_line(x, y - s * .05, x, y + s * .35, **ln)
    elif name == "newfolder":
        c.create_polygon(x - s, y - s * .6, x - s * .35, y - s * .6, x - s * .05, y - s * .3, x + s, y - s * .3,
                         x + s, y + s * .75, x - s, y + s * .75, outline=col, fill="", width=w, joinstyle="round")
        c.create_line(x - s * .25, y + s * .22, x + s * .25, y + s * .22, **ln)
        c.create_line(x, y - s * .05, x, y + s * .5, **ln)
    elif name == "refresh":
        c.create_arc(x - s * .8, y - s * .8, x + s * .8, y + s * .8, start=40, extent=285, style="arc",
                     outline=col, width=w)
        c.create_polygon(x + s * .55, y - s * 1.0, x + s * .95, y - s * .3, x + s * .2, y - s * .35, fill=col,
                         outline=col)
    elif name == "home":
        c.create_polygon(x - s, y, x, y - s * .9, x + s, y, outline=col, fill="", width=w, joinstyle="round")
        c.create_polygon(x - s * .65, y - s * .1, x - s * .65, y + s * .85, x + s * .65, y + s * .85, x + s * .65,
                         y - s * .1, outline=col, fill="", width=w)
    elif name == "save":
        c.create_polygon(x - s * .8, y - s * .8, x + s * .5, y - s * .8, x + s * .8, y - s * .5, x + s * .8,
                         y + s * .8, x - s * .8, y + s * .8, outline=col, fill="", width=w, joinstyle="round")
        c.create_rectangle(x - s * .4, y + s * .1, x + s * .4, y + s * .8, outline=col, width=w)
        c.create_rectangle(x - s * .35, y - s * .8, x + s * .15, y - s * .3, outline=col, width=w)
    elif name == "open":
        c.create_polygon(x - s, y - s * .6, x - s * .35, y - s * .6, x - s * .05, y - s * .3, x + s * .7, y - s * .3,
                         x + s * .7, y, outline=col, fill="", width=w, joinstyle="round")
        c.create_polygon(x - s, y + s * .75, x - s * .6, y - s * .05, x + s, y - s * .05, x + s * .6, y + s * .75,
                         outline=col, fill="", width=w, joinstyle="round")
    elif name == "file":
        c.create_polygon(x - s * .65, y - s, x + s * .15, y - s, x + s * .65, y - s * .45, x + s * .65, y + s,
                         x - s * .65, y + s, outline=col, fill="", width=w, joinstyle="round")
    elif name == "panel":
        c.create_rectangle(x - s, y - s * .8, x + s, y + s * .8, outline=col, width=w)
        c.create_line(x - s, y + s * .2, x + s, y + s * .2, fill=col, width=w)
    elif name == "sidebar":
        c.create_rectangle(x - s, y - s * .8, x + s, y + s * .8, outline=col, width=w)
        c.create_line(x - s * .3, y - s * .8, x - s * .3, y + s * .8, fill=col, width=w)
    elif name == "trash":
        c.create_line(x - s * .8, y - s * .55, x + s * .8, y - s * .55, **ln)
        c.create_polygon(x - s * .55, y - s * .4, x + s * .55, y - s * .4, x + s * .4, y + s * .9, x - s * .4,
                         y + s * .9, outline=col, fill="", width=w, joinstyle="round")
        c.create_line(x - s * .25, y - s * .8, x + s * .25, y - s * .8, **ln)
    elif name == "chev":
        c.create_line(x - s * .6, y - s * .3, x, y + s * .35, x + s * .6, y - s * .3, joinstyle="round", **ln)
    elif name == "terminal":
        c.create_line(x - s * .8, y - s * .5, x - s * .1, y, x - s * .8, y + s * .5, joinstyle="round", **ln)
        c.create_line(x + s * .1, y + s * .6, x + s * .85, y + s * .6, **ln)
    elif name == "warn":
        c.create_polygon(x, y - s * .9, x + s, y + s * .8, x - s, y + s * .8, outline=col, fill="", width=w,
                         joinstyle="round")
        c.create_line(x, y - s * .3, x, y + s * .25, **ln)
    elif name == "bolt":
        c.create_polygon(x + s * .2, y - s, x - s * .6, y + s * .15, x - s * .05, y + s * .15, x - s * .2, y + s,
                         x + s * .6, y - s * .2, x + s * .05, y - s * .2, fill=col, outline=col, joinstyle="round")


LOGO = dict(bg="#12151C", edge="#2B3141", amber="#F2B84B", cream="#F6EBD0")


def draw_logo(c, x, y, s, glow=False, fade=1.0):
    """Legend Code mark: a dark tile with a squared-C code bracket whose lower half is the letter L.
    (x, y) = centre, s = half of the tile size. The colours are fixed - it is a brand mark, not a theme colour."""
    th = T()
    k = 2.0 * s / 480.0
    if glow:
        for i in range(14, 0, -1):
            r = s * (1 + i * .16)
            c.create_oval(x - r, y - r, x + r, y + r, fill=mix(th["bg"], th["accent"], .014 * (15 - i) * fade), outline="")
    fz = lambda col: mix(th["bg"], col, fade)
    round_rect(c, x - s, y - s, x + s, y + s, 112 * k, fill=fz(LOGO["bg"]), outline=fz(LOGO["edge"] if s >= 14 else LOGO["bg"]))
    g = 1.28 if s < 14 else 1.0                       # tiny sizes: a slightly larger glyph stays readable

    def pts(lst):
        out = []
        for px, py in lst:
            out += [x + (256 + (px - 256) * g - 256) * k, y + (256 + (py - 256) * g - 256) * k]
        return out
    c.create_polygon(pts([(140, 110), (380, 110), (346, 194), (140, 194)]), fill=fz(LOGO["cream"]), outline="")
    c.create_polygon(pts([(140, 194), (224, 194), (224, 318), (380, 318), (346, 402), (140, 402)]), fill=fz(LOGO["amber"]), outline="")


# ---- tooltip ----------------------------------------------------------------
class Tooltip:
    def __init__(self, w, text, side="below", delay=500):
        self.w, self.text, self.side, self.delay = w, text, side, delay
        self.tw = None
        self.job = None
        w.bind("<Enter>", self._enter, add="+")
        w.bind("<Leave>", self._leave, add="+")
        w.bind("<ButtonPress>", self._leave, add="+")
        w.bind("<Destroy>", self._leave, add="+")

    def _enter(self, e=None):
        self._leave()
        self.job = self.w.after(self.delay, self._show)

    def _leave(self, e=None):
        if self.job:
            try:
                self.w.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.tw is not None:
            try:
                self.tw.destroy()
            except Exception:
                pass
            self.tw = None

    def _show(self):
        self.job = None
        text = K(tr(self.text() if callable(self.text) else self.text))
        if not text:
            return
        try:
            th = T()
            tw = tk.Toplevel(self.w)
            tw.wm_overrideredirect(True)
            tw.configure(bg=th["border"])
            TLabel(tw, text=text, bg=th["pop"], fg=th["fg"], padx=9, pady=4, font=("Segoe UI" if IS_WIN else "TkDefaultFont", fs(9)),
                     justify="left").pack(padx=1, pady=1)
            if self.side == "right":
                x, y = self.w.winfo_rootx() + self.w.winfo_width() + 6, self.w.winfo_rooty() + 4
            else:
                x, y = self.w.winfo_rootx(), self.w.winfo_rooty() + self.w.winfo_height() + 6
            tw.geometry("+%d+%d" % (x, y))
            self.tw = tw
            self.w.after(250, self._watch)
        except Exception:
            self.tw = None

    def _watch(self):
        """macOS doesn't always send <Leave> (for example when a menu covers the button): hide once the pointer is away."""
        if self.tw is None:
            return
        try:
            px, py = self.w.winfo_pointerxy()
            x0, y0 = self.w.winfo_rootx(), self.w.winfo_rooty()
            inside = x0 <= px < x0 + self.w.winfo_width() and y0 <= py < y0 + self.w.winfo_height()
            if not inside or not self.w.winfo_viewable():
                self._leave()
                return
            self.w.after(250, self._watch)
        except tk.TclError:
            self._leave()


# ---- buttons ----------------------------------------------------------------
def fade_attr(w, attr, target, ms=130, ease=ease_out, paint="paint"):
    """Ease w.<attr> to `target` and repaint every frame (hover, press and active states all use this)."""
    a = getattr(w, attr)
    fn = getattr(w, paint)
    tween((attr, id(w)), ms, lambda p: (setattr(w, attr, a + (target - a) * p), fn()), ease=ease)


class IconButton(tk.Canvas):
    """Square icon button. hover / pressed / active are three eased 0..1 values, so every state change glides."""

    def __init__(self, master, icon, command, tip="", size=32, role="bar", isize=8, side="below", mark=False, hue=None):
        super().__init__(master, width=size, height=size, highlightthickness=0, bd=0, cursor="hand2")
        self.icon, self.cmd, self.size, self.role, self.isize, self.mark, self.hue = icon, command, size, role, isize, mark, hue
        self.hover = self.active = False
        self.hv = self.pr = self.ap = 0.0
        self.enabled = True
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<ButtonPress-1>", self._down)
        self.bind("<ButtonRelease-1>", self._click)
        if tip:
            Tooltip(self, tip, side=side)
        self.paint()

    def _set(self, hover):
        self.hover = hover
        fade_attr(self, "hv", 1.0 if hover else 0.0)

    def _down(self, e):
        if self.enabled:
            fade_attr(self, "pr", 1.0, 70)

    def _click(self, e):
        fade_attr(self, "pr", 0.0, 220, ease_out_quint)
        if self.enabled and 0 <= e.x < self.size and 0 <= e.y < self.size and self.cmd:
            self.cmd()

    def set_active(self, on):
        self.active = on
        fade_attr(self, "ap", 1.0 if on else 0.0, 260, ease_out_quint)

    def set_enabled(self, on):
        self.enabled = on
        self.configure(cursor="hand2" if on else "arrow")
        self.paint()

    def paint(self):
        th, s = T(), self.size
        self.delete("all")
        self.configure(bg=th[self.role])
        k = max(self.hv, self.ap) if self.enabled else 0.0
        self._imgs = []
        if not self.mark and (k > .01 or self.pr > .01):
            col = mix(th[self.role], th["hover"], k)
            if self.pr > .01:
                col = mix(col, th["accent"], .22 * self.pr)
            if th.get("glass"):
                lg_rect(self, 3, 3, s - 3, s - 3, R(9), th, tint=th["accent"] if self.pr > .01 else None,
                        tint_a=.35 * self.pr, k=k, m=3)
            else:
                aa_round_rect(self, 2, 2, s - 2, s - 2, R(9), col)
        hue = self.hue if th.get("hues") else None
        if self.mark and self.ap > .01:
            h = (s - 14) * self.ap
            self.create_rectangle(0, s / 2 - h / 2, 2, s / 2 + h / 2, fill=hue or th["accent"], outline="")
        if not self.enabled:
            col = th["dim"]
        elif hue:
            col = mix(th["muted"], hue, .45 + .55 * k)
        else:
            col = mix(th["muted"], th["fg"], k)
        draw_icon(self, self.icon, s / 2, s / 2, self.isize * (1 - .10 * self.pr), col)

    retheme = paint


class Btn(tk.Canvas):
    """Text button (optional icon). kind: ghost | primary | success | danger | outline | ai"""

    def __init__(self, master, text, command, icon=None, kind="ghost", role="bar", height=30, tip="", padx=12,
                 bold=None, minw=0, font=None):
        self.text, self.cmd, self.icon, self.kind, self.role, self.h, self.padx = tr(text), command, icon, kind, role, height, padx
        self.hover = False
        self.hv = self.pr = 0.0
        self.enabled = True
        self._minw = minw
        base = font or tkfont.nametofont("TkDefaultFont")
        self.f = tkfont.Font(family=base.cget("family"), size=int(abs(int(base.cget("size")))) or 10,
                             weight="bold" if (bold if bold is not None else kind in ("primary", "success", "ai")) else "normal")
        super().__init__(master, width=self._calc_w(), height=height, highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<ButtonPress-1>", self._down)
        self.bind("<ButtonRelease-1>", self._click)
        if tip:
            Tooltip(self, tip)
        self.paint()

    def _calc_w(self):
        w = self.padx * 2 + self.f.measure(visual(self.text)) + (22 if self.icon else 0)
        return max(w, self._minw)

    def _set(self, v):
        self.hover = v
        fade_attr(self, "hv", 1.0 if v else 0.0, 150)

    def _down(self, e):
        if self.enabled:
            fade_attr(self, "pr", 1.0, 70)

    def _click(self, e):
        fade_attr(self, "pr", 0.0, 220, ease_out_quint)
        if self.enabled and 0 <= e.x < int(self.cget("width")) and 0 <= e.y < self.h and self.cmd:
            self.cmd()

    def set_text(self, text):
        self.text = tr(text)
        self.configure(width=self._calc_w())
        self.paint()

    def set_enabled(self, on):
        self.enabled = on
        self.configure(cursor="hand2" if on else "arrow")
        self.paint()

    def _style(self, th, hot):
        """(fill, text colour, outline) for one state; '' = transparent."""
        fill, fg, outline = "", th["fg"], ""
        if self.kind == "primary":
            fill, fg = (mix(th["accent"], "#ffffff", .14) if hot else th["accent"]), th["accent_fg"]
        elif self.kind == "success":
            fill, fg = (mix(th["green"], "#ffffff", .14) if hot else th["green"]), "#06210f"
        elif self.kind == "danger":
            fill, fg, outline = (th["red"] if hot else ""), ("#ffffff" if hot else th["red"]), th["red"]
        elif self.kind == "outline":
            fill, outline = (th["hover"] if hot else ""), (th["accent"] if hot else th["border"])
        elif self.kind == "ai":
            fill, fg, outline = (mix(th[self.role], th["accent"], .18) if hot else mix(th[self.role], th["accent"], .08)), th["accent"], mix(th[self.role], th["accent"], .55)
        else:
            fill = th["hover"] if hot else ""
        if not self.enabled:
            fill, fg, outline = "", th["dim"], (th["border"] if self.kind in ("danger", "outline", "ai") else "")
        return fill, fg, outline

    def paint(self):
        th = T()
        self.delete("all")
        w, h = int(self.cget("width")), self.h
        bgc = th[self.role]
        self.configure(bg=bgc)
        k = self.hv if self.enabled else 0.0
        f0, g0, o0 = self._style(th, False)
        f1, g1, o1 = self._style(th, True) if self.enabled else (f0, g0, o0)
        fill = mix(f0 or bgc, f1 or bgc, k)
        fg = mix(g0, g1, k)
        outline = mix(o0 or bgc, o1 or bgc, k)
        if self.pr > .01:
            fill = mix(fill, "#000000" if th["dark"] or self.kind in ("primary", "success") else th["accent"], .14 * self.pr)
        self._imgs = []
        if f0 or f1 or o0 or o1 or self.pr > .01:
            gx, gy = 1 + 1.6 * (1 - k) + 1.2 * self.pr, 1 + 1.0 * (1 - k) + 0.8 * self.pr      # grows ~4% on hover, presses in
            if th.get("glass") and (f0 or f1 or self.kind == "outline"):
                coloured = self.kind in ("primary", "success", "danger", "ai")
                lg_rect(self, gx + 1, gy + 1, w - gx - 1, h - gy - 1, R(9), th, tint=fill,
                        tint_a=.86 if coloured else .5, k=k, m=3)
            else:
                aa_round_rect(self, gx, gy, w - gx, h - gy, R(9), fill, line=outline if (o0 or o1) else None)
        x = self.padx
        label = visual(self.text)
        if self.icon:
            draw_icon(self, self.icon, x + 6, h / 2, 6.5, fg, 1.4)
            x += 22
            self.create_text(x, h / 2, text=label, anchor="w", fill=fg, font=self.f)
        else:
            self.create_text(w / 2, h / 2, text=label, anchor="center", fill=fg, font=self.f)

    retheme = paint


class Chip(TLabel):
    """Small clickable status-bar / toolbar label with hover effect."""

    def __init__(self, master, text="", command=None, role="bar", font=None, padx=8, pady=2, fg="muted", tip=""):
        super().__init__(master, text=text, padx=padx, pady=pady, font=font, cursor="hand2" if command else "arrow", bd=0)
        self.role, self.cmd, self.fgkey, self.hover = role, command, fg, False
        self.hv = 0.0
        self.pinned = False
        self.fg_override = None
        self.bind("<Enter>", lambda e: self._h(True))
        self.bind("<Leave>", lambda e: self._h(False))
        self.bind("<ButtonRelease-1>", lambda e: self.cmd() if self.cmd else None)
        if tip:
            Tooltip(self, tip)
        self.retheme()

    def _h(self, v):
        self.hover = v
        a, b = self.hv, 1.0 if (v and self.cmd) else 0.0
        tween(("hv", id(self)), 130, lambda p: (setattr(self, "hv", a + (b - a) * p), self.retheme()))

    def retheme(self):
        th = T()
        k = max(self.hv if self.cmd else 0.0, 1.0 if self.pinned else 0.0)
        fg0 = self.fg_override or th[self.fgkey]
        fg1 = fg0 if self.fg_override else th["fg"]
        self.configure(bg=mix(th[self.role], th["hover"], k), fg=mix(fg0, fg1, k))


# ---- popup menu (replaces the plain native Tk menus) -----------------------------
class PopupMenu:
    """Rounded menu drawn on ONE canvas (fast to build, no widget per row) with a highlight that glides between rows.
    items: (label, shortcut, callback[, icon[, colour]])  |  None = separator.  callback None = disabled row."""
    ROW, PADX, PADY = 32, 7, 8
    KEY = "#010203"                       # Windows treats this colour as transparent -> genuinely rounded corners

    def __init__(self, app, items, x, y, minw=230, on_close=None):
        app.close_popup()
        self.app, self.on_close = app, on_close
        self.closed = False
        self.sel = -1
        self._hy = None
        th = T()
        f = app.ui_font
        items = list(items)
        has_icon = any(it is not None and len(it) > 3 and it[3] for it in items)
        left = 46 if has_icon else 20
        mw = 0
        for it in items:
            if it is not None:
                mw = max(mw, f.measure(visual(tr(it[0]))) + (f.measure(K(it[1])) + 40 if it[1] else 0))
        W = int(max(minw, mw + left + 26))
        self.rows, seps = [], []
        yy = self.PADY
        for it in items:
            if it is None:
                seps.append(yy + 4)
                yy += 9
            else:
                self.rows.append(dict(y=yy, it=it))
                yy += self.ROW
        H = int(yy + self.PADY)
        x = max(4, min(int(x), app.root.winfo_screenwidth() - W - 8))
        y = max(4, min(int(y), app.root.winfo_screenheight() - H - 12))
        w = tk.Toplevel(app.root)
        self.w = w
        w.withdraw()
        borderless(w)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        rounded = False
        br_, bg_, bb_ = _rgb(th["border"])
        key = "#%02x%02x%02x" % (br_, bg_, bb_ ^ 1)               # almost the border colour: no dark fringe on the curve
        if IS_WIN:
            try:
                w.attributes("-transparentcolor", key)
                rounded = True
            except tk.TclError:
                pass
        base = key if rounded else th["pop"]
        w.configure(bg=base)
        cv = tk.Canvas(w, width=W, height=H, highlightthickness=0, bd=0, bg=base, cursor="arrow")
        cv.pack()
        self.cv, self.W = cv, W
        cv._imgs = []
        self.hl_col = mix(th["pop"], th["accent"], .22)
        if th.get("glass"):
            aa_round_rect(cv, 0, 0, W, H, R(16) if rounded else 0, th["pop"])
            lg_rect(cv, 0, 0, W, H, R(16) if rounded else 2, th, m=0)
            lg_rect(cv, self.PADX, -300, W - self.PADX, -300 + self.ROW - 2, R(10), th, tint=th["accent"], tint_a=.30, m=0, tag="hl")
        else:
            aa_round_rect(cv, 0, 0, W, H, R(16) if rounded else 0, th["pop"], line=th["border"])
            aa_round_rect(cv, self.PADX, -300, W - self.PADX, -300 + self.ROW - 2, R(10), self.hl_col, tag="hl")
        for sy in seps:
            cv.create_line(self.PADX + 12, sy, W - self.PADX - 12, sy, fill=th["border"])
        hues = th.get("hues")
        for rw in self.rows:
            it = rw["it"]
            label, key, fn = it[0], it[1], it[2]
            icon = it[3] if len(it) > 3 else None
            hue = it[4] if len(it) > 4 else None
            cy = rw["y"] + self.ROW / 2
            if icon:
                draw_icon(cv, icon, 28, cy, 7, (hue if (hues and hue) else th["muted"]) if fn else th["dim"], 1.4)
            cv.create_text(left, cy, text=visual(tr(label)), anchor="w", fill=th["fg"] if fn else th["dim"], font=f)
            if key:
                cv.create_text(W - 20, cy, text=K(key), anchor="e", fill=th["muted"] if fn else th["dim"], font=f)
        cv.bind("<Motion>", self._motion)
        cv.bind("<ButtonRelease-1>", self._release)
        for seq, fn in (("<Up>", lambda e: self.move(-1)), ("<Down>", lambda e: self.move(1)),
                        ("<Home>", lambda e: self.move(0, "first")), ("<End>", lambda e: self.move(0, "last")),
                        ("<Return>", lambda e: self.activate(self.sel)), ("<KP_Enter>", lambda e: self.activate(self.sel)),
                        ("<Escape>", lambda e: self.close()), ("<Key>", self._typeahead)):
            w.bind(seq, fn)
        show_window(w, x, y, dy=-10, ms=200)
        app.root.after(40, self._focus)
        app.popup = self
        if IS_MAC and os.environ.get("LEGEND_MACTRACK", "1") == "1":
            app.root.after(30, self._mac_track)

    def _mac_track(self):
        """macOS may not send mouse-move events to a borderless window that isn't the active one, so the
        highlight would never follow the mouse: read the pointer ourselves while the menu is open."""
        if self.closed:
            return
        try:
            px, py = self.cv.winfo_pointerxy()
            cx, cy = px - self.cv.winfo_rootx(), py - self.cv.winfo_rooty()
            if 0 <= cx < self.W and 0 <= cy < self.cv.winfo_height():
                i = self._row_at(cy)
                if i is not None and self._enabled(i) and i != self.sel:
                    self.select(i)
            self.app.root.after(25, self._mac_track)
        except tk.TclError:
            pass

    def _focus(self):
        try:
            if IS_MAC and os.environ.get("LEGEND_MACFOCUS", MAC_POPUP_FOCUS) == "0":
                return                                   # a borderless Mac window can't be the key window: keys go via the root
            if not self.closed:
                self.w.focus_force()
        except Exception:
            pass

    def _enabled(self, i):
        return 0 <= i < len(self.rows) and self.rows[i]["it"][2] is not None

    def _row_at(self, y):
        for i, rw in enumerate(self.rows):
            if rw["y"] <= y < rw["y"] + self.ROW:
                return i
        return None

    def _motion(self, e):
        i = self._row_at(e.y)
        if i is not None and self._enabled(i):
            self.select(i)

    def _release(self, e):
        i = self._row_at(e.y)
        if i is not None:
            self.activate(i)

    def select(self, i):
        """Move the highlight (it glides from the previous row)."""
        if i == self.sel or not self._enabled(i) or self.closed:
            return
        self.sel = i
        ty = self.rows[i]["y"] + 1

        def put(yv):
            yv = int(round(yv))
            self.cv.move("hl", 0, yv - self._hy)
            self._hy = yv
            mac_flush(self.w)
        if self._hy is None:
            self._hy = -300
            put(ty)
            return
        a = self._hy
        tween(("menu-hl", id(self)), 200, lambda p: put(a + (ty - a) * p), ease=ease_out_quint)

    def move(self, d, where=None):
        idx = [i for i in range(len(self.rows)) if self._enabled(i)]
        if not idx:
            return "break"
        if where == "first" or (self.sel < 0 and d > 0):
            self.select(idx[0])
        elif where == "last" or (self.sel < 0 and d < 0):
            self.select(idx[-1])
        else:
            k = idx.index(self.sel) if self.sel in idx else 0
            self.select(idx[(k + d) % len(idx)])
        return "break"

    def _typeahead(self, e):
        ch = (e.char or "").lower()
        if ch and ch.isprintable() and not ch.isspace():
            idx = [i for i in range(len(self.rows)) if self._enabled(i)]
            order = [i for i in idx if i > self.sel] + [i for i in idx if i <= self.sel]
            for i in order:
                if tr(self.rows[i]["it"][0]).lower().startswith(ch):
                    self.select(i)
                    break

    def activate(self, i):
        if i is None or not self._enabled(i) or self.closed:
            return "break"
        fn = self.rows[i]["it"][2]
        self.close()
        self.app.root.after(14, fn)
        return "break"

    def close(self, fast=False):
        if self.closed:
            return
        self.closed = True
        if self.app.popup is self:
            self.app.popup = None
            self.app.menu_name = None
        cb, self.on_close = self.on_close, None
        if cb:
            try:
                cb()
            except Exception:
                pass
        w = self.w

        def kill():
            try:
                w.destroy()
            except Exception:
                pass
        a = ANIM[0]
        if IS_MAC:                                   # Mac: fading a window is slow there and leaves a ghost behind the next menu
            try:
                w.withdraw()
                self.app.root.update_idletasks()
            except tk.TclError:
                pass
            kill()
            return
        if fast or a is None or not a.on:
            kill()
            return
        try:
            tween(("win-out", id(self)), 120, lambda p: w.attributes("-alpha", 1.0 - p), kill, ease=ease_in)
        except tk.TclError:
            kill()


class Toasts:
    ICON = {"info": "●", "success": "✔", "error": "✖", "warn": "▲"}

    def __init__(self, app):
        self.app = app
        self.items = []

    def show(self, text, kind="info", ms=2600, action=None):
        app, th = self.app, T()
        col = {"info": th["accent"], "success": th["green"], "error": th["red"], "warn": th["yellow"]}.get(kind, th["accent"])
        f = tk.Frame(app.root, bg=th["border"])
        inner = tk.Frame(f, bg=th["pop"])
        inner.pack(padx=1, pady=1)
        tk.Frame(inner, width=4, bg=col).pack(side="left", fill="y")
        TLabel(inner, text=self.ICON.get(kind, "●"), fg=col, bg=th["pop"], font=app.ui_bold, padx=10).pack(side="left")
        TLabel(inner, text=text, fg=th["fg"], bg=th["pop"], font=app.ui_font, padx=0, pady=11, justify="left",
               wraplength=420).pack(side="left", padx=(0, 16))
        if action:
            lab = TLabel(inner, text=action[0], fg=th["accent"], bg=th["pop"], font=app.ui_bold, cursor="hand2", padx=4)
            lab.pack(side="left", padx=(0, 14))
            lab.bind("<Button-1>", lambda e, fn=action[1], f=f: (self.dismiss(f), app.root.after(10, fn)))
        bar = tk.Frame(f, height=2, bg=col)
        bar.place(relx=0.0, rely=1.0, anchor="sw", relwidth=1.0, height=2)
        for wd in (f, inner):
            wd.bind("<Button-1>", lambda e, f=f: self.dismiss(f))
        it = dict(f=f, y=0.0, xo=90.0, dying=False)
        self.items.append(it)
        if len(self.items) > 4:
            self.dismiss(self.items[0]["f"])
        self.layout(new=it)
        tween(("toast-in", id(f)), 460, lambda p: (it.__setitem__("xo", 90.0 * (1 - p)), self._place(it)), ease=spring)
        tween(("toast-t", id(f)), ms, lambda p: bar.place(relx=0.0, rely=1.0, anchor="sw", relwidth=max(0.0, 1.0 - p), height=2), ease=lambda p: p)
        app.root.after(ms, lambda f=f: self.dismiss(f))

    def _place(self, it):
        try:
            it["f"].place(relx=1.0, rely=1.0, x=-18 + int(it["xo"]), y=-int(it["y"]), anchor="se")
            it["f"].lift()
        except tk.TclError:
            pass

    def layout(self, new=None):
        """Stack from the bottom up; toasts that are already on screen glide to their new slot."""
        y = 40.0
        for it in reversed(self.items):
            try:
                it["f"].update_idletasks()
                h = it["f"].winfo_reqheight() + 8
            except tk.TclError:
                continue
            if it is new:
                it["y"] = y
                it["xo"] = 90.0 if ANIM[0] and ANIM[0].on else 0.0
                self._place(it)
            else:
                a, b = it["y"], y
                tween(("toast-y", id(it)), 320, lambda p, it=it, a=a, b=b: (it.__setitem__("y", a + (b - a) * p), self._place(it)), ease=ease_out_quint)
            y += h

    def dismiss(self, f):
        it = next((i for i in self.items if i["f"] is f), None)
        if not it or it["dying"]:
            return
        it["dying"] = True
        a = it["xo"]

        def gone():
            if it in self.items:
                self.items.remove(it)
            try:
                f.destroy()
            except tk.TclError:
                pass
            self.layout()
        tween(("toast-out", id(f)), 200, lambda p: (it.__setitem__("xo", a + (120.0 - a) * p), self._place(it)), gone, ease=ease_in)


def quick_input(app, title, label, initial="", validate=None, ok="OK"):
    """Themed one-line prompt. Returns the text, or None if cancelled."""
    th = T()
    w = tk.Toplevel(app.root)
    w.title(title)
    w.transient(app.root)
    w.resizable(False, False)
    w.configure(bg=th["pop"])
    TLabel(w, text=title, bg=th["pop"], fg=th["fg"], font=app.ui_bold, anchor="w").pack(fill="x", padx=18, pady=(16, 2))
    TLabel(w, text=label, bg=th["pop"], fg=th["muted"], font=app.ui_font, anchor="w", justify="left").pack(fill="x", padx=18)
    var = tk.StringVar(value=initial)
    e = tk.Entry(w, textvariable=var, width=44, font=app.ui_font, bg=th["panel2"], fg=th["fg"], insertbackground=th["accent"],
                 relief="flat", highlightthickness=1, highlightbackground=th["border"], highlightcolor=th["accent"])
    e.pack(fill="x", padx=18, pady=(10, 2), ipady=6)
    err = TLabel(w, text="", bg=th["pop"], fg=th["red"], font=app.ui_font, anchor="w")
    err.pack(fill="x", padx=18)
    row = tk.Frame(w, bg=th["pop"])
    row.pack(fill="x", padx=18, pady=(6, 16))
    res = {"v": None}

    def submit(ev=None):
        v = var.get().strip()
        if validate:
            msg = validate(v)
            if msg:
                err.configure(text=msg)
                return "break"
        res["v"] = v
        w.destroy()
        return "break"
    Btn(row, ok, submit, kind="primary", role="pop", height=32, padx=18).pack(side="right")
    Btn(row, "Cancel", w.destroy, kind="outline", role="pop", height=32, padx=14).pack(side="right", padx=8)
    e.bind("<Return>", submit)
    w.bind("<Escape>", lambda ev: w.destroy())
    try:
        app.root.update_idletasks()
        w.update_idletasks()
        x = app.root.winfo_rootx() + (app.root.winfo_width() - w.winfo_reqwidth()) // 2
        y = app.root.winfo_rooty() + max(60, (app.root.winfo_height() - w.winfo_reqheight()) // 3)
        w.geometry("+%d+%d" % (x, y))
        w.grab_set()
    except tk.TclError:
        pass
    e.focus_force()
    e.select_range(0, "end")
    app.root.wait_window(w)
    return res["v"]


def shorten_path(p, n=46):
    p = p.replace("\\", "/")
    return p if len(p) <= n else p[:14] + "…" + p[-(n - 15):]


def fold_ranges(text, lang):
    """{start_line: last_hidden_line} (1-based) for blocks that can be folded. Pure function."""
    out = {}
    lines = text.split("\n")
    if lang == "python":
        stack, last = [], -1
        for k, l in enumerate(lines):
            if not l.strip():
                continue
            d = len(l.expandtabs(4)) - len(l.expandtabs(4).lstrip())
            while stack and stack[-1][0] >= d:
                _, s0 = stack.pop()
                if last > s0:
                    out[s0 + 1] = last + 1
            stack.append((d, k))
            last = k
        for _, s0 in stack:
            if last > s0:
                out[s0 + 1] = last + 1
    elif lang in ("cpp", "c"):
        clean = re.sub(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'',
                       lambda m: re.sub(r"[^\n]", " ", m.group()), text, flags=re.S)
        stack = []
        for k, l in enumerate(clean.split("\n")):
            for ch in l:
                if ch == "{":
                    stack.append(k)
                elif ch == "}" and stack:
                    s0 = stack.pop()
                    if k - 1 >= s0 + 1:
                        out[s0 + 1] = k       # keep the closing-brace line visible
    return out


class Completion:
    def __init__(self, ed):
        self.ed = ed
        self.win = None
        self.lb = None
        self.items = []
        self.prefix = ""

    @property
    def visible(self):
        return self.win is not None

    def show(self, items, prefix):
        self.hide()
        t = self.ed.text
        bb = t.bbox("insert")
        if not bb:
            return
        th = self.ed.app.theme
        x = t.winfo_rootx() + bb[0]
        y = t.winfo_rooty() + bb[1] + bb[3] + 2
        w = tk.Toplevel(t)
        w.wm_overrideredirect(True)
        w.wm_geometry("+%d+%d" % (x, y))
        w.configure(bg=th["border"])
        width = min(max(max(len(n) for n, k in items), 12), 40)
        lb = tk.Listbox(w, height=min(10, len(items)), width=width + 14, bg=th["panel2"], fg=th["fg"],
                        selectbackground=th["accent"], selectforeground="#ffffff", bd=0, relief="flat",
                        highlightthickness=0, activestyle="none", font=self.ed.app.font, exportselection=False)
        lb.pack(padx=1, pady=1)
        colors = {"v": th["fg"], "f": th["fn"], "c": th["ty"], "m": th["pp"], "s": th["dc"], "k": th["kw"],
                  "b": th["bi"], "t": th["ty"], "p": th["fn"], "w": th["muted"]}
        for i, (name, kind) in enumerate(items):
            lb.insert("end", " %s  %s" % (name.ljust(width), KIND_LABEL[kind]))
            lb.itemconfigure(i, foreground=colors.get(kind, th["fg"]))
        lb.selection_set(0)
        lb.bind("<Double-Button-1>", lambda e: self.accept())
        self.doc = tk.Label(w, bg=th["panel"], fg=th["muted"], justify="left", anchor="w", font=self.ed.app.ui_font,
                            wraplength=max(260, (width + 14) * 8), padx=8, pady=4)
        self.win, self.lb, self.items, self.prefix = w, lb, items, prefix
        self._show_doc(0)
        t.after_idle(t.focus_set)

    def _show_doc(self, i):
        """Smarter completion: a short explanation of the highlighted item (signature + first line of its docs)."""
        if self.win is None or not self.items:
            return
        try:
            name, kind = self.items[i]
            txt = completion_doc(self.ed, name, kind)
        except Exception:
            txt = ""
        if txt:
            self.doc.configure(text=visual(txt))
            self.doc.pack(fill="x", padx=1, pady=(0, 1))
        else:
            self.doc.pack_forget()

    def move(self, d):
        if not self.lb:
            return
        cur = self.lb.curselection()
        i = max(0, min(len(self.items) - 1, (cur[0] if cur else 0) + d))
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(i)
        self.lb.see(i)
        self._show_doc(i)

    def accept(self):
        if not self.lb:
            return "break"
        cur = self.lb.curselection()
        name, kind = self.items[cur[0] if cur else 0]
        prefix = self.prefix
        self.hide()
        self.ed.apply_completion(name, kind, prefix)
        return "break"

    def hide(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = self.lb = None


# ----------------------------------------------------------------------------
#  Editor (one per tab)
# ----------------------------------------------------------------------------
class Editor(tk.Frame):
    def __init__(self, master, app, path=None, content="", lang=None):
        super().__init__(master)
        self.app = app
        self.path = path
        self.lang = lang or detect_lang(path)
        self.dirty = False
        self.untitled_n = None
        self.syn_line = None
        self.syn_msg = ""
        self.run_errs = set()
        self.windowed = False
        self.rev = 0
        self.fold_cands = {}
        self.folded = {}
        self._fold_n = 0
        self._hl = self._chk = self._cc = self._hlv = self._ln_job = self._fold_job = None
        self.popup = Completion(self)

        self.ln = tk.Canvas(self, width=64, highlightthickness=0, bd=0, cursor="arrow")
        self.text = tk.Text(self, wrap="none", undo=True, maxundo=-1, autoseparators=True, bd=0,
                            highlightthickness=0, padx=10, pady=8, font=app.font, insertwidth=2, spacing1=1,
                            spacing3=1)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.text.yview, style="Legend.Vertical.TScrollbar")
        self.hbar = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview, style="Legend.Horizontal.TScrollbar")
        self.text.configure(yscrollcommand=self._yscroll, xscrollcommand=self.hbar.set)
        self.ln.grid(row=0, column=0, sticky="ns")
        self.text.grid(row=0, column=1, sticky="nsew")
        self.vbar.grid(row=0, column=2, sticky="ns")
        self.hbar.grid(row=1, column=1, sticky="ew")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self.text.insert("1.0", content)
        self.text.edit_reset()
        self.text.edit_modified(False)
        self._setup_bindings()
        self.ln.bind("<Button-1>", self._gutter_click)
        self.apply_theme()
        self.apply_settings()
        self.highlight()
        self.check_python()
        self.refresh_folds()

    @property
    def tab(self):
        return " " * max(1, min(8, int(self.app.cfg.get("tab_size", 4) or 4)))

    def selected_text(self):
        t = self.text
        return t.get("sel.first", "sel.last") if t.tag_ranges("sel") else ""

    def apply_settings(self):
        """Re-read editor settings (wrap, gutter, tab width ...). Safe to call any time."""
        cfg, t = self.app.cfg, self.text
        t.configure(wrap="word" if cfg.get("word_wrap") else "none")
        if cfg.get("word_wrap"):
            self.hbar.grid_remove()
        else:
            self.hbar.grid()
        if cfg.get("line_numbers", True):
            self.ln.grid()
        else:
            self.ln.grid_remove()
        try:
            t.configure(tabs=(str(self.app.font.measure("0") * len(self.tab)),))
        except tk.TclError:
            pass
        try:
            style = cfg.get("cursor_style", "line")
            t.configure(insertwidth={"line": 2, "thick": 4, "block": max(6, self.app.font.measure("0"))}.get(style, 2),
                        insertofftime=300 if cfg.get("cursor_blink", True) else 0, insertontime=600)
            ls = int(cfg.get("line_spacing", 1))
            t.configure(spacing1=ls, spacing3=ls)
        except (tk.TclError, ValueError):
            pass
        self.on_cursor()
        self.schedule_ln()

    # ---- basics -------------------------------------------------------
    def title(self):
        rm = getattr(self, "room", None)
        if rm is not None:
            return "%s · %s" % (rm.name, getattr(rm, "label", None) or rm.path)
        if self.path:
            return os.path.basename(self.path)
        return "untitled-%d%s" % (self.untitled_n or 1, LANG_EXT.get(self.lang, ".txt"))

    def get_text(self):
        return self.text.get("1.0", "end-1c")

    def comment_token(self):
        return "// " if self.lang in ("cpp", "c") else "# "

    def set_lang(self, lang):
        self.lang = lang
        self.highlight()
        self.check_python()
        self.app.update_status()

    # ---- bindings -----------------------------------------------------
    def _setup_bindings(self):
        t = self.text

        def B(seq, fn, ctrl=True):
            """Bind a Ctrl shortcut and, on a Mac, its Command twin (Ctrl+A is the emacs 'line start' there, so skip it)."""
            t.__dict__.setdefault("_ctrl_fns", {})[seq[9:-1]] = fn
            if ctrl or not IS_MAC:
                t.bind(seq, fn)
            if IS_MAC:
                try:
                    t.bind(seq.replace("Control-", "Command-"), fn)
                except tk.TclError:
                    pass
        t.bind("<<Modified>>", self._on_modified)
        t.bind("<KeyPress>", self._on_keypress)
        self.app._ctrl_hook(t)
        t.bind("<KeyRelease>", self._on_keyrelease)
        t.bind("<Motion>", self._lint_hover, add="+")
        t.bind("<Leave>", lambda e: self._lint_tip_hide(), add="+")
        t.bind("<KeyPress>", lambda e: self._lint_tip_hide() if getattr(self, "_lt", None) is not None else None, add="+")
        t.bind("<ButtonRelease-1>", lambda e: self.on_cursor())
        t.bind("<Button-1>", lambda e: (self.popup.hide(), self.app.close_popup()))
        t.bind("<FocusOut>", lambda e: self.popup.hide())
        t.bind("<Configure>", lambda e: self.schedule_ln())
        t.bind("<Return>", self._on_return)
        t.bind("<KP_Enter>", self._on_return)
        t.bind("<Tab>", self._on_tab)
        t.bind("<BackSpace>", self._on_backspace)
        for seq in ("<Shift-Tab>", "<ISO_Left_Tab>"):
            try:
                t.bind(seq, lambda e: (self.indent_selection(-1), "break")[1])
            except tk.TclError:
                pass
        B("<Control-slash>", lambda e: (self.toggle_comment(), "break")[1])
        B("<Control-d>", lambda e: (self.duplicate_line(), "break")[1])
        B("<Control-K>", lambda e: (self.delete_line(), "break")[1])
        t.bind("<Alt-Up>", lambda e: (self.move_lines(-1), "break")[1])
        t.bind("<Alt-Down>", lambda e: (self.move_lines(1), "break")[1])
        B("<Control-a>", lambda e: (self.select_all(), "break")[1], ctrl=False)
        B("<Control-y>", lambda e: (self.redo(), "break")[1])
        B("<Control-space>", lambda e: (self.try_complete(force=True), "break")[1])
        if IS_MAC:
            t.bind("<Option-space>", lambda e: (self.try_complete(force=True), "break")[1])
        B("<Control-bracketleft>", lambda e: (self.toggle_fold(int(t.index("insert").split(".")[0])), "break")[1])
        t.bind("<Control-MouseWheel>", lambda e: (self.app.zoom(1 if e.delta > 0 else -1), "break")[1])
        t.bind("<Control-Button-4>", lambda e: (self.app.zoom(1), "break")[1])
        t.bind("<Control-Button-5>", lambda e: (self.app.zoom(-1), "break")[1])
        SmoothWheel(t, "text", lambda: self.app.font.metrics("linespace") + 2)
        for seq in RIGHT_CLICK:
            t.bind(seq, lambda e: (self.app.editor_menu(self, e), "break")[1])
        self.app.bind_shortcuts(t)

    def select_all(self):
        self.text.tag_add("sel", "1.0", "end-1c")
        self.text.mark_set("insert", "end-1c")

    def redo(self):
        try:
            self.text.edit_redo()
        except tk.TclError:
            pass

    # ---- theme --------------------------------------------------------
    def apply_theme(self):
        th = T()
        t = self.text
        t.configure(bg=th["bg"], fg=th["fg"], insertbackground=th["accent"], selectbackground=th["sel"],
                    selectforeground=th["fg"], inactiveselectbackground=th["sel"])
        self.ln.configure(bg=th["bg"])
        self.configure(bg=th["bg"])
        for tag in TAGS:
            t.tag_configure(tag, foreground=th[tag])
        t.tag_configure("cm", foreground=th["cm"], font=self.app.font_i)
        t.tag_configure("curline", background=th["cur"])
        t.tag_configure("runerr", background=th["err"])
        t.tag_configure("synerr", background=th["err"])
        for tag, col in (("lint_err", th["red"]), ("lint_warn", th["yellow"]), ("lint_hint", th.get("muted", th["fg"]))):
            try:
                t.tag_configure(tag, underline=True, underlinefg=col)
            except tk.TclError:
                t.tag_configure(tag, underline=True)
        t.tag_configure("bracket", background=th["bracket"])
        t.tag_configure("match", background=th["match"])
        t.tag_configure("matchcur", background=th["accent"], foreground=th["accent_fg"])
        for name in list(self.folded):
            t.tag_configure("fold_%d" % name, elide=True)
        t.tag_lower("curline")
        t.tag_raise("sel")
        self.schedule_ln()

    # ---- line numbers -------------------------------------------------
    def _yscroll(self, a, b):
        self.vbar.set(a, b)
        self.schedule_ln()
        if self.windowed:
            if self._hlv:
                self.after_cancel(self._hlv)
            self._hlv = self.after(80, self._highlight_visible)

    def _highlight_visible(self):
        self._hlv = None
        self.highlight()

    def schedule_ln(self):
        """Coalesce gutter redraws: at most one per idle moment."""
        if self._ln_job is None:
            self._ln_job = self.after_idle(self.redraw_ln)

    def redraw_ln(self):
        self._ln_job = None
        c, t, th = self.ln, self.text, T()
        if not self.app.cfg.get("line_numbers", True):
            return
        total = int(t.index("end-1c").split(".")[0])
        w = self.app.font.measure("0") * max(3, len(str(total))) + 44
        if int(c.cget("width")) != w:
            c.configure(width=w)
        c.delete("all")
        cur = int(t.index("insert").split(".")[0])
        starts = set(self._fold_starts())
        bps = set(self.breakpoints()) if getattr(self, "_bps", None) else set()
        height = max(t.winfo_height(), 1)
        y, prev, guard = 0, -1, 0
        while y < height and guard < 600:
            guard += 1
            try:
                idx = t.index("@0,%d" % y)
                d = t.dlineinfo(idx)
            except tk.TclError:
                break
            if not d:
                break
            ln = int(str(idx).split(".")[0])
            if ln != prev:
                prev = ln
                ty = d[1]
                col = th["ln_cur"] if ln == cur else th["ln_fg"]
                c.create_text(w - 26, ty + 1, anchor="ne", text=str(ln), fill=col, font=self.app.font)
                if ln == getattr(self, "dbg_line", None):
                    c.create_polygon(4, ty + 4, 13, ty + 9, 4, ty + 14, fill=th["yellow"], outline="")
                elif ln in bps:
                    c.create_oval(5, ty + 4, 15, ty + 14, fill="#e5484d", outline="")
                elif ln == self.syn_line:
                    c.create_oval(8, ty + 5, 16, ty + 13, fill=th["red"], outline="")
                elif ln in self.run_errs:
                    c.create_oval(8, ty + 5, 16, ty + 13, fill=th["yellow"], outline="")
                if ln in starts or ln in self.fold_cands:
                    fx, fy = w - 13, ty + 9
                    folded = ln in starts
                    fc = th["accent"] if folded else (th["muted"] if ln == cur else th["dim"])
                    if folded:
                        c.create_polygon(fx - 3, fy - 4, fx + 3, fy, fx - 3, fy + 4, fill=fc, outline=fc)
                    else:
                        c.create_polygon(fx - 4, fy - 2, fx + 4, fy - 2, fx, fy + 3, fill=fc, outline=fc)
            ny = d[1] + max(d[3], 1) + 1
            if ny <= y:                      # below the last line Tk keeps answering with that line -> stop
                break
            y = ny

    # ---- change handling ----------------------------------------------
    def _on_modified(self, e=None):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        self.rev += 1
        rm = getattr(self, "room", None)
        if rm is not None:
            rm.local_changed()
        pv = getattr(self.app, "_preview", None)
        if pv is not None and pv.ed is self:
            pv.changed(self)
        if not self.dirty:
            self.dirty = True
            self.app.tabbar.refresh()
            self.app.update_title()
        n = int(self.text.index("end-1c").split(".")[0])
        if self._hl:
            self.after_cancel(self._hl)
        self._hl = self.after(70 if n < 800 else 160, self.highlight)
        if self._chk:
            self.after_cancel(self._chk)
        self._chk = self.after(650 if n < 2500 else 1500, self.check_python)
        if self._fold_job:
            self.after_cancel(self._fold_job)
        self._fold_job = self.after(500 if n < 2500 else 1500, self.refresh_folds)
        self.schedule_ln()

    def highlight(self):
        """Colour the code. Small files are coloured whole; big files only around the visible part."""
        self._hl = None
        t = self.text
        nlines = int(t.index("end-1c").split(".")[0])
        self.windowed = nlines > FULL_HL_LINES
        if self.lang == "text":
            for tag in TAGS:
                t.tag_remove(tag, "1.0", "end")
            return
        if self.windowed:
            top = int(t.index("@0,0").split(".")[0])
            bot = int(t.index("@0,%d" % max(1, t.winfo_height())).split(".")[0])
            a_line, b_line = max(1, top - 150), min(nlines, bot + 150)
        else:
            a_line, b_line = 1, nlines
        a_idx, b_idx = "%d.0" % a_line, "%d.end" % b_line
        s = t.get(a_idx, b_idx)
        if len(s) > MAX_HL:
            return
        for tag in TAGS:
            t.tag_remove(tag, a_idx, b_idx)
        rngs = compute_ranges(s, self.lang)
        starts = line_starts(s)

        def idx(off):
            ln = bisect.bisect_right(starts, off) - 1
            return "%d.%d" % (ln + a_line, off - starts[ln])
        for tag, lst in rngs.items():
            if not lst:
                continue
            args = []
            for a, b in lst:
                args += [idx(a), idx(b)]
            for k in range(0, len(args), 4000):
                t.tag_add(tag, *args[k:k + 4000])
        t.tag_raise("sel")

    def check_python(self):
        self._chk = None
        t = self.text
        t.tag_remove("synerr", "1.0", "end")
        self.syn_line, self.syn_msg = None, ""
        if self.lang == "python" and int(t.index("end-1c").split(".")[0]) <= 6000:
            try:
                compile(self.get_text(), self.title(), "exec")
            except SyntaxError as e:
                if e.lineno:
                    self.syn_line = e.lineno
                    t.tag_add("synerr", "%d.0" % e.lineno, "%d.0" % (e.lineno + 1))
                    try:
                        c0 = max(0, (e.offset or 1) - 1)
                        t.tag_add("lint_err", "%d.%d" % (e.lineno, c0), "%d.%d" % (e.lineno, c0 + max(1, (getattr(e, "end_offset", 0) or 0) - c0 - 1)))
                    except (tk.TclError, TypeError):
                        pass
                self.syn_msg = "%s (line %s)" % (e.msg, e.lineno)
            except Exception:
                pass
        self.lint = []
        for tag in ("lint_err", "lint_warn", "lint_hint"):
            if tag != "lint_err" or not self.syn_line:
                t.tag_remove(tag, "1.0", "end")
        if self.lang == "python" and not self.syn_line and self.app.cfg.get("live_errors", True) and int(t.index("end-1c").split(".")[0]) <= 4000:
            self.lint = py_lint(self.get_text())
            self._paint_lint()
        elif self.lang in ("cpp", "c") and self.app.cfg.get("live_errors", True):
            self._cpp_check_soon()
        self.schedule_ln()
        self.app.update_status()
        self.app.update_problems_syntax(self)

    def _paint_lint(self):
        t = self.text
        for tag in ("lint_err", "lint_warn", "lint_hint"):
            if tag != "lint_err" or not self.syn_line:
                t.tag_remove(tag, "1.0", "end")
        for ln, c0, c1, kind, msg in self.lint:
            tag = {"error": "lint_err", "warning": "lint_warn"}.get(kind, "lint_hint")
            try:
                t.tag_add(tag, "%d.%d" % (ln, c0), "%d.%d" % (ln, max(c1, c0 + 1)))
            except tk.TclError:
                pass
        self.app.update_problems_syntax(self)

    def _cpp_check_soon(self):
        try:
            cc = find_cxx(self.app.cfg)
        except Exception:
            cc = shutil.which("g++") or shutil.which("clang++")
        if not cc or getattr(self, "_cpp_busy", False):
            return
        src, rev = self.get_text(), self.rev
        self._cpp_busy = True

        def work():
            res = cpp_check(src, cc)
            try:
                self.after(0, lambda: done(res))
            except (tk.TclError, RuntimeError):
                pass

        def done(res):
            self._cpp_busy = False
            if res is None or rev != self.rev:
                return
            self.lint = res
            self._paint_lint()
        threading.Thread(target=work, daemon=True).start()

    def _lint_hover(self, e):
        if getattr(self, "_lt_job", None):
            self.after_cancel(self._lt_job)
        self._lt_job = self.after(380, lambda x=e.x, y=e.y: self._lint_tip(x, y))

    def _lint_tip(self, x, y):
        self._lt_job = None
        msg = self.lint_at("@%d,%d" % (x, y))
        if not msg:
            self._lint_tip_hide()
            return
        if getattr(self, "_lt_msg", None) == msg and getattr(self, "_lt", None) is not None:
            return
        self._lint_tip_hide()
        th = T()
        try:
            tw = tk.Toplevel(self.text)
            tw.wm_overrideredirect(True)
            tw.configure(bg=th["border"])
            tk.Label(tw, text=visual(msg), bg=th["pop"], fg=th["fg"], padx=10, pady=5, wraplength=460, justify="left",
                     font=("Segoe UI" if IS_WIN else "TkDefaultFont", fs(10))).pack(padx=1, pady=1)
            tw.geometry("+%d+%d" % (self.text.winfo_rootx() + x + 12, self.text.winfo_rooty() + y + 18))
            self._lt, self._lt_msg = tw, msg
            self.after(6000, self._lint_tip_hide)
        except tk.TclError:
            self._lt = None

    def _lint_tip_hide(self):
        tw = getattr(self, "_lt", None)
        self._lt, self._lt_msg = None, None
        if tw is not None:
            try:
                tw.destroy()
            except tk.TclError:
                pass

    def lint_at(self, index):
        """Message of the live error/warning under a text index, if any."""
        try:
            ln, col = map(int, self.text.index(index).split("."))
        except (tk.TclError, ValueError):
            return None
        if self.syn_line == ln and self.syn_msg:
            return self.syn_msg
        for l, c0, c1, kind, msg in getattr(self, "lint", []):
            if l == ln and c0 <= col <= max(c1, c0 + 1):
                return msg
        return None

    def set_run_errors(self, lines):
        self.clear_run_errors()
        self.run_errs = set(lines)
        for ln in self.run_errs:
            self.text.tag_add("runerr", "%d.0" % ln, "%d.0" % (ln + 1))
        self.redraw_ln()

    def clear_run_errors(self):
        if self.run_errs:
            self.text.tag_remove("runerr", "1.0", "end")
            self.run_errs = set()
            self.redraw_ln()

    # ---- cursor -------------------------------------------------------
    def on_cursor(self):
        t, cfg = self.text, self.app.cfg
        t.tag_remove("curline", "1.0", "end")
        if cfg.get("highlight_line", True):
            t.tag_add("curline", "insert linestart", "insert lineend +1c")
        t.tag_remove("bracket", "1.0", "end")
        if cfg.get("bracket_match", True):
            win = t.get("insert-4000c", "insert+4000c")
            pos = len(t.get("insert-4000c", "insert"))
            m = match_bracket(win, pos)
            if m:
                for off in m:
                    rel = off - pos
                    t.tag_add("bracket", "insert%+dc" % rel, "insert%+dc" % (rel + 1))
        self.schedule_ln()
        self.app.update_status()

    def goto(self, line, col=1):
        self.unfold_at(line)
        self.text.mark_set("insert", "%d.%d" % (max(1, line), max(0, col - 1)))
        self.text.see("insert")
        self.text.focus_set()
        self.on_cursor()

    # ---- keyboard: pairs, indent, backspace ----------------------------
    def _on_keypress(self, e):
        p = self.popup
        if p.visible:
            if e.keysym == "Up":
                p.move(-1)
                return "break"
            if e.keysym == "Down":
                p.move(1)
                return "break"
            if e.keysym == "Escape":
                p.hide()
                return "break"
        ch = e.char
        if not ch or len(ch) != 1 or not ch.isprintable():
            return None
        t = self.text
        has_sel = bool(t.tag_ranges("sel"))
        before = t.get("insert linestart", "insert")
        after = t.get("insert", "insert lineend")
        if ch in PAIRS or ch in "\"'":
            if self.lang == "text" or not self.app.cfg.get("auto_pair", True):
                return None
            close = PAIRS.get(ch, ch)
            if has_sel:
                a = t.index("sel.first")
                sel = t.get("sel.first", "sel.last")
                t.delete("sel.first", "sel.last")
                t.insert(a, ch + sel + close)
                t.mark_set("insert", "%s+%dc" % (a, len(sel) + 2))
                return "break"
            if ch in "\"'":
                if after[:1] == ch:
                    t.mark_set("insert", "insert+1c")
                    return "break"
                if not can_pair_quote(before, after, ch):
                    return None
            else:
                nxt = after[:1]
                if nxt and not nxt.isspace() and nxt not in ")]}":
                    return None
            t.insert("insert", ch + close)
            t.mark_set("insert", "insert-1c")
            return "break"
        if ch in ")]}":
            if after[:1] == ch and not has_sel:
                t.mark_set("insert", "insert+1c")
                return "break"
            if ch == "}" and before.strip() == "" and before.endswith(" ") and self.lang in ("cpp", "c"):
                n = min(len(self.tab), len(before) - len(before.rstrip(" ")))
                t.delete("insert-%dc" % n, "insert")
        return None

    def _on_keyrelease(self, e):
        ks = e.keysym
        if ks in ("Up", "Down", "Left", "Right", "Home", "End", "Prior", "Next", "Return", "Escape"):
            if ks in ("Left", "Right", "Home", "End", "Return", "Escape"):
                self.popup.hide()
            self.on_cursor()
            return
        if len(e.char or "") == 1 and e.char.isprintable() or ks == "BackSpace":
            if self._cc:
                self.after_cancel(self._cc)
            self._cc = self.after(140, self.try_complete)
        self.on_cursor()

    def _on_return(self, e=None):
        if self.popup.visible:
            return self.popup.accept()
        t = self.text
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        before = t.get("insert linestart", "insert")
        after = t.get("insert", "insert lineend")
        ins, back = newline_indent(before, after, self.lang, self.tab)
        t.insert("insert", ins)
        if back:
            t.mark_set("insert", "insert-%dc" % back)
        t.see("insert")
        return "break"

    def _on_tab(self, e=None):
        if self.popup.visible:
            return self.popup.accept()
        t = self.text
        if t.tag_ranges("sel"):
            self.indent_selection(1)
            return "break"
        if self.try_snippet():
            return "break"
        col = int(t.index("insert").split(".")[1])
        n = len(self.tab)
        t.insert("insert", " " * (n - col % n))
        return "break"

    def _on_backspace(self, e=None):
        t = self.text
        if t.tag_ranges("sel"):
            return None
        before = t.get("insert linestart", "insert")
        after = t.get("insert", "insert lineend")
        if before and after and PAIRS.get(before[-1]) == after[0]:
            t.delete("insert-1c", "insert+1c")
            return "break"
        if before[-1:] in ("\"", "'") and after[:1] == before[-1:] and can_unpair(before):
            t.delete("insert-1c", "insert+1c")
            return "break"
        if before and before.strip() == "" and before.endswith(" "):
            n = len(before) % len(self.tab) or len(self.tab)
            n = min(n, len(before) - len(before.rstrip(" ")))
            t.delete("insert-%dc" % n, "insert")
            return "break"
        return None

    # ---- line helpers -------------------------------------------------
    def _sel_lines(self):
        t = self.text
        if t.tag_ranges("sel"):
            a, b = t.index("sel.first"), t.index("sel.last")
            l1, l2 = int(a.split(".")[0]), int(b.split(".")[0])
            if b.endswith(".0") and l2 > l1:
                l2 -= 1
            return l1, l2
        l = int(t.index("insert").split(".")[0])
        return l, l

    def _replace_lines(self, l1, l2, lines):
        t = self.text
        t.edit_separator()
        a, b = "%d.0" % l1, "%d.end" % l2
        t.delete(a, b)
        t.insert(a, "\n".join(lines))
        t.edit_separator()

    def _get_lines(self, l1, l2):
        return self.text.get("%d.0" % l1, "%d.end" % l2).split("\n")

    def indent_selection(self, direction):
        t = self.text
        had_sel = bool(t.tag_ranges("sel"))
        l1, l2 = self._sel_lines()
        lines = self._get_lines(l1, l2)
        new = indent_lines(lines, self.tab) if direction > 0 else dedent_lines(lines, self.tab)
        cur = t.index("insert")
        self._replace_lines(l1, l2, new)
        if had_sel:
            t.tag_add("sel", "%d.0" % l1, "%d.end" % l2)
        else:
            cl, cc = [int(x) for x in cur.split(".")]
            delta = len(new[0]) - len(lines[0])
            t.mark_set("insert", "%d.%d" % (cl, max(0, cc + delta)))

    def toggle_comment(self):
        if self.lang == "text":
            return
        l1, l2 = self._sel_lines()
        t = self.text
        had_sel = bool(t.tag_ranges("sel"))
        lines = self._get_lines(l1, l2)
        self._replace_lines(l1, l2, toggle_comment(lines, self.comment_token()))
        if had_sel:
            t.tag_add("sel", "%d.0" % l1, "%d.end" % l2)

    def duplicate_line(self):
        t = self.text
        if t.tag_ranges("sel"):
            s = t.get("sel.first", "sel.last")
            t.edit_separator()
            t.insert("sel.last", s)
            t.edit_separator()
            return
        l, c = [int(x) for x in t.index("insert").split(".")]
        line = t.get("%d.0" % l, "%d.end" % l)
        t.edit_separator()
        t.insert("%d.end" % l, "\n" + line)
        t.edit_separator()
        t.mark_set("insert", "%d.%d" % (l + 1, c))

    def delete_line(self):
        t = self.text
        l1, l2 = self._sel_lines()
        last = int(t.index("end-1c").split(".")[0])
        t.edit_separator()
        if l2 < last:
            t.delete("%d.0" % l1, "%d.0" % (l2 + 1))
        elif l1 > 1:
            t.delete("%d.end" % (l1 - 1), "%d.end" % l2)
        else:
            t.delete("1.0", "end-1c")
        t.edit_separator()

    def move_lines(self, d):
        t = self.text
        l1, l2 = self._sel_lines()
        last = int(t.index("end-1c").split(".")[0])
        cl, cc = [int(x) for x in t.index("insert").split(".")]
        had_sel = bool(t.tag_ranges("sel"))
        if d < 0 and l1 > 1:
            prev = self._get_lines(l1 - 1, l1 - 1)
            block = self._get_lines(l1, l2)
            self._replace_lines(l1 - 1, l2, block + prev)
            n1, n2 = l1 - 1, l2 - 1
        elif d > 0 and l2 < last:
            nxt = self._get_lines(l2 + 1, l2 + 1)
            block = self._get_lines(l1, l2)
            self._replace_lines(l1, l2 + 1, nxt + block)
            n1, n2 = l1 + 1, l2 + 1
        else:
            return
        t.mark_set("insert", "%d.%d" % (cl + (n1 - l1), cc))
        if had_sel:
            t.tag_add("sel", "%d.0" % n1, "%d.end" % n2)

    # ---- autocomplete & snippets --------------------------------------
    def try_complete(self, force=False):
        self._cc = None
        if self.lang == "text" or not self.winfo_exists():
            return
        if not force and not self.app.cfg.get("autocomplete", True):
            return
        t = self.text
        if t.tag_ranges("sel"):
            return
        before = t.get("insert linestart", "insert")
        after = t.get("insert", "insert lineend")
        cm = "#" if self.lang == "python" else "//"
        if after[:1].isalnum() or after[:1] == "_" or in_string(before) or \
                (cm in before and not re.search(r"['\"].*" + re.escape(cm), before)):
            self.popup.hide()
            return
        line = int(t.index("insert").split(".")[0])
        doc = self.get_text()
        if len(doc) > 250_000:                               # keep completion fast on huge files
            ls = doc.split("\n")
            lo = max(0, line - 2500)
            doc, line = "\n".join(ls[lo:line + 2500]), line - lo
        items, prefix = completions(self.lang, before, doc, force, line)
        if not items:
            self.popup.hide()
            return
        self.popup.show(items, prefix)

    def apply_completion(self, name, kind, prefix):
        t = self.text
        if kind == "s" and self.expand_snippet(name, len(prefix)):
            return
        if prefix:
            t.delete("insert-%dc" % len(prefix), "insert")
        t.insert("insert", name)

    def expand_snippet(self, key, delete_len):
        snips = PY_SNIPS if self.lang == "python" else CPP_SNIPS if self.lang in ("cpp", "c") else {}
        body = snips.get(key)
        if body is None:
            return False
        t = self.text
        before = t.get("insert linestart", "insert")
        base = re.match(r"[ \t]*", before).group()
        body = body.replace("\n", "\n" + base)
        pos = body.find("$0")
        tail = 0
        if pos >= 0:
            tail = len(body) - pos - 2
            body = body.replace("$0", "", 1)
        t.edit_separator()
        if delete_len:
            t.delete("insert-%dc" % delete_len, "insert")
        t.insert("insert", body)
        if tail:
            t.mark_set("insert", "insert-%dc" % tail)
        t.edit_separator()
        return True

    def try_snippet(self):
        before = self.text.get("insert linestart", "insert")
        m = re.search(r"(?:^|[\s;{(])([A-Za-z_]+)$", before)
        if not m:
            return False
        return self.expand_snippet(m.group(1), len(m.group(1)))

    def destroy(self):
        """Cancel pending timers first - a timer that fires after its widget is gone pops up a Tcl error dialog."""
        for name in ("_hl", "_chk", "_cc", "_hlv", "_ln_job", "_fold_job"):
            job = getattr(self, name, None)
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, name, None)
        super().destroy()

    # ---- code folding -----------------------------------------------------
    def _fold_starts(self):
        """Line numbers of the currently folded blocks (derived from marks, so they survive edits)."""
        out = []
        for n in list(self.folded):
            try:
                out.append(int(self.text.index("fa_%d" % n).split(".")[0]))
            except tk.TclError:
                self.folded.pop(n, None)
        return out

    def refresh_folds(self):
        self._fold_job = None
        t = self.text
        if self.lang in ("python", "cpp", "c") and int(t.index("end-1c").split(".")[0]) <= 20000:
            self.fold_cands = fold_ranges(self.get_text(), self.lang)
        else:
            self.fold_cands = {}
        for n in list(self.folded):                       # drop folds whose block no longer exists
            try:
                ln = int(t.index("fa_%d" % n).split(".")[0])
            except tk.TclError:
                self.folded.pop(n, None)
                continue
            if ln not in self.fold_cands:
                self._unfold(n)
        self.schedule_ln()

    def toggle_fold(self, line):
        for n in list(self.folded):
            if int(self.text.index("fa_%d" % n).split(".")[0]) == line:
                self._unfold(n)
                self.schedule_ln()
                return True
        end = self.fold_cands.get(line)
        if not end or end <= line:
            return False
        t = self.text
        self._fold_n += 1
        n = self._fold_n
        t.mark_set("fa_%d" % n, "%d.end" % line)
        t.mark_gravity("fa_%d" % n, "left")
        t.mark_set("fb_%d" % n, "%d.end" % end)
        t.mark_gravity("fb_%d" % n, "right")
        t.tag_configure("fold_%d" % n, elide=True)
        t.tag_add("fold_%d" % n, "fa_%d" % n, "fb_%d" % n)
        self.folded[n] = line
        cl = int(t.index("insert").split(".")[0])
        if line < cl <= end:
            t.mark_set("insert", "%d.end" % line)
        self.schedule_ln()
        return True

    def _unfold(self, n):
        t = self.text
        try:
            t.tag_remove("fold_%d" % n, "1.0", "end")
            t.tag_delete("fold_%d" % n)
            t.mark_unset("fa_%d" % n, "fb_%d" % n)
        except tk.TclError:
            pass
        self.folded.pop(n, None)

    def unfold_at(self, line):
        for n in list(self.folded):
            try:
                a = int(self.text.index("fa_%d" % n).split(".")[0])
                b = int(self.text.index("fb_%d" % n).split(".")[0])
            except tk.TclError:
                self.folded.pop(n, None)
                continue
            if a < line <= b:
                self._unfold(n)
        self.schedule_ln()

    def fold_all(self):
        for ln in sorted(self.fold_cands, reverse=True):
            if all(ln != int(self.text.index("fa_%d" % n).split(".")[0]) for n in self.folded):
                self.toggle_fold(ln)

    def unfold_all(self):
        for n in list(self.folded):
            self._unfold(n)
        self.schedule_ln()

    def breakpoints(self):
        out = set()
        for m in list(getattr(self, "_bps", set())):
            try:
                out.add(int(self.text.index(m).split(".")[0]))
            except tk.TclError:
                self._bps.discard(m)
        return sorted(out)

    def toggle_breakpoint(self, ln=None):
        if ln is None:
            ln = int(self.text.index("insert").split(".")[0])
        self.__dict__.setdefault("_bps", set())
        for m in list(self._bps):
            try:
                if int(self.text.index(m).split(".")[0]) == ln:
                    self.text.mark_unset(m)
                    self._bps.discard(m)
                    self.redraw_ln()
                    return
            except tk.TclError:
                self._bps.discard(m)
        name = "bp%d_%d" % (ln, int(time.time() * 1000) % 100000)
        self.text.mark_set(name, "%d.0" % ln)
        self.text.mark_gravity(name, "left")
        self._bps.add(name)
        self.redraw_ln()

    def _gutter_click(self, e):
        t = self.text
        try:
            ln = int(str(t.index("@0,%d" % max(0, e.y))).split(".")[0])
        except tk.TclError:
            return
        if e.x >= int(self.ln.cget("width")) - 24 and self.toggle_fold(ln):
            return
        if e.x < 22:                                           # the left edge of the gutter toggles a breakpoint
            self.toggle_breakpoint(ln)
            return
        t.tag_remove("sel", "1.0", "end")
        t.tag_add("sel", "%d.0" % ln, "%d.0" % (ln + 1))
        t.mark_set("insert", "%d.0" % ln)
        t.focus_set()
        self.on_cursor()

    # ---- formatting ---------------------------------------------------------
    def format_document(self):
        """Light, safe clean-up: leading tabs -> spaces, trailing spaces removed, one final newline."""
        t = self.text
        old = self.get_text()
        lines = [re.sub(r"^\t+", lambda m: self.tab * len(m.group()), l.rstrip()) for l in old.split("\n")]
        while len(lines) > 1 and lines[-1] == "":
            lines.pop()
        new = "\n".join(lines) + "\n"
        if new == old:
            return 0
        cl, cc = [int(x) for x in t.index("insert").split(".")]
        top = t.yview()[0]
        t.edit_separator()
        t.delete("1.0", "end-1c")
        t.insert("1.0", new)
        t.edit_separator()
        t.mark_set("insert", "%d.%d" % (cl, cc))
        t.yview_moveto(top)
        return sum(1 for a, b in zip(old.split("\n"), new.split("\n")) if a != b)


def can_unpair(before):
    return len(before) < 2 or before[-2:-1] != before[-1:]



# ----------------------------------------------------------------------------
#  Form widgets: entry style, switch, select
# ----------------------------------------------------------------------------
def style_entry(e, role="panel2"):
    th = T()
    e.configure(bg=th[role], fg=th["fg"], insertbackground=th["accent"], relief="flat", bd=0, highlightthickness=1,
                highlightbackground=th["border"], highlightcolor=th["accent"], selectbackground=th["sel"],
                selectforeground=th["fg"])
    try:
        e.configure(disabledbackground=th["panel"], disabledforeground=th["dim"])
    except tk.TclError:
        pass


class Switch(tk.Canvas):
    """Modern on/off toggle."""

    def __init__(self, master, value=False, command=None, role="pop"):
        super().__init__(master, width=40, height=22, highlightthickness=0, bd=0, cursor="hand2")
        self.value, self.cmd, self.role = bool(value), command, role
        self.pos = 1.0 if self.value else 0.0
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self.paint()

    def get(self):
        return self.value

    def set(self, v):
        self.value = bool(v)
        self.pos = 1.0 if self.value else 0.0
        self.paint()

    def toggle(self):
        self.value = not self.value
        a, b = self.pos, 1.0 if self.value else 0.0
        tween(("sw", id(self)), 180, lambda p: (setattr(self, "pos", a + (b - a) * p), self.paint()))
        if self.cmd:
            self.cmd(self.value)

    def paint(self):
        th = T()
        self.delete("all")
        self.configure(bg=th[self.role])
        k = self.pos
        self._imgs = []
        aa_round_rect(self, 1, 2, 39, 20, 9 if SHAPE["k"] > .5 else R(9), mix(th["border"], th["accent"], k))
        x = 11 + 18 * k
        if SHAPE["k"] > .5:
            aa_circle(self, x, 11, 7, mix(th["muted"], th["accent_fg"], k))
        else:
            aa_round_rect(self, x - 7, 4, x + 7, 18, R(7), mix(th["muted"], th["accent_fg"], k))

    retheme = paint


class Select(tk.Frame):
    """Drop-down made of our own PopupMenu (so it matches the rest of the UI)."""

    def __init__(self, master, app, options, value, command=None, width=22, role="panel2"):
        super().__init__(master, bd=0, highlightthickness=1, cursor="hand2")
        self.app, self.options, self.value, self.cmd, self.role = app, list(options), value, command, role
        self.lab = TLabel(self, text=str(value), anchor="w", font=app.ui_font, width=width, padx=10, pady=5, cursor="hand2")
        self.lab.pack(side="left", fill="x", expand=True)
        self.chev = tk.Canvas(self, width=26, height=26, highlightthickness=0, bd=0, cursor="hand2")
        self.chev.pack(side="right")
        for wd in (self, self.lab, self.chev):
            wd.bind("<ButtonRelease-1>", lambda e: self.open())
            wd._menu_trigger = True
        self.paint()

    def get(self):
        return self.value

    def set(self, v):
        self.value = v
        self.lab.configure(text=str(v))

    def open(self):
        items = [(("✓  " if o == self.value else "     ") + tr(str(o)), "", lambda o=o: self._pick(o)) for o in self.options]
        PopupMenu(self.app, items, self.winfo_rootx(), self.winfo_rooty() + self.winfo_height() + 2, minw=self.winfo_width())

    def _pick(self, o):
        self.set(o)
        if self.cmd:
            self.cmd(o)

    def paint(self):
        th = T()
        self.configure(bg=th[self.role], highlightbackground=th["border"], highlightcolor=th["border"])
        self.lab.configure(bg=th[self.role], fg=th["fg"])
        self.chev.configure(bg=th[self.role])
        self.chev.delete("all")
        draw_icon(self.chev, "chev", 13, 13, 5, th["muted"])

    retheme = paint


# ----------------------------------------------------------------------------
#  Find / Replace bar (sits above the editor)
# ----------------------------------------------------------------------------
class ToggleChip(TLabel):
    def __init__(self, master, text, command, tip=""):
        super().__init__(master, text=text, padx=7, pady=3, cursor="hand2", bd=0)
        self.on, self.cmd, self.hover = False, command, False
        self.hv = 0.0
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self.bind("<Enter>", lambda e: self._h(True))
        self.bind("<Leave>", lambda e: self._h(False))
        if tip:
            Tooltip(self, tip)
        self.retheme()

    def _h(self, v):
        self.hover = v
        a, b = self.hv, 1.0 if v else 0.0
        tween(("hv", id(self)), 130, lambda p: (setattr(self, "hv", a + (b - a) * p), self.retheme()))

    def toggle(self):
        self.on = not self.on
        self.retheme()
        self.cmd()

    def retheme(self):
        th = T()
        if self.on:
            self.configure(bg=mix(th["panel"], th["accent"], .28), fg=th["accent"])
        else:
            self.configure(bg=mix(th["panel"], th["hover"], self.hv), fg=mix(th["muted"], th["fg"], self.hv))


class FindBar(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.fv, self.rv = tk.StringVar(), tk.StringVar()
        self.cnt = tk.StringVar(value="")
        self.matches = []
        self.shown = False
        self.replace_mode = False
        self._job = None
        f = app.ui_font
        self.row1 = tk.Frame(self)
        self.row2 = tk.Frame(self)
        self.row1.pack(fill="x", padx=10, pady=(8, 3))
        self.fe = tk.Entry(self.row1, textvariable=self.fv, width=30, font=f)
        self.fe.pack(side="left", fill="x", expand=True, ipady=4)
        self.chips = [ToggleChip(self.row1, "Aa", self._opt_changed, "Match case"),
                      ToggleChip(self.row1, "W", self._opt_changed, "Whole word"),
                      ToggleChip(self.row1, ".*", self._opt_changed, "Regular expression")]
        for c in self.chips:
            c.pack(side="left", padx=(5, 0))
        self.cl = TLabel(self.row1, textvariable=self.cnt, font=f, width=11, anchor="e")
        self.cl.pack(side="left", padx=(8, 4))
        self.bp = Chip(self.row1, "↑", lambda: self.step(-1), role="panel", font=app.ui_bold, padx=8, tip="Previous (Shift+Enter)")
        self.bn = Chip(self.row1, "↓", lambda: self.step(1), role="panel", font=app.ui_bold, padx=8, tip="Next (Enter)")
        self.bx = Chip(self.row1, "✕", self.hide, role="panel", font=f, padx=8, tip="Close (Esc)")
        for c in (self.bp, self.bn, self.bx):
            c.pack(side="left")
        self.re_ = tk.Entry(self.row2, textvariable=self.rv, width=30, font=f)
        self.re_.pack(side="left", fill="x", expand=True, ipady=4)
        self.br = Btn(self.row2, "Replace", self.replace_one, kind="outline", role="panel", height=28, padx=10)
        self.ba = Btn(self.row2, "Replace all", self.replace_all, kind="outline", role="panel", height=28, padx=10)
        self.br.pack(side="left", padx=(8, 0))
        self.ba.pack(side="left", padx=(6, 0))
        self.line = tk.Frame(self, height=1)
        self.line.pack(side="bottom", fill="x")
        self.fv.trace_add("write", lambda *a: self._soon())
        self.fe.bind("<Return>", lambda e: (self.step(1), "break")[1])
        self.fe.bind("<Shift-Return>", lambda e: (self.step(-1), "break")[1])
        self.fe.bind("<Escape>", lambda e: self.hide())
        self.re_.bind("<Return>", lambda e: (self.replace_one(), "break")[1])
        self.re_.bind("<Escape>", lambda e: self.hide())
        self.retheme()

    @property
    def case(self):
        return self.chips[0].on

    @property
    def word(self):
        return self.chips[1].on

    @property
    def regex(self):
        return self.chips[2].on

    def retheme(self):
        th = T()
        for w in (self, self.row1, self.row2):
            w.configure(bg=th["panel"])
        self.line.configure(bg=th["border"])
        self.cl.configure(bg=th["panel"], fg=th["muted"])
        for e in (self.fe, self.re_):
            style_entry(e)
        for c in self.chips + [self.bp, self.bn, self.bx]:
            c.retheme()
        for b in (self.br, self.ba):
            b.retheme()

    def show(self, replace=False):
        self.replace_mode = replace
        if not self.shown:
            self.pack(side="top", fill="x", before=self.app.host)
            self.shown = True
        if replace:
            self.row2.pack(fill="x", padx=10, pady=(0, 8), before=self.line)
        else:
            self.row2.pack_forget()
        ed = self.app.cur
        if ed and ed.text.tag_ranges("sel"):
            sel = ed.text.get("sel.first", "sel.last")
            if "\n" not in sel and sel.strip():
                self.fv.set(sel)
        self.fe.focus_set()
        self.fe.select_range(0, "end")
        self.refresh_matches()

    def hide(self):
        if self.shown:
            self.pack_forget()
            self.shown = False
        ed = self.app.cur
        if ed:
            ed.text.tag_remove("match", "1.0", "end")
            ed.text.tag_remove("matchcur", "1.0", "end")
            ed.text.focus_set()
        return "break"

    def _opt_changed(self):
        self.refresh_matches()

    def _soon(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(110, self.refresh_matches)

    def _pattern(self):
        q = self.fv.get()
        if not q:
            return None
        try:
            body = q if self.regex else re.escape(q)
            if self.word and (self.regex or (q[0].isalnum() or q[0] == "_") and (q[-1].isalnum() or q[-1] == "_")):
                body = r"\b(?:%s)\b" % body
            return re.compile(body, 0 if self.case else re.I)
        except re.error:
            return None

    def refresh_matches(self):
        self._job = None
        ed = self.app.cur
        if not ed or not self.shown:
            return
        t = ed.text
        t.tag_remove("match", "1.0", "end")
        t.tag_remove("matchcur", "1.0", "end")
        self.matches = []
        pat = self._pattern()
        if not pat:
            self.cnt.set("")
            return
        s = ed.get_text()
        starts = line_starts(s)
        args = []
        for m in pat.finditer(s):
            if m.end() == m.start():
                continue
            self.matches.append((m.start(), m.end()))
            args += [off2idx(starts, m.start()), off2idx(starts, m.end())]
            if len(self.matches) >= 5000:
                break
        for k in range(0, len(args), 4000):
            t.tag_add("match", *args[k:k + 4000])
        t.tag_raise("sel")
        self.cnt.set("%d found" % len(self.matches) if self.matches else "No results")

    def step(self, d):
        ed = self.app.cur
        if not ed:
            return
        self.refresh_matches()
        if not self.matches:
            return
        t = ed.text
        cur = len(t.get("1.0", "insert"))
        if d > 0:
            nxt = next((m for m in self.matches if m[0] >= cur), self.matches[0])
        else:
            if t.tag_ranges("sel"):
                cur = len(t.get("1.0", "sel.first"))
            nxt = next((m for m in reversed(self.matches) if m[1] <= cur), self.matches[-1])
        starts = line_starts(ed.get_text())
        a, b = off2idx(starts, nxt[0]), off2idx(starts, nxt[1])
        ed.unfold_at(int(a.split(".")[0]))
        t.tag_remove("matchcur", "1.0", "end")
        t.tag_add("matchcur", a, b)
        t.tag_remove("sel", "1.0", "end")
        t.tag_add("sel", a, b)
        t.mark_set("insert", b)
        t.see(a)
        ed.schedule_ln()
        self.cnt.set("%d of %d" % (self.matches.index(nxt) + 1, len(self.matches)))

    def replace_one(self):
        ed = self.app.cur
        pat = self._pattern()
        if not ed or not pat:
            return
        t = ed.text
        if t.tag_ranges("sel"):
            sel = t.get("sel.first", "sel.last")
            m = pat.fullmatch(sel)
            if m:
                try:
                    rep = m.expand(self.rv.get()) if self.regex else self.rv.get()
                except (re.error, IndexError) as e:
                    self.app.toast("Bad replacement: %s" % e, "error")
                    return
                t.edit_separator()
                a = t.index("sel.first")
                t.delete("sel.first", "sel.last")
                t.insert(a, rep)
                t.edit_separator()
        self.step(1)

    def replace_all(self):
        ed = self.app.cur
        pat = self._pattern()
        if not ed or not pat:
            return
        s = ed.get_text()
        try:
            new, n = pat.subn((lambda m: m.expand(self.rv.get())) if self.regex else (lambda m: self.rv.get()), s)
        except (re.error, IndexError) as e:
            self.app.toast("Bad replacement: %s" % e, "error")
            return
        if n:
            t = ed.text
            cur = t.index("insert")
            t.edit_separator()
            t.delete("1.0", "end-1c")
            t.insert("1.0", new)
            t.edit_separator()
            t.mark_set("insert", cur)
        self.refresh_matches()
        self.cnt.set("%d replaced" % n)
        self.app.toast("%d replacement%s" % (n, "" if n == 1 else "s"), "success" if n else "info")


# ----------------------------------------------------------------------------
#  Tab strip
# ----------------------------------------------------------------------------
class TabStrip(tk.Frame):
    H = 38

    def __init__(self, master, app):
        super().__init__(master, height=self.H)
        self.app = app
        self.pack_propagate(False)
        self.right = tk.Frame(self)
        self.right.pack(side="right", fill="y")
        self.list_btn = IconButton(self.right, "chev", self._list_menu, "Open files", size=30, role="act", isize=6)
        self.list_btn.pack(side="left", pady=4)
        self.list_btn._menu_trigger = True
        self.plus = IconButton(self.right, "plus", lambda: app.new_file(), "New file (Ctrl+N)", size=30, role="act", isize=6)
        self.plus.pack(side="left", padx=(0, 6), pady=4)
        self.canvas = tk.Canvas(self, height=self.H, highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas)
        self.win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw", height=self.H)
        self.ind = tk.Frame(self.inner, height=2)
        self._ind_pos = None
        self.home_tab = None
        self.inner.bind("<Configure>", lambda e: self._sync())
        self.canvas.bind("<Configure>", lambda e: self._sync())
        for wd in (self.canvas, self.inner):
            wd.bind("<MouseWheel>", self._wheel)
            wd.bind("<Button-4>", lambda e: self.canvas.xview_scroll(-2, "units"))
            wd.bind("<Button-5>", lambda e: self.canvas.xview_scroll(2, "units"))
        self.tabs = {}

    def _wheel(self, e):
        self.canvas.xview_scroll(-2 if e.delta > 0 else 2, "units")

    def _sync(self):
        try:
            bbox = (0, 0, self.inner.winfo_reqwidth(), self.H)
            self.canvas.configure(scrollregion=bbox)
        except tk.TclError:
            pass

    def retheme(self):
        th = T()
        self.configure(bg=th["act"])
        self.right.configure(bg=th["act"])
        self.canvas.configure(bg=th["act"])
        self.list_btn.retheme()
        self.plus.retheme()
        self.refresh()

    def _list_menu(self):
        app = self.app
        items = [(("●  " if e.dirty else "     ") + e.title(), "", lambda e=e: app.switch_to(e)) for e in app.editors]
        if not items:
            items = [("No open files", "", None)]
        PopupMenu(app, items, self.list_btn.winfo_rootx() - 180, self.list_btn.winfo_rooty() + self.list_btn.winfo_height() + 2)

    def refresh(self):
        app, th = self.app, T()
        for w in self.inner.winfo_children():
            if w is not self.ind:
                w.destroy()
        self.inner.configure(bg=th["act"])
        self.canvas.configure(bg=th["act"])
        self.tabs = {}
        self._make_tab("Home", None, app.home_visible or not app.editors, None)
        for ed in app.editors:
            self._make_tab(ed.title(), ed, ed is app.cur and not app.home_visible, ed.dirty)
        self.after_idle(self._reveal)
        self.after_idle(self._move_ind)

    def _move_ind(self):
        """Glide the accent line under the active tab (one persistent frame, so it can slide between tabs)."""
        app = self.app
        try:
            target = self.home_tab if (app.home_visible or app.cur not in self.tabs) else self.tabs[app.cur]
            if target is None:
                return
            self.update_idletasks()
            x, w = target.winfo_x(), target.winfo_width()
            self.ind.configure(bg=T()["accent"])
        except tk.TclError:
            return
        old = self._ind_pos
        self._ind_pos = (x, w)

        def put(px, pw):
            self.ind.place(x=int(px), y=0, width=max(int(pw), 1), height=2)
            self.ind.lift()
        if old is None:
            put(x, w)
            return
        ox, ow = old
        tween(("ind", id(self)), 260, lambda p: put(ox + (x - ox) * p, ow + (w - ow) * p), ease=ease_in_out)

    def _lang_color(self, ed):
        th = T()
        return {"python": th["bi"], "cpp": th["kw"], "c": th["cyan"]}.get(ed.lang, th["muted"])

    def _make_tab(self, title, ed, active, dirty):
        app, th = self.app, T()
        bg = th["bg"] if active else th["act"]
        f = tk.Frame(self.inner, bg=bg, cursor="hand2")
        f.pack(side="left", fill="y", padx=(0, 1))
        tk.Frame(f, height=2, bg=bg).pack(side="top", fill="x")
        body = tk.Frame(f, bg=bg)
        body.pack(fill="both", expand=True)
        widgets = [f, body]
        if ed is None:                                      # the Home tab
            self.home_tab = f
            ic = tk.Canvas(body, width=22, height=22, highlightthickness=0, bd=0, bg=bg, cursor="hand2")
            draw_icon(ic, "home", 11, 12, 6, th["accent"] if active else th["muted"], 1.4)
            ic.pack(side="left", padx=(12, 0), pady=(4, 0))
            widgets.append(ic)
            lab = TLabel(body, text="Home", bg=bg, fg=th["fg"] if active else th["muted"], font=app.ui_font, padx=6, pady=6, cursor="hand2")
            lab.pack(side="left", padx=(0, 12))
            widgets.append(lab)
            for w in widgets:
                w.bind("<Button-1>", lambda e: app.show_home())
            return
        dot = tk.Canvas(body, width=18, height=22, highlightthickness=0, bd=0, bg=bg, cursor="hand2")
        dot.create_oval(5, 8, 13, 16, fill=self._lang_color(ed), outline="")
        dot.pack(side="left", padx=(8, 0), pady=(4, 0))
        lab = TLabel(body, text=title, bg=bg, fg=th["fg"] if active else th["muted"], font=app.ui_font, padx=4, pady=6, cursor="hand2")
        lab.pack(side="left")
        x = TLabel(body, text="●" if dirty else "✕", bg=bg, fg=th["accent"] if dirty else th["dim"], font=app.ui_font, padx=8, cursor="hand2")
        x.pack(side="left", padx=(0, 4))
        x.bind("<Enter>", lambda e, x=x: x.configure(text="✕", fg=th["red"]))
        x.bind("<Leave>", lambda e, x=x, d=dirty: x.configure(text="●" if d else "✕", fg=th["accent"] if d else th["dim"]))
        x.bind("<Button-1>", lambda e, ed=ed: app.close_tab(ed))
        for w in (f, body, dot, lab):
            w.bind("<Button-1>", lambda e, ed=ed: app.switch_to(ed))
            w.bind(MIDDLE_CLICK, lambda e, ed=ed: app.close_tab(ed))
            for seq in RIGHT_CLICK:
                w.bind(seq, lambda e, ed=ed: app.tab_menu(ed, e))
        if not active:
            def hov(on, w=body, ws=(f, body, dot, lab, x)):
                for q in ws:
                    try:
                        q.configure(bg=th["panel"] if on else th["act"])
                    except tk.TclError:
                        pass
            for w in (f, body, dot, lab):
                w.bind("<Enter>", lambda e, h=hov: h(True), add="+")
                w.bind("<Leave>", lambda e, h=hov: h(False), add="+")
        self.tabs[ed] = f

    def _reveal(self):
        """Scroll so the active tab is fully visible."""
        try:
            app = self.app
            if app.home_visible or app.cur not in self.tabs:
                return
            f = self.tabs[app.cur]
            self.update_idletasks()
            total = max(self.inner.winfo_reqwidth(), 1)
            x1, x2 = f.winfo_x(), f.winfo_x() + f.winfo_width()
            lo, hi = self.canvas.xview()
            vis_a, vis_b = lo * total, hi * total
            if x1 < vis_a:
                self.canvas.xview_moveto(max(0, (x1 - 8) / total))
            elif x2 > vis_b:
                self.canvas.xview_moveto(min(1, (x2 - (hi - lo) * total + 8) / total))
        except tk.TclError:
            pass


# ----------------------------------------------------------------------------
#  Explorer (sidebar)
# ----------------------------------------------------------------------------
def make_tree_icons(th):
    try:
        return _make_tree_icons(th)
    except tk.TclError:
        blank = tk.PhotoImage(width=16, height=16)
        return {k: blank for k in ("folder", "folder_open", "file", "py", "cpp", "c", "h", "json", "txt")}


def _make_tree_icons(th):
    """16x16 file/folder icons built from coloured rectangles (no image files needed)."""
    def blank():
        return tk.PhotoImage(width=16, height=16)

    def box(im, col, x1, y1, x2, y2):
        im.put(col, to=(x1, y1, x2, y2))
    icons = {}
    fol, fol2 = th["accent"], mix(th["accent"], "#ffffff", .25)
    im = blank()
    box(im, mix(fol, th["side"], .25), 1, 3, 7, 5)
    box(im, fol, 1, 5, 15, 13)
    icons["folder"] = im
    im = blank()
    box(im, mix(fol, th["side"], .25), 1, 3, 7, 5)
    box(im, mix(fol, th["side"], .45), 1, 5, 14, 8)
    box(im, fol2, 3, 7, 16, 13)
    icons["folder_open"] = im
    pg = mix(th["side"], th["fg"], .30)
    for key, col in (("file", th["muted"]), ("py", th["bi"]), ("cpp", th["kw"]), ("c", th["cyan"]), ("h", th["ty"]),
                     ("json", th["yellow"]), ("txt", th["muted"])):
        im = blank()
        box(im, pg, 3, 1, 13, 15)
        box(im, mix(pg, th["side"], .5), 9, 1, 13, 5)
        box(im, col, 5, 8, 11, 10)
        box(im, col, 5, 11, 9, 13)
        icons[key] = im
    return icons


FILE_KIND = {".py": "py", ".pyw": "py", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "h", ".h": "h", ".c": "c",
             ".json": "json", ".txt": "txt", ".md": "txt"}


class Explorer(tk.Frame):
    SKIP = {".git", "__pycache__", "node_modules", ".idea", ".vscode", ".venv", "venv", ".mypy_cache", ".pytest_cache"}

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.paths, self.kinds, self.by_path = {}, {}, {}
        self.root_path = None
        self.icons = {}
        f = app.ui_font
        self.head = tk.Frame(self)
        self.head.pack(fill="x")
        self.title = TLabel(self.head, text="Explorer", font=app.ui_bold, anchor="w", padx=14, pady=10)
        self.title.pack(side="left")
        self.btns = []
        for icon, tip, cmd in (("openfolder", "Open folder", app.open_folder), ("refresh", "Refresh", self.refresh),
                               ("newfolder", "New folder", lambda: self.new_folder()), ("newfile", "New file", lambda: self.new_file())):
            b = IconButton(self.head, icon, cmd, tip, size=28, role="side", isize=6)
            b.pack(side="right", padx=(0, 2), pady=4)
            self.btns.append(b)
        self.body = tk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(self.body, show="tree", selectmode="browse", style="Legend.Treeview")
        self.sb = ttk.Scrollbar(self.body, orient="vertical", command=self.tree.yview, style="Legend.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=self.sb.set)
        self.empty = tk.Frame(self.body)
        self.empty_l = TLabel(self.empty, text="No folder open", font=app.ui_bold, pady=4)
        self.empty_l.pack(pady=(40, 2))
        self.empty_s = TLabel(self.empty, text="Open a folder to browse and\nmanage its files here.", font=f, justify="center")
        self.empty_s.pack()
        self.empty_b = Btn(self.empty, "Open Folder", app.open_folder, icon="openfolder", kind="primary", role="side", height=34, padx=16)
        self.empty_b.pack(pady=16)
        self.tree.bind("<<TreeviewOpen>>", self._expand)
        self.tree.bind("<ButtonRelease-1>", self._click)
        self.tree.bind("<Return>", self._activate)
        self.tree.bind("<F2>", lambda e: self.rename())
        self.tree.bind("<Delete>", lambda e: self.delete())
        for seq in RIGHT_CLICK:
            self.tree.bind(seq, self._menu)
        self._show_empty(True)
        self.retheme()

    def _show_empty(self, on):
        if on:
            self.tree.pack_forget()
            self.sb.pack_forget()
            self.empty.pack(fill="both", expand=True)
        else:
            self.empty.pack_forget()
            self.sb.pack(side="right", fill="y")
            self.tree.pack(fill="both", expand=True)

    def retheme(self):
        th = T()
        self.configure(bg=th["side"])
        for w in (self.head, self.body, self.empty):
            w.configure(bg=th["side"])
        self.title.configure(bg=th["side"], fg=th["fg"])
        self.empty_l.configure(bg=th["side"], fg=th["fg"])
        self.empty_s.configure(bg=th["side"], fg=th["muted"])
        for b in self.btns:
            b.retheme()
        self.empty_b.retheme()
        self.icons = make_tree_icons(th)
        for iid, kind in self.kinds.items():
            try:
                self.tree.item(iid, image=self.icons[kind if kind != "folder" or not self.tree.item(iid, "open") else "folder_open"])
            except tk.TclError:
                pass

    # ---- tree content ------------------------------------------------------
    def _kind(self, path):
        if os.path.isdir(path):
            return "folder"
        return FILE_KIND.get(os.path.splitext(path)[1].lower(), "file")

    def set_root(self, path):
        self.root_path = path
        self.tree.delete(*self.tree.get_children())
        self.paths, self.kinds, self.by_path = {}, {}, {}
        if not path or not os.path.isdir(path):
            self._show_empty(True)
            return
        self._show_empty(False)
        iid = self.tree.insert("", "end", text="  " + (os.path.basename(path.rstrip("/\\")) or path), open=True,
                               image=self.icons["folder_open"])
        self._add_node(iid, path, "folder")
        self._fill(iid)

    def _add_node(self, iid, path, kind):
        self.paths[iid] = path
        self.kinds[iid] = kind
        self.by_path[os.path.normcase(os.path.abspath(path))] = iid

    def _fill(self, parent):
        path = self.paths[parent]
        for c in self.tree.get_children(parent):
            self._forget(c)
            self.tree.delete(c)
        try:
            names = sorted(os.listdir(path), key=lambda n: (not os.path.isdir(os.path.join(path, n)), n.lower()))
        except Exception:
            return
        for n in names:
            if n in self.SKIP or n.startswith("."):
                continue
            p = os.path.join(path, n)
            kind = self._kind(p)
            iid = self.tree.insert(parent, "end", text="  " + n, image=self.icons[kind])
            self._add_node(iid, p, kind)
            if kind == "folder":
                self.tree.insert(iid, "end", text="…")

    def _forget(self, iid):
        for c in self.tree.get_children(iid):
            self._forget(c)
        p = self.paths.pop(iid, None)
        self.kinds.pop(iid, None)
        if p:
            self.by_path.pop(os.path.normcase(os.path.abspath(p)), None)

    def _expand(self, e=None):
        iid = self.tree.focus()
        if iid in self.paths and self.kinds.get(iid) == "folder":
            self._fill(iid)
            self.tree.item(iid, image=self.icons["folder_open"])

    def refresh(self):
        if not self.root_path:
            return
        open_dirs = {p for i, p in self.paths.items() if self.kinds.get(i) == "folder" and self.tree.item(i, "open")}
        self.set_root(self.root_path)

        def reopen(parent):
            for c in self.tree.get_children(parent):
                p = self.paths.get(c)
                if p and p in open_dirs:
                    self._fill(c)
                    self.tree.item(c, open=True, image=self.icons["folder_open"])
                    reopen(c)
        top = self.tree.get_children("")
        if top:
            reopen(top[0])
        self.app.toast("Explorer refreshed", "info", 1200)

    def reveal(self, path):
        """Select (and expand to) a file in the tree, if it lives inside the opened folder."""
        if not self.root_path or not path:
            return
        root = os.path.normcase(os.path.abspath(self.root_path))
        full = os.path.normcase(os.path.abspath(path))
        if not full.startswith(root + os.sep):
            return
        parts = os.path.relpath(path, self.root_path).split(os.sep)
        cur = os.path.abspath(self.root_path)
        for part in parts[:-1]:
            cur = os.path.join(cur, part)
            iid = self.by_path.get(os.path.normcase(cur))
            if iid is None:
                return
            self._fill(iid)
            self.tree.item(iid, open=True, image=self.icons["folder_open"])
        iid = self.by_path.get(full)
        if iid:
            self.tree.selection_set(iid)
            self.tree.see(iid)

    # ---- interaction -----------------------------------------------------------
    def _click(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid or iid not in self.paths:
            return
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        if self.kinds.get(iid) == "folder":
            if self.tree.identify_element(e.x, e.y) == "Treeitem.indicator":
                return
            opening = not self.tree.item(iid, "open")
            if opening:
                self._fill(iid)
            self.tree.item(iid, open=opening, image=self.icons["folder_open" if opening else "folder"])
        else:
            self.app.open_file(self.paths[iid])

    def _activate(self, e=None):
        iid = self.tree.focus()
        p = self.paths.get(iid)
        if p and os.path.isfile(p):
            self.app.open_file(p)

    def _target_dir(self, path=None):
        path = path or self.paths.get(self.tree.focus()) or self.root_path
        if not path:
            return None
        return path if os.path.isdir(path) else os.path.dirname(path)

    def _menu(self, e):
        iid = self.tree.identify_row(e.y)
        if iid:
            self.tree.selection_set(iid)
            self.tree.focus(iid)
        p = self.paths.get(iid) if iid else self.root_path
        isfile = bool(p and os.path.isfile(p))
        items = []
        if isfile:
            items += [("Open", "", lambda: self.app.open_file(p)), None]
        items += [("New File…", "", lambda: self.new_file(p)), ("New Folder…", "", lambda: self.new_folder(p)), None]
        if iid and p != self.root_path:
            items += [("Rename…", "F2", lambda: self.rename(p)), ("Delete", "Del", lambda: self.delete(p)), None]
        if p:
            items += [("Copy path", "", lambda: self.app.copy_text(p, "Path copied")),
                      ("Reveal in file manager", "", lambda: self.app.reveal_in_os(p))]
        items += [None, ("Refresh", "", self.refresh)]
        PopupMenu(self.app, items, e.x_root, e.y_root)

    def _valid_name(self, folder):
        def check(v):
            if not v:
                return "Enter a name."
            if any(ch in v for ch in '/\\:*?"<>|'):
                return 'A name can\'t contain / \\ : * ? " < > |'
            if os.path.exists(os.path.join(folder, v)):
                return "That name already exists."
            return None
        return check

    def new_file(self, path=None):
        d = self._target_dir(path)
        if not d:
            self.app.open_folder()
            return
        name = quick_input(self.app, "New file", "Create in " + shorten_path(d, 52), "untitled.py", self._valid_name(d), "Create")
        if not name:
            return
        p = os.path.join(d, name)
        try:
            open(p, "a", encoding="utf-8").close()
        except Exception as ex:
            messagebox.showerror(APP, "Could not create the file:\n%s" % ex)
            return
        self.refresh_dir(d)
        self.app.open_file(p)
        self.app.toast("Created " + name, "success")

    def new_folder(self, path=None):
        d = self._target_dir(path)
        if not d:
            self.app.open_folder()
            return
        name = quick_input(self.app, "New folder", "Create in " + shorten_path(d, 52), "", self._valid_name(d), "Create")
        if not name:
            return
        try:
            os.makedirs(os.path.join(d, name))
        except Exception as ex:
            messagebox.showerror(APP, "Could not create the folder:\n%s" % ex)
            return
        self.refresh_dir(d)
        self.app.toast("Created folder " + name, "success")

    def rename(self, path=None):
        p = path or self.paths.get(self.tree.focus())
        if not p or p == self.root_path:
            return
        d = os.path.dirname(p)
        name = quick_input(self.app, "Rename", "New name for " + os.path.basename(p), os.path.basename(p),
                           lambda v: None if v == os.path.basename(p) else self._valid_name(d)(v), "Rename")
        if not name or name == os.path.basename(p):
            return
        new = os.path.join(d, name)
        try:
            os.rename(p, new)
        except Exception as ex:
            messagebox.showerror(APP, "Could not rename:\n%s" % ex)
            return
        self.app.on_path_renamed(p, new)
        self.refresh_dir(d)
        self.app.toast("Renamed to " + name, "success")

    def delete(self, path=None):
        p = path or self.paths.get(self.tree.focus())
        if not p or p == self.root_path:
            return
        what = "folder" if os.path.isdir(p) else "file"
        if not messagebox.askyesno(APP, "Delete the %s '%s'?\nThis cannot be undone." % (what, os.path.basename(p)), icon="warning"):
            return
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except Exception as ex:
            messagebox.showerror(APP, "Could not delete:\n%s" % ex)
            return
        self.app.on_path_deleted(p)
        self.refresh_dir(os.path.dirname(p))
        self.app.toast("Deleted " + os.path.basename(p), "info")

    def refresh_dir(self, d):
        iid = self.by_path.get(os.path.normcase(os.path.abspath(d)))
        if iid:
            self._fill(iid)
            self.tree.item(iid, open=True, image=self.icons["folder_open"])
        elif self.root_path:
            self.set_root(self.root_path)


# ----------------------------------------------------------------------------
#  Search in files (sidebar)
# ----------------------------------------------------------------------------
TEXT_EXT = {".py", ".pyw", ".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".txt", ".md", ".json", ".cfg", ".ini", ".toml",
            ".yaml", ".yml", ".html", ".css", ".js", ".ts", ".csv", ".xml", ".sh", ".bat", ".cmake", ".mk", ""}


class SearchView(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.q = queue.Queue()
        self.gen = 0
        self.hits = []
        self.var = tk.StringVar()
        f = app.ui_font
        self.title = TLabel(self, text="Search", font=app.ui_bold, anchor="w", padx=14, pady=10)
        self.title.pack(fill="x")
        self.box = tk.Frame(self)
        self.box.pack(fill="x", padx=12)
        self.entry = tk.Entry(self.box, textvariable=self.var, font=f)
        self.entry.pack(side="left", fill="x", expand=True, ipady=5)
        self.chip_case = ToggleChip(self.box, "Aa", self._go, "Match case")
        self.chip_re = ToggleChip(self.box, ".*", self._go, "Regular expression")
        self.chip_case.pack(side="left", padx=(5, 0))
        self.chip_re.pack(side="left", padx=(3, 0))
        self.status = TLabel(self, text="Type to search the open folder and open files.", font=f, anchor="w", justify="left",
                               padx=14, pady=8, wraplength=240)
        self.status.pack(fill="x")
        self.body = tk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.lb = tk.Listbox(self.body, activestyle="none", bd=0, highlightthickness=0, font=f, exportselection=False)
        self.sb = ttk.Scrollbar(self.body, orient="vertical", command=self.lb.yview, style="Legend.Vertical.TScrollbar")
        self.lb.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.lb.pack(fill="both", expand=True, padx=(8, 0))
        self.lb.bind("<ButtonRelease-1>", self._open)
        self.lb.bind("<Return>", self._open)
        self._job = None
        self.var.trace_add("write", lambda *a: self._soon())
        self.entry.bind("<Return>", lambda e: (self._go(), "break")[1])
        self.entry.bind("<Down>", lambda e: (self.lb.focus_set(), self.lb.selection_set(0), "break")[2])
        self.retheme()

    def retheme(self):
        th = T()
        self.configure(bg=th["side"])
        for w in (self.box, self.body):
            w.configure(bg=th["side"])
        self.title.configure(bg=th["side"], fg=th["fg"])
        self.status.configure(bg=th["side"], fg=th["muted"])
        style_entry(self.entry)
        self.chip_case.retheme()
        self.chip_re.retheme()
        self.lb.configure(bg=th["side"], fg=th["fg"], selectbackground=mix(th["side"], th["accent"], .25), selectforeground=th["fg"])

    def focus_entry(self):
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def _soon(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(380, self._go)

    def _pattern(self):
        q = self.var.get()
        if not q:
            return None
        try:
            return re.compile(q if self.chip_re.on else re.escape(q), 0 if self.chip_case.on else re.I)
        except re.error:
            return None

    def _go(self):
        self._job = None
        self.gen += 1
        self.hits = []
        self.lb.delete(0, "end")
        pat = self._pattern()
        if not pat:
            self.status.configure(text="Type to search the open folder and open files." if not self.var.get() else "Invalid regular expression.")
            return
        app = self.app
        buffers = {}
        for ed in app.editors:
            key = os.path.normcase(os.path.abspath(ed.path)) if ed.path else "untitled:%s" % ed.title()
            buffers[key] = (ed.path or ed.title(), ed.get_text())
        root = app.explorer.root_path
        self.status.configure(text="Searching…")
        threading.Thread(target=self._work, args=(self.gen, pat, root, buffers), daemon=True).start()
        self.after(60, self._pump, self.gen)

    def _work(self, gen, pat, root, buffers):
        count = 0
        seen = set()

        def scan(label, path, text):
            nonlocal count
            for i, line in enumerate(text.split("\n"), 1):
                m = pat.search(line)
                if m:
                    count += 1
                    self.q.put((gen, "hit", (path, i, m.start() + 1, line.strip()[:160])))
                    if count >= 500:
                        return False
            return True
        for key, (path, text) in buffers.items():
            seen.add(key)
            if not scan(path, path, text):
                self.q.put((gen, "done", count))
                return
        if root:
            for dp, dns, fns in os.walk(root):
                if gen != self.gen:
                    return
                dns[:] = [d for d in dns if d not in Explorer.SKIP and not d.startswith(".")]
                for fn in fns:
                    p = os.path.join(dp, fn)
                    if os.path.splitext(fn)[1].lower() not in TEXT_EXT or os.path.normcase(os.path.abspath(p)) in seen:
                        continue
                    try:
                        if os.path.getsize(p) > 1_000_000:
                            continue
                        with open(p, "r", encoding="utf-8") as f:
                            text = f.read()
                    except Exception:
                        continue
                    if not scan(p, p, text):
                        self.q.put((gen, "done", count))
                        return
        self.q.put((gen, "done", count))

    def _pump(self, gen):
        if gen != self.gen:
            return
        finished = False
        try:
            for _ in range(200):
                g, kind, data = self.q.get_nowait()
                if g != self.gen:
                    continue
                if kind == "hit":
                    path, ln, col, text = data
                    self.hits.append((path, ln, col))
                    self.lb.insert("end", "%s:%d   %s" % (os.path.basename(path), ln, text))
                else:
                    finished = True
                    n = data
                    self.status.configure(text=("%d result%s%s" % (n, "" if n == 1 else "s", " (first 500)" if n >= 500 else ""))
                                          if n else "No results.")
        except queue.Empty:
            pass
        if not finished:
            self.after(80, self._pump, gen)

    def _open(self, e=None):
        sel = self.lb.curselection()
        if sel and sel[0] < len(self.hits):
            path, ln, col = self.hits[sel[0]]
            self.app.goto_file(path, ln, col)


# ----------------------------------------------------------------------------
#  Run & Build (sidebar)
# ----------------------------------------------------------------------------
class RunView(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        f = app.ui_font
        self.title = TLabel(self, text="Run & Build", font=app.ui_bold, anchor="w", padx=14, pady=10)
        self.title.pack(fill="x")
        self.run_b = Btn(self, "Run current file", app.run_current, icon="run", kind="success", role="side", height=36, padx=14, minw=210)
        self.run_b.pack(anchor="w", padx=14, pady=(2, 6))
        row = tk.Frame(self)
        row.pack(anchor="w", padx=14)
        self.row = row
        self.stop_b = Btn(row, "Stop", app.stop_run, icon="stop", kind="danger", role="side", height=30, padx=12)
        self.stop_b.pack(side="left")
        self.build_b = Btn(row, "Build only", lambda: app.run_current(build_only=True), icon="build", kind="outline", role="side", height=30, padx=12)
        self.build_b.pack(side="left", padx=(8, 0))
        self.lab_args = TLabel(self, text="Program arguments", font=f, anchor="w", padx=14, pady=0)
        self.lab_args.pack(fill="x", pady=(16, 4))
        self.args_var = tk.StringVar(value=app.cfg.get("run_args", ""))
        self.args = tk.Entry(self, textvariable=self.args_var, font=f)
        self.args.pack(fill="x", padx=14, ipady=5)
        self.args_var.trace_add("write", lambda *a: app.cfg.__setitem__("run_args", self.args_var.get()))
        self.opts = []
        for text, key in (("Save the file before running", "autosave_on_run"), ("Clear the terminal on each run", "clear_on_run")):
            r = tk.Frame(self)
            r.pack(fill="x", padx=14, pady=(12, 0))
            sw = Switch(r, app.cfg.get(key, True), lambda v, k=key: app.cfg.__setitem__(k, v), role="side")
            sw.pack(side="left")
            lb = TLabel(r, text=text, font=f, anchor="w", padx=10)
            lb.pack(side="left")
            self.opts.append((r, sw, lb))
        self.tool = TLabel(self, text="", font=f, anchor="w", justify="left", padx=14, pady=0)
        self.tool.pack(fill="x", pady=(22, 4))
        self.set_b = Btn(self, "Compiler settings", lambda: app.open_settings("C/C++"), icon="gear", kind="outline", role="side", height=30, padx=12)
        self.set_b.pack(anchor="w", padx=14, pady=(4, 0))
        self.note = TLabel(self, text="Tip: errors in the Terminal and Problems list are clickable and jump to the exact line.\n"
                             "Step-by-step debugging isn't built in yet.", font=f, anchor="w", justify="left", wraplength=240, padx=14)
        self.note.pack(fill="x", pady=(18, 0))
        self.retheme()

    def retheme(self):
        th = T()
        self.configure(bg=th["side"])
        self.row.configure(bg=th["side"])
        for w in (self.title, self.lab_args, self.tool):
            w.configure(bg=th["side"], fg=th["fg"] if w is self.title else th["muted"])
        self.note.configure(bg=th["side"], fg=th["dim"])
        style_entry(self.args)
        for r, sw, lb in self.opts:
            r.configure(bg=th["side"])
            sw.retheme()
            lb.configure(bg=th["side"], fg=th["fg"])
        for b in (self.run_b, self.stop_b, self.build_b, self.set_b):
            b.retheme()

    def refresh(self):
        app = self.app
        py, cx, cc = app.toolchain()
        self.tool.configure(text="Toolchain\n  Python    %s\n  C++ (g++) %s\n  C (gcc)   %s" % (
            "✔ " + shorten_path(py, 30), "✔ " + shorten_path(cx, 30) if cx else "✖ not found",
            "✔ " + shorten_path(cc, 30) if cc else "✖ not found"))
        self.stop_b.set_enabled(app.runner.running)
        self.args_var.set(app.cfg.get("run_args", ""))
        for (r, sw, lb), key in zip(self.opts, ("autosave_on_run", "clear_on_run")):
            sw.set(app.cfg.get(key, True))


# ----------------------------------------------------------------------------
#  Log view (terminal / output / debug console) with clickable error lines
# ----------------------------------------------------------------------------
class LogView(tk.Frame):
    def __init__(self, master, app, name="log"):
        super().__init__(master)
        self.app, self.name = app, name
        self.link_n = 0
        self._pend = None            # last Python traceback frame waiting for its "XxxError: ..." line
        self.text = tk.Text(self, wrap="word", bd=0, highlightthickness=0, padx=14, pady=8, font=app.font, height=6,
                            state="disabled", cursor="arrow", spacing1=1, spacing3=1)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview, style="Legend.Vertical.TScrollbar")
        self.text.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        self.text.mark_set("scan", "1.0")
        self.text.mark_gravity("scan", "left")
        SmoothWheel(self.text, "text", lambda: app.font.metrics("linespace") + 2)
        self.retheme()

    def retheme(self):
        th = T()
        t = self.text
        t.configure(bg=th["panel"], fg=th["fg"], insertbackground=th["fg"], selectbackground=th["sel"], font=self.app.font)
        t.tag_configure("out", foreground=th["fg"])
        t.tag_configure("err", foreground=th["red"])
        t.tag_configure("warn", foreground=th["yellow"])
        t.tag_configure("info", foreground=th["cyan"])
        t.tag_configure("in", foreground=th["green"])
        t.tag_configure("dim", foreground=th["muted"])
        for tag in t.tag_names():
            if tag.startswith("lnk"):
                t.tag_configure(tag, foreground=th["cyan"], underline=True)

    def append(self, text, tag="out"):
        t = self.text
        at_bottom = t.yview()[1] > 0.97
        t.configure(state="normal")
        t.insert("end", visual(text) if (_NEED_BIDI[0] and _has_rtl(text)) else text, tag)
        self._scan()
        t.configure(state="disabled")
        if at_bottom:
            t.see("end")

    def clear(self):
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.configure(state="disabled")
        t.mark_set("scan", "1.0")
        self._pend = None

    def get_all(self):
        return self.text.get("1.0", "end-1c")

    def _scan(self):
        t, app, th = self.text, self.app, T()
        start = t.index("scan")
        end = t.index("end-1c")
        chunk = t.get(start, end)
        if "\n" not in chunk:
            return
        complete = chunk[:chunk.rfind("\n") + 1]
        base_line = int(start.split(".")[0])
        for i, line in enumerate(complete.split("\n")[:-1]):
            info = parse_error_line(line)
            if info:
                path, ln, col, kind = info
                full = path if os.path.isabs(path) else os.path.join(app.last_run_dir(), path)
                self.link_n += 1
                tag = "lnk%d" % self.link_n
                ls, le = "%d.0" % (base_line + i), "%d.end" % (base_line + i)
                t.tag_configure(tag, foreground=th["cyan"], underline=True)
                t.tag_add(tag, ls, le)
                t.tag_bind(tag, "<Button-1>", lambda e, p=full, l=ln, cc=col: app.goto_file(p, l, cc))
                t.tag_bind(tag, "<Enter>", lambda e: t.configure(cursor="hand2"))
                t.tag_bind(tag, "<Leave>", lambda e: t.configure(cursor="arrow"))
                if PYTB_RE.match(line):
                    self._pend = (full, ln, col)
                elif kind in ("error", "fatal error", "warning"):
                    parts = re.split(r"(?:fatal error|error|warning):\s*", line, maxsplit=1, flags=re.I)
                    app.add_diag("warning" if kind == "warning" else "error", full, ln, col, (parts[1] if len(parts) > 1 else line).strip())
            elif self._pend and line.strip() and not line.startswith((" ", "\t")) and not line.startswith("Traceback"):
                app.add_diag("error", self._pend[0], self._pend[1], self._pend[2], line.strip())
                self._pend = None
        t.mark_set("scan", "%d.0" % (base_line + complete.count("\n")))


# ----------------------------------------------------------------------------
#  Problems list
# ----------------------------------------------------------------------------
class ProblemsView(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.items = {}
        self.tree = ttk.Treeview(self, show="tree", selectmode="browse", style="Legend.Panel.Treeview")
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview, style="Legend.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.empty = TLabel(self, text="No problems found", font=app.ui_font)
        self.tree.bind("<ButtonRelease-1>", self._open)
        self.tree.bind("<Return>", self._open)
        self.retheme()

    def retheme(self):
        th = T()
        self.configure(bg=th["panel"])
        self.empty.configure(bg=th["panel"], fg=th["muted"])
        self.tree.tag_configure("error", foreground=th["red"])
        self.tree.tag_configure("warning", foreground=th["yellow"])

    def refresh(self, diags):
        self.tree.delete(*self.tree.get_children())
        self.items = {}
        for d in diags:
            icon = "✖" if d["kind"] == "error" else "▲"
            text = "%s  %s      %s:%d" % (icon, d["msg"][:160], os.path.basename(d["path"]), d["line"])
            iid = self.tree.insert("", "end", text=text, tags=(d["kind"],))
            self.items[iid] = d
        if diags:
            self.empty.place_forget()
        else:
            self.empty.place(relx=.5, rely=.45, anchor="center")

    def _open(self, e=None):
        iid = self.tree.identify_row(e.y) if (e is not None and hasattr(e, "y")) else self.tree.focus()
        d = self.items.get(iid or self.tree.focus())
        if d:
            self.app.goto_file(d["path"], d["line"], d["col"])


# ----------------------------------------------------------------------------
#  Bottom panel: Terminal | Output | Problems | Debug Console
# ----------------------------------------------------------------------------
class BottomPanel(tk.Frame):
    TABS = ("Terminal", "Output", "Problems", "Debug Console")

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        f = app.ui_font
        self.tab = "Terminal"
        self.head = tk.Frame(self, height=38)
        self.head.pack(fill="x")
        self.head.pack_propagate(False)
        self.tab_w = {}
        for name in self.TABS:
            box = tk.Frame(self.head, cursor="hand2")
            box.pack(side="left", fill="y", padx=(10 if name == "Terminal" else 0, 0))
            lab = TLabel(box, text=name, font=f, padx=10, cursor="hand2")
            lab.pack(fill="both", expand=True, pady=(8, 0))
            bar = tk.Frame(box, height=2)
            bar.pack(side="bottom", fill="x", padx=8)
            for w in (box, lab):
                w.bind("<Button-1>", lambda e, n=name: self.show_tab(n))
            self.tab_w[name] = (box, lab, bar)
        self.close_b = IconButton(self.head, "close", app.hide_panel, "Hide panel (Ctrl+J)", size=28, role="panel", isize=5)
        self.close_b.pack(side="right", padx=(0, 8), pady=4)
        self.clear_b = IconButton(self.head, "trash", self.clear_current, "Clear", size=28, role="panel", isize=6)
        self.clear_b.pack(side="right", pady=4)
        self.fix_b = Btn(self.head, "Fix with AI", app.ai_fix_error, icon="ai", kind="ai", role="panel", height=26, padx=10, tip="Ask the assistant to fix the last error")
        self.fix_b.pack(side="right", padx=8, pady=6)
        self.line = tk.Frame(self, height=1)
        self.line.pack(fill="x")
        self.body = tk.Frame(self)
        self.body.pack(fill="both", expand=True)
        # terminal = program output + a stdin line
        self.term_f = tk.Frame(self.body)
        self.term = LogView(self.term_f, app, "terminal")
        self.inrow = tk.Frame(self.term_f)
        self.inrow.pack(side="bottom", fill="x")
        self.term.pack(fill="both", expand=True)
        self.in_label = TLabel(self.inrow, text="  input ›", font=f)
        self.in_label.pack(side="left")
        self.stdin_var = tk.StringVar()
        self.stdin = tk.Entry(self.inrow, textvariable=self.stdin_var, font=app.font)
        self.stdin.pack(side="left", fill="x", expand=True, pady=6, padx=(6, 6), ipady=3)
        self.send_b = Btn(self.inrow, "Send", app.send_stdin, kind="outline", role="panel", height=28, padx=12)
        self.send_b.pack(side="left")
        self.eof_b = Btn(self.inrow, "EOF", app.close_stdin, kind="ghost", role="panel", height=28, padx=10, tip="Close input (Ctrl+D)")
        self.eof_b.pack(side="left", padx=(2, 8))
        self.stdin.bind("<Return>", lambda e: (app.send_stdin(), "break")[1])
        self.stdin.bind("<Control-d>", lambda e: (app.close_stdin(), "break")[1])
        self.output = LogView(self.body, app, "output")
        self.problems = ProblemsView(self.body, app)
        self.debug = LogView(self.body, app, "debug")
        self.views = {"Terminal": self.term_f, "Output": self.output, "Problems": self.problems, "Debug Console": self.debug}
        self.retheme()
        self.show_tab("Terminal")

    def retheme(self):
        th = T()
        for w in (self, self.head, self.body, self.term_f, self.inrow):
            w.configure(bg=th["panel"])
        self.line.configure(bg=th["border"])
        self.in_label.configure(bg=th["panel"], fg=th["green"])
        style_entry(self.stdin)
        for b in (self.close_b, self.clear_b, self.fix_b, self.send_b, self.eof_b):
            b.retheme()
        for v in (self.term, self.output, self.problems, self.debug):
            v.retheme()
        self._paint_tabs()

    def _paint_tabs(self):
        th = T()
        for name, (box, lab, bar) in self.tab_w.items():
            on = name == self.tab
            box.configure(bg=th["panel"])
            lab.configure(bg=th["panel"], fg=th["fg"] if on else th["muted"])
            bar.configure(bg=th["accent"] if on else th["panel"])

    def show_tab(self, name):
        self.tab = name
        for n, v in self.views.items():
            v.pack_forget()
        self.views[name].pack(fill="both", expand=True)
        self._paint_tabs()
        self.fix_b.pack_forget()
        if name in ("Terminal", "Output", "Problems"):
            self.fix_b.pack(side="right", padx=8, pady=6)
        self.app.cfg["panel_tab"] = name

    def set_problem_count(self, errors, warnings):
        th = T()
        lab = self.tab_w["Problems"][1]
        n = errors + warnings
        lab.configure(text="Problems  %d" % n if n else "Problems")
        if n and self.tab != "Problems":
            lab.configure(fg=th["red"] if errors else th["yellow"])
        else:
            self._paint_tabs()

    def clear_current(self):
        self.app.clear_view(self.tab)

    def view(self, name):
        return {"terminal": self.term, "output": self.output, "debug": self.debug}[name]


# ----------------------------------------------------------------------------
#  AI chat panel (docked on the right)
# ----------------------------------------------------------------------------
class AIPanel(tk.Frame):
    QUICK = [("Explain", "explain"), ("Fix", "fix"), ("Improve", "improve"), ("Refactor", "refactor"),
             ("Generate", "generate"), ("Comment", "comment"), ("Tests", "tests"), ("Error help", "error_help")]
    HINT = ("Hi! I'm your coding assistant.\n\nAsk me anything, or press a button above. "
            "Select some code first to work on just that part.\n\n"
            "No account, no key, no cost. When something fails, press Error help - it works even offline.")
    PLACEHOLDER = "Ask the assistant…   Enter = send · Shift+Enter = new line"

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.msgs = load_chat()
        self.busy = False
        self.rid = None
        self.need = False
        self.mark_n = 0
        self.gen_mode = False
        self._ph_on = False
        f = app.ui_font
        # header
        self.head = tk.Frame(self)
        self.head.pack(side="top", fill="x")
        self.spark = tk.Canvas(self.head, width=30, height=30, highlightthickness=0, bd=0)
        self._orb_t = 0.0
        self.after(300, self._orb_tick)
        self.spark.pack(side="left", padx=(12, 0), pady=8)
        self.title_l = TLabel(self.head, text="Assistant", font=app.ui_bold, padx=6)
        self.title_l.pack(side="left")
        self.model_chip = Chip(self.head, "", lambda: app.open_settings("AI"), role="panel", font=f, tip="AI settings")
        self.model_chip.pack(side="left", padx=2)
        self.hbtns = []
        for icon, tip, cmd in (("close", "Hide (Ctrl+L)", app.hide_ai), ("trash", "Clear chat", self.clear), ("gear", "AI settings", lambda: app.open_settings("AI"))):
            b = IconButton(self.head, icon, cmd, tip, size=28, role="panel", isize=6)
            b.pack(side="right", padx=(0, 2), pady=6)
            self.hbtns.append(b)
        self.line1 = tk.Frame(self, height=1)
        self.line1.pack(side="top", fill="x")
        # first-use notice (built-in AI sends code to a free online service)
        self.notice = tk.Frame(self)
        self.notice_l = TLabel(self.notice, justify="left", anchor="w", wraplength=330, font=f, padx=12, pady=8,
                                 text="The assistant is built in and free - no account needed. It uses a free online model, "
                                      "so your code is sent to that service. For fully private, offline use, set up a local model.")
        self.notice_l.pack(fill="x")
        nb = tk.Frame(self.notice)
        nb.pack(anchor="w", padx=12, pady=(0, 10))
        self.nb = nb
        self.notice_b1 = Btn(nb, "Set up local AI", lambda: self.enable_local_ai(), kind="primary", role="pop", height=28, padx=12)
        self.notice_b1.pack(side="left")
        self.notice_b2 = Btn(nb, "Got it", self.dismiss_notice, kind="outline", role="pop", height=28, padx=12)
        self.notice_b2.pack(side="left", padx=8)
        # context + quick actions
        self.ctx_l = TLabel(self, text="", font=f, anchor="w", padx=14, pady=5)
        self.ctx_l.pack(side="top", fill="x")
        self.quick_f = tk.Frame(self)
        self.quick_f.pack(side="top", fill="x", padx=10, pady=(0, 6))
        self.qb = []
        for i, (text, kind) in enumerate(self.QUICK):
            b = Btn(self.quick_f, text, lambda k=kind: self.quick(k), kind="outline", role="panel", height=26, padx=4, minw=76)
            b.grid(row=i // 4, column=i % 4, sticky="ew", padx=2, pady=2)
            self.qb.append(b)
        for c in range(4):
            self.quick_f.grid_columnconfigure(c, weight=1)
        # footer (input) is packed before the chat so it never gets squeezed out
        self.foot = tk.Frame(self)
        self.foot.pack(side="bottom", fill="x")
        self.opt = tk.Frame(self.foot)
        self.opt.pack(fill="x", padx=12, pady=(8, 4))
        self.t_file = ToggleChip(self.opt, "Current file", lambda: None, "Send the open file with your question")
        self.t_file.on = True
        self.t_file.retheme()
        self.t_out = ToggleChip(self.opt, "Terminal output", lambda: None, "Send the program output (useful for errors)")
        self.t_file.pack(side="left")
        self.t_out.pack(side="left", padx=6)
        self.row = tk.Frame(self.foot)
        self.row.pack(fill="x", padx=12, pady=(0, 12))
        self.send_b = Btn(self.row, "Send", self.on_send, kind="primary", role="panel", height=34, padx=14)
        self.send_b.pack(side="right", padx=(8, 0), anchor="s")          # packed first so the input can never push it away
        self.inp = tk.Text(self.row, height=3, width=10, wrap="word", bd=0, highlightthickness=1, padx=10, pady=8, font=f, undo=True)
        self.app._ctrl_hook(self.inp)
        self.inp.pack(side="left", fill="x", expand=True)
        self.inp.bind("<Return>", lambda e: (self.on_send(), "break")[1])
        self.inp.bind("<Shift-Return>", lambda e: None)
        self.inp.bind("<Escape>", lambda e: (self.stop() if self.busy else None, "break")[1])
        self.inp.bind("<FocusIn>", self._focus_in)
        self.inp.bind("<FocusOut>", self._focus_out)
        self.sb = ttk.Scrollbar(self, orient="vertical", style="Legend.Vertical.TScrollbar")
        self.chat = tk.Text(self, wrap="word", bd=0, highlightthickness=0, padx=14, pady=10, font=f, state="disabled", cursor="arrow")
        self.chat.configure(yscrollcommand=self.sb.set)
        self.sb.configure(command=self.chat.yview)
        self.sb.pack(side="right", fill="y")
        self.chat.pack(side="top", fill="both", expand=True)
        self._cw, self._cjob = 0, None
        self.chat.bind("<Configure>", self._on_chat_resize)
        SmoothWheel(self.chat, "text", lambda: app.font.metrics("linespace") + 4)
        self.retheme()
        self._set_placeholder()
        self.render()

    # ---- look ----------------------------------------------------------
    def retheme(self):
        th, app = T(), self.app
        for w in (self, self.head, self.foot, self.opt, self.row, self.quick_f, self.nb):
            w.configure(bg=th["panel"])
        self.nb.configure(bg=th["pop"])
        self.line1.configure(bg=th["border"])
        self.spark.configure(bg=th["panel"])
        self._orb_draw()
        self.title_l.configure(bg=th["panel"], fg=th["fg"])
        self.model_chip.retheme()
        for b in self.hbtns + self.qb + [self.send_b, self.notice_b1, self.notice_b2]:
            b.retheme()
        self.t_file.retheme()
        self.t_out.retheme()
        self.ctx_l.configure(bg=th["panel"], fg=th["muted"])
        self.notice.configure(bg=th["pop"], highlightthickness=1, highlightbackground=th["border"])
        self.notice_l.configure(bg=th["pop"], fg=th["fg"])
        self.inp.configure(bg=th["panel2"], insertbackground=th["accent"], highlightbackground=th["border"],
                           highlightcolor=th["accent"], selectbackground=th["sel"], fg=th["muted"] if self._ph_on else th["fg"])
        c = self.chat
        c.configure(bg=th["bg"], fg=th["fg"], selectbackground=th["sel"], insertbackground=th["bg"])
        self._cfont = tkfont.Font(family=app.font.cget("family"), size=max(8, int(app.font.cget("size")) - 2))
        self._bold = tkfont.Font(family=app.ui_font.cget("family"), size=fs(10), weight="bold")
        c.tag_configure("who_user", foreground=th["muted"], font=self._bold, spacing1=10)
        c.tag_configure("who_ai", foreground=th["accent"], font=self._bold, spacing1=10)
        c.tag_configure("user", foreground=th["fg"], background=th["panel2"], lmargin1=8, lmargin2=8, rmargin=8, spacing1=3, spacing3=3)
        c.tag_configure("ai", foreground=th["fg"], lmargin1=2, lmargin2=2, spacing1=1)
        c.tag_configure("bold", foreground=th["fg"], font=self._bold)
        c.tag_configure("icode", foreground=th["dc"], background=th["panel2"], font=self._cfont)
        c.tag_configure("code", foreground=th["fg"], background=th["panel"], font=self._cfont, lmargin1=10, lmargin2=10,
                        rmargin=10, spacing1=1, spacing3=1)
        c.tag_configure("hint", foreground=th["muted"])
        c.tag_configure("rtl", justify="right", wrap="none")
        c.tag_configure("err", foreground=th["red"])
        self.refresh_ready()

    def _orb_draw(self):
        """The assistant as a living orb in the theme's accent: it breathes when idle and swirls while thinking."""
        th = T()
        c = self.spark
        c.delete("all")
        acc, bg = th["accent"], th["panel"]
        t = self._orb_t
        busy = bool(getattr(self, "busy", False))
        r = 10.5 + (0.9 if busy else 0.6) * math.sin(t * (5.0 if busy else 1.6))
        cx = cy = 15
        for i in range(7, 0, -1):                       # soft glow -> solid core
            k = i / 7.0
            rr = r * (0.45 + 0.75 * k)
            col = mix(bg, acc, 0.10 + 0.9 * (1 - k) ** 1.4)
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=col, outline="")
        a = t * (3.2 if busy else 0.9)                  # moving highlight
        hx, hy = cx + r * 0.35 * math.cos(a), cy + r * 0.35 * math.sin(a) - 2
        c.create_oval(hx - 3.2, hy - 2.4, hx + 3.2, hy + 2.4, fill=mix(acc, "#ffffff", .7), outline="")
        if busy:
            for j in range(3):
                b = a * 1.4 + j * 2.094
                px, py = cx + (r + 2.5) * math.cos(b), cy + (r + 2.5) * math.sin(b)
                c.create_oval(px - 1.3, py - 1.3, px + 1.3, py + 1.3, fill=acc, outline="")

    def _orb_tick(self):
        try:
            if not self.winfo_exists():
                return
            busy = bool(getattr(self, "busy", False))
            if self.winfo_viewable() and self.app.cfg.get("animations", True):
                self._orb_t += 0.06 if busy else 0.08
                self._orb_draw()
            self.after(40 if busy else 90, self._orb_tick)
        except tk.TclError:
            pass
    def dismiss_notice(self):
        self.app.cfg["ai_notice_seen"] = True
        self.refresh_ready()

    def enable_local_ai(self):
        """Free, no account: install Ollama (Windows) and download a small coding model, all from inside the app."""
        app = self.app
        if getattr(self, "_setting_up", False):
            return
        self._setting_up = True
        q = queue.Queue()
        url = app.cfg.get("ollama_url", "http://localhost:11434")
        model = recommended_local_model()

        def say(t):
            q.put(("msg", t))

        def work():
            try:
                if ollama_models(url, 1.5) is None:
                    if not IS_WIN:
                        q.put(("err", "Install Ollama from ollama.com, then press the button again.")); return
                    exe = os.path.join(tempfile.gettempdir(), "OllamaSetup.exe")
                    say(tr("Downloading the free local assistant…"))
                    req = urllib.request.Request("https://ollama.com/download/OllamaSetup.exe", headers={"User-Agent": UA})
                    with urllib.request.urlopen(req, timeout=60) as r, open(exe, "wb") as fo:
                        total = int(r.headers.get("content-length") or 0); done = 0
                        while True:
                            b = r.read(1 << 16)
                            if not b:
                                break
                            fo.write(b); done += len(b)
                            if total:
                                q.put(("pct", done * 100.0 / total))
                    say(tr("Installing…"))
                    subprocess.run([exe, "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"], timeout=600, creationflags=subprocess.CREATE_NO_WINDOW)
                    for _ in range(60):
                        if ollama_models(url, 1.5) is not None:
                            break
                        lp = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama app.exe")
                        if os.path.exists(lp):
                            subprocess.Popen([lp], creationflags=subprocess.CREATE_NO_WINDOW)
                        time.sleep(2)
                if model not in (ollama_models(url, 2) or []):
                    say(tr("Downloading the model (one time)…"))
                    ok = ollama_pull(url, model, lambda st, d, t: q.put(("pct", d * 100.0 / t)) if t else None, threading.Event())
                    if not ok:
                        q.put(("err", "Download stopped.")); return
                app.cfg["ollama_model"] = model
                app.cfg["ai_provider"] = "auto"
                app.ai.refresh_probe(force=True)
                q.put(("done", None))
            except Exception as e:
                q.put(("err", str(e)))

        def pump():
            try:
                while True:
                    k, v = q.get_nowait()
                    if k == "msg":
                        app.set_status(v); app.toast(v, "info", 2500)
                    elif k == "pct":
                        app.set_status("%s %d%%" % (tr("Setting up the assistant"), v))
                    elif k == "done":
                        self._setting_up = False
                        app.toast(tr("The assistant is ready - free, private, works offline"), "success", 4000)
                        self.refresh_ready(); return
                    elif k == "err":
                        self._setting_up = False
                        app.toast(tr("Setup failed: ") + v, "error", 6000); return
            except queue.Empty:
                pass
            app.root.after(300, pump)
        threading.Thread(target=work, daemon=True).start()
        pump()

    def refresh_ready(self):
        ai, cfg = self.app.ai, self.app.cfg
        self.model_chip.configure(text=ai.describe() + "  ▾")
        want = ai.provider() == "free" and not cfg.get("ai_notice_seen")
        if want:
            self.notice.pack(side="top", fill="x", padx=10, pady=(8, 0), before=self.ctx_l)
        else:
            self.notice.pack_forget()
        self.refresh_context()

    def refresh_context(self):
        ed = self.app.cur
        if not ed:
            self.ctx_l.configure(text="No file open")
            return
        n = 0
        t = ed.text
        if t.tag_ranges("sel"):
            n = t.get("sel.first", "sel.last").count("\n") + 1
        self.ctx_l.configure(text=("%s  ·  %d line%s selected" % (ed.title(), n, "" if n == 1 else "s")) if n else "%s  ·  whole file" % ed.title())

    def show_setup(self):
        self.app.open_settings("AI")

    # ---- input placeholder -------------------------------------------------
    def _set_placeholder(self):
        self.inp.delete("1.0", "end")
        self.inp.insert("1.0", "Describe the code to generate…" if self.gen_mode else self.PLACEHOLDER)
        self.inp.configure(fg=T()["muted"])
        self._ph_on = True

    def _focus_in(self, e=None):
        if self._ph_on:
            self.inp.delete("1.0", "end")
            self.inp.configure(fg=T()["fg"])
            self._ph_on = False

    def _focus_out(self, e=None):
        if not self.inp.get("1.0", "end-1c").strip():
            self._set_placeholder()

    def get_input(self):
        return "" if self._ph_on else self.inp.get("1.0", "end-1c").strip()

    def focus_input(self):
        self.inp.focus_set()

    # ---- rendering ----------------------------------------------------------
    def clear(self):
        if self.busy:
            self.stop()
        self.msgs = []
        self.render()

    def render(self, streaming=False):
        t = self.chat
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not self.msgs:
            t.insert("end", K(self.HINT), "hint")
        last = len(self.msgs) - 1
        for i, m in enumerate(self.msgs):
            if i == last and m["role"] == "assistant":
                t.mark_set("last_ai", "end-1c")
                t.mark_gravity("last_ai", "left")
            self._render_msg(m, streaming and i == last)
        t.configure(state="disabled")
        t.see("end")

    def _render_msg(self, m, streaming):
        t = self.chat
        if m["role"] == "user":
            t.insert("end", tr("You") + "\n", "who_user")
            for ln in m["content"].split("\n"):
                if _NEED_BIDI[0] and _has_rtl(ln):
                    self._rtl_line(ln, "user")
                else:
                    t.insert("end", ln + "\n", "user")
            t.insert("end", "\n")
        else:
            t.insert("end", tr("Assistant") + "\n", "who_ai")
            if not m["content"] and streaming:
                t.insert("end", "thinking…\n", "hint")
            self._md(m["content"], m, final=not streaming)
            t.insert("end", "\n")

    def _stream_render(self):
        """While the answer streams in, only the last message is redrawn (keeps long chats fast)."""
        t = self.chat
        try:
            at_bottom = t.yview()[1] > 0.97
            t.configure(state="normal")
            t.delete("last_ai", "end")
            self._render_msg(self.msgs[-1], True)
            t.configure(state="disabled")
            if at_bottom:
                t.see("end")
        except tk.TclError:
            self.render(streaming=True)

    def _md(self, text, msg, final):
        t = self.chat
        for blk in split_blocks(text):
            if blk[0] == "text":
                self._inline(blk[1])
            else:
                _, lang, code, closed = blk
                t.insert("end", code + "\n", "code")
                if final and closed:
                    self._code_buttons(code, msg)

    def _on_chat_resize(self, e):
        """Arabic lines are wrapped by us, so they are laid out again when the panel changes width."""
        if abs(e.width - self._cw) < 24:
            return
        self._cw = e.width
        if self._cjob:
            self.after_cancel(self._cjob)
        self._cjob = self.after(250, self._relayout)

    def _relayout(self):
        self._cjob = None
        if not self.busy and any(_has_rtl(m["content"]) for m in self.msgs):
            self.render()

    def _rtl_line(self, line, tag):
        """Arabic text: wrap first (logical order), then reorder each line for the left-to-right-only Tk and right-align it."""
        t = self.chat
        txt = re.sub(r"^\s{0,3}#{1,6}\s+", "", line)
        txt = re.sub(r"^(\s*)[-*]\s+", lambda m: m.group(1) + "• ", txt).replace("**", "").replace("`", "")
        px = max(160, t.winfo_width() - 60)
        for part in wrap_logical(txt, self.app.ui_font, px):
            t.insert("end", visual(part) + "\n", (tag, "rtl"))

    def _inline(self, s):
        t = self.chat
        s = s.strip("\n")
        if not s:
            return
        for line in s.split("\n"):
            if _NEED_BIDI[0] and _has_rtl(line):
                self._rtl_line(line, "ai")
                continue
            tag = "ai"
            m = re.match(r"^\s{0,3}#{1,6}\s+(.*)$", line)
            if m:
                line, tag = m.group(1), "bold"
            else:
                m = re.match(r"^(\s*)[-*]\s+(.*)$", line)
                if m:
                    line = m.group(1) + "• " + m.group(2)
            for part in re.split(r"(`[^`\n]+`|\*\*[^*\n]+\*\*)", line):
                if len(part) > 2 and part.startswith("`") and part.endswith("`"):
                    t.insert("end", part[1:-1], "icode")
                elif len(part) > 4 and part.startswith("**") and part.endswith("**"):
                    t.insert("end", part[2:-2], "bold")
                else:
                    t.insert("end", part, tag)
            t.insert("end", "\n", "ai")

    def _code_buttons(self, code, msg):
        th, app = T(), self.app
        fr = tk.Frame(self.chat, bg=th["bg"])
        ctx = msg.get("ctx") or {}
        gen = ctx.get("mode") == "generate"
        rep = "Replace selection" if ctx.get("sel") else "Replace file"
        if gen:
            Btn(fr, "Insert at cursor", lambda: app.ai_apply(code, "insert", ctx), kind="primary", role="bg", height=26, padx=10).pack(side="left", padx=(0, 5))
            Btn(fr, "Copy", lambda: self._copy(code), kind="outline", role="bg", height=26, padx=10).pack(side="left")
        else:
            Btn(fr, rep, lambda: app.ai_review(code, ctx), kind="primary", role="bg", height=26, padx=10).pack(side="left", padx=(0, 5))
            Btn(fr, "Insert at cursor", lambda: app.ai_apply(code, "insert", ctx), kind="outline", role="bg", height=26, padx=10).pack(side="left", padx=(0, 5))
            Btn(fr, "Copy", lambda: self._copy(code), kind="outline", role="bg", height=26, padx=10).pack(side="left")
        self.chat.window_create("end", window=fr, padx=6, pady=4)
        self.chat.insert("end", "\n")

    def _copy(self, code):
        self.app.copy_text(code, "Code copied")

    # ---- sending --------------------------------------------------------------
    def build_context(self, include_file, include_out, mode="ask"):
        app, ed = self.app, self.app.cur
        parts, ctx = [], {"ed": ed, "sel": None, "mode": mode}
        scope = "[Scope: the whole file. If you change code, return the complete updated file.]"
        if mode == "generate":
            scope = ("[Scope: write NEW code for the request. Return ONLY the new code in one fenced code block; "
                     "it will be inserted at the cursor. Match the language and style of the file.]")
        if ed:
            t = ed.text
            lang = LANG_LABEL[ed.lang]
            fence = ed.lang if ed.lang != "text" else ""
            sel = ""
            if t.tag_ranges("sel"):
                a, b = t.index("sel.first"), t.index("sel.last")
                sel = t.get(a, b)
                self.mark_n += 1
                na, nb = "ai_a%d" % self.mark_n, "ai_b%d" % self.mark_n
                t.mark_set(na, a)
                t.mark_gravity(na, "left")
                t.mark_set(nb, b)
                t.mark_gravity(nb, "right")
                ctx["sel"] = (na, nb)
                if mode != "generate":
                    scope = "[Scope: ONLY the selected code. Return just the replacement for the selection.]"
            if include_file and not sel:                 # a selection is all the model needs: less to send = faster answer
                code = ed.get_text()
                if len(code) > 12000:
                    code = code[:12000] + "\n... (truncated)"
                parts.append("File: %s (%s)\n```%s\n%s\n```" % (ed.title(), lang, fence, code))
            if sel:
                parts.append("Selected code:\n```%s\n%s\n```" % (fence, sel))
        if include_out:
            out = app.bottom.term.get_all().strip() or app.bottom.output.get_all().strip()
            if out:
                parts.append("Program output / errors:\n```\n%s\n```" % out[-5000:])
        parts.append(scope)
        return "\n\n".join(parts), ctx

    def on_send(self):
        if self.busy:
            self.stop()
            return
        prompt = self.get_input()
        if not prompt:
            return
        self.inp.delete("1.0", "end")
        if self.gen_mode:
            self.gen_mode = False
            ed = self.app.cur
            lang = LANG_LABEL[ed.lang] if ed else "Python"
            self.send("Write %s code for this task: %s" % (lang, prompt), self.t_file.on, self.t_out.on, mode="generate")
        else:
            self.send(prompt, self.t_file.on, self.t_out.on)
        self.inp.focus_set()

    def ask(self, text, include_file=True):
        """Programmatic entry (welcome page, menus)."""
        self.app.show_ai(True)
        self.send(text, include_file and self.app.cur is not None, False)

    def quick(self, kind):
        self.app.show_ai(True)
        if self.busy:
            return
        ed = self.app.cur
        if kind == "generate":
            self.gen_mode = True
            self._set_placeholder()
            self.inp.focus_set()
            self._focus_in()
            self.inp.delete("1.0", "end")
            self.inp.insert("1.0", "")
            return
        if kind == "error_help":
            err = self.app.last_error_text()
            if not err.strip():
                self.app.toast(tr("Nothing to explain yet - run your program first"), "info")
                return
            doc = explain_error(err, self.app.reply_ar())
            self.msgs.append({"role": "user", "content": tr("Explain the last error"), "api": ""})
            self.msgs.append({"role": "assistant", "content": ("**" + tr("Quick diagnosis (works offline)") + "**\n\n" + doc) if doc else
                              tr("I could not recognise this error offline. Press Fix and I will ask the online assistant."),
                              "ctx": {"ed": ed, "sel": None, "mode": "ask"}})
            self.render()
            return
        if not ed:
            self.app.toast("Open a file first", "warn")
            return
        if kind == "convert":
            prompt = ("Convert this code to idiomatic C++17." if ed.lang == "python" else "Convert this code to clean, idiomatic Python 3.")
        else:
            prompt = AI_PROMPTS[kind]
        prefix = ""
        if kind == "fix":
            doc = explain_error(self.app.last_error_text(), self.app.reply_ar())
            if doc:
                prefix = "**" + tr("Quick diagnosis (works offline)") + "**\n\n" + doc + "\n\n---\n\n"
        self.send(prompt, True, kind == "fix", prefix=prefix)

    def send(self, prompt, include_file=True, include_out=False, mode="ask", prefix=""):
        app = self.app
        if self.busy:
            return
        chat = mode == "ask" and not prefix and not include_out and is_small_talk(prompt)
        if chat:                                       # no file attached to a 'hello': fewer tokens, faster answer
            include_file = False
        ctx_text, ctx = self.build_context(include_file, include_out, mode)
        extra = self._mentioned_files(prompt)
        if extra:
            ctx_text = extra + "\n\n" + ctx_text
        self.msgs.append({"role": "user", "content": prompt, "api": prompt + "\n\n" + ctx_text})
        self.msgs.append({"role": "assistant", "content": prefix, "pre": prefix, "raw": "", "ctx": ctx})
        self.busy = True
        self.send_b.set_text("Stop")
        self.render(streaming=True)
        self.rid = app.ai_request(app.ai.system_prompt(), self._api_messages(), on_delta=self.on_delta,
                                  on_done=self.on_done, on_error=self.on_error,
                                  max_tokens=500 if chat else 2400, chat=chat)
        if self.rid is None:
            self.msgs = self.msgs[:-2]
            self.busy = False
            self.send_b.set_text("Send")
            self.render()
            return
        self._tick()

    def _mentioned_files(self, prompt, limit=2, size=8000):
        """Files of the open folder that the question names (e.g. 'utils.py') are attached - only those, never the project."""
        folder = self.app.cfg.get("folder") or ""
        if not folder or not os.path.isdir(folder):
            return ""
        names = set(re.findall(r"[\w\-]+\.(?:py|pyw|c|cc|cpp|cxx|h|hpp|txt|json|md|csv)", prompt or "", re.I))
        cur = self.app.cur.path if self.app.cur else None
        out = []
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules", "venv", ".venv", "build")]
            for f in files:
                if f in names and len(out) < limit:
                    p = os.path.join(root, f)
                    if cur and os.path.abspath(p) == os.path.abspath(cur):
                        continue
                    try:
                        with open(p, "r", encoding="utf-8", errors="replace") as fh:
                            txt = fh.read(size + 1)
                    except OSError:
                        continue
                    out.append("File: %s\n```\n%s\n```" % (os.path.relpath(p, folder), txt[:size] + ("\n... (truncated)" if len(txt) > size else "")))
            if len(out) >= limit:
                break
        return "\n\n".join(out)

    def _api_messages(self):
        hist = [m for m in self.msgs[:-1]][-12:]
        while hist and hist[0]["role"] != "user":
            hist = hist[1:]
        out = []
        for i, m in enumerate(hist):
            is_last = i == len(hist) - 1
            text = m.get("api") if (m["role"] == "user" and is_last) else m["content"]
            if text and not is_last and len(text) > 2000:      # older turns: keep the gist, not every line of code again
                text = text[:1400] + "\n…\n" + text[-500:]
            if text:
                out.append({"role": m["role"], "content": text})
        return out

    def on_delta(self, text):
        m = self.msgs[-1]
        if "raw" not in m:
            m["content"] += text
        else:                                  # some free models think out loud: hide '<think>...</think>' (and never send it back)
            m["raw"] += text
            r = m["raw"]
            if "</think>" in r:
                r = r.split("</think>")[-1].lstrip()
            elif r.lstrip().startswith("<think>"):
                r = ""
            m["content"] = m.get("pre", "") + r
        self.need = True

    def on_done(self):
        self.busy = False
        threading.Thread(target=save_chat, args=([dict(role=m["role"], content=m["content"]) for m in self.msgs],), daemon=True).start()
        self.send_b.set_text("Send")
        self.render()
        self.app.set_status(tr("Assistant") + ": done")

    def on_error(self, msg):
        self.busy = False
        self.send_b.set_text("Send")
        m = self.msgs[-1]
        m["content"] += ("\n\n" if m["content"] else "") + "⚠ " + msg
        if self.app.ai.provider() == "free":
            m["content"] += "\n\n" + tr("The free online service is not answering. Press 'Set up local AI' above: it installs a free assistant on this PC (no account) in one step.")
            self.app.toast(tr("Set up the free local assistant?"), "info", 9000, action=(tr("Set up"), self.enable_local_ai))
        doc = explain_error(self.app.last_error_text(), self.app.reply_ar())
        if doc and doc not in m["content"]:
            m["content"] += "\n\n**" + tr("Meanwhile, from the error text (offline)") + "**\n\n" + doc
        self.render()
        self.app.set_status(tr("Assistant") + ": error")
        self.app.toast(msg, "error", 5000)

    def stop(self):
        self.app.ai_cancel(self.rid)
        self.busy = False
        self.send_b.set_text("Send")
        if self.msgs and self.msgs[-1]["role"] == "assistant":
            self.msgs[-1]["content"] += "\n\n(stopped)"
        self.render()

    def _tick(self):
        if not self.busy:
            return
        if self.need:
            self.need = False
            self._stream_render()
        self.after(70, self._tick)


# ----------------------------------------------------------------------------
#  Home / welcome page
# ----------------------------------------------------------------------------
class CardStrip(tk.Canvas):
    """The start cards on ONE canvas: rounded (follows the Shapes setting), one hue each in colourful mode,
    they float in one after another and lift when you point at them."""
    H = 124

    def __init__(self, master, app, specs, role="bg", inset=0, host=None):
        super().__init__(master, height=self.H, highlightthickness=0, bd=0)
        self.app, self.specs, self.role, self.inset, self.host = app, specs, role, inset, host
        n = len(specs)
        self.hv, self.pr, self.intro = [0.0] * n, [0.0] * n, [1.0] * n
        self.hot = -1
        self.bind("<Configure>", lambda e: self.paint())
        self.bind("<Motion>", self._move)
        self.bind("<Leave>", lambda e: self._hot(-1))
        self.bind("<ButtonPress-1>", self._down)
        self.bind("<ButtonRelease-1>", self._up)

    def _box(self, i):
        n, w, gap = len(self.specs), max(self.winfo_width() - 2 * self.inset, 400), 14
        cw = (w - gap * (n - 1)) / n
        return self.inset + i * (cw + gap), cw

    def _at(self, x, y):
        for i in range(len(self.specs)):
            x0, cw = self._box(i)
            if x0 <= x <= x0 + cw and 4 <= y <= self.H - 4:
                return i
        return -1

    def _ease(self, arr, i, target, ms, name):
        a = arr[i]
        tween((name, id(self), i), ms, lambda p: (arr.__setitem__(i, a + (target - a) * p), self.paint()), ease=ease_out_quint)

    def _hot(self, i):
        if i == self.hot:
            return
        for k in range(len(self.specs)):
            self._ease(self.hv, k, 1.0 if k == i else 0.0, 220, "card-hv")
        self.hot = i
        self.configure(cursor="hand2" if i >= 0 else "arrow")

    def _move(self, e):
        self._hot(self._at(e.x, e.y))

    def _down(self, e):
        i = self._at(e.x, e.y)
        if i >= 0:
            self._ease(self.pr, i, 1.0, 70, "card-pr")

    def _up(self, e):
        i = self._at(e.x, e.y)
        for k in range(len(self.specs)):
            if self.pr[k] > 0:
                self._ease(self.pr, k, 0.0, 240, "card-pr")
        if i >= 0:
            self.app.root.after(60, self.specs[i][3])

    def play_intro(self):
        for i in range(len(self.specs)):
            self.intro[i] = 0.0
            tween(("card-in", id(self), i), 640, lambda p, i=i: (self.intro.__setitem__(i, p), self.paint()), delay=i * 90, ease=ease_out_expo)
        self.paint()

    def paint(self):
        th = T()
        self.delete("all")
        self._imgs = []
        self.configure(bg=th[self.role])
        f_b, f_s = self.app.ui_bold, self.app.ui_font
        wall = self.host.glass_wall() if (th.get("glass") and self.host) else None
        if wall:                                                     # the welcome colour field continues behind the cards
            ox, oy = self.host.strip_origin()
            self.create_image(0, 0, image=wall.photo(ox, oy, max(self.winfo_width(), 1), self.H, 2), anchor="nw")
            self._imgs.append(wall.photo(ox, oy, max(self.winfo_width(), 1), self.H, 2))
        warm = []
        for i, (icon, title, hint, fn, hue) in enumerate(self.specs):
            x0, cw = self._box(i)
            a = max(0.0, min(1.0, self.intro[i]))
            if a <= 0.01:
                continue
            a = 1.0 if a > 0.97 else round(a * 5) / 5.0            # 5 fade levels: corner images are reused from the cache
            col = hue if th.get("hues") else th["accent"]
            hv, pr = self.hv[i], self.pr[i]
            y0 = 8 + (1 - a) * 22 - hv * 4 + pr * 2
            y1 = y0 + self.H - 20
            fz = lambda c: mix(th["bg"], c, a)
            fill = fz(mix(th["panel"], th["panel2"], hv * .6))
            if wall:                                                 # Liquid Glass card: refracts the field, lifts on hover
                fz = lambda c: c
                lg_rect(self, x0, y0, x0 + cw, y1, R(16), th, k=hv, lift=hv, m=10, wall=wall, ox=ox + int(x0), oy=oy + 8)
                warm.append((int(round(x0 + cw)) - int(round(x0)), int(round(y1)) - int(round(y0)), ox + int(x0), oy + 8))
                lg_rect(self, x0 + 16, y0 + 16, x0 + 58, y0 + 58, R(12), th, tint=col, tint_a=.30 + .12 * hv, m=0)
            else:
                aa_round_rect(self, x0, y0, x0 + cw, y1, R(16), fill, line=fz(mix(th["border"], col, hv)))
                aa_round_rect(self, x0 + 16, y0 + 16, x0 + 58, y0 + 58, R(12), fz(mix(fill, col, .18 + .1 * hv)))
            draw_icon(self, icon, x0 + 37, y0 + 37, 9, fz(col), 1.7)
            self.create_text(x0 + 16, y0 + 74, text=visual(tr(title)), anchor="w", fill=fz(th["fg"]), font=f_b)
            self.create_text(x0 + 16, y0 + 94, text=visual(K(tr(hint))), anchor="w", fill=fz(th["muted"]), font=f_s)
        if warm and getattr(self, "_warm_key", None) != (wall.key, tuple(warm)):
            self._warm_key = (wall.key, tuple(warm))             # render the hover states ahead, one per idle moment
            jobs = [(w_, h_, ox_, oy_, q) for (w_, h_, ox_, oy_) in warm for q in (.5, 1.0)]

            def step(dark=th["dark"]):
                if jobs and self._warm_key[0] == wall.key:
                    w_, h_, ox_, oy_, q = jobs.pop(0)
                    lg_photo(w_, h_, R(16), dark, None, 0.0, wall, ox_, oy_, q, 10, q)
                    self.after(90, step)
            self.after(2500, step)

    retheme = paint


class WelcomePage(tk.Frame):
    W = 760

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.canvas)
        self.win = self.canvas.create_window(0, 210, window=self.inner, anchor="n", width=self.W)
        self.sw = SmoothWheel(self.canvas, "canvas", bind=False)
        self.canvas.bind("<Configure>", self._layout)
        self.inner.bind("<Configure>", self._sync)
        for wd in (self.canvas, self.inner):
            wd.bind("<MouseWheel>", self._wheel)
            wd.bind("<Button-4>", lambda e: self._scroll(-3))
            wd.bind("<Button-5>", lambda e: self._scroll(3))
            try:
                wd.bind("<TouchpadScroll>", self.sw.on_touchpad)
            except tk.TclError:
                pass
        self.retheme()

    def _wheel(self, e):
        return self.sw.on_wheel(e)

    def _scroll(self, n):
        self.sw.add_lines(n)

    def _sync(self, e=None):
        try:
            self.canvas.configure(scrollregion=(0, 0, max(self.canvas.winfo_width(), 1), 210 + self.inner.winfo_reqheight() + 30))
        except tk.TclError:
            pass

    def glass_wall(self):
        """The Liquid Glass colour field for the current theme and width (None when glass is off)."""
        th = T()
        if not th.get("glass"):
            return None
        w = max(self.canvas.winfo_width(), 1)
        key = (th["bg"], th["accent"], w)
        if getattr(self, "_wall", None) is None or self._wall_key != key:
            self._wall, self._wall_key = GlassWall(th, w, fade_to=210 + CardStrip.H), key
        return self._wall

    def strip_origin(self):
        w = max(self.canvas.winfo_width(), 1)
        return int(w / 2 - self.W / 2), 210

    def _paint_wall(self):
        c = self.canvas
        c.delete("wall")
        wall = self.glass_wall()
        if wall is None:
            return
        w = max(c.winfo_width(), 1)
        img = wall.photo(0, 0, w, 210 + CardStrip.H, 2)
        c._wall_img = img
        c.create_image(0, 0, image=img, anchor="nw", tags=("wall",))
        c.tag_lower("wall")
        try:
            self.cards.paint()
        except (AttributeError, tk.TclError):
            pass

    def _layout(self, e=None):
        if T().get("glass"):
            w0 = max(self.canvas.winfo_width(), 1)
            if getattr(self, "_wall_w", None) != w0:
                self._wall_w = w0
                if getattr(self, "_wall_job", None):
                    self.after_cancel(self._wall_job)
                self._wall_job = self.after(90, self._paint_wall)
        else:
            self.canvas.delete("wall")
            self._wall_w = None
        if getattr(self, "_intro_on", False):          # the entrance animation owns the position until it ends
            return
        w = max(self.canvas.winfo_width(), 1)
        self.canvas.coords(self.win, w / 2, 210)
        self._hero(w)
        self._sync()

    def _hero(self, w, a=1.0):
        """Logo + name + tagline, drawn straight on the canvas. `a` (0..1) fades it in during the intro."""
        th, c = T(), self.canvas
        c.delete("hero")
        cx = w / 2
        before = set(c.find_all())
        fam = self.app.ui_font.cget("family")
        if getattr(self, "_hf", (None,))[0] != fam:
            self._hf = (fam, tkfont.Font(family=fam, size=fs(30), weight="bold"), tkfont.Font(family=fam, size=fs(30)), tkfont.Font(family=fam, size=fs(13)))
        _, fb, fr, ft = self._hf
        fz = lambda col: mix(th["bg"], col, a)
        draw_logo(c, cx, 78, 31 + 3 * a, glow=not th.get("glass"), fade=a)
        w1, w2, gap = fb.measure("Legend"), fr.measure("Code"), 10
        x0 = cx - (w1 + gap + w2) / 2
        c.create_text(x0, 146, text="Legend", anchor="w", fill=fz(th["fg"]), font=fb)
        c.create_text(x0 + w1 + gap, 146, text="Code", anchor="w", fill=fz(th["accent"]), font=fr)
        c.create_text(cx, 184, text=tr("Code. Build. Create."), fill=fz(th["muted"]), font=ft)
        for i in set(c.find_all()) - before:
            c.addtag_withtag("hero", i)
        c.tag_lower("hero")
        c.tag_lower("wall")

    def play_intro(self):
        """Entrance: the hero fades in while the content glides up (instant when animations are off)."""
        def go():
            try:
                self.update_idletasks()

                def step(p):
                    w = max(self.canvas.winfo_width(), 1)      # read every frame: the page may still be settling its size
                    self.canvas.coords(self.win, w / 2, 210 + 30 * (1 - p))
                    self._hero(w, p)
                self._intro_on = True

                def end():
                    self._intro_on = False
                    self._layout()
                tween(("welcome", id(self)), 700, step, end, ease=ease_out_expo)
                self.cards.play_intro()
            except tk.TclError:
                pass
        self.after_idle(go)

    def retheme(self):
        th = T()
        self.configure(bg=th["bg"])
        self.canvas.configure(bg=th["bg"])
        self.inner.configure(bg=th["bg"])
        self.rebuild()
        self._wall_w = None
        self._layout()

    def rebuild(self):
        app, th = self.app, T()
        for w in self.inner.winfo_children():
            w.destroy()
        f, fb = app.ui_font, app.ui_bold
        self.cards = CardStrip(self.inner, app, [
            ("newfile", "New Python File", "Ctrl+N", lambda: app.new_file("python"), HUES["files"]),
            ("newfile", "New C++ File", "Start a C++ program", lambda: app.new_file("cpp", starter=True), HUES["search"]),
            ("open", "Open File", "Ctrl+O", app.open_file, HUES["run"]),
            ("openfolder", "Open Folder", "Ctrl+Shift+O", app.open_folder, HUES["ai"])], "bg", inset=26, host=self)
        self.cards.pack(fill="x")
        cols = tk.Frame(self.inner, bg=th["bg"])
        cols.pack(fill="x", padx=26, pady=(28, 0))
        cols.grid_columnconfigure(0, weight=1, uniform="r")
        cols.grid_columnconfigure(1, weight=1, uniform="r")
        self._recent(cols, 0, "Recent projects", app.cfg.get("recent_folders", []), app.open_recent_folder,
                     "Folders you open will appear here.")
        self._recent(cols, 1, "Recent files", app.cfg.get("recent_files", []), app.open_file,
                     "Files you open will appear here.")
        ai = tk.Frame(self.inner, bg=th["panel"], highlightthickness=1, highlightbackground=th["border"])
        ai.pack(fill="x", padx=26, pady=(30, 0))
        ic = tk.Canvas(ai, width=34, height=34, highlightthickness=0, bd=0, bg=th["panel"])
        draw_icon(ic, "ai", 16, 18, 9, th["accent"])
        ic.pack(side="left", padx=(12, 0), pady=10)
        self.ask_var = tk.StringVar()
        e = tk.Entry(ai, textvariable=self.ask_var, font=f)
        style_entry(e, "panel")
        e.configure(highlightthickness=0)
        e.pack(side="left", fill="x", expand=True, ipady=8, padx=8)
        Btn(ai, "Ask the assistant", self._ask, kind="primary", role="panel", height=30, padx=14).pack(side="right", padx=10, pady=8)
        e.bind("<Return>", lambda ev: (self._ask(), "break")[1])
        self.ask_entry = e
        TLabel(self.inner, text=K(tr("Built-in assistant · no account needed        Ctrl+Shift+P  commands        F5  run        Ctrl+L  assistant")),
                 bg=th["bg"], fg=th["dim"], font=f).pack(pady=(14, 16))

    def _ask(self):
        text = self.ask_var.get().strip()
        if not text:
            self.app.show_ai(True)
            self.app.ai_panel.focus_input()
            return
        self.ask_var.set("")
        self.app.ai_panel.ask(text, include_file=False)

    def _card(self, parent, icon, title, hint, fn):
        th, app = T(), self.app
        card = tk.Frame(parent, bg=th["panel"], highlightthickness=1, highlightbackground=th["border"], cursor="hand2")
        ic = tk.Canvas(card, width=40, height=40, highlightthickness=0, bd=0, bg=th["panel"], cursor="hand2")
        round_rect(ic, 2, 2, 38, 38, 10, fill=mix(th["panel"], th["accent"], .16), outline="")
        draw_icon(ic, icon, 20, 20, 8, th["accent"], 1.6)
        ic.pack(anchor="w", padx=14, pady=(14, 8))
        t1 = TLabel(card, text=title, bg=th["panel"], fg=th["fg"], font=app.ui_bold, anchor="w", cursor="hand2")
        t1.pack(fill="x", padx=14)
        t2 = TLabel(card, text=K(hint), bg=th["panel"], fg=th["muted"], font=app.ui_font, anchor="w", cursor="hand2")
        t2.pack(fill="x", padx=14, pady=(2, 14))
        parts = (card, ic, t1, t2)

        def on(v):
            for p in parts:
                try:
                    p.configure(bg=mix(th["panel"], th["accent"], .07) if v else th["panel"])
                except tk.TclError:
                    pass
            card.configure(highlightbackground=th["accent"] if v else th["border"])
        for p in parts:
            p.bind("<Enter>", lambda e: on(True))
            p.bind("<Leave>", lambda e: on(False))
            p.bind("<Button-1>", lambda e: fn())
            p.bind("<MouseWheel>", self._wheel)
        return card

    def _recent(self, parent, col, title, items, fn, empty):
        th, app = T(), self.app
        box = tk.Frame(parent, bg=th["bg"])
        box.grid(row=0, column=col, sticky="nsew", padx=6)
        TLabel(box, text=title, bg=th["bg"], fg=th["fg"], font=app.ui_bold, anchor="w").pack(fill="x", pady=(0, 6))
        items = [p for p in items if os.path.exists(p)][:5]
        if not items:
            TLabel(box, text=empty, bg=th["bg"], fg=th["dim"], font=app.ui_font, anchor="w", justify="left").pack(fill="x")
        for p in items:
            row = tk.Frame(box, bg=th["bg"], cursor="hand2")
            row.pack(fill="x", pady=1)
            a = TLabel(row, text=os.path.basename(p.rstrip("/\\")) or p, bg=th["bg"], fg=th["accent"], font=app.ui_font, anchor="w", cursor="hand2")
            a.pack(side="left")
            b = TLabel(row, text="   " + shorten_path(os.path.dirname(p.rstrip("/\\")), 30), bg=th["bg"], fg=th["dim"], font=app.ui_font, anchor="w", cursor="hand2")
            b.pack(side="left")
            for w in (row, a, b):
                w.bind("<Button-1>", lambda e, p=p: fn(p))
                w.bind("<Enter>", lambda e, a=a: a.configure(fg=th["fg"]))
                w.bind("<Leave>", lambda e, a=a: a.configure(fg=th["accent"]))


# ----------------------------------------------------------------------------
#  Main application
# ----------------------------------------------------------------------------
# ======================================================================================================
# Legend Academy: learn a language by typing code over a faint copy that loses words every round.
# ======================================================================================================
ACADEMY_PATH = os.path.join(HOME, ".legend_academy.json")
ACADEMY_LEVELS, ACADEMY_PER_LEVEL, ACADEMY_PASS = 10, 3, 0.90
ACADEMY_HIDE = (0.0, 0.25, 0.5, 0.8)         # share of words hidden in rounds 1..4
ACADEMY_LANGS = {"python": "Python", "cpp": "C++"}
ACADEMY_BANK = {
    "python": {
        1: ['name = "Legend"\nprint("Hello", name)', 'x = 5\ny = 3\nprint(x + y)'],
        2: ['for i in range(5):\n    print(i * i)', 'age = 17\nif age >= 18:\n    print("adult")\nelse:\n    print("young")'],
        3: ['def square(n):\n    return n * n\n\nprint(square(7))', 'fruits = ["apple", "date", "fig"]\nfor f in fruits:\n    print(f.upper())'],
        4: ['scores = {"ali": 90, "sara": 95}\nfor name, s in scores.items():\n    print(name, s)',
            'count = 0\nwhile count < 3:\n    count += 1\n    print("round", count)'],
        5: ['def is_prime(n):\n    if n < 2:\n        return False\n    for d in range(2, int(n ** 0.5) + 1):\n        if n % d == 0:\n            return False\n    return True'],
        6: ['class Player:\n    def __init__(self, name):\n        self.name = name\n        self.score = 0\n\n    def add(self, points):\n        self.score += points'],
        7: ['evens = [n for n in range(20) if n % 2 == 0]\ntotal = sum(evens)\nprint(total)',
            'words = "legend code academy".split()\nlengths = {w: len(w) for w in words}\nprint(lengths)'],
        8: ['def fib(n, memo={}):\n    if n < 2:\n        return n\n    if n not in memo:\n        memo[n] = fib(n - 1) + fib(n - 2)\n    return memo[n]'],
        9: ['with open("notes.txt", "w") as f:\n    for i in range(3):\n        f.write(f"line {i}\\n")',
            'try:\n    value = int(input("number: "))\nexcept ValueError:\n    print("not a number")'],
        10: ['def binary_search(items, target):\n    lo, hi = 0, len(items) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n        if items[mid] == target:\n            return mid\n        if items[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1'],
    },
    "cpp": {
        1: ['#include <iostream>\nusing namespace std;\n\nint main() {\n    cout << "Hello" << endl;\n    return 0;\n}'],
        2: ['int x = 5;\nint y = 3;\ncout << x + y << endl;', 'int age;\ncin >> age;\nif (age >= 18) cout << "adult";'],
        3: ['for (int i = 0; i < 5; i++) {\n    cout << i * i << endl;\n}'],
        4: ['int square(int n) {\n    return n * n;\n}', 'int total = 0;\nwhile (total < 10) {\n    total += 3;\n}'],
        5: ['vector<int> v = {3, 1, 2};\nsort(v.begin(), v.end());\nfor (int x : v) cout << x << " ";'],
        6: ['struct Player {\n    string name;\n    int score = 0;\n};'],
        7: ['map<string, int> ages;\nages["ali"] = 17;\nfor (auto& p : ages) {\n    cout << p.first << " " << p.second << endl;\n}'],
        8: ['bool isPrime(int n) {\n    if (n < 2) return false;\n    for (int d = 2; d * d <= n; d++)\n        if (n % d == 0) return false;\n    return true;\n}'],
        9: ['class Counter {\npublic:\n    void add() { value++; }\n    int get() const { return value; }\nprivate:\n    int value = 0;\n};'],
        10: ['int binarySearch(vector<int>& a, int t) {\n    int lo = 0, hi = a.size() - 1;\n    while (lo <= hi) {\n        int mid = (lo + hi) / 2;\n        if (a[mid] == t) return mid;\n        if (a[mid] < t) lo = mid + 1;\n        else hi = mid - 1;\n    }\n    return -1;\n}'],
    },
}


def academy_load():
    try:
        with open(ACADEMY_PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def academy_save(d):
    try:
        tmp = ACADEMY_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ACADEMY_PATH)
    except OSError:
        pass


def academy_clean(code):
    """Make a snippet typeable: spaces not tabs, no trailing spaces, ASCII only, short."""
    code = code.replace("\t", "    ").replace("\r", "")
    lines = [l.rstrip() for l in code.strip("\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    code = "\n".join(lines[:18])
    return code if code and all(32 <= ord(c) < 127 or c == "\n" for c in code) else ""


ACADEMY_TOPICS = {
    "python": ["Variables and printing", "Conditions and loops", "Functions and lists", "Dictionaries and while",
               "Thinking in functions", "Classes", "Comprehensions", "Recursion and memory", "Files and errors", "Binary search"],
    "cpp": ["Your first program", "Variables and input", "The for loop", "Functions and while", "Vectors and sorting",
            "Structs", "Maps", "Prime numbers", "Classes", "Binary search"],
}
STR_AR.update({
    "Export as an app (.exe / .app)": "صدّر كتطبيق (.exe / .app)", "Classroom": "الفصل", "Debug": "تنقيح (Debug)", "Toggle breakpoint": "نقطة توقف", "Split editor": "تقسيم الشاشة", "Custom shortcuts": "تخصيص الاختصارات",
    "Community": "المجتمع", "Daily challenge": "التحدي اليومي", "Theme editor": "محرر الثيمات", "Source control (Git)": "التحكم بالنسخ (Git)",
    "Account & friends": "الحساب والأصدقاء", "Admin panel": "لوحة المدير", "File history…": "سجل النسخ…", "Restart Legend Code": "إعادة تشغيل البرنامج",
    "Live preview (HTML / Markdown)": "معاينة مباشرة (HTML / Markdown)", "Take the tour again": "الجولة التعريفية",
    "Beta updates": "النسخ التجريبية", "Get new versions early, before everyone else. They may have bugs - tell us about them.": "تجيك النسخ الجديدة قبل الكل. ممكن فيها أخطاء - بلّغنا عنها.",
    "Send crash reports": "إرسال تقارير الأعطال", "If the app hits an error, send only the error text (no code or files) so it gets fixed.": "إذا صار خطأ في البرنامج، يرسل نص الخطأ بس (بدون كود أو ملفات) عشان ينصلح.",
    "Live error checking": "كشف الأخطاء وأنت تكتب", "Underline mistakes while you type: red for errors, yellow for likely mistakes.": "يحط خط تحت الأخطاء وأنت تكتب: أحمر للأخطاء وأصفر للأخطاء المحتملة.", "Code rooms": "غرف الكود", "What's New": "وش الجديد",
    "Variables and printing": "المتغيرات والطباعة", "Conditions and loops": "الشروط والحلقات", "Functions and lists": "الدوال والقوائم",
    "Dictionaries and while": "القواميس و while", "Thinking in functions": "التفكير بالدوال", "Classes": "الكلاسات",
    "Comprehensions": "الكتابة المختصرة للقوائم", "Recursion and memory": "الاستدعاء الذاتي والذاكرة", "Files and errors": "الملفات والأخطاء",
    "Binary search": "البحث الثنائي", "Your first program": "أول برنامج", "Variables and input": "المتغيرات والإدخال",
    "The for loop": "حلقة for", "Functions and while": "الدوال و while", "Vectors and sorting": "vector والترتيب", "Structs": "struct",
    "Maps": "map", "Prime numbers": "الأعداد الأولية",
    "Explanation": "الشرح", "This line": "هذا السطر", "This round": "هذي الجولة", "Whole code": "الكود كامل",
    "Accuracy": "الدقة", "Speed": "السرعة", "Mistakes": "الأخطاء", "WPM": "كلمة/د", "Copy": "نسخ", "Skip": "تخطي",
    "New exercise (AI)": "تمرين جديد (AI)", "Start typing - the cursor is already in the code.": "ابدأ الكتابة - المؤشر جاهز داخل الكود.",
    "Expected": "المتوقع", "You typed": "كتبت",
})


def bring_front(w, root):
    """Open a window in front and keep it there: a menu closing hands focus back to the main window, which used to
    push a freshly opened window behind it (it flashed and vanished)."""
    try:
        w.transient(root)
    except tk.TclError:
        pass

    def up(n=0):
        try:
            if not w.winfo_exists():
                return
            w.deiconify()
            w.lift()
            w.focus_force()
            if n == 0:
                w.attributes("-topmost", True)
                w.after(400, lambda: w.winfo_exists() and w.attributes("-topmost", False))
            if n < 2:
                w.after(120, lambda: up(n + 1))
        except tk.TclError:
            pass
    w.after(30, up)


def log_crash(where):
    """Append the current exception to the crash log (never raises)."""
    try:
        import traceback
        with open(CRASH_LOG, "a", encoding="utf-8") as f:
            f.write("\n[%s] %s\n%s" % (time.strftime("%Y-%m-%d %H:%M:%S"), where, traceback.format_exc()))
    except Exception:
        pass


def _A(en, ar):
    return ar.replace("C++", "C++\u200e") if _LANG[0] == "ar" else en


ACADEMY_ROUND_TIPS = (
    ("Round 1 - copy. Type over the faint copy and get the shape right: spaces, brackets, quotes and colons.",
     "الجولة 1 - نسخ. اكتب فوق النسخة الباهتة وركّز على الشكل: المسافات والأقواس وعلامات التنصيص والنقطتين."),
    ("Round 2 - a quarter of the words are hidden (the _ marks). Read the line's explanation and write what fits.",
     "الجولة 2 - ربع الكلمات مخفية (مكان _). اقرأ شرح السطر واكتب الكلمة اللي تناسب."),
    ("Round 3 - half the words are gone. You are writing the code from understanding now, not copying.",
     "الجولة 3 - نص الكلمات مخفية. الحين أنت تكتب من فهمك مو نسخ."),
    ("Round 4 - 80% hidden. This is writing the program from memory - exactly what you'll do in real projects.",
     "الجولة 4 - 80% مخفية. هذي كتابة البرنامج من راسك، نفس اللي بتسويه في مشاريعك."),
)

# (regex, English, Arabic) - the first match explains the line. {0},{1} are regex groups.
_EXPLAIN = {
    "python": [
        (r"^\s*$", "An empty line: Python ignores it, it only makes the code easier to read.", "سطر فاضي: بايثون يتجاهله، فايدته يخلي الكود أسهل للقراءة."),
        (r"^\s*import (\w+)", "Loads the '{0}' module so you can use its tools.", "يستدعي مكتبة '{0}' عشان تستخدم أدواتها."),
        (r"^\s*from (\w+) import (.+)", "Takes {1} from the '{0}' module.", "ياخذ {1} من مكتبة '{0}'."),
        (r"^\s*class (\w+)", "Defines a class '{0}': a blueprint for objects that carry their own data and functions.", "يعرّف كلاس اسمه '{0}': قالب تصنع منه كائنات لها بياناتها ودوالها."),
        (r"^\s*def __init__\(self(.*)\)", "The constructor: runs automatically when a new object is created and sets its starting data.", "الدالة البانية: تشتغل تلقائياً لما تسوي كائن جديد وتحط بياناته الأولى."),
        (r"^\s*def (\w+)\((.*)\)", "Defines a function '{0}' that takes ({1}). The indented lines under it are its body.", "يعرّف دالة اسمها '{0}' تاخذ ({1}). الأسطر المزاحة تحتها هي جسمها."),
        (r"^\s*return (.+)", "Ends the function and gives back {0} to whoever called it.", "ينهي الدالة ويرجّع {0} للي ناداها."),
        (r"^\s*for (\w+), (\w+) in (.+)\.items\(\):", "Loops over the dictionary {2}: '{0}' gets each key and '{1}' its value.", "يلف على القاموس {2}: '{0}' ياخذ كل مفتاح و'{1}' قيمته."),
        (r"^\s*for (\w+) in range\((.+)\):", "Repeats the block, with '{0}' counting through range({1}) (starts at 0, stops before the end).", "يكرر الكتلة، و'{0}' يعد على range({1}) (يبدأ من 0 ويوقف قبل النهاية)."),
        (r"^\s*for (\w+) in (.+):", "Takes each item of {1}, one at a time, into '{0}' and runs the block for it.", "ياخذ كل عنصر من {1} واحد واحد في '{0}' ويشغّل الكتلة عليه."),
        (r"^\s*while (.+):", "Keeps repeating the block as long as ({0}) is true. Make sure it becomes false at some point.", "يكرر الكتلة دام ({0}) صحيح. لازم يصير خطأ في النهاية وإلا تعلق الحلقة."),
        (r"^\s*if (.+):", "Checks a condition: the indented block runs only if ({0}) is true.", "يفحص شرط: الكتلة المزاحة تشتغل بس إذا ({0}) صحيح."),
        (r"^\s*elif (.+):", "Otherwise, if ({0}) is true, this block runs instead.", "وإلا، إذا ({0}) صحيح، تشتغل هذي الكتلة بدالها."),
        (r"^\s*else:", "Runs when none of the conditions above were true.", "تشتغل إذا ولا شرط فوق كان صحيح."),
        (r"^\s*try:", "Tries the block; if an error happens, Python jumps to 'except' instead of crashing.", "يجرّب الكتلة؛ لو صار خطأ يروح لـ except بدل ما يطيح البرنامج."),
        (r"^\s*except (\w+)", "Catches a {0} error from the try block and handles it here.", "يمسك خطأ من نوع {0} صار في try ويتعامل معه هنا."),
        (r"^\s*with open\((.+?)\) as (\w+):", "Opens the file {0} as '{1}' and closes it by itself when the block ends.", "يفتح الملف {0} باسم '{1}' ويقفله لحاله لما تخلص الكتلة."),
        (r"^\s*(\w+)\.write\((.+)\)", "Writes {1} into the file.", "يكتب {1} داخل الملف."),
        (r"^\s*print\((.*)\)", "Shows {0} on the screen (in the terminal).", "يطبع {0} على الشاشة (في الترمنال)."),
        (r"^\s*self\.(\w+) = (.+)", "Stores {1} inside the object as '{0}', so every method can reach it.", "يحفظ {1} داخل الكائن باسم '{0}' عشان كل الدوال توصل له."),
        (r"^\s*self\.(\w+) \+= (.+)", "Adds {1} to the object's '{0}'.", "يزيد '{0}' حق الكائن بمقدار {1}."),
        (r"^\s*(\w+) \+= (.+)", "Adds {1} to '{0}' (short for {0} = {0} + {1}).", "يزيد '{0}' بمقدار {1} (اختصار لـ {0} = {0} + {1})."),
        (r"^\s*(\w+), (\w+) = (.+)", "Gives two variables values at once: '{0}' and '{1}'.", "يعطي متغيرين قيم مرة وحدة: '{0}' و'{1}'."),
        (r"^\s*(\w+) = \[(.+) for (.+)\]", "Builds the list '{0}' in one line: for each item, keep {1}.", "يبني القائمة '{0}' في سطر واحد: لكل عنصر ياخذ {1}."),
        (r"^\s*(\w+) = \{(.+) for (.+)\}", "Builds the dictionary '{0}' in one line.", "يبني القاموس '{0}' في سطر واحد."),
        (r"^\s*(\w+) = \[(.*)\]", "Creates a list '{0}': an ordered group of values inside [ ].", "يسوي قائمة '{0}': مجموعة قيم مرتبة داخل [ ]."),
        (r"^\s*(\w+) = \{(.*)\}", "Creates a dictionary '{0}': key: value pairs inside {{ }}.", "يسوي قاموس '{0}': أزواج مفتاح: قيمة داخل {{ }}."),
        (r"^\s*(\w+) = int\(input\((.*)\)\)", "Asks the user for input, turns it into a whole number and stores it in '{0}'.", "يطلب من المستخدم يكتب شي، يحوله لرقم صحيح ويحفظه في '{0}'."),
        (r"^\s*(\w+) = input\((.*)\)", "Waits for the user to type something and stores the text in '{0}'.", "ينتظر المستخدم يكتب ويحفظ النص في '{0}'."),
        (r'^\s*(\w+) = ".*"', "Stores a piece of text (a string) in the variable '{0}'.", "يحفظ نص (string) في المتغير '{0}'."),
        (r"^\s*(\w+)\[(.+)\] = (.+)", "Puts {2} into '{0}' at [{1}].", "يحط {2} في '{0}' عند [{1}]."),
        (r"^\s*(\w+) = (.+)", "Creates the variable '{0}' and stores {1} in it.", "يسوي متغير اسمه '{0}' ويحفظ فيه {1}."),
    ],
    "cpp": [
        (r"^\s*$", "An empty line - only for readability.", "سطر فاضي - بس عشان الكود يصير أوضح."),
        (r"^\s*#include <(\w+)>", "Brings in the <{0}> library so the program can use its tools.", "يضيف مكتبة <{0}> عشان البرنامج يستخدم أدواتها."),
        (r"^\s*using namespace std;", "Lets you write cout instead of std::cout.", "يخليك تكتب cout بدل std::cout."),
        (r"^\s*int main\(\)", "main is where every C++ program starts running.", "main هي المكان اللي يبدأ منه أي برنامج C++."),
        (r"^\s*return 0;", "Ends main and tells the system the program finished fine (0 = no error).", "ينهي main ويقول للنظام إن البرنامج خلص تمام (0 = بدون خطأ)."),
        (r"^\s*return (.+);", "Ends the function and sends back {0}.", "ينهي الدالة ويرجّع {0}."),
        (r"^\s*(struct|class) (\w+)", "Defines a {0} '{1}': its own type that groups data (and functions).", "يعرّف {0} اسمه '{1}': نوع خاص فيك يجمع بيانات (ودوال)."),
        (r"^\s*(public|private):", "Members below are {0}: public = anyone can use them, private = only the class itself.", "الأعضاء تحت {0}: public يقدر يستخدمها أي أحد، private الكلاس نفسه بس."),
        (r"^\s*};", "Closes the struct/class - C++ needs the ; after it.", "يقفل الـ struct/class، و C++ يحتاج ; بعده."),
        (r"^\s*}", "Closes the block that the matching { opened.", "يقفل الكتلة اللي فتحها القوس { المقابل."),
        (r"^\s*for \((.+?);(.+?);(.+?)\)", "A for loop: start ({0}), keep going while ({1}), and after each turn ({2}).", "حلقة for: البداية ({0})، تستمر دام ({1})، وبعد كل لفة ({2})."),
        (r"^\s*for \((.+?) : (\w+)\)", "Goes through every element of {1}, one at a time.", "يمر على كل عنصر في {1} واحد واحد."),
        (r"^\s*while \((.+)\)", "Repeats while ({0}) is true.", "يكرر دام ({0}) صحيح."),
        (r"^\s*if \((.+?)\)", "Runs what follows only if ({0}) is true.", "يشغّل اللي بعده بس إذا ({0}) صحيح."),
        (r"^\s*else", "Runs when the if condition was false.", "يشتغل إذا شرط if كان خطأ."),
        (r"^\s*cout << (.+);", "Prints {0} to the screen. << sends each piece to the output, endl starts a new line.", "يطبع {0} على الشاشة. << يرسل كل جزء للمخرج، و endl ينزل سطر."),
        (r"^\s*cin >> (\w+);", "Reads what the user types into '{0}'.", "يقرا اللي يكتبه المستخدم ويحطه في '{0}'."),
        (r"^\s*sort\((.+)\);", "Sorts the elements from smallest to largest.", "يرتب العناصر من الأصغر للأكبر."),
        (r"^\s*(vector|map)<(.+)> (\w+)", "Creates a {0} named '{2}' that holds {1}.", "يسوي {0} اسمه '{2}' يحفظ {1}."),
        (r"^\s*(int|bool|double|float|char|string|void) (\w+)\((.*)\)", "Defines a function '{1}' that takes ({2}) and returns a {0}.", "يعرّف دالة '{1}' تاخذ ({2}) وترجّع {0}."),
        (r"^\s*(int|bool|double|float|char|string) (\w+)(?: = (.+))?;", "Declares a {0} variable '{1}'.", "يعرّف متغير نوعه {0} اسمه '{1}'."),
        (r"^\s*(\w+)\[(.+)\] = (.+);", "Stores {2} in '{0}' under [{1}].", "يحفظ {2} في '{0}' عند [{1}]."),
        (r"^\s*(\w+) \+= (.+);", "Adds {1} to '{0}'.", "يزيد '{0}' بمقدار {1}."),
        (r"^\s*(\w+)\+\+", "Adds 1 to '{0}'.", "يزيد '{0}' بواحد."),
        (r"^\s*(\w+) = (.+);", "Puts {1} into '{0}'.", "يحط {1} في '{0}'."),
    ],
}

_CHAR_HELP = {
    "(": ("( opens the brackets of a call or condition.", "( يفتح أقواس استدعاء أو شرط."),
    ")": (") closes the brackets.", ") يقفل الأقواس."),
    ":": (": ends a Python header line (if, for, def...) - the block under it is indented.", ": ينهي سطر بداية في بايثون (if, for, def...) والكتلة تحته مزاحة."),
    ";": ("; ends a statement in C++.", "; ينهي الأمر في C++."),
    '"': ('" opens or closes a piece of text.', '" يفتح أو يقفل نص.'),
    "{": ("{ opens a block (or a dictionary).", "{ يفتح كتلة (أو قاموس)."),
    "}": ("} closes the block.", "} يقفل الكتلة."),
    "[": ("[ opens a list or an index.", "[ يفتح قائمة أو رقم عنصر."),
    "]": ("] closes it.", "] يقفلها."),
    "=": ("= stores a value (== compares two values).", "= يحفظ قيمة (و == يقارن قيمتين)."),
    ".": (". reaches inside something: a method or a field.", ". يدخل داخل الشي: دالة أو خاصية فيه."),
    ",": (", separates values.", ", يفصل بين القيم."),
}


def academy_explain(line, lang):
    for pat, en, ar in _EXPLAIN.get(lang, []):
        m = re.match(pat, line)
        if m:
            gs = [(g or "").strip() for g in m.groups()]
            try:
                return _A(en, ar).format(*gs)
            except (IndexError, KeyError, ValueError):
                return _A(en, ar)
    return _A("A line of code - read it piece by piece: names, operators and brackets.", "سطر كود - اقراه قطعة قطعة: الأسماء والعمليات والأقواس.")


class AcademyWindow:
    SIDE_W = 310

    def __init__(self, app):
        self.app = app
        self.data = academy_load()
        self.lang = self.data.get("last_lang", "python") if self.data.get("last_lang") in ACADEMY_LANGS else "python"
        self.target, self.typed, self.errors = "", "", 0
        self.shown = ""                                   # what the text widget currently shows (one char per target char)
        self.round, self.hidden, self.round_acc = 0, set(), []
        self.t_start = None
        self.gen_rid = None
        self._cur_line = -1
        th = app.theme
        self.th = th
        panel = th.get("panel", th["bg"])
        muted = th.get("muted", th["fg"])
        self.w = w = tk.Toplevel(app.root)
        bring_front(w, app.root)
        w.title(tr("Legend Academy"))
        w.configure(bg=th["bg"])
        w.geometry("1120x720")
        w.minsize(860, 560)
        fam = app.ui_font.cget("family")
        self.fam = fam
        # header
        top = tk.Frame(w, bg=th["bg"])
        top.pack(fill="x", padx=24, pady=(18, 4))
        tk.Label(top, text="Legend Academy", font=(fam, fs(21), "bold"), bg=th["bg"], fg=th["accent"]).pack(side="left")
        self.lang_btns = {}
        for k, label in ACADEMY_LANGS.items():
            b = Btn(top, label, lambda k=k: self.set_lang(k), kind="outline", role="bg", height=30, padx=14)
            b.pack(side="right", padx=4)
            self.lang_btns[k] = b
        info = tk.Frame(w, bg=th["bg"])
        info.pack(fill="x", padx=24)
        self.level_l = tk.Label(info, font=(fam, fs(13), "bold"), bg=th["bg"], fg=th["fg"])
        self.level_l.pack(side="left")
        self.steps = tk.Canvas(info, height=38, width=300, bg=th["bg"], highlightthickness=0)
        self.steps.pack(side="right")
        self.bar = tk.Canvas(w, height=6, bg=th["bg"], highlightthickness=0)
        self.bar.pack(fill="x", padx=24, pady=(8, 10))
        bottom = tk.Frame(w, bg=th["bg"])
        bottom.pack(side="bottom", fill="x", padx=24, pady=(0, 16))
        body = tk.Frame(w, bg=th["bg"])
        body.pack(fill="both", expand=True, padx=24, pady=(0, 10))
        # explanation side card
        side = tk.Frame(body, bg=panel, width=self.SIDE_W, highlightthickness=1, highlightbackground=th.get("border", th["fg"]))
        side.pack(side="right", fill="y", padx=(12, 0))
        side.pack_propagate(False)
        wrap = self.SIDE_W - 36
        anchor, just = ("e", "right") if _LANG[0] == "ar" else ("w", "left")
        self._anchor, self._just = anchor, just

        def head(t):
            tk.Label(side, text=visual(tr(t)), font=(fam, fs(10), "bold"), bg=panel, fg=th["accent"], anchor=anchor).pack(fill="x", padx=16, pady=(14, 2))

        def body_l(size=11, color=None):
            l = tk.Label(side, font=(fam, fs(size)), bg=panel, fg=color or th["fg"], wraplength=wrap, justify=just, anchor=anchor)
            l.pack(fill="x", padx=16)
            return l
        head("Explanation")
        self.topic_l = body_l(13)
        self.topic_l.configure(font=(fam, fs(13), "bold"))
        head("This line")
        self.code_l = tk.Label(side, font=(app.font.cget("family"), fs(10)), bg=mix(panel, th["fg"], .06), fg=th["fg"], anchor="w",
                               justify="left", wraplength=wrap, padx=8, pady=5)
        self.code_l.pack(fill="x", padx=16, pady=(2, 4))
        self.line_l = body_l(11)
        self.err_l = body_l(10, th.get("red", "#ff6b7f"))
        head("This round")
        self.round_tip = body_l(10, muted)
        # typing box
        box = tk.Frame(body, bg=panel, highlightthickness=1, highlightbackground=th.get("border", th["fg"]))
        box.pack(side="left", fill="both", expand=True)
        self.text = tk.Text(box, font=(app.font.cget("family"), fs(17)), bg=panel, fg=th["fg"], bd=0,
                            highlightthickness=0, padx=24, pady=20, wrap="none", insertbackground=th["accent"], insertwidth=3,
                            cursor="xterm", spacing1=5, spacing3=5, undo=False)
        self.text.pack(fill="both", expand=True)
        ghost = mix(panel, th["fg"], .30)
        self.text.tag_configure("ok", foreground=th["fg"])
        self.text.tag_configure("bad", foreground=th.get("red", "#ff6b7f"), background=mix(panel, th.get("red", "#ff6b7f"), .20))
        self.text.tag_configure("ghost", foreground=ghost)
        self.text.tag_configure("gap", foreground=mix(panel, th["accent"], .55))
        self.text.tag_configure("cur", background=mix(panel, th["accent"], .07))
        self.text.tag_lower("cur")
        self.text.bind("<Key>", self.on_key)
        for seq in ("<Control-v>", "<Command-v>", "<<Paste>>", "<Button-2>", "<Button-3>", "<<Cut>>"):
            self.text.bind(seq, lambda e: "break")         # no pasting in a typing course
        self.text.bind("<Button-1>", lambda e: (self.text.focus_set(), "break")[1])   # the cursor stays where you type
        # bottom row: stats + actions
        self.stats = tk.Canvas(bottom, height=44, width=420, bg=th["bg"], highlightthickness=0)
        self.stats.pack(side="left")
        self.cert_b = Btn(bottom, "Certificate", self.certificate, kind="primary", role="bg", height=32, padx=14)
        Btn(bottom, "New exercise (AI)", self.ai_snippet, kind="outline", role="bg", height=32, padx=12).pack(side="right", padx=4)
        Btn(bottom, "Skip", self.next_snippet, kind="outline", role="bg", height=32, padx=12).pack(side="right", padx=4)
        self._stat = (None, None)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", lambda e: self.close())
        self.set_lang(self.lang)
        self.draw_stats(None, None)
        self.text.focus_set()

    # ---------- progress ----------
    def prog(self):
        p = self.data.setdefault(self.lang, {})
        p.setdefault("level", 1)
        p.setdefault("done", 0)
        p.setdefault("accs", [])
        p.setdefault("wpms", [])
        p.setdefault("seen", [])
        return p

    def set_lang(self, k):
        self.lang = k
        self.data["last_lang"] = k
        for kk, b in self.lang_btns.items():
            b.kind = "primary" if kk == k else "outline"
            try:
                b.retheme() if hasattr(b, "retheme") else b.paint()
            except Exception:
                pass
        self.next_snippet()

    def pick_snippet(self):
        p = self.prog()
        lvl = p["level"]
        for L in range(lvl, 0, -1):                     # this level's bank first, then the nearest easier one
            pool = [s for s in ACADEMY_BANK[self.lang].get(L, []) if s not in p["seen"][-12:]]
            if pool:
                return random.choice(pool)
        return random.choice(ACADEMY_BANK[self.lang].get(lvl) or ACADEMY_BANK[self.lang][1])

    def next_snippet(self, code=None):
        if self.gen_rid is None and code is None:
            p = self.prog()
            # higher levels have few built-in exercises: ask the AI for fresh ones when it is available
            if p["level"] >= 5 and random.random() < 0.6 and self.app.ai.ready():
                self.ai_snippet()
                return
        self.start(code or self.pick_snippet())

    def start(self, code):
        self.target = code
        self.round = 0
        self.round_acc = []
        p = self.prog()
        p["seen"] = (p["seen"] + [code])[-30:]
        words = [m.span() for m in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*|\d+", code)]
        random.Random(hash(code) & 0xffff).shuffle(words)
        self.words = words
        self.begin_round()

    def begin_round(self):
        if not self.w.winfo_exists():
            return
        k = int(round(len(self.words) * ACADEMY_HIDE[self.round]))
        self.hidden = set()
        for a, b in self.words[:k]:
            self.hidden.update(range(a, b))
        self.typed, self.errors, self.t_start = "", 0, None
        self.shown = ""
        self.render(full=True)
        self.update_labels()
        self.round_tip.configure(text=visual(_A(*ACADEMY_ROUND_TIPS[self.round])))
        self.err_l.configure(text="")
        self._cur_line = -1
        self.explain_line()

    # ---------- typing ----------
    def on_key(self, e):
        try:
            return self._on_key(e)
        except Exception:                                # a typing course must never freeze on a bad key
            log_crash("academy key")
            return "break"

    def _on_key(self, e):
        if e.state & 0x4 or e.state & 0x8 and IS_MAC:     # let Ctrl/Cmd shortcuts through untouched
            return None
        tgt, pos = self.target, len(self.typed)
        if pos >= len(tgt):
            return "break"
        if self.t_start is None:
            self.t_start = time.perf_counter()
        ks = e.keysym
        wrong = None
        if ks == "BackSpace":
            if self.typed:
                self.typed = self.typed[:-1]
                line = self.typed.rsplit("\n", 1)[-1]
                if "\n" in self.typed and line and not line.strip():
                    self.typed = self.typed[:len(self.typed) - len(line)]   # leading indent goes back with one press
        elif ks in ("Return", "KP_Enter"):
            if tgt[pos] == "\n":
                self.typed += "\n"
            else:
                self.errors += 1
                wrong = ("Enter", tgt[pos])
        elif ks == "Tab":
            while len(self.typed) < len(tgt) and tgt[len(self.typed)] == " ":
                self.typed += " "
        elif e.char and len(e.char) == 1 and e.char.isprintable():
            line = self.typed.rsplit("\n", 1)[-1]
            if e.char != " " and tgt[pos] == " " and not line.strip():
                while len(self.typed) < len(tgt) and tgt[len(self.typed)] == " ":   # indentation: skip it for you
                    self.typed += " "
                pos = len(self.typed)
                if pos >= len(tgt):
                    self.render()
                    return "break"
            if tgt[pos] == "\n":
                self.errors += 1
                wrong = (e.char, "Enter")
            else:
                if e.char != tgt[pos]:
                    self.errors += 1
                    wrong = (e.char, tgt[pos])
                self.typed += e.char
        else:
            return "break"
        self.render()
        self.show_mistake(wrong)
        self.explain_line()
        self.draw_stats(*self.live_stats())
        if len(self.typed) >= len(tgt):
            self.finish_round()
        return "break"

    def _cell(self, i):
        """(text, tag) for target position i given what has been typed."""
        tgt, typed = self.target, self.typed
        ch = tgt[i]
        if i < len(typed):
            return ("\n" if ch == "\n" else (typed[i] if typed[i] != "\n" else " ")), ("ok" if typed[i] == ch else "bad")
        if ch == "\n" or ch == " ":
            return ch, "ghost"
        if i in self.hidden:
            return "_", "gap"
        return ch, "ghost"

    def render(self, full=False):
        """Redraw only the characters that changed (one text char per target char), so typing stays instant."""
        t, tgt = self.text, self.target
        t.configure(state="normal")
        cells = [self._cell(i) for i in range(len(tgt))]
        if full or len(self.shown) != len(tgt):
            t.delete("1.0", "end")
            for s, tag in cells:
                t.insert("end", s, tag)
        else:
            for i, (s, tag) in enumerate(cells):
                if self.shown[i] != s + tag:
                    a = "1.0 + %d chars" % i
                    t.delete(a)
                    t.insert(a, s, tag)
        self.shown = [s + tag for s, tag in cells]
        t.mark_set("insert", "1.0 + %d chars" % len(self.typed))
        t.see("insert")

    def live_stats(self):
        if not self.t_start or not self.typed:
            return None, None
        n = max(1, len(self.typed.replace("\n", "").replace(" ", "")))
        acc = max(0.0, 1.0 - self.errors / n)
        secs = max(0.5, time.perf_counter() - self.t_start)
        return acc, (len(self.typed) / 5.0) / (secs / 60.0)

    def explain_line(self):
        tgt, pos = self.target, min(len(self.typed), max(0, len(self.target) - 1))
        ln = tgt[:pos].count("\n")
        if ln == self._cur_line:
            return
        self._cur_line = ln
        lines = tgt.split("\n")
        line = lines[ln] if ln < len(lines) else ""
        self.code_l.configure(text=line.strip() or " ")
        self.line_l.configure(text=visual(academy_explain(line, self.lang)))
        t = self.text
        t.tag_remove("cur", "1.0", "end")
        t.tag_add("cur", "%d.0" % (ln + 1), "%d.0" % (ln + 2))

    def show_mistake(self, wrong):
        if not wrong:
            if self.err_l.cget("text") and self.typed and self.typed[-1:] == self.target[len(self.typed) - 1:len(self.typed)]:
                self.err_l.configure(text="")
            return
        got, want = wrong
        msg = "%s: %s    %s: %s" % (tr("Expected"), want, tr("You typed"), got)
        tip = _CHAR_HELP.get(want)
        if tip:
            msg += "\n" + _A(*tip)
        self.err_l.configure(text=visual(msg))

    def draw_stats(self, acc, wpm):
        c, th = self.stats, self.th
        c.delete("all")
        items = ((tr("Accuracy"), "%d%%" % (acc * 100) if acc is not None else "-",
                  th.get("green", th["accent"]) if acc is None or acc >= ACADEMY_PASS else th.get("red", "#ff6b7f")),
                 (tr("Speed"), ("%d %s" % (wpm, tr("WPM"))) if wpm is not None else "-", th["fg"]),
                 (tr("Mistakes"), str(self.errors), th["fg"] if not self.errors else th.get("red", "#ff6b7f")))
        x = 0
        for label, val, col in items:
            c.create_text(x, 12, text=visual(label), anchor="w", fill=th.get("muted", th["fg"]), font=(self.fam, fs(9)))
            c.create_text(x, 31, text=val, anchor="w", fill=col, font=(self.fam, fs(14), "bold"))
            x += 130

    def finish_round(self):
        n = max(1, len(self.target.replace("\n", "").replace(" ", "")))
        acc = max(0.0, 1.0 - self.errors / n)
        secs = max(0.5, time.perf_counter() - (self.t_start or time.perf_counter()))
        wpm = (len(self.target) / 5.0) / (secs / 60.0)
        self.round_acc.append(acc)
        p = self.prog()
        p["accs"] = (p["accs"] + [round(acc, 3)])[-200:]
        p["wpms"] = (p["wpms"] + [round(wpm, 1)])[-200:]
        self.draw_stats(acc, wpm)
        self.round += 1
        if self.round < len(ACADEMY_HIDE):
            self.update_labels()
            self.app.root.after(700, self.begin_round)
            return
        snippet_acc = sum(self.round_acc) / len(self.round_acc)
        if snippet_acc >= ACADEMY_PASS:
            p["done"] += 1
            if p["done"] >= ACADEMY_PER_LEVEL:
                if p["level"] < ACADEMY_LEVELS:
                    p["level"] += 1
                    p["done"] = 0
                    self.app.toast(tr("Level up! You are now level %d") % p["level"], "success", 4000)
                else:
                    p["graduated"] = True
                    self.app.toast(tr("You finished the academy - your certificate is ready"), "success", 6000)
        else:
            self.app.toast(tr("Under 90%% accuracy - this exercise doesn't count yet, try another"), "warn", 3500)
        academy_save(self.data)
        self.round = len(ACADEMY_HIDE) - 1
        self.update_labels()
        self.app.root.after(900, self.next_snippet)

    def update_labels(self):
        p = self.prog()
        th = self.th
        name = ACADEMY_LANGS[self.lang]
        self.level_l.configure(text=visual("%s  ·  %s %d / %d" % (name, tr("Level"), p["level"], ACADEMY_LEVELS)))
        self.topic_l.configure(text=visual("%s %d: %s" % (tr("Level"), p["level"],
                                                          tr(ACADEMY_TOPICS[self.lang][min(p["level"], ACADEMY_LEVELS) - 1]))))
        # round stepper: four dots, the current one filled
        c = self.steps
        c.delete("all")
        n = len(ACADEMY_HIDE)
        for i in range(n):
            x = 300 - (n - i) * 70 + 24
            done, cur = i < self.round, i == self.round
            col = th["accent"] if (done or cur) else mix(th["bg"], th["fg"], .25)
            if i:
                c.create_line(x - 56, 11, x - 10, 11, fill=th["accent"] if done or cur else mix(th["bg"], th["fg"], .18), width=2)
            if cur:
                c.create_oval(x - 9, 2, x + 9, 20, fill=mix(th["bg"], th["accent"], .25), outline=th["accent"], width=2)
            else:
                c.create_oval(x - 6, 5, x + 6, 17, fill=col if done else th["bg"], outline=col, width=2)
            c.create_text(x, 27, text="%d%%" % int(ACADEMY_HIDE[i] * 100) if i else visual(tr("Copy")),
                          fill=th["fg"] if cur else th.get("muted", th["fg"]), font=(self.fam, fs(8)))
        c = self.bar
        c.delete("all")
        W = max(10, c.winfo_width() if c.winfo_width() > 10 else 1000)
        frac = ((p["level"] - 1) + p["done"] / ACADEMY_PER_LEVEL) / ACADEMY_LEVELS if not p.get("graduated") else 1.0
        c.create_rectangle(0, 0, W, 6, fill=mix(th["bg"], th["fg"], .12), outline="")
        c.create_rectangle(0, 0, max(4, W * frac), 6, fill=th["accent"], outline="")
        if not getattr(self, "_bar_bound", False):
            self._bar_bound = True
            c.bind("<Configure>", lambda e: self.update_labels())
        if p.get("graduated"):
            self.cert_b.pack(side="right", padx=4)
        else:
            self.cert_b.pack_forget()


    # ---------- AI exercises ----------
    def ai_snippet(self):
        if self.gen_rid is not None:
            return
        p = self.prog()
        L = p["level"]
        lang = ACADEMY_LANGS[self.lang]
        topics = ["variables and printing", "if/else", "loops", "functions", "lists/arrays", "dictionaries/maps", "strings",
                  "classes/structs", "recursion", "searching and sorting"]
        prompt = ("Write ONE short %s code snippet for a typing-practice course, level %d of 10 (topic: %s). "
                  "%d to %d lines, no comments, plain ASCII, 4-space indentation, realistic names. "
                  "Reply with only the code in one code block.") % (lang, L, topics[min(L, 10) - 1], 2 + L // 2, 4 + L)
        buf = []
        self.round_tip.configure(text=visual(tr("The assistant is writing a new exercise…")))

        def done():
            self.gen_rid = None
            txt = "".join(buf)
            m = re.search(r"```[a-zA-Z+]*\n(.*?)```", txt, re.S)
            code = academy_clean(m.group(1) if m else txt)
            self.start(code if code and len(code) < 900 else self.pick_snippet())

        def err(msg):
            self.gen_rid = None
            self.start(self.pick_snippet())
        self.gen_rid = self.app.ai_request("You write clean, correct practice code.", [{"role": "user", "content": prompt}],
                                           on_delta=buf.append, on_done=done, on_error=err, max_tokens=500)
        if self.gen_rid is None:
            self.start(self.pick_snippet())

    # ---------- certificate ----------
    def certificate(self):
        p = self.prog()
        if not p.get("graduated"):
            return
        name = (self.app.cfg.get("user_name") or "").strip() or "Legend Student"
        accs, wpms = p["accs"] or [0], p["wpms"] or [0]
        acc = sum(accs) / len(accs)
        wpm = sum(wpms) / len(wpms)
        score = round(min(10.0, 10 * (0.8 * acc + 0.2 * min(1.0, wpm / 40.0))), 1)
        date = time.strftime("%Y-%m-%d")
        cid = hashlib.sha1(("%s|%s|%s|%s" % (name, self.lang, date, score)).encode("utf-8")).hexdigest()[:10].upper()
        lang = ACADEMY_LANGS[self.lang]
        acc_col = self.app.theme["accent"]
        html = CERT_HTML.format(name=html_escape(name), lang=lang, score=score, date=date, cid=cid, acc=acc_col,
                                pct=int(acc * 100), wpm=int(wpm))
        folder = os.path.join(HOME, "Documents") if os.path.isdir(os.path.join(HOME, "Documents")) else HOME
        path = os.path.join(folder, "Legend Academy Certificate - %s - %s.html" % (lang, re.sub(r"[^\w\- ]", "", name) or "student"))
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            self.data.setdefault("certs", []).append(dict(lang=self.lang, score=score, date=date, id=cid))
            academy_save(self.data)
            webbrowser.open("file://" + path.replace("\\", "/") if not path.startswith("/") else "file://" + path)
            self.app.toast(tr("Certificate saved in Documents - print it or save as PDF from the browser"), "success", 6000)
        except OSError as e:
            self.app.toast(str(e)[:100], "error")

    def close(self):
        academy_save(self.data)
        self.w.destroy()
        try:
            self.app.cloud_push_soon(1500)
        except Exception:
            pass


def html_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


CERT_HTML = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>Legend Academy Certificate</title>
<style>
@page {{ size: A4 landscape; margin: 0 }}
body {{ margin: 0; background: #0f1115; display: flex; align-items: center; justify-content: center; min-height: 100vh;
       font-family: "Segoe UI", -apple-system, "Geeza Pro", Tahoma, sans-serif }}
.c {{ width: 1000px; height: 680px; box-sizing: border-box; padding: 56px 70px; background: #fbf8f1; color: #1d1d1f; position: relative;
     border: 14px solid #15171c; outline: 3px solid {acc}; outline-offset: -26px; text-align: center }}
.brand {{ letter-spacing: 6px; font-size: 15px; color: #6a6a6a }}
.brand b {{ color: {acc} }}
h1 {{ font-size: 46px; margin: 18px 0 2px; font-weight: 700 }}
.en {{ font-size: 16px; color: #777; direction: ltr }}
.name {{ font-size: 54px; margin: 34px 0 6px; color: #111; border-bottom: 2px solid {acc}; display: inline-block; padding: 0 40px 8px }}
p {{ font-size: 20px; line-height: 1.8; margin: 18px 0 }}
.score {{ display: inline-block; margin-top: 8px; background: #15171c; color: #fff; border-radius: 50px; padding: 12px 34px; font-size: 26px }}
.score b {{ color: {acc}; font-size: 34px }}
.foot {{ position: absolute; bottom: 44px; left: 70px; right: 70px; display: flex; justify-content: space-between; font-size: 14px; color: #555 }}
.sig {{ border-top: 1px solid #999; padding-top: 6px; min-width: 220px }}
@media print {{ body {{ background: none }} }}
</style></head><body><div class="c">
<div class="brand">LEGEND <b>CODE</b> ACADEMY</div>
<h1>شهادة إتمام</h1><div class="en">Certificate of Completion</div>
<div class="name">{name}</div>
<p>أتمّ بنجاح جميع مستويات أكاديمية ليجيند كود في لغة <b>{lang}</b><br>
<span class="en">has successfully completed all 10 levels of the Legend Code Academy in {lang}</span></p>
<div class="score">التقييم <b>{score}</b> / 10 &nbsp;·&nbsp; الدقة {pct}% &nbsp;·&nbsp; {wpm} WPM</div>
<div class="foot"><div class="sig">Legend Code · حسان / MATRIX</div><div>{date}</div><div>ID: {cid}</div></div>
</div></body></html>"""


ENGINE_RUNTIME = r'''# Legend Engine runtime - plays a Legend Engine project with pygame(-ce). Started by Legend Code.
import json, os, sys, math, importlib.util, traceback
import pygame

PROJ = sys.argv[1]
SCENE = sys.argv[2] if len(sys.argv) > 2 else None
with open(os.path.join(PROJ, "project.lgame"), encoding="utf-8") as f:
    P = json.load(f)
SCN = SCENE or P.get("main_scene", "main")
with open(os.path.join(PROJ, "scenes", SCN + ".json"), encoding="utf-8") as f:
    S = json.load(f)
W, H = int(P.get("width", 960)), int(P.get("height", 540))
pygame.init()
try:
    pygame.mixer.init()
except Exception:
    pass
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption(P.get("name", "Legend Engine game"))
clock = pygame.time.Clock()
FONT_CACHE = {}
IMG_CACHE = {}
SND_CACHE = {}


def font(size):
    if size not in FONT_CACHE:
        FONT_CACHE[size] = pygame.font.SysFont(None, size)
    return FONT_CACHE[size]


def color(c, default=(200, 200, 200)):
    try:
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


SHEETS = {}


def image(path, w, h, flip=False, pixel=False, tile=0, frames=1, frame=0):
    key = (path, int(w), int(h), flip, pixel, tile, frames, frame)
    if key not in IMG_CACHE:
        try:
            if path not in SHEETS:
                SHEETS[path] = pygame.image.load(os.path.join(PROJ, path)).convert_alpha()
            img = SHEETS[path]
            if frames > 1:                             # a sprite sheet: frames side by side, take one
                fw = max(1, img.get_width() // frames)
                img = img.subsurface((fw * (frame % frames), 0, fw, img.get_height())).copy()
            scale = pygame.transform.scale if pixel else pygame.transform.smoothscale
            if tile:                                   # repeat the texture across the whole size (ground, walls)
                t = scale(img, (int(tile), int(tile)))
                surf = pygame.Surface((max(1, int(w)), max(1, int(h))), pygame.SRCALPHA)
                for yy in range(0, int(h), int(tile)):
                    for xx in range(0, int(w), int(tile)):
                        surf.blit(t, (xx, yy))
                img = surf
            else:
                img = scale(img, (max(1, int(w)), max(1, int(h))))
            if flip:
                img = pygame.transform.flip(img, True, False)
            IMG_CACHE[key] = img
        except Exception as e:
            print("Image not found:", path, e)
            IMG_CACHE[key] = None
    return IMG_CACHE[key]


def sound(path):
    if path not in SND_CACHE:
        try:
            SND_CACHE[path] = pygame.mixer.Sound(os.path.join(PROJ, path))
        except Exception:
            SND_CACHE[path] = None
    return SND_CACHE[path]


class Node:
    def __init__(self, d, game):
        self.d = d
        self.game = game
        self.id = d.get("id")
        self.type = d.get("type", "Sprite")
        self.name = d.get("name", self.type)
        self.x, self.y = float(d.get("x", 0)), float(d.get("y", 0))
        self.w, self.h = float(d.get("w", 32)), float(d.get("h", 32))
        self.color = d.get("color", "#cccccc")
        self.image = d.get("image", "")
        self.p = dict(d.get("props", {}))
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.alive = True
        self.visible = True
        self.flip = False
        self.start = (self.x, self.y)
        self.script = None
        self.vars = {}

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), int(self.w), int(self.h))

    def destroy(self):
        self.alive = False

    def touching(self, name_or_type):
        return [n for n in self.game.nodes if n is not self and n.alive and (n.name == name_or_type or n.type == name_or_type)
                and self.rect.colliderect(n.rect)]


class Game:
    def __init__(self):
        self.nodes = [Node(d, self) for d in S.get("nodes", [])]
        self.score = 0
        self.vars = {}
        self.cam = [0.0, 0.0]
        self.debug = False
        self.won = self.lost = False
        self.message = ""
        self.keys = pygame.key.get_pressed()
        self.bg = color(S.get("bg", P.get("bg", "#1b1f2a")), (27, 31, 42))
        self.gravity = float(S.get("gravity", 1800))
        self.t = 0.0                                   # game time: pauses with the game, same on every machine
        self.load_scripts()

    def find(self, name):
        for n in self.nodes:
            if n.name == name and n.alive:
                return n
        return None

    def find_all(self, name_or_type):
        return [n for n in self.nodes if n.alive and (n.name == name_or_type or n.type == name_or_type)]

    def spawn(self, d):
        n = Node(d, self)
        self.nodes.append(n)
        return n

    def key(self, name):
        try:
            return self.keys[pygame.key.key_code(name)]
        except Exception:
            return False

    def play(self, path):
        s = sound(path)
        if s:
            s.play()

    def win(self, msg="You win!"):
        self.won, self.message = True, msg

    def lose(self, msg="Game over"):
        self.lost, self.message = True, msg

    def load_scripts(self):
        for n in self.nodes:
            sp = n.d.get("script")
            if not sp:
                continue
            path = os.path.join(PROJ, sp)
            try:
                spec = importlib.util.spec_from_file_location("lscript_%s" % n.id, path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                n.script = mod
            except Exception:
                print("Script error in %s:" % sp)
                traceback.print_exc()

    def call(self, n, fn, *a):
        f = getattr(n.script, fn, None) if n.script else None
        if f:
            try:
                f(n, self, *a)
            except Exception:
                print("Error in %s.%s:" % (n.d.get("script"), fn))
                traceback.print_exc()
                n.script = None

    def solids(self):
        return [n for n in self.nodes if n.alive and (n.type in ("Solid", "Platform", "Mover") or (n.type == "Door" and not n.vars.get("open")))]

    def move_collide(self, n, dx, dy):
        n.x += dx
        r = n.rect
        for s in self.solids():
            if s is not n and r.colliderect(s.rect):
                if dx > 0:
                    n.x = s.rect.left - n.w
                elif dx < 0:
                    n.x = s.rect.right
                n.vx = 0 if n.type != "Enemy" else -n.vx
                if n.type == "Enemy":
                    n.flip = not n.flip
                r = n.rect
        n.y += dy
        r = n.rect
        n.on_ground = False
        for s in self.solids():
            if s is not n and r.colliderect(s.rect):
                if dy > 0:
                    n.y = s.rect.top - n.h
                    n.on_ground = True
                elif dy < 0:
                    n.y = s.rect.bottom
                n.vy = 0
                r = n.rect

    def update(self, dt):
        self.t += dt
        self.keys = pygame.key.get_pressed()
        k = self.keys
        for n in list(self.nodes):
            if not n.alive:
                continue
            t = n.type
            if t == "Player":
                speed = float(n.p.get("speed", 260))
                left = k[pygame.K_LEFT] or k[pygame.K_a]
                right = k[pygame.K_RIGHT] or k[pygame.K_d]
                if n.p.get("mode", "platformer") == "fps":         # first person: turn with left/right, walk with up/down
                    up = k[pygame.K_UP] or k[pygame.K_w]
                    down = k[pygame.K_DOWN] or k[pygame.K_s]
                    n.ang = getattr(n, "ang", float(n.p.get("angle", 0))) + (right - left) * 2.6 * dt
                    step = (up - down) * speed * dt
                    self.move_collide(n, math.cos(n.ang) * step, 0)
                    self.move_collide(n, 0, math.sin(n.ang) * step)
                    n.vx = n.vy = step / max(dt, 1e-6) * 0.01
                elif n.p.get("mode", "platformer") == "topdown":
                    up = k[pygame.K_UP] or k[pygame.K_w]
                    down = k[pygame.K_DOWN] or k[pygame.K_s]
                    vx, vy = (right - left) * speed, (down - up) * speed
                    if vx and vy:
                        vx, vy = vx * 0.7071, vy * 0.7071
                    self.move_collide(n, vx * dt, 0)
                    self.move_collide(n, 0, vy * dt)
                else:
                    n.vx = (right - left) * speed
                    n.vy = min(n.vy + self.gravity * dt, 1400)
                    self.move_collide(n, n.vx * dt, 0)
                    self.move_collide(n, 0, n.vy * dt)
                if right and not left:
                    n.flip = False
                elif left and not right:
                    n.flip = True
                if n.y > float(S.get("kill_y", H * 3)):
                    n.x, n.y = n.start
                    n.vx = n.vy = 0
                    self.lives_hit(n)
            elif t == "Enemy":
                if not n.vx:
                    n.vx = float(n.p.get("speed", 90))
                rng = float(n.p.get("range", 160))
                if abs(n.x - n.start[0]) > rng:
                    n.vx = -abs(n.vx) if n.x > n.start[0] else abs(n.vx)
                    n.flip = n.vx < 0
                if n.p.get("fly", False):                  # flyers bob up and down instead of falling
                    t_ = self.t
                    n.y = n.start[1] + float(n.p.get("bob", 30)) * math.sin(t_ * 2.5 + n.start[0] * 0.01)
                    n.x += n.vx * dt
                elif n.p.get("gravity", True):
                    n.vy = min(n.vy + self.gravity * dt, 1400)
                    self.move_collide(n, n.vx * dt, 0)
                    self.move_collide(n, 0, n.vy * dt)
                else:
                    self.move_collide(n, n.vx * dt, 0)
            elif t == "Mover":
                ax, ay = float(n.p.get("dx", 120)), float(n.p.get("dy", 0))
                per = max(0.2, float(n.p.get("period", 3)))
                ph = math.sin(self.t * 2 * math.pi / per)
                n.x, n.y = n.start[0] + ax * ph, n.start[1] + ay * ph
            self.call(n, "on_update", dt)
        players = self.find_all("Player")
        for pl in players:
            for o in self.nodes:
                if o is pl or not o.alive or not pl.rect.inflate(4, 4).colliderect(o.rect):
                    continue
                if o.type == "Coin":
                    o.alive = False
                    self.score += int(o.p.get("value", 1))
                    if o.p.get("sound"):
                        self.play(o.p["sound"])
                elif o.type == "Enemy":
                    if pl.vy > 0 and pl.rect.bottom - o.rect.top < 18 and o.p.get("stompable", True):
                        o.alive = False
                        pl.vy = -float(pl.p.get("jump", 620)) * 0.6
                        self.score += int(o.p.get("value", 5))
                    else:
                        pl.x, pl.y = pl.start
                        pl.vx = pl.vy = 0
                        self.lives_hit(pl)
                elif o.type == "Goal":
                    self.win(o.p.get("message", "You win!"))
                elif o.type == "Hazard":
                    pl.x, pl.y = pl.start
                    pl.vx = pl.vy = 0
                    self.lives_hit(pl)
                elif o.type == "Bouncer" and pl.vy >= 0:
                    pl.vy = -float(o.p.get("power", 1000))
                    if o.p.get("sound"):
                        self.play(o.p["sound"])
                elif o.type == "Pickup":
                    o.alive = False
                    kind = o.p.get("kind", "gem")
                    if kind == "life":
                        pl.p["lives"] = int(pl.p.get("lives", 3)) + 1
                    elif kind == "key":
                        self.vars["keys"] = self.vars.get("keys", 0) + 1
                    else:
                        self.score += int(o.p.get("value", 5))
                elif o.type == "Checkpoint":
                    pl.start = (o.x, o.y + o.h - pl.h)
                    o.vars["hit"] = True
                elif o.type == "Door" and not o.vars.get("open") and self.vars.get("keys", 0) > 0:
                    self.vars["keys"] -= 1
                    o.vars["open"] = True
                    o.visible = False
                self.call(pl, "on_collide", o)
                self.call(o, "on_collide", pl)
        self.nodes = [n for n in self.nodes if n.alive]
        cam = next((n for n in self.nodes if n.type == "Camera"), None)
        tgt = self.find(cam.p.get("follow", "Player")) if cam else (players[0] if players and S.get("camera_follow", True) else None)
        if tgt:
            cx, cy = tgt.x + tgt.w / 2 - W / 2, tgt.y + tgt.h / 2 - H / 2
            sm = 1 - math.exp(-dt * 8)
            self.cam[0] += (cx - self.cam[0]) * sm
            self.cam[1] += (cy - self.cam[1]) * sm

    def lives_hit(self, pl):
        lives = int(pl.p.get("lives", 3)) - 1
        pl.p["lives"] = lives
        if lives <= 0:
            self.lose()

    def draw3d(self, pl):
        """Simple 3D: a ray caster. Solids become walls, everything else stands up as a sprite; the level is still the 2D scene."""
        cx, cy = pl.x + pl.w / 2, pl.y + pl.h / 2
        ang = getattr(pl, "ang", float(pl.p.get("angle", 0)))
        sky = color(S.get("sky", "#6fa8dc"), (111, 168, 220))
        floor = color(S.get("floor", "#3b4a32"), (59, 74, 50))
        screen.fill(sky, (0, 0, W, H // 2))
        screen.fill(floor, (0, H // 2, W, H - H // 2))
        fov, cols = 1.05, W // 4
        walls = [(o.x, o.y, o.x + o.w, o.y + o.h, color(o.color, (90, 100, 120))) for o in self.solids()]
        zbuf = []
        for c in range(cols):
            a = ang + (c / cols - 0.5) * fov
            dx, dy = math.cos(a), math.sin(a)
            best, col, side = 1e9, None, 0
            for (x0, y0, x1, y1, wc) in walls:                 # ray vs rectangle (slab method)
                tx0, tx1 = ((x0 - cx) / dx, (x1 - cx) / dx) if dx else ((-1e9, 1e9) if x0 <= cx <= x1 else (1e9, -1e9))
                ty0, ty1 = ((y0 - cy) / dy, (y1 - cy) / dy) if dy else ((-1e9, 1e9) if y0 <= cy <= y1 else (1e9, -1e9))
                tmin = max(min(tx0, tx1), min(ty0, ty1))
                tmax = min(max(tx0, tx1), max(ty0, ty1))
                if tmax >= max(tmin, 0) and 0 < tmin < best:
                    best, col, side = tmin, wc, 0 if min(tx0, tx1) > min(ty0, ty1) else 1
            dist = best * math.cos(a - ang)
            zbuf.append(dist)
            if col is not None and best < 1e8:
                hgt = min(H * 3, 40 * H / max(dist, 1))
                k = max(0.25, 1 - dist / 1800) * (0.82 if side else 1.0)
                pygame.draw.rect(screen, (int(col[0] * k), int(col[1] * k), int(col[2] * k)), (c * 4, H / 2 - hgt / 2, 4, hgt))
        sprites = []
        for n in self.nodes:
            if n is pl or not n.visible or n.type in ("Solid", "Camera", "Text", "Player") or n.type == "Mover":
                continue
            sx, sy = n.x + n.w / 2 - cx, n.y + n.h / 2 - cy
            d = math.hypot(sx, sy)
            rel = (math.atan2(sy, sx) - ang + math.pi) % (2 * math.pi) - math.pi
            if abs(rel) < fov * 0.7 and d > 8:
                sprites.append((d, rel, n))
        for d, rel, n in sorted(sprites, key=lambda s_: -s_[0]):
            dist = d * math.cos(rel)
            size = max(2, min(H * 2, 40 * H / max(dist, 1) * max(n.w, n.h) / 48))
            x = (rel / fov + 0.5) * W - size / 2
            y = H / 2 - size / 2 + size * 0.15
            colx = int((x + size / 2) // 4)
            if 0 <= colx < len(zbuf) and zbuf[colx] < dist:
                continue                                        # hidden behind a wall
            img = image(n.image, size, size, False, n.p.get("pixel", False)) if n.image else None
            if img:
                screen.blit(img, (x, y))
            else:
                pygame.draw.ellipse(screen, color(n.color, (240, 200, 80)), (x, y, size, size))
        # mini map
        mm = 0.08
        ox, oy = W - 10 - 160, 10
        pygame.draw.rect(screen, (0, 0, 0), (ox - 4, oy - 4, 168, 128))
        for (x0, y0, x1, y1, wc) in walls:
            pygame.draw.rect(screen, wc, (ox + x0 * mm, oy + y0 * mm, max(1, (x1 - x0) * mm), max(1, (y1 - y0) * mm)))
        pygame.draw.circle(screen, (255, 230, 120), (int(ox + cx * mm), int(oy + cy * mm)), 3)
        pygame.draw.line(screen, (255, 230, 120), (ox + cx * mm, oy + cy * mm), (ox + cx * mm + math.cos(ang) * 10, oy + cy * mm + math.sin(ang) * 10))

    def draw(self):
        screen.fill(self.bg)
        cx, cy = self.cam
        fp = [p for p in self.find_all("Player") if p.p.get("mode") == "fps"]
        draw_nodes = self.nodes
        if fp:
            self.draw3d(fp[0])
            draw_nodes = [n for n in self.nodes if n.type == "Text"]
        for n in sorted(draw_nodes, key=lambda n: float(n.d.get("z", 0))):
            if not n.visible or n.type == "Camera":
                continue
            fixed = n.type == "Text" and n.p.get("hud", True)
            x, y = (n.x, n.y) if fixed else (n.x - cx, n.y - cy)
            if n.type == "Text":
                txt = str(n.p.get("text", "Text")).replace("{score}", str(self.score))
                pl = self.find_all("Player")
                txt = txt.replace("{lives}", str(pl[0].p.get("lives", 3)) if pl else "")
                for k2, v in self.vars.items():
                    txt = txt.replace("{%s}" % k2, str(v))
                screen.blit(font(int(n.p.get("size", 32))).render(txt, True, color(n.color, (255, 255, 255))), (x, y))
                continue
            frames = max(1, int(n.p.get("frames", 1) or 1))
            fr = 0
            if frames > 1:
                moving = abs(getattr(n, "vx", 0) or 0) > 1 or abs(getattr(n, "vy", 0) or 0) > 1 or n.type not in ("Player", "Enemy")
                fr = int(self.t * float(n.p.get("fps", 8) or 8)) if moving or n.p.get("loop_always") else 0
            img = image(n.image, n.w, n.h, n.flip, n.p.get("pixel", False), float(n.p.get("tile", 0) or 0), frames, fr) if n.image else None
            if img:
                screen.blit(img, (x, y))
            elif n.type in ("Coin", "Pickup"):
                pygame.draw.ellipse(screen, color(n.color, (242, 184, 75)), (x, y, n.w, n.h))
            elif n.type == "Hazard":
                c_ = color(n.color, (230, 80, 80))
                k_ = max(1, int(n.w // 16))
                for i_ in range(k_):
                    bx = x + i_ * n.w / k_
                    pygame.draw.polygon(screen, c_, [(bx, y + n.h), (bx + n.w / k_ / 2, y), (bx + n.w / k_, y + n.h)])
            else:
                pygame.draw.rect(screen, color(n.color), (x, y, n.w, n.h), border_radius=int(n.p.get("radius", 6)))
            if self.debug:
                pygame.draw.rect(screen, (255, 80, 80), (x, y, n.w, n.h), 1)
        if self.debug:
            screen.blit(font(22).render("FPS %d  nodes %d" % (clock.get_fps(), len(self.nodes)), True, (255, 230, 120)), (8, H - 24))
        if self.won or self.lost:
            s = pygame.Surface((W, H), pygame.SRCALPHA)
            s.fill((0, 0, 0, 150))
            screen.blit(s, (0, 0))
            t = font(64).render(self.message, True, (255, 255, 255))
            screen.blit(t, (W / 2 - t.get_width() / 2, H / 2 - 50))
            t2 = font(28).render("R = play again   Esc = quit", True, (220, 220, 220))
            screen.blit(t2, (W / 2 - t2.get_width() / 2, H / 2 + 20))


AUTO = int(os.environ.get("LEGEND_AUTOPLAY", "0") or 0)    # self-test: plays by itself for N frames, then reports


class AutoKeys:
    def __init__(self, frame, mode):
        self.f, self.mode = frame, mode

    def __getitem__(self, k):
        if self.mode == "fps":
            return k in (pygame.K_UP, pygame.K_w) or (k == pygame.K_RIGHT and (self.f // 40) % 3 == 0)
        if self.mode == "topdown":
            return k == (pygame.K_RIGHT if (self.f // 90) % 2 == 0 else pygame.K_DOWN)
        return k == pygame.K_RIGHT


def main():
    game = Game()
    for n in list(game.nodes):
        game.call(n, "on_start")
    frame = 0
    while True:
        dt = min(clock.tick(60) / 1000.0, 1 / 20)
        if AUTO:
            frame += 1
            dt = 1 / 60.0
            if frame >= AUTO:
                if os.environ.get("LEGEND_SHOT"):
                    game.draw()
                    pygame.image.save(screen, os.environ["LEGEND_SHOT"])
                pl = game.find_all("Player")
                print("AUTOPLAY_DONE " + json.dumps(dict(score=game.score, won=game.won, lost=game.lost, nodes=len(game.nodes),
                                                         player=[round(pl[0].x), round(pl[0].y)] if pl else None, vars=game.vars)))
                pygame.quit()
                return
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                pygame.quit()
                return
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_F1:
                    game.debug = not game.debug
                if e.key == pygame.K_r and (game.won or game.lost):
                    game = Game()
                    for n in list(game.nodes):
                        game.call(n, "on_start")
                    continue
                for pl in game.find_all("Player"):
                    if e.key in (pygame.K_SPACE, pygame.K_UP, pygame.K_w) and pl.p.get("mode", "platformer") not in ("topdown", "fps") and pl.on_ground:
                        pl.vy = -float(pl.p.get("jump", 620))
                        if pl.p.get("jump_sound"):
                            game.play(pl.p["jump_sound"])
                for n in list(game.nodes):
                    game.call(n, "on_key", pygame.key.name(e.key))
        if not (game.won or game.lost):
            if AUTO:
                pygame.key.get_pressed = (lambda f=frame, m=(game.find_all("Player")[0].p.get("mode", "platformer") if game.find_all("Player") else ""): AutoKeys(f, m))
                for pl in game.find_all("Player"):
                    if frame % 45 == 0 and pl.on_ground and pl.p.get("mode", "platformer") not in ("topdown", "fps"):
                        pl.vy = -float(pl.p.get("jump", 620))
            game.update(dt)
        game.draw()
        pygame.display.flip()


main()
'''

# ------------------------------------------------------------------------------------------------------
# Built-in asset library: pixel-art sprites drawn by code (16x16 grid, saved as crisp 32x32 PNGs, no download).
# ------------------------------------------------------------------------------------------------------
LIB_VERSION = 3
LIB_DIR = os.path.join(HOME, ".legend_engine", "library_v%d" % LIB_VERSION)


class Pix:
    def __init__(self, n=16):
        self.n, self.g = n, {}

    def p(self, x, y, c):
        if 0 <= x < self.n and 0 <= y < self.n and c:
            self.g[(int(x), int(y))] = c

    def rect(self, x0, y0, x1, y1, c):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.p(x, y, c)

    def disc(self, cx, cy, r, c, sx=1.0, sy=1.0):
        for y in range(self.n):
            for x in range(self.n):
                if ((x + .5 - cx) / sx) ** 2 + ((y + .5 - cy) / sy) ** 2 <= r * r:
                    self.p(x, y, c)

    def rows(self, art, pal, ox=0, oy=0):
        for y, row in enumerate(art):
            for x, ch in enumerate(row):
                if ch in pal:
                    self.p(ox + x, oy + y, pal[ch])

    def save(self, path, scale=2):
        n = self.n * scale
        img = tk.PhotoImage(width=n, height=n)
        for (x, y), c in self.g.items():
            img.put(c, to=(x * scale, y * scale, (x + 1) * scale, (y + 1) * scale))
        img.write(path, format="png")


def _bricks(a, b, mortar):
    P = Pix()
    P.rect(0, 0, 15, 15, mortar)
    for row in range(4):
        y0 = row * 4
        off = 0 if row % 2 == 0 else 4
        for k in range(-1, 3):
            x0 = off + k * 8
            P.rect(max(0, x0 + 1), y0 + 1, min(15, x0 + 7), y0 + 3, a if (row + k) % 2 else b)
    return P


def _ground(top, top2, dirt, dirt2):
    P = Pix()
    P.rect(0, 0, 15, 15, dirt)
    for (x, y) in ((2, 7), (9, 10), (13, 6), (5, 13), (11, 14), (1, 11)):
        P.rect(x, y, x + 1, y, dirt2)
    P.rect(0, 0, 15, 3, top)
    for x in range(0, 16, 3):
        P.p(x, 4, top)
        P.p(x + 1, 0, top2)
    return P


def _blob(body, dark, eye="#ffffff", pupil="#1b1b1b"):
    P = Pix()
    P.disc(8, 10, 6.5, body, 1.0, 0.8)
    P.rect(2, 12, 13, 15, body)
    P.rect(2, 15, 13, 15, dark)
    P.rect(4, 8, 6, 10, eye)
    P.rect(9, 8, 11, 10, eye)
    P.p(5, 9, pupil)
    P.p(10, 9, pupil)
    P.p(6, 5, "#ffffff")
    return P


def _bat():
    P = Pix()
    P.rows(["                ",
            "                ",
            "  w          w  ",
            " ww   b  b   ww ",
            " www bbbbbb www ",
            "wwwwwbbbbbbwwwww",
            "wwwwbbebbebbwwww",
            "ww  bbbbbbbb  ww",
            "w    bbbbbb    w",
            "      b  b      "], {"w": "#5b3f8c", "b": "#3a2a5c", "e": "#ffd54f"}, 0, 3)
    return P


def _spider():
    P = Pix()
    P.disc(8, 9, 4.5, "#2b2b33")
    for i, (x, y) in enumerate(((2, 6), (1, 9), (2, 12), (13, 6), (14, 9), (13, 12))):
        P.rect(min(x, 8), y, max(x, 8), y, "#2b2b33")
        P.p(x, y + 1, "#2b2b33")
    P.p(6, 8, "#ff5252")
    P.p(9, 8, "#ff5252")
    return P


def _robot(body="#90a4ae", dark="#546e7a", eye="#ff5252"):
    P = Pix()
    P.rect(4, 3, 11, 9, body)
    P.rect(5, 5, 10, 7, dark)
    P.p(6, 6, eye)
    P.p(9, 6, eye)
    P.rect(7, 1, 8, 2, dark)
    P.rect(3, 10, 12, 13, body)
    P.rect(4, 14, 6, 15, dark)
    P.rect(9, 14, 11, 15, dark)
    return P


def _ghost():
    P = Pix()
    P.disc(8, 7, 5.5, "#eceff1")
    P.rect(3, 7, 13, 13, "#eceff1")
    for x in (3, 6, 9, 12):
        P.p(x, 14, "#eceff1")
    P.rect(5, 6, 6, 8, "#37474f")
    P.rect(9, 6, 10, 8, "#37474f")
    return P


def _hero(skin, shirt, pants, hair, cape=None):
    P = Pix()
    if cape:
        P.rect(3, 6, 4, 12, cape)
    P.rect(5, 1, 10, 3, hair)
    P.rect(5, 3, 10, 6, skin)
    P.p(6, 4, "#1b1b1b")
    P.p(9, 4, "#1b1b1b")
    P.rect(4, 7, 11, 11, shirt)
    P.rect(2, 8, 3, 10, skin)
    P.rect(12, 8, 13, 10, skin)
    P.rect(5, 12, 7, 15, pants)
    P.rect(8, 12, 10, 15, pants)
    return P


class Sheet:
    """A sprite sheet: several Pix frames saved side by side in one PNG (the engine plays them as an animation)."""

    def __init__(self, frames):
        self.frames = frames

    def save(self, path, scale=2):
        n = self.frames[0].n * scale
        img = tk.PhotoImage(width=n * len(self.frames), height=n)
        for i, P in enumerate(self.frames):
            for (x, y), c in P.g.items():
                img.put(c, to=(i * n + x * scale, y * scale, i * n + (x + 1) * scale, (y + 1) * scale))
        img.write(path, format="png")


def _hero_walk(skin="#ffcc80", shirt="#1e88e5", pants="#37474f", hair="#5d4037"):
    frames = []
    for k in range(4):
        P = Pix()
        bob = 1 if k in (1, 3) else 0
        P.rect(5, 1 + bob, 10, 3 + bob, hair)
        P.rect(5, 3 + bob, 10, 6 + bob, skin)
        P.p(9, 4 + bob, "#1b1b1b")
        P.rect(4, 7 + bob, 11, 11, shirt)
        arm = (-1, 0, 1, 0)[k]
        P.rect(2, 8 + arm + bob, 3, 10 + arm, skin)
        P.rect(12, 8 - arm + bob, 13, 10 - arm, skin)
        step = (-2, 0, 2, 0)[k]
        P.rect(5 + step // 2, 12, 7 + step // 2, 15, pants)
        P.rect(8 - step // 2, 12, 10 - step // 2, 15, pants)
        frames.append(P)
    return Sheet(frames)


def _coin_spin(c="#f2b84b", d="#c98a1b"):
    frames = []
    for sx in (1.0, 0.65, 0.22, 0.65):
        P = Pix()
        P.disc(8, 8, 6.5, d, sx, 1.0)
        P.disc(8, 8, 5.2, c, sx, 1.0)
        if sx > 0.5:
            P.rect(7, 5, 8, 10, d)
            P.p(int(8 - 3 * sx), 5, "#fff3c4")
        frames.append(P)
    return Sheet(frames)


def _slime_bounce(body="#66bb6a", dark="#388e3c"):
    frames = []
    for sy in (0.8, 0.95, 1.1, 0.95):
        P = Pix()
        P.disc(8, 16 - 6.5 * sy, 6.5, body, 1.0 + (0.8 - sy) * 0.6, sy)
        P.rect(2, 13, 13, 15, body)
        P.rect(2, 15, 13, 15, dark)
        ey = int(16 - 8 * sy)
        P.rect(4, ey, 6, ey + 2, "#ffffff")
        P.rect(9, ey, 11, ey + 2, "#ffffff")
        P.p(5, ey + 1, "#1b1b1b")
        P.p(10, ey + 1, "#1b1b1b")
        frames.append(P)
    return Sheet(frames)


def _flame():
    frames = []
    for k in range(4):
        P = Pix()
        w = (4.6, 4.0, 4.9, 4.3)[k]
        top = (3, 2, 4, 2)[k]
        P.disc(8, 11, w, "#ff7043", 1.0, 1.15)
        P.disc(8, 11.5, w * 0.62, "#ffca28", 1.0, 1.1)
        P.rect(7, top, 8, 8, "#ff7043")
        P.disc(8, 12.5, w * 0.3, "#fff8e1")
        frames.append(P)
    return Sheet(frames)


def _coin(c="#f2b84b", d="#c98a1b"):
    P = Pix()
    P.disc(8, 8, 6.5, d)
    P.disc(8, 8, 5.2, c)
    P.rect(7, 5, 8, 10, d)
    P.p(5, 5, "#fff3c4")
    return P


def _gem(c, d, l):
    P = Pix()
    P.rows(["   aaaaaaaa   ",
            "  abbbabbbba  ",
            " abbbbabbbbba ",
            "aaaaaaaaaaaaaa",
            " accccacccca  ",
            "  acccacccca  ",
            "   accacca    ",
            "    acaca     ",
            "     aca      ",
            "      a       "], {"a": d, "b": l, "c": c}, 1, 3)
    return P


def _heart():
    P = Pix()
    P.rows([" rr   rr ",
            "rwrr rrrr",
            "rrrrrrrrr",
            "rrrrrrrrr",
            " rrrrrrr ",
            "  rrrrr  ",
            "   rrr   ",
            "    r    "], {"r": "#e53950", "w": "#ffb3c1"}, 3, 4)
    return P


def _key():
    P = Pix()
    P.disc(5, 8, 3.5, "#f2b84b")
    P.rect(4, 7, 5, 8, "#8a6214")
    P.rect(8, 7, 14, 8, "#f2b84b")
    P.rect(12, 9, 12, 10, "#f2b84b")
    P.rect(14, 9, 14, 11, "#f2b84b")
    return P


def _star():
    P = Pix()
    P.rows(["       y       ",
            "      yyy      ",
            "      yyy      ",
            "yyyyyyyyyyyyyyy",
            " yyyyyyyyyyyyy ",
            "   yyyyyyyyy   ",
            "   yyyyyyyyy   ",
            "  yyyy   yyyy  ",
            "  yy       yy  "], {"y": "#ffd54f"}, 0, 3)
    return P


def _spikes(c="#b0bec5", d="#607d8b"):
    P = Pix()
    for k in range(4):
        x0 = k * 4
        for y in range(8, 16):
            w = (y - 8) // 2
            P.rect(x0 + 2 - w, y, x0 + 1 + w, y, c if w < 2 else d)
    return P


def _lava():
    P = Pix()
    P.rect(0, 0, 15, 15, "#e64a19")
    P.rect(0, 0, 15, 2, "#ffb74d")
    for (x, y) in ((3, 6), (10, 9), (6, 12), (13, 4)):
        P.rect(x, y, x + 1, y + 1, "#ffcc80")
    return P


def _spring():
    P = Pix()
    P.rect(1, 13, 14, 15, "#546e7a")
    for i, y in enumerate((11, 9, 7)):
        P.rect(3 if i % 2 else 4, y, 12 if i % 2 else 11, y, "#cfd8dc")
    P.rect(2, 4, 13, 6, "#e53935")
    return P


def _door():
    P = Pix()
    P.rect(2, 0, 13, 15, "#6d4c41")
    P.rect(3, 1, 12, 15, "#8d6e63")
    for y in (4, 9):
        P.rect(3, y, 12, y, "#6d4c41")
    P.rect(10, 7, 11, 8, "#f2b84b")
    return P


def _flag(c="#43a047"):
    P = Pix()
    P.rect(3, 1, 3, 15, "#cfd8dc")
    P.rows(["ffffff  ", "fffffff ", "ffffffff", "fffffff ", "ffffff  "], {"f": c}, 4, 1)
    return P


def _crate():
    P = Pix()
    P.rect(0, 0, 15, 15, "#8d6e63")
    P.rect(1, 1, 14, 14, "#a1887f")
    for i in range(14):
        P.p(1 + i, 1 + i, "#6d4c41")
        P.p(14 - i, 1 + i, "#6d4c41")
    return P


def _tree():
    P = Pix()
    P.rect(7, 10, 8, 15, "#6d4c41")
    P.disc(8, 6, 5.5, "#2e7d32")
    P.disc(6, 5, 2.5, "#43a047")
    return P


def _bush():
    P = Pix()
    P.disc(5, 11, 4, "#388e3c")
    P.disc(10, 11, 4.5, "#43a047")
    P.rect(1, 13, 14, 15, "#2e7d32")
    return P


def _cloud():
    P = Pix()
    P.disc(5, 10, 3.5, "#eceff1")
    P.disc(9, 8, 4.5, "#ffffff")
    P.disc(12, 11, 3, "#eceff1")
    P.rect(3, 11, 14, 13, "#f5f7f8")
    return P


def _torch():
    P = Pix()
    P.rect(7, 8, 8, 15, "#6d4c41")
    P.disc(8, 5, 3, "#ff9800")
    P.disc(8, 6, 1.8, "#ffeb3b")
    return P


def _rock():
    P = Pix()
    P.disc(8, 11, 5.5, "#78909c", 1.2, 0.8)
    P.disc(6, 9, 2, "#90a4ae")
    return P


def _sign():
    P = Pix()
    P.rect(7, 9, 8, 15, "#6d4c41")
    P.rect(2, 3, 13, 9, "#a1887f")
    P.rect(4, 5, 11, 5, "#5d4037")
    P.rect(4, 7, 9, 7, "#5d4037")
    return P


def _plain(c, d):
    P = Pix()
    P.rect(0, 0, 15, 15, c)
    P.rect(0, 15, 15, 15, d)
    P.rect(15, 0, 15, 15, d)
    P.rect(0, 0, 15, 0, mix(c, "#ffffff", .25))
    return P


# name, category, type, size (w, h), sprite, extra props
LIBRARY = [
    ("Grass ground", "Ground", "Solid", (640, 32), lambda: _ground("#4caf50", "#81c784", "#8d6e63", "#6d4c41"), dict(tile=32)),
    ("Snow ground", "Ground", "Solid", (640, 32), lambda: _ground("#eceff1", "#ffffff", "#78909c", "#607d8b"), dict(tile=32)),
    ("Sand ground", "Ground", "Solid", (640, 32), lambda: _ground("#ffe082", "#fff3c4", "#d7b56d", "#c49a4a"), dict(tile=32)),
    ("Stone platform", "Ground", "Solid", (192, 32), lambda: _plain("#78909c", "#546e7a"), dict(tile=32)),
    ("Wood platform", "Ground", "Solid", (192, 24), lambda: _bricks("#a1887f", "#8d6e63", "#5d4037"), dict(tile=24)),
    ("Ice block", "Ground", "Solid", (96, 32), lambda: _plain("#b3e5fc", "#81d4fa"), dict(tile=32)),
    ("Brick wall", "Walls", "Solid", (64, 192), lambda: _bricks("#c0634a", "#a84f39", "#5d4037"), dict(tile=32)),
    ("Stone wall", "Walls", "Solid", (64, 192), lambda: _bricks("#90a4ae", "#78909c", "#455a64"), dict(tile=32)),
    ("Castle wall", "Walls", "Solid", (64, 192), lambda: _bricks("#bcaaa4", "#a1887f", "#5d4037"), dict(tile=32)),
    ("Crate", "Walls", "Solid", (48, 48), _crate, dict()),
    ("Moving platform", "Ground", "Mover", (128, 24), lambda: _plain("#8d6e63", "#5d4037"), dict(tile=24)),
    ("Spikes", "Hazards", "Hazard", (96, 24), _spikes, dict(tile=24)),
    ("Lava", "Hazards", "Hazard", (192, 32), _lava, dict(tile=32)),
    ("Slime", "Enemies", "Enemy", (40, 32), lambda: _blob("#66bb6a", "#388e3c"), dict()),
    ("Red slime", "Enemies", "Enemy", (40, 32), lambda: _blob("#ef5350", "#c62828"), dict(speed=140)),
    ("Bat", "Enemies", "Enemy", (44, 32), _bat, dict(fly=True, gravity=False, bob=40, stompable=True)),
    ("Spider", "Enemies", "Enemy", (40, 36), _spider, dict(speed=60, range=100)),
    ("Robot", "Enemies", "Enemy", (40, 48), lambda: _robot(), dict(speed=70, stompable=False)),
    ("Ghost", "Enemies", "Enemy", (40, 44), _ghost, dict(fly=True, gravity=False, bob=50, stompable=False)),
    ("Hero", "Characters", "Player", (40, 52), lambda: _hero("#ffcc80", "#1e88e5", "#37474f", "#5d4037"), dict()),
    ("Knight", "Characters", "Player", (40, 52), lambda: _hero("#ffcc80", "#90a4ae", "#455a64", "#78909c", "#c62828"), dict()),
    ("Ninja", "Characters", "Player", (40, 52), lambda: _hero("#ffcc80", "#263238", "#263238", "#263238", "#e53935"), dict(speed=320, jump=680)),
    ("Robot hero", "Characters", "Player", (40, 52), lambda: _robot("#4fc3f7", "#0277bd", "#ffeb3b"), dict()),
    ("Top-down hero", "Characters", "Player", (36, 36), lambda: _hero("#ffcc80", "#8e24aa", "#4a148c", "#3e2723"), dict(mode="topdown")),
    ("Coin", "Items", "Coin", (24, 24), _coin, dict()),
    ("Spinning coin", "Items", "Coin", (24, 24), _coin_spin, dict(frames=4, fps=8)),
    ("Hero (walking)", "Characters", "Player", (40, 52), _hero_walk, dict(frames=4, fps=10)),
    ("Bouncing slime", "Enemies", "Enemy", (40, 32), _slime_bounce, dict(frames=4, fps=6)),
    ("Fire", "Decor", "Sprite", (32, 32), _flame, dict(frames=4, fps=10)),
    ("Gem", "Items", "Pickup", (28, 24), lambda: _gem("#29b6f6", "#0277bd", "#b3e5fc"), dict(kind="gem", value=5)),
    ("Ruby", "Items", "Pickup", (28, 24), lambda: _gem("#ef5350", "#b71c1c", "#ffcdd2"), dict(kind="gem", value=10)),
    ("Star", "Items", "Pickup", (30, 28), _star, dict(kind="gem", value=20)),
    ("Heart", "Items", "Pickup", (28, 26), _heart, dict(kind="life")),
    ("Key", "Items", "Pickup", (32, 24), _key, dict(kind="key")),
    ("Spring", "Interactive", "Bouncer", (36, 32), _spring, dict(power=1050)),
    ("Door", "Interactive", "Door", (40, 64), _door, dict()),
    ("Checkpoint", "Interactive", "Checkpoint", (32, 56), lambda: _flag("#1e88e5"), dict()),
    ("Goal flag", "Interactive", "Goal", (36, 64), lambda: _flag("#43a047"), dict(message="You win!")),
    ("Tree", "Decor", "Sprite", (72, 96), _tree, dict()),
    ("Bush", "Decor", "Sprite", (56, 36), _bush, dict()),
    ("Cloud", "Decor", "Sprite", (96, 56), _cloud, dict()),
    ("Torch", "Decor", "Sprite", (24, 48), _torch, dict()),
    ("Rock", "Decor", "Sprite", (48, 32), _rock, dict()),
    ("Sign", "Decor", "Sprite", (40, 40), _sign, dict()),
    ("Score label", "UI", "Text", (260, 40), None, dict(text="Score: {score}", size=32, hud=True)),
    ("Lives label", "UI", "Text", (200, 40), None, dict(text="Lives: {lives}", size=32, hud=True)),
    ("Title", "UI", "Text", (420, 70), None, dict(text="My Game", size=64, hud=True)),
]
LIB_CATS = ["All", "Ground", "Walls", "Characters", "Enemies", "Items", "Hazards", "Interactive", "Decor", "UI"]


def lib_slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def first_frame(img, frames):
    """Frame 1 of a sprite sheet (for the editor's previews)."""
    if frames <= 1:
        return img
    fw = max(1, img.width() // frames)
    out = tk.PhotoImage(width=fw, height=img.height())
    out.tk.call(out, "copy", img, "-from", 0, 0, fw, img.height())
    return out


def ensure_library():
    """Draw every library sprite once into LIB_DIR (needs a Tk root). Returns the folder."""
    os.makedirs(LIB_DIR, exist_ok=True)
    for name, cat, typ, size, make, props in LIBRARY:
        if make is None:
            continue
        path = os.path.join(LIB_DIR, lib_slug(name) + ".png")
        if not os.path.exists(path):
            try:
                make().save(path)
            except tk.TclError:
                pass
    return LIB_DIR


# ======================================================================================================
# Legend Engine: a 2D game engine inside Legend Code. The editor is Tk; games run with pygame in their own window.
# A project is a folder: project.lgame + scenes/*.json + scripts/*.py + assets/*. The runtime ships inside this file.
# ======================================================================================================
ENGINE_DIR = os.path.join(HOME, "Documents", "Legend Engine") if os.path.isdir(os.path.join(HOME, "Documents")) else os.path.join(HOME, "Legend Engine")
ENGINE_TYPES = {
    "Player": dict(w=40, h=56, color="#4fc3f7", props=dict(mode="platformer", speed=260, jump=620, lives=3)),
    "Solid": dict(w=240, h=32, color="#5b6478", props=dict(radius=4)),
    "Coin": dict(w=22, h=22, color="#f2b84b", props=dict(value=1)),
    "Enemy": dict(w=40, h=36, color="#ef5350", props=dict(speed=90, range=160, gravity=True, stompable=True, value=5)),
    "Goal": dict(w=40, h=64, color="#66bb6a", props=dict(message="You win!")),
    "Mover": dict(w=120, h=24, color="#8d6e63", props=dict(dx=120, dy=0, period=3)),
    "Sprite": dict(w=64, h=64, color="#7aa2f7", props=dict(radius=6)),
    "Text": dict(w=220, h=40, color="#ffffff", props=dict(text="Score: {score}", size=32, hud=True)),
    "Camera": dict(w=40, h=40, color="#9e9e9e", props=dict(follow="Player")),
    "Hazard": dict(w=96, h=24, color="#e57373", props=dict()),
    "Bouncer": dict(w=36, h=32, color="#e53935", props=dict(power=1050)),
    "Pickup": dict(w=26, h=26, color="#29b6f6", props=dict(kind="gem", value=5)),
    "Door": dict(w=40, h=64, color="#8d6e63", props=dict()),
    "Checkpoint": dict(w=32, h=56, color="#1e88e5", props=dict()),
}
ENGINE_HINT = {"Player": "Arrows / WASD + Space", "Solid": "Walls & ground", "Coin": "Collect for points", "Enemy": "Patrols; stomp it",
               "Goal": "Reach it to win", "Mover": "Moving platform", "Sprite": "Image / decoration", "Text": "{score} {lives}",
               "Camera": "Follows a node", "Hazard": "Spikes / lava: hurts", "Bouncer": "Spring: launches up",
               "Pickup": "Gem, heart or key", "Door": "Opens with a key", "Checkpoint": "Respawn point"}
SCRIPT_TEMPLATE = '''# Script for "{name}".  self = this node, game = the running game.
# Handy: self.x self.y self.vx self.vy self.w self.h self.p[...] (its properties)  self.destroy()  self.touching("Enemy")
#        game.score  game.key("space")  game.find("Player")  game.spawn({{...}})  game.play("assets/x.wav")  game.win()  game.lose()


def on_start(self, game):
    pass


def on_update(self, game, dt):
    pass


def on_collide(self, game, other):
    pass


def on_key(self, game, key):
    pass
'''


def engine_template(kind):
    N = []

    def add(t, x, y, **kw):
        d = dict(ENGINE_TYPES[t])
        node = dict(id=len(N) + 1, type=t, name=kw.pop("name", t if t not in [n["type"] for n in N] else "%s %d" % (t, len(N) + 1)),
                    x=x, y=y, w=kw.pop("w", d["w"]), h=kw.pop("h", d["h"]), color=kw.pop("color", d["color"]), z=0,
                    props=dict(d["props"], **kw))
        N.append(node)
    if kind == "platformer":
        add("Solid", 0, 480, w=1600, h=32, name="Ground")
        add("Solid", 260, 380, w=160, h=24, name="Ledge 1")
        add("Solid", 500, 300, w=160, h=24, name="Ledge 2")
        add("Mover", 760, 340, name="Lift", dx=120)
        add("Solid", 1080, 260, w=200, h=24, name="Ledge 3")
        add("Player", 80, 400)
        for i, (x, y) in enumerate([(320, 340), (560, 260), (800, 300), (1150, 220), (1300, 440)]):
            add("Coin", x, y, name="Coin %d" % (i + 1))
        add("Enemy", 620, 444, name="Slime")
        add("Goal", 1500, 416, name="Flag")
        add("Text", 16, 12, name="Score", text="Score: {score}   Lives: {lives}")
        return dict(bg="#1b2233", gravity=1800, nodes=N)
    if kind == "topdown":
        add("Solid", 0, 0, w=960, h=24, name="Wall top")
        add("Solid", 0, 516, w=960, h=24, name="Wall bottom")
        add("Solid", 0, 0, w=24, h=540, name="Wall left")
        add("Solid", 936, 0, w=24, h=540, name="Wall right")
        add("Solid", 400, 180, w=160, h=160, name="Rock", color="#6d5d4b")
        add("Player", 100, 240, mode="topdown", w=36, h=36)
        for i, (x, y) in enumerate([(200, 80), (700, 100), (820, 420), (300, 440), (620, 260)]):
            add("Coin", x, y, name="Coin %d" % (i + 1))
        add("Enemy", 700, 400, name="Bat", gravity=False, stompable=False, range=120)
        add("Text", 40, 36, name="Score", text="Coins: {score}")
        return dict(bg="#22301f", gravity=0, camera_follow=False, nodes=N)
    if kind == "maze3d":                                       # simple 3D: the same 2D level, seen in first person
        M = ["##########",
             "#P...#..C#",
             "#.##.#.#.#",
             "#.#..C.#.#",
             "#.#.####.#",
             "#C#....#G#",
             "#.####.#.#",
             "#....C...#",
             "##########"]
        cell = 96
        k = 0
        for r, row in enumerate(M):
            for c, ch in enumerate(row):
                x, y = c * cell, r * cell
                if ch == "#":
                    k += 1
                    add("Solid", x, y, w=cell, h=cell, name="Wall %d" % k, color=("#7e57c2", "#5c6bc0", "#26a69a")[(r + c) % 3])
                elif ch == "P":
                    add("Player", x + 30, y + 30, w=36, h=36, mode="fps", speed=220, angle=0.0)
                elif ch == "C":
                    add("Coin", x + 36, y + 36, name="Coin %d" % (k + r * 10 + c), w=24, h=24)
                elif ch == "G":
                    add("Goal", x + 24, y + 16, name="Exit", w=48, h=64)
        add("Text", 16, 12, name="Score", text="Coins: {score}  -  find the exit (arrows / WASD)")
        return dict(bg="#20222c", gravity=0, camera_follow=False, sky="#6fa8dc", floor="#3b4a32", nodes=N)
    add("Text", 40, 40, name="Title", text="My game", size=48)
    return dict(bg="#1b1f2a", gravity=1800, nodes=N)


class EngineView:
    """The engine screen: it covers the editor while open; 'Back to code' returns to the editor exactly as it was."""

    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.proj = None
        self.P = {}
        self.S = {"nodes": []}
        self.sel = None
        self.zoom, self.cam = 0.75, [-40.0, -40.0]
        self.grid, self.snap = 16, True
        self.undo, self.redo = [], []
        self.proc = None
        self.q = queue.Queue()
        self._save_job = None
        self._imgs = {}
        self.build()

    # ---------------- layout ----------------
    def build(self):
        th = T()
        fam = self.app.ui_font.cget("family")
        self.fam = fam
        dock = th["panel"]
        self.f = f = tk.Frame(self.root, bg=th["bg"])
        # ---------- top bar: back · logo · workspace tabs (2D / Script / AssetLib) · play ----------
        top = tk.Frame(f, bg=dock, height=50)
        top.pack(fill="x")
        top.pack_propagate(False)
        Btn(top, "Back to code", self.close, kind="outline", role="panel", height=30, padx=12).pack(side="left", padx=(12, 6), pady=10)
        logo = tk.Canvas(top, width=26, height=26, bg=dock, highlightthickness=0)
        logo.pack(side="left", padx=(8, 4))
        logo.create_rectangle(3, 3, 23, 23, outline=th["accent"], width=2)
        logo.create_rectangle(9, 9, 17, 17, fill=th["accent"], outline="")
        tk.Label(top, text="Legend", font=(fam, fs(14), "bold"), bg=dock, fg=th["fg"]).pack(side="left")
        tk.Label(top, text="Engine", font=(fam, fs(14), "bold"), bg=dock, fg=th["accent"]).pack(side="left", padx=(4, 14))
        self.title_l = tk.Label(top, text="", font=(fam, fs(10)), bg=dock, fg=th["muted"])
        self.title_l.pack(side="left")
        right = tk.Frame(top, bg=dock)
        right.pack(side="right", padx=8)
        for txt, cmd in (("Save", lambda: self.save(True)), ("Open…", self.open_dialog), ("New game", self.new_dialog),
                         (_A("Export app", "صدّر كتطبيق"), self.export_app), (_A("Publish", "انشر"), self.app._publish_game), ("✦ AI", self.ai_help)):
            Btn(right, txt, cmd, kind="ghost", role="panel", height=30, padx=10).pack(side="right", padx=2, pady=10)
        self.stop_b = Btn(right, "Stop", self.stop, icon="stop", kind="danger", role="panel", height=30, padx=10)
        self.stop_b.pack(side="right", padx=(4, 10), pady=10)
        self.stop_b.set_enabled(False)
        self.play_b = Btn(right, "Play", self.play, icon="run", kind="success", role="panel", height=30, padx=14, tip="Play (F5)")
        self.play_b.pack(side="right", padx=4, pady=10)
        tabs = tk.Frame(top, bg=dock)
        tabs.place(relx=.5, rely=.5, anchor="center")
        self.ws_btns = {}
        for name in ("2D", "Script", "AssetLib"):
            b = Btn(tabs, name, lambda n=name: self.workspace(n), kind="ghost", role="panel", height=30, padx=14)
            b.pack(side="left", padx=3)
            self.ws_btns[name] = b
        body = tk.Frame(f, bg=th["bg"])
        body.pack(fill="both", expand=True)
        # ---------- left docks: Scene (tree) over FileSystem ----------
        left = tk.Frame(body, bg=dock, width=240)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        def dock_title(parent, text):
            tk.Label(parent, text=tr(text), font=(fam, fs(10), "bold"), bg=dock, fg=th["muted"], anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        dock_title(left, "Scene")
        add = tk.Frame(left, bg=dock)
        add.pack(fill="x", padx=8)
        self.add_menu_b = Btn(add, "+ Add node", self.add_menu, kind="primary", role="panel", height=28, padx=10)
        self.add_menu_b.pack(side="left", padx=2)
        Btn(add, "Library", lambda: self.workspace("AssetLib"), kind="outline", role="panel", height=28, padx=10).pack(side="left", padx=4)
        lb = dict(bg=th["panel2"], fg=th["fg"], selectbackground=th["sel"], selectforeground=th["fg"], bd=0, highlightthickness=0,
                  activestyle="none", font=(fam, fs(10)), exportselection=False)
        self.tree = tk.Listbox(left, height=14, **lb)
        self.tree.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        self.tree.bind("<<ListboxSelect>>", self.on_tree)
        dock_title(left, "FileSystem")
        self.files = tk.Listbox(left, height=9, **lb)
        self.files.pack(fill="x", padx=8, pady=(0, 10))
        self.files.bind("<Double-Button-1>", self.on_file_open)
        # ---------- right dock: Inspector ----------
        self.right = tk.Frame(body, bg=dock, width=300)
        self.right.pack(side="right", fill="y")
        self.right.pack_propagate(False)
        # ---------- centre: workspaces + output ----------
        mid = tk.Frame(body, bg=th["bg"])
        mid.pack(side="left", fill="both", expand=True)
        self.log_t = tk.Text(mid, height=6, bg=th["panel2"], fg=th["muted"], bd=0, highlightthickness=0, font=(self.app.font.cget("family"), fs(10)),
                             padx=10, pady=6, state="disabled")
        self.log_t.pack(side="bottom", fill="x")
        self.log_t.tag_configure("err", foreground=th["red"])
        tk.Label(mid, text=tr("Output"), font=(fam, fs(9), "bold"), bg=th["panel2"], fg=th["muted"], anchor="w", padx=10).pack(side="bottom", fill="x")
        self.ws_host = tk.Frame(mid, bg=th["bg"])
        self.ws_host.pack(fill="both", expand=True)
        self.ws = {}
        # 2D
        w2 = self.ws["2D"] = tk.Frame(self.ws_host, bg=th["bg"])
        tb = tk.Frame(w2, bg=mix(dock, th["bg"], .5), height=36)
        tb.pack(fill="x")
        self.snap_b = Btn(tb, "Snap: on", self.toggle_snap, kind="ghost", role="panel", height=26, padx=10)
        self.snap_b.pack(side="left", padx=6, pady=4)
        Btn(tb, "Fit view", self.fit_view, kind="ghost", role="panel", height=26, padx=10).pack(side="left", padx=2)
        Btn(tb, "Undo", self.do_undo, kind="ghost", role="panel", height=26, padx=8).pack(side="left", padx=2)
        Btn(tb, "Redo", self.do_redo, kind="ghost", role="panel", height=26, padx=8).pack(side="left", padx=2)
        self.zoom_l = tk.Label(tb, text="", font=(fam, fs(9)), bg=mix(dock, th["bg"], .5), fg=th["muted"])
        self.zoom_l.pack(side="right", padx=10)
        self.cv = tk.Canvas(w2, bg=mix(th["bg"], "#000000", .3), highlightthickness=0, cursor="arrow")
        self.cv.pack(fill="both", expand=True)
        # Script
        ws = self.ws["Script"] = tk.Frame(self.ws_host, bg=th["bg"])
        stb = tk.Frame(ws, bg=mix(dock, th["bg"], .5), height=36)
        stb.pack(fill="x")
        self.script_l = tk.Label(stb, text=tr("No script open - pick a node and press 'Add script'"), font=(fam, fs(10)),
                                 bg=mix(dock, th["bg"], .5), fg=th["muted"])
        self.script_l.pack(side="left", padx=10)
        Btn(stb, "Save script", self.save_script, kind="primary", role="panel", height=26, padx=10).pack(side="right", padx=6, pady=4)
        Btn(stb, "Open in code editor", self.script_to_editor, kind="ghost", role="panel", height=26, padx=10).pack(side="right", padx=2)
        self.code = tk.Text(ws, bg=th["bg"], fg=th["fg"], insertbackground=th["accent"], bd=0, highlightthickness=0, undo=True,
                            font=self.app.font, padx=16, pady=12, wrap="none", tabs=(self.app.font.measure("    "),))
        self.code.pack(fill="both", expand=True)
        for tag, col in (("kw", th.get("hues", {}).get("ai", th["accent"]) if isinstance(th.get("hues"), dict) else th["accent"]),
                         ("str", "#9ece6a"), ("com", th["muted"]), ("num", "#ff9e64"), ("fn", "#7aa2f7")):
            self.code.tag_configure(tag, foreground=col)
        self.code.bind("<KeyRelease>", lambda e: self.highlight())
        self.code.bind("<Control-s>", lambda e: (self.save_script(), "break")[1])
        self.code.bind("<Tab>", lambda e: (self.code.insert("insert", "    "), "break")[1])
        self.script_path = None
        # AssetLib
        wa = self.ws["AssetLib"] = tk.Frame(self.ws_host, bg=th["bg"])
        atb = tk.Frame(wa, bg=mix(dock, th["bg"], .5))
        atb.pack(fill="x")
        self.cat = "All"
        self.cat_btns = {}
        cats = tk.Frame(atb, bg=mix(dock, th["bg"], .5))
        cats.pack(side="left", padx=6, pady=6)
        for c in LIB_CATS:
            b = Btn(cats, c, lambda c=c: self.set_cat(c), kind="ghost", role="panel", height=26, padx=8)
            b.pack(side="left", padx=1)
            self.cat_btns[c] = b
        self.lib_q = tk.StringVar()
        se = tk.Entry(atb, textvariable=self.lib_q, bg=th["panel2"], fg=th["fg"], insertbackground=th["fg"], relief="flat", font=(fam, fs(10)), width=16)
        se.pack(side="right", padx=10, ipady=3)
        self.lib_q.trace_add("write", lambda *a: self.draw_lib())
        self.lib = tk.Canvas(wa, bg=th["bg"], highlightthickness=0)
        self.lib.pack(fill="both", expand=True)
        self.lib.bind("<Configure>", lambda e: self.draw_lib())
        self.lib.bind("<Button-1>", self.lib_click)
        self.lib.bind("<Motion>", self.lib_hover)
        self.lib.bind("<MouseWheel>", lambda e: (self.lib.yview_scroll(-1 if e.delta > 0 else 1, "units"), "break")[1])
        self.lib.bind("<Button-4>", lambda e: self.lib.yview_scroll(-1, "units"))
        self.lib.bind("<Button-5>", lambda e: self.lib.yview_scroll(1, "units"))
        self._lib_imgs, self._lib_hit, self._lib_hover = {}, [], None
        self.cur_ws = None
        c = self.cv
        c.bind("<Configure>", lambda e: (setattr(self, "_cv_size", (e.width, e.height)), self.draw()))
        c.bind("<Button-1>", self.on_down)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_up)
        c.bind("<Double-Button-1>", lambda e: self.node(self.sel) and self.edit_script(self.node(self.sel)))
        for b in ("<Button-2>", "<Button-3>"):
            c.bind(b, self.pan_start)
        for b in ("<B2-Motion>", "<B3-Motion>"):
            c.bind(b, self.pan_move)
        c.bind("<MouseWheel>", self.on_wheel)
        c.bind("<Button-4>", lambda e: self.zoom_at(e, 1.1))
        c.bind("<Button-5>", lambda e: self.zoom_at(e, 1 / 1.1))
        for seq, fn in (("<Delete>", self.delete), ("<BackSpace>", self.delete), ("<Control-d>", self.duplicate),
                        ("<Control-z>", self.do_undo), ("<Control-y>", self.do_redo), ("<Control-s>", lambda e=None: self.save(True)),
                        ("<Left>", lambda e: self.nudge(-1, 0, e)), ("<Right>", lambda e: self.nudge(1, 0, e)),
                        ("<Up>", lambda e: self.nudge(0, -1, e)), ("<Down>", lambda e: self.nudge(0, 1, e)), ("<F5>", lambda e: self.play())):
            c.bind(seq, lambda e, fn=fn: self._key(fn, e))
        self._pop = {}
        self.workspace("2D", animate=False)
        self.inspect()

    # ---------- workspaces ----------
    def workspace(self, name, animate=True):
        if name == self.cur_ws:
            return
        old = self.ws.get(self.cur_ws)
        new = self.ws[name]
        order = ["2D", "Script", "AssetLib"]
        direction = 1 if (self.cur_ws is None or order.index(name) > order.index(self.cur_ws)) else -1
        self.cur_ws = name
        for n, b in self.ws_btns.items():
            b.kind = "primary" if n == name else "ghost"
            try:
                b.paint()
            except Exception:
                pass
        if name == "AssetLib":
            ensure_library()
        if old is not None and animate and self.app.anim.on:
            new.place(relx=direction, rely=0, relwidth=1, relheight=1)
            old.place(relx=0, rely=0, relwidth=1, relheight=1)

            def step(p):
                if new.winfo_exists():
                    new.place_configure(relx=direction * (1 - p))
                    old.place_configure(relx=-direction * p)
            tween(("engine-ws",), 300, step, lambda: old.place_forget(), ease_out_expo)
        else:
            if old is not None:
                old.place_forget()
            new.place(relx=0, rely=0, relwidth=1, relheight=1)
        if name == "AssetLib":
            self.root.after(10, self.draw_lib)
        elif name == "2D":
            self.root.after(10, self.draw)

    def add_menu(self):
        th = T()
        m = tk.Menu(self.root, tearoff=0, bg=th["pop"], fg=th["fg"], activebackground=th["accent"], activeforeground="#ffffff", bd=0)
        for t in ENGINE_TYPES:
            m.add_command(label="%s   —  %s" % (t, tr(ENGINE_HINT.get(t, ""))), command=lambda t=t: self.add_node(t))
        m.add_separator()
        m.add_command(label=_A("Animated sprite from a sprite sheet…", "شكل متحرك من صورة إطارات…"), command=self.import_sheet)
        b = self.add_menu_b
        try:
            m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            m.grab_release()

    # ---------- sprite sheet import ----------
    def import_sheet(self):
        if not self.proj:
            return
        p = filedialog.askopenfilename(parent=self.root, title=tr("Pick a sprite sheet (frames side by side)"),
                                       filetypes=[("PNG", "*.png"), ("GIF", "*.gif")])
        if not p:
            return

        def go(v):
            try:
                frames = max(1, min(64, int(v.get("frames") or 1)))
                fps = max(1, min(60, int(v.get("fps") or 8)))
            except ValueError:
                frames, fps = 1, 8
            name = os.path.basename(p)
            dst = os.path.join(self.proj, "assets", name)
            try:
                if os.path.abspath(p) != os.path.abspath(dst):
                    shutil.copy(p, dst)
                img = tk.PhotoImage(file=dst)
                w, h = max(8, img.width() // frames), max(8, img.height())
            except (OSError, tk.TclError) as e:
                self.app.toast(str(e)[:120], "error")
                return
            self.add_node("Sprite", name=os.path.splitext(name)[0], w=w * 2 if w < 40 else w, h=h * 2 if h < 40 else h,
                          image="assets/" + name, props=dict(frames=frames, fps=fps, pixel=True))
            self.app.toast(_A("Animated sprite added - change Frames / FPS in the Inspector", "انضاف الشكل المتحرك - غيّر Frames و FPS من الخصائص"), "success", 3500)
        self.app._ask(_A("Sprite sheet", "صورة متحركة"), [("frames", _A("How many frames are in the picture (side by side)?", "كم إطار في الصورة (جنب بعض)؟"), "4", False),
                                                          ("fps", _A("Frames per second", "سرعة الحركة (إطار في الثانية)"), "8", False)], _A("Add", "أضف"), go)

    # ---------- export as an app ----------
    def export_app(self):
        if not self.proj:
            return
        self.save()
        name = re.sub(r"[^\w\- ]", "", self.P.get("name", "Game")).strip() or "Game"
        runtime = ENGINE_RUNTIME.replace("PROJ = sys.argv[1]", "PROJ = os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__))), 'project')", 1)
        self.app.export_program(name, runtime, data_dir=self.proj, windowed=True, needs=["pygame-ce"])

    # ---------- AI inside the engine ----------
    def ai_help(self):
        if not self.proj:
            return
        n = self.node(self.sel)

        def go(v):
            want = v.get("want", "").strip()
            if not want:
                return
            if v.get("mode") == "script" and n:
                self._ai_script(n, want)
            else:
                self._ai_level(want)
        what = _A("Selected: %s - write 'script' to give it a behaviour, or leave 'level' to build the scene.",
                  "المحدد: %s - اكتب 'script' عشان تعطيه سلوك، أو خلها 'level' يبني لك المرحلة.") % (n["name"] if n else "-")
        self.app._ask(_A("Ask the AI", "اسأل الذكاء الاصطناعي"), [("want", _A("What do you want? (e.g. 'add 5 coins in an arc and two bats' or 'make it jump twice')",
                                                                             "وش تبي؟ (مثلاً 'ضف 5 عملات على شكل قوس وخفاشين' أو 'خله ينط مرتين')"), "", True),
                                                                  ("mode", what, "script" if n and n["type"] != "Solid" else "level", False)],
                      _A("Go", "يلا"), go)

    def _ai_level(self, want):
        nodes = [{k: n.get(k) for k in ("type", "name", "x", "y", "w", "h")} for n in self.nodes()][:60]
        types = {t: d["props"] for t, d in ENGINE_TYPES.items()}
        prompt = ("You edit a 2D game scene for Legend Engine. Node types and their props: %s.\nCurrent nodes: %s\nWorld: x grows right, y grows DOWN, "
                  "ground is usually near y=480, screen is %dx%d.\nRequest: %s\nReply with ONLY a JSON list of NEW nodes to add, each "
                  '{"type":..., "name":..., "x":..., "y":..., "w":..., "h":..., "props":{...}}. No prose.') % (
            json.dumps(types), json.dumps(nodes), int(self.P.get("width", 960)), int(self.P.get("height", 540)), want)
        buf = []
        self.log(_A("AI is building…", "الذكاء الاصطناعي يبني…"))

        def done():
            txt = "".join(buf)
            m = re.search(r"\[.*\]", txt, re.S)
            try:
                items = json.loads(m.group(0)) if m else []
            except ValueError:
                items = []
            added = 0
            self.changed()
            for it in items[:60]:
                t = it.get("type")
                if t not in ENGINE_TYPES:
                    continue
                d = ENGINE_TYPES[t]
                nid = max([x.get("id", 0) for x in self.nodes()] + [0]) + 1
                self.nodes().append(dict(id=nid, type=t, name=str(it.get("name") or t)[:40], x=float(it.get("x", 100)), y=float(it.get("y", 100)),
                                         w=float(it.get("w", d["w"])), h=float(it.get("h", d["h"])), color=d["color"], z=-1 if t == "Sprite" else 0,
                                         props=dict(d["props"], **(it.get("props") or {}))))
                added += 1
            self.refresh()
            self.save()
            self.log(_A("AI added %d nodes (Ctrl+Z to undo)", "الذكاء الاصطناعي أضاف %d عنصر (Ctrl+Z يتراجع)") % added)
            self.app.toast(_A("AI added %d nodes", "انضاف %d عنصر") % added, "success" if added else "warn")
        rid = self.app.ai_request("You design small 2D game levels and answer with JSON only.", [{"role": "user", "content": prompt}],
                                  on_delta=buf.append, on_done=done, on_error=lambda m: self.log(str(m), True), max_tokens=1500)
        if rid is None:
            self.app.toast(_A("The assistant isn't available right now", "المساعد مو متاح الحين"), "warn")

    def _ai_script(self, n, want):
        prompt = ("Write a Legend Engine node script in Python for a node of type %s named %s (props %s). API:\n%s\n"
                  "Request: %s\nReply with only the full script in one code block, keeping the four functions.") % (
            n["type"], n["name"], json.dumps(n.get("props", {})), SCRIPT_TEMPLATE.split("\n\n\n")[0], want)
        buf = []
        self.log(_A("AI is writing the script…", "الذكاء الاصطناعي يكتب السكربت…"))

        def done():
            txt = "".join(buf)
            m = re.search(r"```(?:python)?\n(.*?)```", txt, re.S)
            code = (m.group(1) if m else txt).strip() + "\n"
            try:
                compile(code, "script", "exec")
            except SyntaxError as e:
                self.log(_A("The AI script had an error: ", "سكربت الذكاء الاصطناعي فيه خطأ: ") + str(e), True)
                return
            self.edit_script(n)
            path = os.path.join(self.proj, n["script"])
            with open(path, "w", encoding="utf-8") as f:
                f.write(code)
            self.open_script(path)
            self.log(_A("Script written - press Play to try it", "انكتب السكربت - اضغط Play وجربه"))
        rid = self.app.ai_request("You write short, correct game scripts.", [{"role": "user", "content": prompt}],
                                  on_delta=buf.append, on_done=done, on_error=lambda m: self.log(str(m), True), max_tokens=1200)
        if rid is None:
            self.app.toast(_A("The assistant isn't available right now", "المساعد مو متاح الحين"), "warn")

    # ---------- AssetLib ----------
    def set_cat(self, c):
        self.cat = c
        for n, b in self.cat_btns.items():
            b.kind = "primary" if n == c else "ghost"
            try:
                b.paint()
            except Exception:
                pass
        self.lib.yview_moveto(0)
        self.draw_lib()

    def lib_items(self):
        q = self.lib_q.get().strip().lower() if hasattr(self, "lib_q") else ""
        return [it for it in LIBRARY if (self.cat == "All" or it[1] == self.cat) and (not q or q in it[0].lower() or q in it[2].lower())]

    def lib_image(self, name, size):
        key = (name, size)
        if key not in self._lib_imgs:
            try:
                img = tk.PhotoImage(file=os.path.join(LIB_DIR, lib_slug(name) + ".png"))
                fr = int(([it[5] for it in LIBRARY if it[0] == name] or [{}])[0].get("frames", 1) or 1)
                img = first_frame(img, fr)
                k = max(1, size // max(1, img.width()))
                self._lib_imgs[key] = img.zoom(k) if k > 1 else img
            except tk.TclError:
                self._lib_imgs[key] = None
        return self._lib_imgs[key]

    def draw_lib(self):
        if self.cur_ws != "AssetLib":
            return
        c, th = self.lib, T()
        c.delete("all")
        W = max(300, c.winfo_width())
        tw, thh, pad = 150, 150, 14
        cols = max(1, (W - pad) // (tw + pad))
        x0 = (W - cols * (tw + pad) + pad) // 2
        self._lib_hit = []
        items = self.lib_items()
        for i, it in enumerate(items):
            name, cat, typ, size, make, props = it
            r, k = divmod(i, cols)
            x, y = x0 + k * (tw + pad), pad + r * (thh + pad)
            hv = self._lib_hover == i
            fill = mix(th["panel"], th["accent"], .14) if hv else th["panel"]
            c.create_rectangle(x, y - (3 if hv else 0), x + tw, y + thh - (3 if hv else 0), fill=fill,
                               outline=th["accent"] if hv else th["border"], width=2 if hv else 1)
            img = self.lib_image(name, 64) if make else None
            cy = y + 58 - (3 if hv else 0)
            if img:
                c.create_image(x + tw / 2, cy, image=img)
            else:
                c.create_text(x + tw / 2, cy, text="Aa", fill=th["fg"], font=(self.fam, 26, "bold"))
            c.create_text(x + tw / 2, y + 112 - (3 if hv else 0), text=tr(name), fill=th["fg"], font=(self.fam, fs(10), "bold"))
            c.create_text(x + tw / 2, y + 131 - (3 if hv else 0), text="%s · %s" % (tr(cat), typ), fill=th["muted"], font=(self.fam, fs(8)))
            self._lib_hit.append((x, y, x + tw, y + thh, it))
        rows = (len(items) + cols - 1) // cols
        c.configure(scrollregion=(0, 0, W, pad + rows * (thh + pad)))
        if not items:
            c.create_text(W / 2, 80, text=tr("Nothing matches"), fill=th["muted"], font=(self.fam, fs(11)))

    def _lib_at(self, e):
        x, y = self.lib.canvasx(e.x), self.lib.canvasy(e.y)
        for i, (x0, y0, x1, y1, it) in enumerate(self._lib_hit):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return i, it
        return None, None

    def lib_hover(self, e):
        i, it = self._lib_at(e)
        if i != self._lib_hover:
            self._lib_hover = i
            self.lib.configure(cursor="hand2" if i is not None else "arrow")
            self.draw_lib()

    def lib_click(self, e):
        i, it = self._lib_at(e)
        if it is None or not self.proj:
            return
        name, cat, typ, (w, h), make, props = it
        img = None
        if make:
            src = os.path.join(ensure_library(), lib_slug(name) + ".png")
            dst = os.path.join(self.proj, "assets", lib_slug(name) + ".png")
            try:
                if not os.path.exists(dst):
                    shutil.copy(src, dst)
                img = "assets/" + lib_slug(name) + ".png"
            except OSError:
                img = None
        self.add_node(typ, name=name, w=w, h=h, image=img, props=dict(props, pixel=True) if make else dict(props))
        self.workspace("2D")
        self.app.toast(tr("%s added to the scene") % tr(name), "success", 1600)

    # ---------- FileSystem + Script ----------
    def refresh_files(self):
        self.files.delete(0, "end")
        self._files = []
        if not self.proj:
            return
        for sub in ("scripts", "assets", "scenes"):
            d = os.path.join(self.proj, sub)
            for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                self._files.append(os.path.join(d, fn))
                self.files.insert("end", "  %s/%s" % (sub, fn))

    def on_file_open(self, e=None):
        s = self.files.curselection()
        if not s:
            return
        p = self._files[s[0]]
        if p.endswith(".py"):
            self.open_script(p)

    def open_script(self, path):
        self.script_path = path
        try:
            with open(path, encoding="utf-8") as f:
                txt = f.read()
        except OSError:
            txt = ""
        self.code.delete("1.0", "end")
        self.code.insert("1.0", txt)
        self.code.edit_reset()
        self.script_l.configure(text=os.path.relpath(path, self.proj))
        self.highlight()
        self.workspace("Script")
        self.code.focus_set()

    def save_script(self):
        if not self.script_path:
            return
        try:
            with open(self.script_path, "w", encoding="utf-8") as f:
                f.write(self.code.get("1.0", "end-1c"))
            self.app.toast(tr("Script saved"), "success", 1200)
        except OSError as e:
            self.app.toast(str(e)[:80], "error")

    def script_to_editor(self):
        if self.script_path:
            self.save_script()
            self.close()
            self.app.open_file(self.script_path)

    def highlight(self):
        t = self.code
        for tag in ("kw", "str", "com", "num", "fn"):
            t.tag_remove(tag, "1.0", "end")
        txt = t.get("1.0", "end-1c")
        for tag, rx in (("num", r"\b\d+(\.\d+)?\b"), ("fn", r"(?<=def )\w+"),
                        ("kw", r"\b(def|return|if|elif|else|for|while|in|and|or|not|import|from|class|True|False|None|pass|self|game)\b"),
                        ("str", r"(\"[^\"\n]*\"|'[^'\n]*')"), ("com", r"#[^\n]*")):
            for m in re.finditer(rx, txt):
                t.tag_add(tag, "1.0 + %d chars" % m.start(), "1.0 + %d chars" % m.end())

    def _key(self, fn, e):
        try:
            fn(e)
        except TypeError:
            fn()
        return "break"

    # ---------------- open / close with the transition ----------------
    def open(self, origin=None):
        """Circle wipe from the button in the accent colour -> loading screen -> the engine slides in."""
        th = T()
        r = self.root
        ov = tk.Canvas(r, highlightthickness=0, bd=0, bg=th["bg"])
        ov.place(x=0, y=0, relwidth=1, relheight=1)
        tk.Misc.tkraise(ov)
        r.update_idletasks()
        W, H = max(r.winfo_width(), 400), max(r.winfo_height(), 300)
        ox, oy = origin or (W // 2, 30)
        R = math.hypot(max(ox, W - ox), max(oy, H - oy)) + 20
        ov.configure(bg=self.app.theme["bg"])
        fam = self.app.ui_font.cget("family")
        steps = [tr("Starting the engine…"), tr("Loading your project…"), tr("Preparing the scene…"), tr("Ready")]

        def wipe(p):
            if not ov.winfo_exists():
                return
            ov.delete("all")
            rr = R * p
            ov.create_oval(ox - rr, oy - rr, ox + rr, oy + rr, fill=th["accent"], outline="")

        def loading():
            if not ov.winfo_exists():
                return
            dark = mix(th["bg"], "#000000", .35)
            t0 = time.perf_counter()

            def frame(p):
                if not ov.winfo_exists():
                    return
                ov.delete("all")
                ov.configure(bg=mix(th["accent"], dark, min(1, p * 4)))
                cy = H / 2 - 30
                s = 34 + 6 * math.sin(p * 9)
                ov.create_rectangle(W / 2 - s, cy - 70 - s, W / 2 + s, cy - 70 + s, outline=th["accent"], width=3)
                ov.create_rectangle(W / 2 - s * .45, cy - 70 - s * .45, W / 2 + s * .45, cy - 70 + s * .45, fill=th["accent"], outline="")
                ov.create_text(W / 2 - 4, cy + 10, text="Legend", anchor="e", font=(fam, 30, "bold"), fill="#ffffff")
                ov.create_text(W / 2 + 4, cy + 10, text="Engine", anchor="w", font=(fam, 30, "bold"), fill=th["accent"])
                bw = min(420, W * .5)
                ov.create_rectangle(W / 2 - bw / 2, cy + 60, W / 2 + bw / 2, cy + 66, fill=mix(dark, "#ffffff", .12), outline="")
                ov.create_rectangle(W / 2 - bw / 2, cy + 60, W / 2 - bw / 2 + bw * p, cy + 66, fill=th["accent"], outline="")
                ov.create_text(W / 2, cy + 90, text=steps[min(len(steps) - 1, int(p * len(steps)))], font=(fam, 12), fill=mix(dark, "#ffffff", .7))

            def done():
                if not ov.winfo_exists():
                    return
                if self.proj is None:
                    self.load_last()
                self.f.place(x=0, y=0, relwidth=1, relheight=1)
                tk.Misc.tkraise(self.f)
                tk.Misc.tkraise(ov)
                self.draw()

                def slide(p):
                    if ov.winfo_exists():
                        ov.place_configure(rely=-p)
                tween(("engine-reveal",), 380, slide, lambda: ov.winfo_exists() and ov.destroy(), ease_in_out)
                self.cv.focus_set()
            tween(("engine-load",), 1100, frame, done, ease=lambda p: p)
        tween(("engine-wipe",), 420, wipe, loading, ease_in_out)
        self.app.engine_open = True

    def close(self):
        self.save()

        def slide(p):
            if self.f.winfo_exists():
                self.f.place_configure(rely=p)
        tween(("engine-close",), 340, slide, lambda: self.f.place_forget(), ease_in_out)
        self.app.engine_open = False

    # ---------------- project files ----------------
    def load_last(self):
        last = self.app.cfg.get("engine_project")
        if last and os.path.isfile(os.path.join(last, "project.lgame")):
            self.load(last)
        else:
            self.create("My First Game", "platformer")

    def create(self, name, kind):
        base = os.path.join(ENGINE_DIR, re.sub(r"[^\w\- ]", "", name).strip() or "Game")
        path, i = base, 2
        while os.path.exists(path):
            path, i = "%s %d" % (base, i), i + 1
        for d in ("scenes", "scripts", "assets"):
            os.makedirs(os.path.join(path, d), exist_ok=True)
        P = dict(name=name, width=960, height=540, main_scene="main", engine=1)
        with open(os.path.join(path, "project.lgame"), "w", encoding="utf-8") as f:
            json.dump(P, f, indent=1)
        scene = engine_template(kind)
        self.dress(path, scene, kind)
        with open(os.path.join(path, "scenes", "main.json"), "w", encoding="utf-8") as f:
            json.dump(scene, f, indent=1)
        self.load(path)
        self.log(tr("New project: %s") % path)

    def dress(self, path, scene, kind):
        """Give a new template real pixel-art sprites from the library (falls back to coloured boxes)."""
        try:
            ensure_library()
        except Exception:
            return
        lib = {it[0]: it for it in LIBRARY}
        pick = {"Ground": "Grass ground", "Player": "Hero (walking)" if kind != "topdown" else "Top-down hero", "Slime": "Bouncing slime", "Bat": "Bat",
                "Flag": "Goal flag", "Lift": "Moving platform", "Rock": "Crate"}

        def use(n, item):
            name, cat, typ, size, make, props = lib[item]
            src = os.path.join(LIB_DIR, lib_slug(name) + ".png")
            dst = os.path.join(path, "assets", lib_slug(name) + ".png")
            try:
                if not os.path.exists(dst):
                    shutil.copy(src, dst)
            except OSError:
                return
            n["image"] = "assets/" + lib_slug(name) + ".png"
            n["props"] = dict(n.get("props", {}), **{k: v for k, v in props.items() if k in ("tile", "fly", "gravity", "bob", "frames", "fps")}, pixel=True)
        for n in scene["nodes"]:
            nm = n.get("name", "")
            if nm in pick:
                use(n, pick[nm])
            elif nm.startswith("Ledge"):
                use(n, "Wood platform")
            elif nm.startswith("Coin"):
                use(n, "Spinning coin")
            elif nm.startswith("Wall"):
                use(n, "Stone wall")
        if kind == "platformer":
            nid = max(n["id"] for n in scene["nodes"]) + 1
            for i, (item, x, y, w, h) in enumerate((("Cloud", 120, 60, 96, 56), ("Cloud", 700, 40, 96, 56), ("Tree", 900, 384, 72, 96),
                                                     ("Bush", 380, 444, 56, 36), ("Torch", 1240, 432, 24, 48))):
                n = dict(id=nid + i, type="Sprite", name="%s %d" % (item, i + 1), x=x, y=y, w=w, h=h, color="#cccccc", z=-1, props={})
                use(n, item)
                scene["nodes"].append(n)

    def load(self, path):
        try:
            with open(os.path.join(path, "project.lgame"), encoding="utf-8") as f:
                self.P = json.load(f)
            with open(os.path.join(path, "scenes", self.P.get("main_scene", "main") + ".json"), encoding="utf-8") as f:
                self.S = json.load(f)
        except (OSError, ValueError) as e:
            self.app.toast(tr("Could not open the project") + ": " + str(e)[:80], "error")
            return
        self.proj = path
        self.app.cfg["engine_project"] = path
        self.S.setdefault("nodes", [])
        self.sel, self.undo, self.redo = None, [], []
        self.title_l.configure(text=self.P.get("name", "Game"))
        self.refresh()
        self.refresh_files()
        self.root.after(50, self.fit_view)

    def save(self, announce=False):
        if not self.proj:
            return
        try:
            for name, obj in (("project.lgame", self.P), (os.path.join("scenes", self.P.get("main_scene", "main") + ".json"), self.S)):
                p = os.path.join(self.proj, name)
                with open(p + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(obj, f, indent=1)
                os.replace(p + ".tmp", p)
            if announce:
                self.app.toast(tr("Game saved"), "success", 1500)
        except OSError as e:
            self.app.toast(tr("Could not save") + ": " + str(e)[:80], "error")

    def changed(self, snapshot=True):
        if snapshot:
            self.undo.append(json.dumps(self.S["nodes"]))
            self.undo = self.undo[-100:]
            self.redo = []
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(800, self.save)

    def new_dialog(self):
        th = T()
        w = tk.Toplevel(self.root)
        w.title(tr("New game"))
        w.configure(bg=th["bg"])
        w.transient(self.root)
        fam = self.app.ui_font.cget("family")
        tk.Label(w, text=tr("Name"), bg=th["bg"], fg=th["fg"], font=(fam, fs(11))).pack(anchor="w", padx=24, pady=(20, 4))
        var = tk.StringVar(value="My Game")
        e = tk.Entry(w, textvariable=var, bg=th["panel2"], fg=th["fg"], insertbackground=th["fg"], relief="flat", font=(fam, fs(12)), width=32)
        e.pack(padx=24, ipady=5)
        tk.Label(w, text=tr("Start from"), bg=th["bg"], fg=th["fg"], font=(fam, fs(11))).pack(anchor="w", padx=24, pady=(16, 6))
        row = tk.Frame(w, bg=th["bg"])
        row.pack(padx=20, pady=(0, 22))
        for label, kind in (("Platformer", "platformer"), ("Top-down", "topdown"), ("3D maze", "maze3d"), ("Empty", "empty")):
            Btn(row, label, lambda k=kind: (self.create(var.get(), k), w.destroy()), kind="primary" if kind == "platformer" else "outline",
                role="bg", height=34, padx=16).pack(side="left", padx=4)
        e.focus_set()

    def open_dialog(self):
        from tkinter import filedialog
        p = filedialog.askopenfilename(parent=self.root, title=tr("Open a Legend Engine game"), initialdir=ENGINE_DIR,
                                       filetypes=[("Legend Engine project", "project.lgame")])
        if p:
            self.load(os.path.dirname(p))

    # ---------------- nodes ----------------
    def nodes(self):
        return self.S["nodes"]

    def node(self, nid):
        return next((n for n in self.nodes() if n.get("id") == nid), None)

    def add_node(self, t, name=None, w=None, h=None, image=None, props=None):
        d = ENGINE_TYPES[t]
        cw, ch = getattr(self, "_cv_size", (self.cv.winfo_width(), self.cv.winfo_height()))
        x, y = self.to_world(cw / 2, ch / 2)
        nid = max([n.get("id", 0) for n in self.nodes()] + [0]) + 1
        names = {n.get("name") for n in self.nodes()}
        base = name or t
        name, i = base, 2
        while name in names:
            name, i = "%s %d" % (base, i), i + 1
        w, h = w or d["w"], h or d["h"]
        self.changed()
        node = dict(id=nid, type=t, name=name, x=self.snapv(x - w / 2), y=self.snapv(y - h / 2), w=w, h=h,
                    color=d["color"], z=-1 if t == "Sprite" else 0, props=dict(d["props"], **(props or {})))
        if image:
            node["image"] = image
        self.nodes().append(node)
        self.sel = nid
        self.refresh()
        self.refresh_files()
        tween(("engine-pop", nid), 320, lambda p: (self._pop.__setitem__(nid, p), self.draw()), lambda: (self._pop.pop(nid, None), self.draw()), ease_out_back)

    def delete(self, e=None):
        if self.sel is None:
            return
        self.changed()
        self.S["nodes"] = [n for n in self.nodes() if n.get("id") != self.sel]
        self.sel = None
        self.refresh()

    def duplicate(self, e=None):
        n = self.node(self.sel)
        if not n:
            return
        self.changed()
        c = json.loads(json.dumps(n))
        c["id"] = max(m.get("id", 0) for m in self.nodes()) + 1
        c["name"] = n["name"] + " copy"
        c["x"] += self.grid * 2
        c["y"] += self.grid * 2
        self.nodes().append(c)
        self.sel = c["id"]
        self.refresh()

    def nudge(self, dx, dy, e=None):
        n = self.node(self.sel)
        if not n:
            return
        step = self.grid if self.snap else 1
        self.changed()
        n["x"] += dx * step
        n["y"] += dy * step
        self.refresh(tree=False)

    def do_undo(self, e=None):
        if self.undo:
            self.redo.append(json.dumps(self.S["nodes"]))
            self.S["nodes"] = json.loads(self.undo.pop())
            self.changed(snapshot=False)
            self.refresh()

    def do_redo(self, e=None):
        if self.redo:
            self.undo.append(json.dumps(self.S["nodes"]))
            self.S["nodes"] = json.loads(self.redo.pop())
            self.changed(snapshot=False)
            self.refresh()

    def toggle_snap(self):
        self.snap = not self.snap
        self.snap_b.text = tr("Snap: on") if self.snap else tr("Snap: off")
        try:
            self.snap_b.paint()
        except Exception:
            pass

    def snapv(self, v):
        return round(v / self.grid) * self.grid if self.snap else round(v)

    # ---------------- view ----------------
    def fit_view(self):
        cw, ch = max(200, self.cv.winfo_width()), max(150, self.cv.winfo_height())
        W, H = int(self.P.get("width", 960)), int(self.P.get("height", 540))
        xs = [n["x"] for n in self.nodes()] + [0]
        ys = [n["y"] for n in self.nodes()] + [0]
        x1 = max([n["x"] + n["w"] for n in self.nodes()] + [W])
        y1 = max([n["y"] + n["h"] for n in self.nodes()] + [H])
        x0, y0 = min(xs), min(ys)
        self.zoom = max(0.15, min(2.0, min((cw - 60) / max(1, x1 - x0), (ch - 60) / max(1, y1 - y0))))
        self.cam = [x0 - 30 / self.zoom, y0 - 30 / self.zoom]
        self.draw()

    def to_screen(self, x, y):
        return (x - self.cam[0]) * self.zoom, (y - self.cam[1]) * self.zoom

    def to_world(self, sx, sy):
        return sx / self.zoom + self.cam[0], sy / self.zoom + self.cam[1]

    def refresh(self, tree=True):
        if tree:
            self.tree.delete(0, "end")
            self._order = []
            for n in self.nodes():
                self.tree.insert("end", "  %s   ·  %s" % (n.get("name"), n.get("type")))
                self._order.append(n.get("id"))
            if self.sel in self._order:
                i = self._order.index(self.sel)
                self.tree.selection_clear(0, "end")
                self.tree.selection_set(i)
                self.tree.see(i)
        self.draw()
        self.inspect()

    def draw(self):
        c, th = self.cv, T()
        c.delete("all")
        W, H = int(self.P.get("width", 960)), int(self.P.get("height", 540))
        cw, ch = c.winfo_width(), c.winfo_height()
        bgc = self.S.get("bg", "#1b1f2a")
        x0, y0 = self.to_screen(0, 0)
        x1, y1 = self.to_screen(W, H)
        c.create_rectangle(x0, y0, x1, y1, fill=bgc, outline="")
        g = self.grid * self.zoom
        if g >= 7:
            col = mix(bgc, "#ffffff", .06)
            wx0, wy0 = self.to_world(0, 0)
            wx1, wy1 = self.to_world(cw, ch)
            gx = math.floor(wx0 / self.grid) * self.grid
            while gx <= wx1:
                sx = (gx - self.cam[0]) * self.zoom
                c.create_line(sx, 0, sx, ch, fill=col)
                gx += self.grid
            gy = math.floor(wy0 / self.grid) * self.grid
            while gy <= wy1:
                sy = (gy - self.cam[1]) * self.zoom
                c.create_line(0, sy, cw, sy, fill=col)
                gy += self.grid
        c.create_rectangle(x0, y0, x1, y1, outline=th["accent"], dash=(6, 4))
        if hasattr(self, "zoom_l"):
            self.zoom_l.configure(text="%d%%" % round(self.zoom * 100))
        c.create_text(x0 + 4, y0 - 4, text="%dx%d %s" % (W, H, tr("screen")), anchor="sw", fill=th["muted"], font=(self.app.ui_font.cget("family"), 9))
        fam = self.app.ui_font.cget("family")
        for n in sorted(self.nodes(), key=lambda n: float(n.get("z", 0))):
            sx, sy = self.to_screen(n["x"], n["y"])
            ex, ey = sx + n["w"] * self.zoom, sy + n["h"] * self.zoom
            pp = self._pop.get(n.get("id"))
            if pp is not None:                                   # freshly added: grows in with a small spring
                cx_, cy_ = (sx + ex) / 2, (sy + ey) / 2
                k_ = max(0.05, pp)
                sx, ex, sy, ey = cx_ - (cx_ - sx) * k_, cx_ + (ex - cx_) * k_, cy_ - (cy_ - sy) * k_, cy_ + (ey - cy_) * k_
            t = n.get("type")
            col = n.get("color", "#cccccc")
            tile = float(n.get("props", {}).get("tile", 0) or 0)
            img = self.tk_image(n, tile) if n.get("image") and pp is None else None
            if img and tile:
                step = tile * self.zoom
                nx, ny = int(math.ceil(n["w"] / tile)), int(math.ceil(n["h"] / tile))
                if nx * ny <= 600:
                    for j in range(ny):
                        for i in range(nx):
                            c.create_image(sx + i * step, sy + j * step, image=img, anchor="nw")
                else:
                    c.create_rectangle(sx, sy, ex, ey, fill=col, outline="")
            elif img:
                c.create_image(sx, sy, image=img, anchor="nw")
            elif t == "Coin":
                c.create_oval(sx, sy, ex, ey, fill=col, outline="")
            elif t == "Text":
                c.create_text(sx, sy, text=str(n.get("props", {}).get("text", "Text")), anchor="nw", fill=col,
                              font=(fam, max(6, int(int(n.get("props", {}).get("size", 32)) * self.zoom * .75))))
            elif t == "Camera":
                c.create_rectangle(sx, sy, ex, ey, outline=col, dash=(3, 3))
                c.create_text((sx + ex) / 2, (sy + ey) / 2, text="CAM", fill=col, font=(fam, 8))
            else:
                c.create_rectangle(sx, sy, ex, ey, fill=col, outline=mix(col, "#000000", .3))
                if t in ("Player", "Enemy", "Goal") and self.zoom > .4:
                    c.create_text((sx + ex) / 2, (sy + ey) / 2, text=t[0], fill=mix(col, "#000000", .55), font=(fam, max(7, int(14 * self.zoom)), "bold"))
            if n.get("id") == self.sel:
                c.create_rectangle(sx - 2, sy - 2, ex + 2, ey + 2, outline=th["accent"], width=2)
                c.create_rectangle(ex - 5, ey - 5, ex + 5, ey + 5, fill=th["accent"], outline="")
                c.create_text(sx, sy - 6, text=n.get("name"), anchor="sw", fill=th["accent"], font=(fam, 9, "bold"))

    def tk_image(self, n, tile=0):
        path = os.path.join(self.proj or "", n["image"])
        tw, th_ = (tile * self.zoom, tile * self.zoom) if tile else (n["w"] * self.zoom, n["h"] * self.zoom)
        key = (path, int(tw), int(th_))
        if key in self._imgs:
            return self._imgs[key]
        img = None
        try:
            src = first_frame(tk.PhotoImage(file=path), int((n.get("props") or {}).get("frames", 1) or 1))
            r = max(tw / max(1, src.width()), th_ / max(1, src.height()))
            best = (9.9, 1, 1)
            for b in range(1, 9):                               # nearest a/b <= 8 for zoom(a).subsample(b)
                a = max(1, min(8, int(round(r * b))))
                best = min(best, (abs(a / b - r), a, b))
            _, a, b = best
            img = src.zoom(a) if a > 1 else src
            img = img.subsample(b) if b > 1 else img
        except tk.TclError:
            img = None
        if len(self._imgs) > 300:
            self._imgs.clear()
        self._imgs[key] = img
        return img

    def hit(self, sx, sy):
        x, y = self.to_world(sx, sy)
        for n in sorted(self.nodes(), key=lambda n: float(n.get("z", 0)), reverse=True):
            if n["x"] <= x <= n["x"] + n["w"] and n["y"] <= y <= n["y"] + n["h"]:
                return n
        return None

    def on_down(self, e):
        self.cv.focus_set()
        n = self.node(self.sel)
        self.mode = None
        if n:
            ex, ey = self.to_screen(n["x"] + n["w"], n["y"] + n["h"])
            if abs(e.x - ex) < 8 and abs(e.y - ey) < 8:
                self.mode, self.start = "resize", (e.x, e.y, n["w"], n["h"])
                self.before = json.dumps(self.S["nodes"])
                return
        n = self.hit(e.x, e.y)
        self.sel = n.get("id") if n else None
        if n:
            wx, wy = self.to_world(e.x, e.y)
            self.mode, self.start = "move", (wx - n["x"], wy - n["y"])
            self.before = json.dumps(self.S["nodes"])
        self.refresh()

    def on_drag(self, e):
        n = self.node(self.sel)
        if not n or not getattr(self, "mode", None):
            return
        if self.mode == "move":
            wx, wy = self.to_world(e.x, e.y)
            n["x"], n["y"] = self.snapv(wx - self.start[0]), self.snapv(wy - self.start[1])
        else:
            sx, sy, w0, h0 = self.start
            n["w"] = max(4, self.snapv(w0 + (e.x - sx) / self.zoom))
            n["h"] = max(4, self.snapv(h0 + (e.y - sy) / self.zoom))
        self.draw()

    def on_up(self, e):
        if getattr(self, "mode", None) and json.dumps(self.S["nodes"]) != self.before:
            self.undo.append(self.before)
            self.undo = self.undo[-100:]
            self.redo = []
            self.changed(snapshot=False)
            self.inspect()
        self.mode = None

    def pan_start(self, e):
        self._pan = (e.x, e.y, self.cam[0], self.cam[1])

    def pan_move(self, e):
        x, y, cx, cy = self._pan
        self.cam = [cx - (e.x - x) / self.zoom, cy - (e.y - y) / self.zoom]
        self.draw()

    def on_wheel(self, e):
        if e.state & 0x4 or e.state & 0x8:
            self.zoom_at(e, 1.1 if e.delta > 0 else 1 / 1.1)
        elif e.state & 0x1:
            self.cam[0] -= (e.delta / (120 if abs(e.delta) >= 120 else 1)) * 40 / self.zoom
            self.draw()
        else:
            self.zoom_at(e, 1.1 if e.delta > 0 else 1 / 1.1)

    def zoom_at(self, e, k):
        wx, wy = self.to_world(e.x, e.y)
        self.zoom = max(0.15, min(4.0, self.zoom * k))
        self.cam = [wx - e.x / self.zoom, wy - e.y / self.zoom]
        self.draw()

    def on_tree(self, e=None):
        s = self.tree.curselection()
        if s and s[0] < len(self._order):
            self.sel = self._order[s[0]]
            self.draw()
            self.inspect()

    # ---------------- inspector ----------------
    def inspect(self):
        th = T()
        fr = self.right
        for w in fr.winfo_children():
            w.destroy()
        fam = self.app.ui_font.cget("family")
        n = self.node(self.sel)

        def head(t):
            tk.Label(fr, text=t, font=(fam, fs(10), "bold"), bg=th["panel"], fg=th["muted"], anchor="w").pack(fill="x", padx=16, pady=(14, 4))
        if not n:
            head(tr("Game"))
            self.field(fr, "Name", self.P.get("name", ""), lambda v: self.P.__setitem__("name", v))
            self.field(fr, "Width", self.P.get("width", 960), lambda v: self.P.__setitem__("width", int(float(v))))
            self.field(fr, "Height", self.P.get("height", 540), lambda v: self.P.__setitem__("height", int(float(v))))
            self.color_field(fr, "Background", self.S.get("bg", "#1b1f2a"), lambda v: self.S.__setitem__("bg", v))
            self.field(fr, "Gravity", self.S.get("gravity", 1800), lambda v: self.S.__setitem__("gravity", float(v)))
            tk.Label(fr, text=tr("Click a thing in the scene to edit it.\nWheel = zoom · right-drag = move the view\nDelete · Ctrl+D copy · Ctrl+Z undo · F5 play"),
                     justify="left", bg=th["panel"], fg=th["muted"], font=(fam, fs(9)), anchor="w").pack(fill="x", padx=16, pady=16)
            return
        head("%s  ·  %s" % (n.get("type"), tr("properties")))
        self.field(fr, "Name", n.get("name", ""), lambda v: n.__setitem__("name", v), tree=True)
        row = tk.Frame(fr, bg=th["panel"])
        row.pack(fill="x")
        for k in ("x", "y", "w", "h"):
            self.field(row, k.upper(), n.get(k, 0), lambda v, k=k: n.__setitem__(k, float(v)), small=True)
        self.field(fr, "Layer (z)", n.get("z", 0), lambda v: n.__setitem__("z", float(v)))
        self.color_field(fr, "Color", n.get("color", "#cccccc"), lambda v: n.__setitem__("color", v))
        imr = tk.Frame(fr, bg=th["panel"])
        imr.pack(fill="x", padx=16, pady=4)
        tk.Label(imr, text=tr("Image"), bg=th["panel"], fg=th["fg"], font=(fam, fs(10)), width=10, anchor="w").pack(side="left")
        Btn(imr, os.path.basename(n.get("image", "")) or "Choose…", lambda: self.pick_image(n), kind="outline", role="panel", height=26, padx=8).pack(side="left")
        if n.get("image"):
            Btn(imr, "×", lambda: (self.changed(), n.pop("image", None), self.refresh(tree=False)), kind="ghost", role="panel", height=26, padx=6).pack(side="left")
        props = n.setdefault("props", {})
        if props:
            head(tr("Behaviour"))
        for k, v in list(props.items()):
            if k == "mode":
                self.choice(fr, k, v, ("platformer", "topdown", "fps"), lambda val, k=k: props.__setitem__(k, val))
            elif k == "kind":
                self.choice(fr, k, v, ("gem", "life", "key"), lambda val, k=k: props.__setitem__(k, val))
            elif isinstance(v, bool):
                self.check(fr, k, v, lambda val, k=k: props.__setitem__(k, val))
            elif isinstance(v, (int, float)):
                self.field(fr, k, v, lambda val, k=k, t=type(v): props.__setitem__(k, t(float(val))))
            else:
                self.field(fr, k, v, lambda val, k=k: props.__setitem__(k, val))
        head(tr("Script"))
        sr = tk.Frame(fr, bg=th["panel"])
        sr.pack(fill="x", padx=16)
        Btn(sr, "Edit script" if n.get("script") else "Add script", lambda: self.edit_script(n), kind="primary", role="panel", height=28, padx=12).pack(side="left")
        if n.get("script"):
            tk.Label(sr, text=n["script"], bg=th["panel"], fg=th["muted"], font=(fam, fs(9))).pack(side="left", padx=8)

    def _commit(self, setter, var, tree=False):
        try:
            before = json.dumps([self.S, self.P])
            nodes_before = json.dumps(self.S["nodes"])
            setter(var.get())
            if before != json.dumps([self.S, self.P]):
                self.undo.append(nodes_before)
                self.undo = self.undo[-100:]
                self.changed(snapshot=False)
                self.refresh(tree=tree)
        except (ValueError, TypeError):
            self.app.toast(tr("That value doesn't fit here"), "warn", 1800)

    def field(self, parent, label, value, setter, small=False, tree=False):
        th = T()
        fam = self.app.ui_font.cget("family")
        r = tk.Frame(parent, bg=th["panel"])
        r.pack(side="left" if small else "top", fill="x", padx=(16, 0) if small else 16, pady=3, expand=small)
        tk.Label(r, text=tr(label) if not small else label, bg=th["panel"], fg=th["fg"] if not small else th["muted"], font=(fam, fs(10)),
                 width=3 if small else 10, anchor="w").pack(side="left")
        var = tk.StringVar(value=str(int(value) if isinstance(value, float) and value.is_integer() else value))
        e = tk.Entry(r, textvariable=var, bg=th["panel2"], fg=th["fg"], insertbackground=th["fg"], relief="flat", font=(fam, fs(10)),
                     width=5 if small else 16, highlightthickness=1, highlightbackground=th["border"], highlightcolor=th["accent"])
        e.pack(side="left", fill="x", expand=True, ipady=3)
        e.bind("<Return>", lambda ev: self._commit(setter, var, tree))
        e.bind("<FocusOut>", lambda ev: self._commit(setter, var, tree))

    def color_field(self, parent, label, value, setter):
        th = T()
        fam = self.app.ui_font.cget("family")
        r = tk.Frame(parent, bg=th["panel"])
        r.pack(fill="x", padx=16, pady=3)
        tk.Label(r, text=tr(label), bg=th["panel"], fg=th["fg"], font=(fam, fs(10)), width=10, anchor="w").pack(side="left")
        sw = tk.Label(r, text="      ", bg=value, cursor="hand2", relief="flat", bd=0)
        sw.pack(side="left", ipady=4)
        tk.Label(r, text=value, bg=th["panel"], fg=th["muted"], font=(fam, fs(9))).pack(side="left", padx=8)

        def pick(e=None):
            from tkinter import colorchooser
            col = colorchooser.askcolor(color=value, parent=self.root)
            if col and col[1]:
                self.changed()
                setter(col[1])
                self.refresh(tree=False)
        sw.bind("<Button-1>", pick)

    def check(self, parent, label, value, setter):
        th = T()
        var = tk.BooleanVar(value=value)
        cb = tk.Checkbutton(parent, text=label, variable=var, bg=th["panel"], fg=th["fg"], selectcolor=th["panel2"], activebackground=th["panel"],
                            activeforeground=th["fg"], anchor="w", font=(self.app.ui_font.cget("family"), fs(10)),
                            command=lambda: (self.changed(), setter(var.get()), self.draw()))
        cb.pack(fill="x", padx=14, pady=2)

    def choice(self, parent, label, value, options, setter):
        th = T()
        fam = self.app.ui_font.cget("family")
        r = tk.Frame(parent, bg=th["panel"])
        r.pack(fill="x", padx=16, pady=3)
        tk.Label(r, text=label, bg=th["panel"], fg=th["fg"], font=(fam, fs(10)), width=10, anchor="w").pack(side="left")
        for o in options:
            Btn(r, o, lambda o=o: (self.changed(), setter(o), self.inspect()), kind="primary" if o == value else "outline", role="panel",
                height=26, padx=8).pack(side="left", padx=2)

    def pick_image(self, n):
        from tkinter import filedialog
        p = filedialog.askopenfilename(parent=self.root, title=tr("Choose an image"), filetypes=[("Images", "*.png *.gif"), ("All", "*.*")])
        if not p:
            return
        dst = os.path.join(self.proj, "assets", os.path.basename(p))
        try:
            if os.path.abspath(p) != os.path.abspath(dst):
                shutil.copy(p, dst)
        except OSError as e:
            self.app.toast(str(e)[:80], "error")
            return
        self.changed()
        n["image"] = "assets/" + os.path.basename(p)
        self.refresh(tree=False)

    def edit_script(self, n):
        if not n.get("script"):
            fn = re.sub(r"[^\w]", "_", n["name"]).strip("_").lower() or "node"
            rel = "scripts/%s.py" % fn
            path = os.path.join(self.proj, rel)
            if not os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(SCRIPT_TEMPLATE.format(name=n["name"]))
            self.changed()
            n["script"] = rel
            self.save()
            self.refresh_files()
            self.inspect()
        self.open_script(os.path.join(self.proj, n["script"]))

    # ---------------- play ----------------
    def log(self, text, err=False):
        t = self.log_t
        t.configure(state="normal")
        t.insert("end", text.rstrip("\n") + "\n", "err" if err else "")
        t.see("end")
        t.configure(state="disabled")

    def play(self, e=None):
        if not self.proj:
            return
        self.save()
        rt = os.path.join(self.proj, ".legend")
        os.makedirs(rt, exist_ok=True)
        with open(os.path.join(rt, "runtime.py"), "w", encoding="utf-8") as f:
            f.write(ENGINE_RUNTIME)
        py = find_python(self.app.cfg)
        if not py:
            self.app.toast(tr("Python is not installed"), "error")
            return
        r = subprocess.run([py, "-c", "import pygame"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW if IS_WIN else 0)
        if r.returncode != 0:
            self.log(tr("Installing pygame (one time)…"))
            self.app.pip_install("pygame", after=self.play)
            return
        self.stop()
        self.log("▶ " + tr("Playing") + " — Esc " + tr("to quit") + ", F1 " + tr("shows hitboxes"))
        env = dict(os.environ, PYGAME_HIDE_SUPPORT_PROMPT="1", PYTHONUNBUFFERED="1")
        try:
            self.proc = subprocess.Popen([py, os.path.join(rt, "runtime.py"), self.proj], cwd=self.proj, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, env=env, creationflags=subprocess.CREATE_NO_WINDOW if IS_WIN else 0)
        except OSError as e:
            self.log(str(e), True)
            return
        self.play_b.set_enabled(False)
        self.stop_b.set_enabled(True)
        proc = self.proc

        def reader():
            for line in proc.stdout:
                self.q.put(line)
            self.q.put(None)
        threading.Thread(target=reader, daemon=True).start()
        self.root.after(100, self.pump)

    def pump(self):
        try:
            while True:
                line = self.q.get_nowait()
                if line is None:
                    self.log("■ " + tr("Game closed"))
                    self.play_b.set_enabled(True)
                    self.stop_b.set_enabled(False)
                    self.proc = None
                    return
                self.log(line, err=("Error" in line or "Traceback" in line or line.startswith("  File")))
        except queue.Empty:
            pass
        if self.proc:
            self.root.after(100, self.pump)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except OSError:
                pass


# ---- Legend Cloud: accounts, synced work, friends and shared rooms (Supabase REST, no extra packages) -------------------
SUPA_URL = "https://nfqlvnvjyxlbcncjmnsp.supabase.co"
SUPA_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im5mcWx2bnZqeXhsYmNuY2ptbnNwIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTcyMzYyMDgsImV4cCI6MjExMjgxMjIwOH0.BftsHrYLcGZHkxaV3s2FgvVTral6_3CBx0AvzOGRxbg"            # public anon key: safe in the app, the database is locked by row-level security
CLOUD_PATH = os.path.join(HOME, ".legend_cloud.json")
CLOUD_DIR = os.path.join(HOME, "Legend Cloud")
CLOUD_CFG_KEYS = ("custom_themes", "daily", "theme", "accent", "font_size", "font_family", "glass", "ui_lang", "user_name", "colorful", "anim_level",
                  "corner", "tab_size", "line_spacing", "autosave")


class CloudError(Exception):
    pass


def merge3(base, mine, theirs):
    """Line-based three-way merge: keeps both people's edits; where they touch the same lines, `mine` wins."""
    import difflib
    if mine == base or theirs == mine:
        return theirs
    if theirs == base:
        return mine
    b, m, t = base.splitlines(True), mine.splitlines(True), theirs.splitlines(True)
    mp = {}
    for i, j, n in difflib.SequenceMatcher(None, b, t, autojunk=False).get_matching_blocks():
        for k in range(n):
            mp[i + k] = j + k

    def before(i):                              # theirs index right after the last kept base line before i
        k = i - 1
        while k >= 0 and k not in mp:
            k -= 1
        return mp[k] + 1 if k >= 0 else 0

    def after(i):                               # theirs index of the first kept base line at/after i
        k = i
        while k < len(b) and k not in mp:
            k += 1
        return mp[k] if k < len(b) else len(t)
    edits = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, b, m, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        s, e = before(i1), after(i2)
        if i2 > i1 and all(k in mp for k in range(i1, i2)) and mp[i2 - 1] - mp[i1] == i2 - 1 - i1:
            s, e = mp[i1], mp[i2 - 1] + 1
        elif i2 == i1:
            s = e = mp[i1] if i1 in mp else before(i1)
        edits.append((s, max(s, e), m[j1:j2]))
    out, last = t[:], None
    for s, e, rep in sorted(edits, key=lambda x: (x[0], x[1]), reverse=True):
        if last is not None and e > last:
            continue                            # overlapping edit: skip rather than scramble
        out[s:e] = rep
        last = s
    return "".join(out)


class Cloud:
    """Talks to Supabase on worker threads; callbacks come back on the Tk thread."""

    def __init__(self, app):
        self.app = app
        self.q = queue.Queue()
        self.lock = threading.Lock()
        self.s = self._load()
        self._push_job = None
        app.root.after(150, self._pump)

    @staticmethod
    def enabled():
        return bool(SUPA_URL and SUPA_KEY)

    def signed_in(self):
        return bool(self.enabled() and self.s.get("access_token") and self.s.get("uid"))

    uid = property(lambda self: self.s.get("uid"))
    username = property(lambda self: self.s.get("username") or "")
    email = property(lambda self: self.s.get("email") or "")

    def _load(self):
        try:
            with open(CLOUD_PATH, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self):
        try:
            tmp = CLOUD_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.s, f)
            os.replace(tmp, CLOUD_PATH)
            if not IS_WIN:
                os.chmod(CLOUD_PATH, 0o600)
        except OSError:
            pass

    # ---- http ----
    def _http(self, method, path, body=None, token=True, prefer=None):
        if not self.enabled():
            raise CloudError(_A("Cloud is not set up in this build", "السحابة مو مفعلة في هذي النسخة"))
        if token:
            self._fresh()
        h = {"apikey": SUPA_KEY, "Content-Type": "application/json", "User-Agent": UA,
             "Authorization": "Bearer " + ((self.s.get("access_token") if token else None) or SUPA_KEY)}
        if prefer:
            h["Prefer"] = prefer
        data = json.dumps(body).encode("utf-8") if body is not None else None
        try:
            got = _pooled_request(method, SUPA_URL.rstrip("/") + path, data, h)
        except (OSError, http.client.HTTPException) as e:
            raise CloudError(_A("No connection to the server", "ما فيه اتصال بالسيرفر") + " (%s)" % str(e)[:60])
        if got is not None:
            code, raw = got
            if code < 400:
                return json.loads(raw) if raw else None
            msg = raw.decode("utf-8", "replace")
            try:
                j = json.loads(msg)
                msg = j.get("msg") or j.get("message") or j.get("error_description") or j.get("error") or msg
            except ValueError:
                pass
            if code == 401 and token:
                self.s.pop("access_token", None)
            raise CloudError(str(msg)[:200])
        req = urllib.request.Request(SUPA_URL.rstrip("/") + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
            return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            try:
                j = json.loads(msg)
                msg = j.get("msg") or j.get("message") or j.get("error_description") or j.get("error") or msg
            except ValueError:
                pass
            if e.code == 401 and token:
                self.s.pop("access_token", None)
            raise CloudError(str(msg)[:200])
        except (urllib.error.URLError, OSError) as e:
            raise CloudError(_A("No connection to the server", "ما فيه اتصال بالسيرفر") + " (%s)" % str(e)[:60])

    def _fresh(self):
        with self.lock:
            if not self.s.get("refresh_token") or time.time() < self.s.get("expires_at", 0) - 90:
                return
            try:
                r = self._http("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": self.s["refresh_token"]}, token=False)
            except CloudError:
                return
            self._session(r)

    def _session(self, r):
        if not r or not r.get("access_token"):
            return False
        u = r.get("user") or {}
        self.s.update(access_token=r["access_token"], refresh_token=r.get("refresh_token", self.s.get("refresh_token")),
                      expires_at=time.time() + int(r.get("expires_in", 3600)), uid=u.get("id", self.s.get("uid")),
                      email=u.get("email", self.s.get("email")))
        self._save()
        return True

    def call(self, fn, ok=None, err=None):
        def run():
            try:
                res = fn()
                self.q.put((ok, res))
            except CloudError as e:
                self.q.put((err, str(e)))
            except Exception as e:                       # noqa: BLE001 - never kill the worker silently
                log_crash("cloud")
                self.q.put((err, str(e)[:160]))
        threading.Thread(target=run, daemon=True).start()

    def _pump(self):
        try:
            while True:
                cb, arg = self.q.get_nowait()
                if cb:
                    try:
                        cb(arg)
                    except Exception:
                        log_crash("cloud callback")
        except queue.Empty:
            pass
        try:
            self.app.root.after(120, self._pump)
        except tk.TclError:
            pass

    # ---- accounts ----
    def _profile(self, want_username=None):
        rows = self._http("GET", "/rest/v1/profiles?id=eq.%s&select=username,display_name" % self.uid) or []
        if rows:
            self.s["username"] = rows[0]["username"]
        else:
            base = re.sub(r"[^A-Za-z0-9_.]", "", want_username or (self.email or "user").split("@")[0])[:16] or "user"
            base = base if len(base) >= 3 else base + "000"
            for i in range(6):
                name = base if i == 0 else "%s%d" % (base[:16], random.randint(10, 9999))
                try:
                    self._http("POST", "/rest/v1/profiles", {"id": self.uid, "username": name,
                                                              "display_name": self.app.cfg.get("user_name") or name})
                    self.s["username"] = name
                    break
                except CloudError as e:
                    if "duplicate" not in str(e).lower() and "unique" not in str(e).lower():
                        raise
        self._save()
        return self.s.get("username")

    def sign_up(self, email, password, username):
        r = self._http("POST", "/auth/v1/signup", {"email": email, "password": password, "data": {"username": username}}, token=False)
        if not self._session(r):
            raise CloudError(_A("Account created - confirm it from your email, then sign in.",
                                "انسوى الحساب - أكده من إيميلك وبعدين سجّل دخول."))
        self._profile(username)
        return self.pull()

    def sign_in(self, email, password):
        r = self._http("POST", "/auth/v1/token?grant_type=password", {"email": email, "password": password}, token=False)
        if not self._session(r):
            raise CloudError(_A("Wrong email or password", "الإيميل أو كلمة السر غلط"))
        self._profile()
        return self.pull()

    def sign_out(self):
        tok = self.s.get("access_token")
        self.s = {}
        self._save()
        if tok and self.enabled():
            def bye():
                try:
                    req = urllib.request.Request(SUPA_URL.rstrip("/") + "/auth/v1/logout", data=b"{}", method="POST",
                                                 headers={"apikey": SUPA_KEY, "Authorization": "Bearer " + tok, "Content-Type": "application/json"})
                    urllib.request.urlopen(req, timeout=8).close()
                except Exception:
                    pass
            threading.Thread(target=bye, daemon=True).start()

    # ---- sync: settings, academy progress and the "Legend Cloud" folder ----
    def _local_files(self):
        out = {}
        if not os.path.isdir(CLOUD_DIR):
            return out
        for root, dirs, files in os.walk(CLOUD_DIR):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for fn in files:
                p = os.path.join(root, fn)
                rel = os.path.relpath(p, CLOUD_DIR).replace("\\", "/")
                try:
                    if os.path.getsize(p) > 300_000 or len(out) >= 300:
                        continue
                    with open(p, encoding="utf-8") as f:
                        out[rel] = (f.read(), os.path.getmtime(p))
                except (OSError, UnicodeDecodeError):
                    continue
        return out

    def pull(self):
        """Bring this account's work onto this device (runs on a worker thread). Returns what changed."""
        got = {"files": 0, "data": None}
        rows = self._http("GET", "/rest/v1/user_data?user_id=eq.%s&select=data" % self.uid) or []
        if rows:
            got["data"] = rows[0].get("data") or {}
        os.makedirs(CLOUD_DIR, exist_ok=True)
        local = self._local_files()
        for r in self._http("GET", "/rest/v1/user_files?user_id=eq.%s&select=path,content,updated_at" % self.uid) or []:
            rel = r["path"].replace("\\", "/")
            if rel.startswith("/") or ".." in rel.split("/"):
                continue
            ts = _iso_ts(r.get("updated_at"))
            if rel in local and (local[rel][0] == r["content"] or local[rel][1] >= ts):
                continue
            dst = os.path.join(CLOUD_DIR, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "w", encoding="utf-8", newline="\n") as f:
                f.write(r["content"])
            if ts:
                try:
                    os.utime(dst, (ts, ts))
                except OSError:
                    pass
            got["files"] += 1
            got.setdefault("paths", []).append(dst)
        return got

    def push(self, data, files=None, extra=None):
        """Upload settings/progress, the Legend Cloud folder and your open/recent work (worker thread)."""
        self._http("POST", "/rest/v1/user_data", {"user_id": self.uid, "data": data, "updated_at": _iso_now()},
                   prefer="resolution=merge-duplicates")
        local = self._local_files()
        for rel, (content, mt) in (extra or {}).items():
            local[rel] = (content, mt)
        sent = self.s.setdefault("sent", {})
        batch = []
        for rel, (content, mt) in local.items():
            if files is not None and rel not in files:
                continue
            h = hashlib.sha1(content.encode("utf-8")).hexdigest()
            if sent.get(rel) == h:
                continue
            batch.append({"user_id": self.uid, "path": rel, "content": content, "updated_at": _iso_now(mt)})
            sent[rel] = h
        for i in range(0, len(batch), 40):
            self._http("POST", "/rest/v1/user_files", batch[i:i + 40], prefer="resolution=merge-duplicates")
        self._save()
        return len(batch)

    # ---- friends ----
    def friends(self):
        rows = self._http("GET", "/rest/v1/friends?select=id,requester,addressee,status") or []
        ids = {r["requester"] for r in rows} | {r["addressee"] for r in rows}
        ids.discard(self.uid)
        names = {}
        if ids:
            for p in self._http("GET", "/rest/v1/profiles?id=in.(%s)&select=id,username,display_name" % ",".join(ids)) or []:
                names[p["id"]] = p
        out = []
        for r in rows:
            other = r["addressee"] if r["requester"] == self.uid else r["requester"]
            p = names.get(other, {})
            out.append(dict(id=r["id"], uid=other, username=p.get("username", "?"), name=p.get("display_name") or p.get("username", "?"),
                            status=r["status"], incoming=r["addressee"] == self.uid))
        return out

    def add_friend(self, username):
        username = username.strip().lstrip("@")
        if not re.match(r"^[A-Za-z0-9_.]{3,20}$", username):
            raise CloudError(_A("No user called @%s", "ما فيه مستخدم اسمه @%s") % username)
        pat = re.sub(r"([_%\\])", r"\\\1", username)           # exact, case-insensitive: _ is not a wildcard here
        rows = self._http("GET", "/rest/v1/profiles?username=ilike.%s&select=id,username" % urllib.parse.quote(pat)) or []
        if not rows:
            raise CloudError(_A("No user called @%s", "ما فيه مستخدم اسمه @%s") % username)
        other = rows[0]["id"]
        if other == self.uid:
            raise CloudError(_A("That's you", "هذا أنت"))
        back = self._http("GET", "/rest/v1/friends?requester=eq.%s&addressee=eq.%s&select=id" % (other, self.uid)) or []
        if back:
            self._http("PATCH", "/rest/v1/friends?id=eq.%s" % back[0]["id"], {"status": "accepted"})
            return "accepted"
        try:
            self._http("POST", "/rest/v1/friends", {"requester": self.uid, "addressee": other})
        except CloudError as e:
            if "duplicate" in str(e).lower():
                return "pending"
            raise
        return "sent"

    def accept_friend(self, fid):
        self._http("PATCH", "/rest/v1/friends?id=eq.%s" % fid, {"status": "accepted"})

    def remove_friend(self, fid):
        self._http("DELETE", "/rest/v1/friends?id=eq.%s" % fid)

    # ---- rooms ----
    def rooms(self):
        try:
            own = self._http("GET", "/rest/v1/rooms?owner=eq.%s&select=id,name,owner,created_at,kind,join_code,locked" % self.uid) or []
            mem = self._http("GET", "/rest/v1/room_members?user_id=eq.%s&select=room_id,accepted,invited_by,rooms(id,name,owner,kind)" % self.uid) or []
        except CloudError as e:                         # server not upgraded yet (no codes / classes): plain rooms
            if "column" not in str(e).lower() and "kind" not in str(e).lower():
                raise
            own = self._http("GET", "/rest/v1/rooms?owner=eq.%s&select=id,name,owner,created_at" % self.uid) or []
            mem = self._http("GET", "/rest/v1/room_members?user_id=eq.%s&select=room_id,accepted,invited_by,rooms(id,name,owner)" % self.uid) or []
        out, seen = [], set()
        for r in own:
            out.append(dict(id=r["id"], name=r["name"], owner=True, accepted=True, kind=r.get("kind") or "room", join_code=r.get("join_code"),
                            locked=r.get("locked")))
            seen.add(r["id"])
        inviters = {m.get("invited_by") for m in mem if not m.get("accepted")} - {None}
        names = {}
        if inviters:
            for p in self._http("GET", "/rest/v1/profiles?id=in.(%s)&select=id,username" % ",".join(inviters)) or []:
                names[p["id"]] = p["username"]
        for m in mem:
            r = m.get("rooms") or {}
            if r.get("id") and r["id"] not in seen:
                out.append(dict(id=r["id"], name=r.get("name", "?"), owner=False, accepted=m.get("accepted"), kind=r.get("kind") or "room",
                                inviter=names.get(m.get("invited_by"), "")))
        return out

    def create_room(self, name, lang, kind="room"):
        r = None
        for _ in range(5):
            try:
                r = self._http("POST", "/rest/v1/rooms", {"owner": self.uid, "name": name[:60], "kind": kind, "join_code": make_join_code()},
                               prefer="return=representation")
                break
            except CloudError as e:
                low = str(e).lower()
                if ("column" in low or "kind" in low or "join_code" in low) and kind == "room":
                    r = self._http("POST", "/rest/v1/rooms", {"owner": self.uid, "name": name[:60]}, prefer="return=representation")
                    break
                if "column" in low or "join_code" in low:
                    raise CloudError(_A("Classes aren't switched on on the server yet", "الفصول ما تفعّلت على السيرفر للحين"))
                if "duplicate" not in low:
                    raise
        rid = r[0]["id"]
        path = ("task" if kind == "class" else "main") + (".cpp" if lang == "cpp" else ".py")
        start = ('#include <iostream>\nusing namespace std;\n\nint main() {\n    cout << "Hello from %s" << endl;\n    return 0;\n}\n' % name
                 if lang == "cpp" else 'print("Hello from %s")\n' % name.replace('"', "'"))
        self._http("POST", "/rest/v1/room_files", {"room_id": rid, "path": path, "content": start, "rev": 0, "updated_by": self.uid})
        return rid

    def invite(self, rid, friend_uid):
        try:
            self._http("POST", "/rest/v1/room_members", {"room_id": rid, "user_id": friend_uid, "invited_by": self.uid})
        except CloudError as e:
            if "duplicate" not in str(e).lower():
                raise

    def accept_room(self, rid):
        self._http("PATCH", "/rest/v1/room_members?room_id=eq.%s&user_id=eq.%s" % (rid, self.uid), {"accepted": True})

    def leave_room(self, rid, owner):
        if owner:
            self._http("DELETE", "/rest/v1/rooms?id=eq.%s" % rid)
        else:
            self._http("DELETE", "/rest/v1/room_members?room_id=eq.%s&user_id=eq.%s" % (rid, self.uid))

    def room_members(self, rid):
        rows = self._http("GET", "/rest/v1/room_members?room_id=eq.%s&select=user_id,accepted" % rid) or []
        ids = [r["user_id"] for r in rows]
        names = {}
        if ids:
            for p in self._http("GET", "/rest/v1/profiles?id=in.(%s)&select=id,username" % ",".join(ids)) or []:
                names[p["id"]] = p["username"]
        return [(names.get(r["user_id"], "?"), r["accepted"]) for r in rows]

    def room_file(self, rid):
        rows = self._http("GET", "/rest/v1/room_files?room_id=eq.%s&select=path,content,rev&order=path" % rid) or []
        if not rows:
            raise CloudError(_A("This room has no file", "الغرفة ما فيها ملف"))
        return rows[0]


def _iso_now(ts=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts if ts is not None else time.time()))


def _iso_ts(s):
    try:
        import calendar
        return calendar.timegm(time.strptime((s or "")[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return 0


_CONN_POOL = []
_CONN_LOCK = threading.Lock()


def _pooled_request(method, url, data, headers, timeout=20):
    """HTTP keep-alive: reuse one open connection instead of a fresh TLS handshake per request (3-4x faster from far away).
    Returns None when a proxy is configured, so the caller falls back to urllib."""
    u = urllib.parse.urlsplit(url)
    try:
        if urllib.request.getproxies().get(u.scheme) and not urllib.request.proxy_bypass(u.hostname or ""):
            return None
    except Exception:
        return None
    key = (u.scheme, u.netloc)
    conn = None
    with _CONN_LOCK:
        for i, (k, c) in enumerate(_CONN_POOL):
            if k == key:
                conn = _CONN_POOL.pop(i)[1]
                break
    reused = conn is not None
    target = u.path + ("?" + u.query if u.query else "")
    hd = dict(headers, Connection="keep-alive")
    for attempt in (0, 1):
        if conn is None:
            cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
            conn = cls(u.netloc, timeout=timeout)
        try:
            conn.request(method, target, body=data, headers=hd)
            r = conn.getresponse()
            raw = r.read()
        except (OSError, http.client.HTTPException):
            conn.close()
            conn = None
            if attempt == 0 and reused:                  # the server dropped an idle connection - try a fresh one
                continue
            raise
        if r.will_close:
            conn.close()
        else:
            with _CONN_LOCK:
                if len(_CONN_POOL) < 8:
                    _CONN_POOL.append((key, conn))
                else:
                    conn.close()
        return r.status, raw


class RoomSession:
    """Keeps one editor tab in step with a shared room file: pushes your edits, merges everyone else's."""

    def __init__(self, app, ed, rid, name, path, rev, content):
        self.app, self.ed, self.rid, self.name, self.path = app, ed, rid, name, path
        self.rev, self.base = rev, content
        self.busy = False
        self.applying = False
        self._job = None
        self.alive = True
        self.who = ""
        self.names, self.peers = {}, []
        ed.room = self
        ed.text.bind("<<Scroll>>", lambda e: self.paint_peers(), add="+")
        ed.after(300, self.poll)
        ed.after(500, self.presence)

    def local_changed(self):
        if self.applying or not self.alive:
            return
        if self._job:
            self.ed.after_cancel(self._job)
        self._job = self.ed.after(150, self.push)

    def push(self):
        self._job = None
        if not self._ok():
            return
        if self.busy:
            self._job = self.ed.after(120, self.push)
            return
        mine = self.ed.get_text()
        if mine == self.base:
            return
        self.busy = True
        cloud, rid, path, rev = self.app.cloud, self.rid, self.path, self.rev

        def work():
            rows = cloud._http("PATCH", "/rest/v1/room_files?room_id=eq.%s&path=eq.%s&rev=eq.%d" % (rid, urllib.parse.quote(path), rev),
                               {"content": mine, "rev": rev + 1, "updated_by": cloud.uid, "updated_at": _iso_now()},
                               prefer="return=representation") or []
            if rows:
                return ("ok", mine, rev + 1)
            cur = cloud.room_file(rid)
            return ("conflict", cur["content"], cur["rev"], mine)

        def ok(res):
            self.busy = False
            if res[0] == "ok":
                self.base, self.rev = res[1], res[2]
                if self.ed.get_text() != self.base:
                    self.local_changed()
            else:
                self._merge_in(res[1], res[2])

        def err(msg):
            self.busy = False
            self.app.set_status(_A("Room sync: ", "مزامنة الغرفة: ") + msg)
            self._job = self.ed.after(2500, self.push)
        cloud.call(work, ok, err)

    def paint_peers(self):
        """Friends' cursors: a thin caret in their colour. Their name shows for a moment when they move, then hides so it never covers code."""
        t = self.ed.text
        marks = getattr(self, "_peer_w", None)
        if marks is None:
            marks = self._peer_w = {}
        seen = getattr(self, "_peer_seen", None)
        if seen is None:
            seen = self._peer_seen = {}
        now = time.time()
        live = set()
        for i, p in enumerate(getattr(self, "peers", [])[:len(PEER_COLORS)]):
            uid = p["user_id"]
            live.add(uid)
            col = PEER_COLORS[i]
            pos = max(0, int(p.get("pos") or 0))
            if seen.get(uid, (None,))[0] != pos:
                seen[uid] = (pos, now)
            if uid not in marks:
                bar = tk.Frame(t, bg=col, width=2, height=16, cursor="xterm")
                lb = tk.Label(t, text="@" + self.names.get(uid, "?"), bg=col, fg="#000000", font=("TkDefaultFont", fs(7), "bold"), padx=2, pady=0)
                for wdg in (bar, lb):
                    wdg.bind("<Button-1>", lambda e, w=wdg: (t.focus_set(), t.mark_set("insert", "@%d,%d" % (w.winfo_x() + e.x, w.winfo_y() + e.y))))
                marks[uid] = (bar, lb)
            bar, lb = marks[uid]
            lb.configure(text="@" + self.names.get(uid, "?"))
            try:
                bb = t.bbox("1.0 + %d chars" % pos)
            except tk.TclError:
                bb = None
            if not bb:
                bar.place_forget()
                lb.place_forget()
                continue
            bar.configure(height=max(10, bb[3]))
            bar.place(x=bb[0], y=bb[1])
            if now - seen[uid][1] < 2.5:                 # just moved: show who it is, above the line (or below it on the top line)
                h = lb.winfo_reqheight()
                y = bb[1] - h if bb[1] >= h else bb[1] + bb[3]
                lb.place(x=bb[0] + 3, y=y)
            else:
                lb.place_forget()
        for uid in list(marks):
            if uid not in live:
                for wdg in marks.pop(uid):
                    try:
                        wdg.destroy()
                    except tk.TclError:
                        pass
        if any(now - v[1] < 2.6 for k, v in seen.items() if k in live) and not getattr(self, "_peer_fade", None):
            def fade():
                self._peer_fade = None
                if self._ok():
                    self.paint_peers()
            self._peer_fade = self.ed.after(800, fade)
        names = ", ".join("@" + self.names.get(p["user_id"], "?") for p in getattr(self, "peers", []))
        if names != getattr(self, "_peer_names", None):
            self._peer_names = names
            if names:
                self.app.set_status(_A("In the room now: ", "في الغرفة الحين: ") + names)

    def _merge_in(self, theirs, rev):
        mine = self.ed.get_text()
        merged = merge3(self.base, mine, theirs)
        self.base, self.rev = theirs, rev
        if merged != mine:
            self.apply(merged)
        if merged != theirs:
            self.local_changed()

    def poll(self):
        """Check the room file often but cheaply: ask only for its revision, fetch the text only when it changed."""
        if not self._ok():
            return
        if self.busy:
            self.ed.after(250, self.poll)
            return
        cloud, rid, path, have = self.app.cloud, self.rid, self.path, self.rev
        q = "/rest/v1/room_files?room_id=eq.%s&path=eq.%s&select=" % (rid, urllib.parse.quote(path))

        def work():
            rows = cloud._http("GET", q + "rev") or []
            if rows and rows[0]["rev"] > have:
                rows = cloud._http("GET", q + "content,rev") or []
                return rows[0] if rows else None
            return None

        def ok(r):
            if r and r["rev"] > self.rev and not self.busy:
                self._merge_in(r["content"], r["rev"])
            if self._ok():
                self.ed.after(350, self.poll)

        def err(msg):
            if self._ok():
                self.ed.after(2500, self.poll)
        cloud.call(work, ok, err)

    def presence(self):
        """Tell the room where your cursor is and see where everyone else's is (its own loop so it never slows the text)."""
        if not self._ok():
            return
        cloud, rid = self.app.cloud, self.rid
        try:
            pos = int(self.ed.text.count("1.0", "insert", "chars")[0] or 0)
        except (tk.TclError, TypeError):
            pos = 0

        def work():
            if pos != getattr(self, "_sent_pos", None) or time.time() - getattr(self, "_sent_at", 0) > 10:
                cloud._http("POST", "/rest/v1/room_presence", {"room_id": rid, "user_id": cloud.uid, "pos": pos, "updated_at": _iso_now()},
                            prefer="resolution=merge-duplicates")
                self._sent_pos, self._sent_at = pos, time.time()
            peers = cloud._http("GET", "/rest/v1/room_presence?room_id=eq.%s&select=user_id,pos,updated_at" % rid) or []
            need = [p["user_id"] for p in peers if p["user_id"] not in self.names]
            if need:
                for p in cloud._http("GET", "/rest/v1/profiles?id=in.(%s)&select=id,username" % ",".join(set(need))) or []:
                    self.names[p["id"]] = p["username"]
            return peers

        def ok(peers):
            self.peers = [p for p in peers if p["user_id"] != cloud.uid and time.time() - _iso_ts(p.get("updated_at")) < 25]
            self.paint_peers()
            if self._ok():
                self.ed.after(700, self.presence)

        def err(msg):
            if self._ok():
                self.ed.after(3000, self.presence)
        cloud.call(work, ok, err)

    def _ok(self):
        try:
            self.alive = self.alive and self.ed.winfo_exists() and self.app.cloud.signed_in()
        except tk.TclError:
            self.alive = False
        return self.alive

    def apply(self, new):
        """Replace only the changed middle part, keeping your cursor and scroll where they were."""
        t = self.ed.text
        old = self.ed.get_text()
        if old == new:
            return
        p = 0
        n = min(len(old), len(new))
        while p < n and old[p] == new[p]:
            p += 1
        s = 0
        while s < n - p and old[len(old) - 1 - s] == new[len(new) - 1 - s]:
            s += 1
        try:
            cur = int(t.count("1.0", "insert", "chars")[0] or 0)
        except (tk.TclError, TypeError):
            cur = 0
        top = t.yview()[0]
        self.applying = True
        try:
            t.edit_separator()
            t.delete("1.0 + %d chars" % p, "1.0 + %d chars" % (len(old) - s))
            t.insert("1.0 + %d chars" % p, new[p:len(new) - s])
            t.edit_separator()
            if cur >= len(old) - s:
                cur += len(new) - len(old)
            elif cur > p:
                cur = p + (len(new) - s - p)
            t.mark_set("insert", "1.0 + %d chars" % max(0, cur))
            t.yview_moveto(top)
            self.ed.highlight()
        finally:
            self.applying = False
        self.ed.dirty = False

    def close(self):
        self.alive = False



ENHANCED_NOTES = (
    ("Simple 3D: make a '3D maze' game - your 2D level becomes a first-person world with walls, coins and an exit.",
     "3D بسيط: سوّ لعبة 'متاهة 3D' - مرحلتك الـ 2D تصير عالم تمشي فيه بعينك، فيه جدران وعملات ومخرج."),
    ("Animated sprites: the library has a walking hero, a spinning coin, a bouncing slime and fire - or add your own sprite sheet (+ Add node).",
     "أشكال متحركة: في المكتبة بطل يمشي وعملة تلف وسلايم ينط ونار - أو أضف صورة إطارات من عندك (+ Add node)."),
    ("Export app: turn your game, or any Python program, into a real .exe (Windows) or .app (Mac) that runs without Python.",
     "صدّر كتطبيق: حوّل لعبتك أو أي برنامج بايثون لملف .exe (ويندوز) أو .app (ماك) يشتغل بدون بايثون."),
    ("AI in the engine: describe what you want ('add 5 coins in an arc') and it builds it, or writes a behaviour script for the selected thing.",
     "الذكاء الاصطناعي في المحرك: اكتب وش تبي ('ضف 5 عملات على شكل قوس') ويبنيه، أو يكتب سكربت للشي المحدد."),
    ("Fixes: classrooms and room codes are switched on; synced files no longer pop open after updates (only your saved files sync now).",
     "إصلاحات: الفصول وأكواد الغرف اشتغلت؛ والملفات المتزامنة ما عادت تنفتح بعد كل تحديث (تتزامن ملفاتك المحفوظة بس)."),
    ("AI: the keyless free services got very limited, so it now says right away when they're busy instead of hanging. For fast, unlimited answers add a free key (Gemini / Groq / OpenRouter buttons in Settings > AI) or a local model.",
     "الذكاء الاصطناعي: الخدمات المجانية بدون مفتاح صارت محدودة مره، فصار يقولك على طول إذا هي مزحومة بدل ما يعلّق. للسرعة وبدون حد: حط مفتاح مجاني (أزرار Gemini / Groq / OpenRouter في الإعدادات > الذكاء الاصطناعي) أو نموذج محلي."),
    ("Rooms and classes are much faster now (edits show up in well under a second), friends' name tags fade so they never cover your code, and room options moved into a tidy 'More' menu.",
     "الغرف والفصول صارت أسرع بكثير (التعديل يوصل بأقل من ثانية)، واسم صديقك يختفي بعد شوي عشان ما يغطي الكود، وخيارات الغرفة صارت في قائمة 'المزيد'."),
)


class AppCloudMixin:
    """Start-up animation, sign-in gate, What's New, and the Account / Friends / Rooms window."""

    # ---- boot animation ----
    def _boot_anim(self, then):
        if os.environ.get("LEGEND_SHOTS") or os.environ.get("LEGEND_NOBOOT"):
            then()
            return
        if self.cfg.get("lite") or self.cfg.get("anim_level") == "off" or not self.cfg.get("animations", True):
            then()
            return
        th = self.theme
        try:
            c = tk.Canvas(self.root, bg=th["bg"], highlightthickness=0, bd=0)
            c.place(x=0, y=0, relwidth=1, relheight=1)
            tk.Misc.tkraise(c)
        except tk.TclError:
            then()
            return
        fam = self.ui_font.cget("family")
        f_big = tkfont.Font(family=fam, size=fs(30), weight="bold")
        f_small = tkfont.Font(family=fam, size=fs(11))
        words = (("Legend ", th["fg"]), ("Code", th["accent"]))
        letters = [(ch, col) for wd, col in words for ch in wd]
        total_w = sum(f_big.measure(ch) for ch, _ in letters)

        def frame(p):
            if not c.winfo_exists():
                return
            c.delete("all")
            w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 300)
            cx, cy = w / 2, h / 2 - 34
            a = ease_out_expo(min(1.0, p / 0.45))
            s = 40 * (0.72 + 0.28 * a)
            ring = min(1.0, p / 0.6)
            if ring > 0:                                   # a light ring draws itself around the mark
                r = s * 1.55
                c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-359.9 * ease_in_out(ring), style="arc",
                             outline=mix(th["bg"], th["accent"], 0.85 * (1 - max(0.0, p - 0.7) / 0.3)), width=3)
            draw_logo(c, cx, cy, s, glow=False, fade=a)
            x = (w - total_w) / 2
            n = len(letters)
            for i, (ch, col) in enumerate(letters):
                q = max(0.0, min(1.0, (p - 0.22 - i * 0.03) / 0.35))
                q = ease_out_expo(q)
                c.create_text(x, cy + s + 46 + 14 * (1 - q), text=ch, anchor="w", fill=mix(th["bg"], col, q), font=f_big)
                x += f_big.measure(ch)
            q = max(0.0, min(1.0, (p - 0.6) / 0.3))
            c.create_text(w / 2, cy + s + 86, text=visual("حسان · MATRIX"), fill=mix(th["bg"], th.get("muted", th["fg"]), q), font=f_small)

        def lift():
            def step(p):
                try:
                    c.place_configure(y=-int(c.winfo_height() * p))
                except tk.TclError:
                    pass

            def done():
                try:
                    c.destroy()
                except tk.TclError:
                    pass
                then()
            tween(("boot", "lift"), 420, step, done, ease=ease_in_out)
        tween(("boot",), 1250, frame, lambda: self.root.after(120, lift), ease=lambda p: p)

    # ---- start sequence: boot animation -> sign-in (once) -> hello -> What's New ----
    def _start_sequence(self, after_gate):
        new_user = not self.cfg.get("whatsnew_seen") and not self.cfg.get("tour_done") and not self.cfg.get("recent_files")
        if new_user:
            self.cfg["whatsnew_seen"] = APP_BUILD                  # a first start shows the tour, not the news
        self.root.after(9000, self._send_crash_reports)
        self.root.bind_all("<F6>", lambda e: (self.debug_current(), "break")[1])
        self.root.bind_all("<F9>", lambda e: (self.cur and self.cur.toggle_breakpoint(), "break")[1])
        self.root.bind_all("<Control-backslash>", lambda e: (self.toggle_split(), "break")[1])
        self.root.after(500, self._apply_keymap)
        self.root.after(12000, self._daily_nudge)
        if new_user and not os.environ.get("LEGEND_SHOTS"):
            self.root.after(3400, self.start_tour)

        def gate():
            if Cloud.enabled() and not self.cloud.signed_in() and self.cfg.get("account_choice") != "guest":
                self._login_overlay(lambda: (after_gate(), self.root.after(2600, self._whats_new), self.root.after(6000, self._check_announcement)))
            else:
                after_gate()
                self.root.after(2600, self._whats_new)
                self.root.after(6000, self._check_announcement)
                if self.cloud.signed_in():
                    self.root.after(4000, self._cloud_bg_pull)
        self._boot_anim(gate)

    def _whats_new(self, force=False):
        if not force and (int(self.cfg.get("whatsnew_seen", 0) or 0) >= APP_BUILD or os.environ.get("LEGEND_SHOTS")):
            return
        self.cfg["whatsnew_seen"] = APP_BUILD
        save_config(self.cfg)
        th = self.theme
        ar = _LANG[0] == "ar"
        anchor, just = ("e", "right") if ar else ("w", "left")
        fam = self.ui_font.cget("family")
        panel = th.get("pop", th.get("panel", th["bg"]))
        shade = tk.Frame(self.root, bg=mix(th["bg"], "#000000", .35))
        shade.place(x=0, y=0, relwidth=1, relheight=1)
        card = tk.Frame(shade, bg=panel, highlightthickness=1, highlightbackground=th.get("border", th["fg"]), padx=30, pady=24)
        card.place(relx=.5, rely=.5, anchor="center", width=600)

        def close(e=None):
            try:
                shade.destroy()
            except tk.TclError:
                pass
        tk.Label(card, text=visual(_A("What's New", "وش الجديد")), font=(fam, fs(11), "bold"), bg=panel, fg=th["accent"],
                 anchor=anchor).pack(fill="x")
        tk.Label(card, text=visual(_A("The Big Update - final part", "التحديث الكبير - الجزء الأخير")), font=(fam, fs(24), "bold"), bg=panel, fg=th["fg"],
                 anchor=anchor).pack(fill="x", pady=(2, 2))
        tk.Label(card, text="Legend Code 3.0.%d" % APP_BUILD, font=(fam, fs(10)), bg=panel, fg=th.get("muted", th["fg"]),
                 anchor=anchor).pack(fill="x", pady=(0, 14))
        for en, a in ENHANCED_NOTES:
            row = tk.Frame(card, bg=panel)
            row.pack(fill="x", pady=4)
            tk.Label(row, text="●", font=(fam, fs(9)), bg=panel, fg=th["accent"]).pack(side="right" if ar else "left", anchor="n", padx=(8, 8) if ar else (0, 8), pady=3)
            tk.Label(row, text=visual(_A(en, a)), font=(fam, fs(11)), bg=panel, fg=th["fg"], wraplength=500, justify=just,
                     anchor=anchor).pack(side="right" if ar else "left", fill="x", expand=True)
        foot = tk.Frame(card, bg=panel)
        foot.pack(fill="x", pady=(18, 0))
        tk.Label(foot, text=visual(_A("Tested by Rayan X", "تم تجربته من ريان X")), font=(fam, fs(10), "bold"), bg=panel,
                 fg=th.get("muted", th["fg"])).pack(side="right" if ar else "left")
        Btn(foot, _A("Let's go", "يلا"), close, kind="primary", role="pop", height=34, padx=22).pack(side="left" if ar else "right")
        shade.bind("<Button-1>", lambda e: close() if e.widget is shade else None)
        self.root.bind("<Escape>", lambda e: close(), add="+")

    # ---- sign-in ----
    def _entry(self, parent, bg, show=None):
        th = self.theme
        e = tk.Entry(parent, font=(self.ui_font.cget("family"), fs(12)), bg=mix(bg, th["fg"], .06), fg=th["fg"], relief="flat",
                     insertbackground=th["accent"], highlightthickness=1, highlightbackground=th.get("border", th["fg"]),
                     highlightcolor=th["accent"], show=show or "")
        return e

    def _login_form(self, parent, bg, on_done, guest=None):
        """Sign in / create account form. on_done() runs after a successful sign-in."""
        th = self.theme
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        anchor = "e" if ar else "w"
        st = {"mode": "in"}
        box = tk.Frame(parent, bg=bg)
        box.pack(fill="x")
        title = tk.Label(box, font=(fam, fs(18), "bold"), bg=bg, fg=th["fg"], anchor=anchor)
        title.pack(fill="x")
        sub = tk.Label(box, font=(fam, fs(10)), bg=bg, fg=th.get("muted", th["fg"]), anchor=anchor, wraplength=380, justify="right" if ar else "left")
        sub.pack(fill="x", pady=(2, 12))
        fields = {}

        def field(key, label, show=None):
            l = tk.Label(box, text=visual(label), font=(fam, fs(10)), bg=bg, fg=th.get("muted", th["fg"]), anchor=anchor)
            e = self._entry(box, bg, show)
            fields[key] = (l, e)
        field("user", _A("Username (letters, numbers, _ .)", "اسم المستخدم (حروف إنجليزي وأرقام و _ .)"))
        field("email", _A("Email", "الإيميل"))
        field("pw", _A("Password (6+ characters)", "كلمة السر (6 خانات أو أكثر)"), "•")
        msg = tk.Label(box, font=(fam, fs(10)), bg=bg, fg=th.get("red", "#ff6b7f"), anchor=anchor, wraplength=380)
        row = tk.Frame(box, bg=bg)
        go_b = Btn(row, "", lambda: go(), kind="primary", role="bg", height=36, padx=20)
        sw_b = Btn(row, "", lambda: switch(), kind="ghost", role="bg", height=36, padx=10)

        def layout():
            for k in ("user", "email", "pw"):
                for w_ in fields[k]:
                    w_.pack_forget()
            msg.pack_forget()
            row.pack_forget()
            keys = ("user", "email", "pw") if st["mode"] == "up" else ("email", "pw")
            for k in keys:
                fields[k][0].pack(fill="x", pady=(6, 2))
                fields[k][1].pack(fill="x", ipady=6)
            msg.pack(fill="x", pady=(8, 0))
            row.pack(fill="x", pady=(10, 0))
            title.configure(text=visual(_A("Sign in", "تسجيل الدخول") if st["mode"] == "in" else _A("Create your account", "سوّ حسابك")))
            sub.configure(text=visual(_A("Your work, settings and academy progress move with your account.",
                                         "أعمالك وإعداداتك وتقدمك في الأكاديمية تنتقل مع حسابك.")))
            go_b.set_text(_A("Sign in", "دخول") if st["mode"] == "in" else _A("Create account", "سوّ الحساب"))
            sw_b.set_text(_A("New here? Create an account", "جديد؟ سوّ حساب") if st["mode"] == "in" else _A("I have an account", "عندي حساب"))
            go_b.pack(side="right" if not ar else "left")
            sw_b.pack(side="left" if not ar else "right")

        def switch():
            st["mode"] = "up" if st["mode"] == "in" else "in"
            msg.configure(text="")
            layout()

        def go(e=None):
            email = fields["email"][1].get().strip()
            pw = fields["pw"][1].get()
            user = fields["user"][1].get().strip().lstrip("@")
            if "@" not in email or "." not in email:
                msg.configure(text=visual(_A("Type a valid email", "اكتب إيميل صحيح")))
                return
            if len(pw) < 6:
                msg.configure(text=visual(_A("The password needs 6 characters or more", "كلمة السر لازم 6 خانات أو أكثر")))
                return
            if st["mode"] == "up" and not re.match(r"^[A-Za-z0-9_.]{3,20}$", user):
                msg.configure(text=visual(_A("Username: 3-20 English letters, numbers, _ or .", "اسم المستخدم: 3 إلى 20 حرف إنجليزي أو رقم أو _ أو .")))
                return
            msg.configure(text=visual(_A("One moment…", "لحظة…")), fg=th.get("muted", th["fg"]))
            fn = (lambda: self.cloud.sign_up(email, pw, user)) if st["mode"] == "up" else (lambda: self.cloud.sign_in(email, pw))

            def ok(got):
                self._apply_pulled(got)
                on_done()

            def err(m):
                msg.configure(text=visual(m), fg=th.get("red", "#ff6b7f"))
            self.cloud.call(fn, ok, err)
        for k in fields:
            fields[k][1].bind("<Return>", go)
        if guest:
            gb = Btn(box, _A("Continue as guest", "ادخل كضيف"), guest, kind="outline", role="bg", height=34, padx=16)
            box.after_idle(lambda: gb.pack(pady=(18, 0)))
        layout()
        box.after(80, lambda: fields["email"][1].focus_set())
        return box

    def _login_overlay(self, then):
        th = self.theme
        bg = th["bg"]
        ov = tk.Frame(self.root, bg=bg)
        ov.place(x=0, y=0, relwidth=1, relheight=1)
        tk.Misc.tkraise(ov)
        card = tk.Frame(ov, bg=bg)
        card.place(relx=.5, rely=.46, anchor="center", width=420)
        lg = tk.Canvas(card, width=80, height=80, bg=bg, highlightthickness=0)
        lg.pack(pady=(0, 10))
        draw_logo(lg, 40, 40, 32)

        def done():
            try:
                ov.destroy()
            except tk.TclError:
                pass
            then()

        def guest():
            self.cfg["account_choice"] = "guest"
            save_config(self.cfg)
            done()

        def signed():
            self.cfg["account_choice"] = "cloud"
            save_config(self.cfg)
            self.toast(_A("Signed in as @%s", "سجلت دخول باسم @%s") % self.cloud.username, "success", 3500)
            self._cloud_start()
            done()
        self._login_form(card, bg, signed, guest=guest)

    # ---- sync glue ----
    def _work_files(self):
        """Your work for the account: every open tab (saved or not) and recent files, as Work/<name> -> (text, mtime)."""
        out, used = {}, {}
        cloud_root = os.path.abspath(CLOUD_DIR) + os.sep

        def add(name, path, text, mt):
            if path and os.path.abspath(path).startswith(cloud_root):
                rel = os.path.relpath(path, CLOUD_DIR).replace("\\", "/")
                out[rel] = (text, mt)
                return
            key = name.lower()
            if key in used and used[key] != (path or name):
                stem, ext = os.path.splitext(name)
                name = "%s-%s%s" % (stem, hashlib.sha1((path or "").encode("utf-8")).hexdigest()[:4], ext)
            used[name.lower()] = path or name
            out["Work/" + name] = (text, mt)
        for e in self.editors:
            if getattr(e, "room", None) is not None or not e.path:
                continue                    # only real, saved files: unsaved scratch tabs stay on this device
            try:
                txt = e.get_text()
            except tk.TclError:
                continue
            if not txt.strip() or len(txt) > 300_000:
                continue
            add(os.path.basename(e.path) if e.path else e.title(), e.path, txt, time.time() if e.dirty or not e.path else os.path.getmtime(e.path) if os.path.exists(e.path) else time.time())
        for p in []:                        # recent files are no longer uploaded (they brought back old scratch scripts)
            if not p or not os.path.isfile(p) or any(e.path == p for e in self.editors):
                continue
            try:
                if os.path.getsize(p) > 300_000:
                    continue
                with open(p, encoding="utf-8") as f:
                    add(os.path.basename(p), p, f.read(), os.path.getmtime(p))
            except (OSError, UnicodeDecodeError):
                continue
        return out

    def _sync_data(self):
        return {"cfg": {k: self.cfg.get(k) for k in CLOUD_CFG_KEYS if k in self.cfg}, "academy": academy_load(), "v": 1}

    def _apply_pulled(self, got):
        d = (got or {}).get("data") or {}
        changed_look = False
        for k, v in (d.get("cfg") or {}).items():
            if k in CLOUD_CFG_KEYS and v is not None and self.cfg.get(k) != v:
                self.cfg[k] = v
                changed_look = True
        rem = d.get("academy") or {}
        if rem:
            loc = academy_load()
            for lang in ACADEMY_LANGS:
                r, l = rem.get(lang) or {}, loc.get(lang) or {}
                if (r.get("level", 0), r.get("done", 0), bool(r.get("graduated"))) > (l.get("level", 0), l.get("done", 0), bool(l.get("graduated"))):
                    loc[lang] = r
            certs = {(c.get("lang"), c.get("id")): c for c in (loc.get("certs") or []) + (rem.get("certs") or []) if isinstance(c, dict)}
            if certs:
                loc["certs"] = list(certs.values())
            academy_save(loc)
        if changed_look:
            save_config(self.cfg)
            try:
                self.set_theme(self.cfg.get("theme", "Legend Dark"))
            except Exception:
                pass
        n = (got or {}).get("files", 0)
        if n:
            self.toast(_A("%d files came from your account (folder: Legend Cloud)", "وصلت %d ملفات من حسابك (في مجلد Legend Cloud)") % n,
                       "success", 6000, action=(_A("Open folder", "افتح المجلد"), lambda: self.open_recent_folder(CLOUD_DIR)))
        self.cloud_push_soon(2000)

    def _cloud_start(self):
        self._check_admin()
        if getattr(self, "_cloud_loop", False):
            return
        self._cloud_loop = True
        self.root.after(5 * 60 * 1000, self._cloud_tick)
        self.root.after(5000, self._cloud_invites)

    def _cloud_bg_pull(self):
        if self.cloud.signed_in():
            self.cloud.call(self.cloud.pull, self._apply_pulled, lambda m: self.set_status(_A("Cloud: ", "السحابة: ") + m))
            self._cloud_start()

    def _cloud_tick(self):
        if self.cloud.signed_in():
            self.cloud_push_soon(10)
        self.root.after(5 * 60 * 1000, self._cloud_tick)

    def cloud_push_soon(self, ms=2500):
        if not self.cloud.signed_in():
            return
        if getattr(self, "_cpush", None):
            self.root.after_cancel(self._cpush)

        def go():
            self._cpush = None
            data = self._sync_data()
            work = self._work_files()
            self.cloud.call(lambda: self.cloud.push(data, extra=work), None, lambda m: self.set_status(_A("Cloud: ", "السحابة: ") + m))
        self._cpush = self.root.after(ms, go)

    def _cloud_invites(self):
        """Every half a minute: new friend requests or room invites show up as a toast."""
        if not self.cloud.signed_in():
            return

        def work():
            fr = [f for f in self.cloud.friends() if f["status"] == "pending" and f["incoming"]]
            rm = [r for r in self.cloud.rooms() if not r["accepted"]]
            return fr, rm

        def ok(res):
            fr, rm = res
            seen = self.__dict__.setdefault("_seen_inv", set())
            for f in fr:
                if ("f", f["id"]) not in seen:
                    seen.add(("f", f["id"]))
                    self.toast(_A("@%s wants to be your friend", "@%s يبي يضيفك صديق") % f["username"], "info", 6000,
                               action=(_A("Open", "افتح"), lambda: self.open_account("friends")))
            for r in rm:
                if ("r", r["id"]) not in seen:
                    seen.add(("r", r["id"]))
                    self.toast(_A("@%s invited you to the room \"%s\"", "@%s دعاك لغرفة \"%s\"") % (r.get("inviter") or "?", r["name"]),
                               "info", 7000, action=(_A("Open", "افتح"), lambda: self.open_account("rooms")))
            self.root.after(30000, self._cloud_invites)
        self.cloud.call(work, ok, lambda m: self.root.after(60000, self._cloud_invites))

    # ---- restart ----
    def restart_app(self):
        self._restart_after = True
        self.on_quit()
        self._restart_after = False                       # still here: the user cancelled closing

    def _spawn_again(self):
        try:
            me = os.path.abspath(globals().get("__file__") or sys.argv[0])
            kw = {"creationflags": 0x00000008 | 0x00000200} if IS_WIN else {"start_new_session": True}
            subprocess.Popen([sys.executable, me] + sys.argv[1:], cwd=os.getcwd(), close_fds=True, **kw)
        except Exception:
            log_crash("restart")

    # ---- crash reports (only the error text: no code, no files; your user folder is removed from paths) ----
    def _send_crash_reports(self):
        if not Cloud.enabled() or not self.cfg.get("crash_reports", True):
            return
        try:
            size = os.path.getsize(CRASH_LOG)
        except OSError:
            return
        sent = int(self.cfg.get("crash_sent", 0) or 0)
        if size < sent:
            sent = 0
        if size == sent:
            return
        try:
            with open(CRASH_LOG, "rb") as f:
                f.seek(max(sent, size - 24000))
                chunk = f.read().decode("utf-8", "replace")
        except OSError:
            return
        self.cfg["crash_sent"] = size
        save_config(self.cfg)
        home = os.path.expanduser("~")
        chunk = chunk.replace(home, "~").replace(home.replace("\\", "/"), "~")
        parts = [p.strip() for p in re.split(r"\n(?=--- |\[\d{4}-\d\d-\d\d )", chunk) if p.strip()]
        parts = [p for p in parts if "Error" in p or "Exception" in p or "Traceback" in p or "too long" in p][-3:]
        if not parts:
            return
        import platform
        osname = "%s %s" % (platform.system(), platform.release())
        uid = self.cloud.uid if self.cloud.signed_in() else None

        def work():
            for p in parts:
                body = {"build": APP_BUILD, "os": osname[:60], "trace": p[-7900:]}
                if uid:
                    body["user_id"] = uid
                    self.cloud._http("POST", "/rest/v1/crash_reports", body)
                else:
                    req = urllib.request.Request(SUPA_URL + "/rest/v1/crash_reports", data=json.dumps(body).encode("utf-8"), method="POST",
                                                 headers={"apikey": SUPA_KEY, "Authorization": "Bearer " + SUPA_KEY,
                                                          "Content-Type": "application/json", "User-Agent": UA})
                    urllib.request.urlopen(req, timeout=15).close()
            return len(parts)
        self.cloud.call(work, None, lambda m: None)

    # ---- file history ----
    def open_history(self):
        ed = self.cur
        if not ed or not ed.path:
            self.toast(_A("Save the file first - history starts from its first save.", "احفظ الملف أول - السجل يبدأ من أول حفظ."), "info")
            return
        vers = history_list(ed.path)
        if not vers:
            self.toast(_A("No saved versions yet. Every save adds one.", "ما فيه نسخ للحين. كل حفظ يضيف نسخة."), "info")
            return
        th = self.theme
        fam = self.ui_font.cget("family")
        w = tk.Toplevel(self.root)
        bring_front(w, self.root)
        w.title(_A("File history", "سجل النسخ") + " - " + ed.title())
        w.configure(bg=th["bg"])
        w.geometry("980x620")
        left = tk.Frame(w, bg=th.get("panel", th["bg"]), width=260)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        lb = tk.Listbox(left, bg=th.get("panel", th["bg"]), fg=th["fg"], selectbackground=mix(th.get("panel", th["bg"]), th["accent"], .35),
                        relief="flat", highlightthickness=0, font=(fam, fs(11)), activestyle="none")
        lb.pack(fill="both", expand=True, padx=8, pady=8)
        right = tk.Frame(w, bg=th["bg"])
        right.pack(side="left", fill="both", expand=True)
        bar = tk.Frame(right, bg=th["bg"])
        bar.pack(fill="x", padx=10, pady=8)
        info = tk.Label(bar, font=(fam, fs(10)), bg=th["bg"], fg=th.get("muted", th["fg"]))
        info.pack(side="left")
        txt = tk.Text(right, font=self.font, bg=th.get("panel", th["bg"]), fg=th["fg"], relief="flat", wrap="none", padx=12, pady=10)
        txt.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        txt.tag_configure("add", background=mix(th.get("panel", th["bg"]), th["green"], .22))
        txt.tag_configure("del", background=mix(th.get("panel", th["bg"]), th["red"], .22), overstrike=True)
        for p in vers:
            b = os.path.basename(p)
            stamp = "%s-%s-%s  %s:%s:%s" % (b[0:4], b[4:6], b[6:8], b[9:11], b[11:13], b[13:15])
            lb.insert("end", "  " + stamp)
        st = {"i": 0}

        def show(i):
            import difflib
            st["i"] = i
            try:
                with open(vers[i], encoding="utf-8") as f:
                    old = f.read()
            except OSError:
                return
            cur = ed.get_text()
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            adds = dels = 0
            for line in difflib.ndiff(cur.splitlines(), old.splitlines()):
                tag = {"+ ": "add", "- ": "del"}.get(line[:2])
                if line[:2] == "? ":
                    continue
                adds += tag == "add"
                dels += tag == "del"
                txt.insert("end", line[2:] + "\n", tag or ())
            txt.configure(state="disabled")
            info.configure(text=visual(_A("Green = only in that version, red = only in your file now  (+%d / -%d)",
                                          "الأخضر = موجود في تلك النسخة بس، الأحمر = في ملفك الحين بس  (+%d / -%d)") % (adds, dels)))

        def restore():
            try:
                with open(vers[st["i"]], encoding="utf-8") as f:
                    old = f.read()
            except OSError:
                return
            t = ed.text
            t.edit_separator()
            t.delete("1.0", "end")
            t.insert("1.0", old)
            t.edit_separator()
            ed.dirty = True
            ed.highlight()
            self.tabbar.refresh()
            w.destroy()
            self.toast(_A("Restored - press Ctrl+Z to undo, or save to keep it", "رجعت النسخة - Ctrl+Z يتراجع، أو احفظ عشان تثبت"), "success", 4000)
        Btn(bar, _A("Restore this version", "رجّع هذي النسخة"), restore, kind="primary", role="bg", height=30, padx=14).pack(side="right")
        lb.bind("<<ListboxSelect>>", lambda e: lb.curselection() and show(lb.curselection()[0]))
        lb.selection_set(0)
        show(0)

    # ---- live preview ----
    def live_preview(self):
        ed = self.cur
        if not ed:
            return
        name = (ed.path or ed.title() or "").lower()
        if not name.endswith((".html", ".htm", ".md", ".markdown")):
            self.toast(_A("Live preview works for .html and .md files", "المعاينة المباشرة لملفات ‎.html و ‎.md"), "info", 3500)
            return
        if getattr(self, "_preview", None) is None:
            self._preview = LivePreview(self)
        self._preview.show(ed)
        self.toast(_A("Preview opened in your browser - it updates as you type", "انفتحت المعاينة في المتصفح - تتحدث وأنت تكتب"), "success", 3500)

    # ---- first-run tour ----
    def start_tour(self):
        th = self.theme
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        steps = [
            (lambda: self.menu_chips.get("File"), "Your menus", "القوائم",
             "File has New, Open, Save, your Account & friends, code rooms and file history.",
             "قائمة File فيها: جديد، فتح، حفظ، الحساب والأصدقاء، غرف الكود، وسجل النسخ."),
            (lambda: self.run_btn, "Run your code", "شغّل كودك", "Runs the open file (F5). Output and errors show in the terminal below.",
             "يشغّل الملف المفتوح (F5). النتيجة والأخطاء تطلع في الترمنال تحت."),
            (lambda: self.act, "Side bar", "الشريط الجانبي", "Files, search, run settings and the assistant. Click again to close.",
             "الملفات، والبحث، وإعدادات التشغيل، والمساعد. اضغط مرة ثانية يتقفل."),
            (lambda: self.ai_btn, "Ask AI", "اسأل الذكاء الاصطناعي", "Explains, fixes and writes code with you - free, no key needed.",
             "يشرح ويصلح ويكتب معك الكود - مجاني وبدون مفتاح."),
            (lambda: self.engine_btn, "Game engine", "محرك الألعاب", "Make 2D games with a big library of ready sprites.",
             "سوّ ألعاب 2D مع مكتبة كبيرة من الأشكال الجاهزة."),
            (lambda: self.gear_btn, "Settings", "الإعدادات", "Themes, Liquid Glass, language, fonts and updates. Tools > Legend Academy teaches you to code.",
             "الثيمات، والزجاج، واللغة، والخطوط، والتحديثات. ومن Tools ← Legend Academy تتعلم البرمجة."),
        ]
        shade = mix(th["bg"], "#000000", .55)
        parts = [tk.Frame(self.root, bg=shade) for _ in range(4)]
        ring = tk.Frame(self.root, bg=th["accent"])
        card = tk.Frame(self.root, bg=th.get("pop", th["bg"]), highlightthickness=1, highlightbackground=th["accent"], padx=18, pady=14)
        st = {"i": 0}

        def end():
            for p in parts + [ring, card]:
                try:
                    p.destroy()
                except tk.TclError:
                    pass
            self.cfg["tour_done"] = True
            save_config(self.cfg)

        def show():
            i = st["i"]
            if i >= len(steps):
                end()
                return
            getw, t_en, t_ar, b_en, b_ar = steps[i]
            try:
                wdg = getw()
                self.root.update_idletasks()
                x0, y0 = wdg.winfo_rootx() - self.root.winfo_rootx() - 6, wdg.winfo_rooty() - self.root.winfo_rooty() - 6
                x1, y1 = x0 + wdg.winfo_width() + 12, y0 + wdg.winfo_height() + 12
            except (tk.TclError, AttributeError):
                st["i"] += 1
                show()
                return
            W, H = self.root.winfo_width(), self.root.winfo_height()
            parts[0].place(x=0, y=0, width=W, height=max(0, y0))
            parts[1].place(x=0, y=y1, width=W, height=max(0, H - y1))
            parts[2].place(x=0, y=y0, width=max(0, x0), height=y1 - y0)
            parts[3].place(x=x1, y=y0, width=max(0, W - x1), height=y1 - y0)
            for p in parts:
                p.lift()
            for c in card.winfo_children():
                c.destroy()
            tk.Label(card, text="%d / %d" % (i + 1, len(steps)), font=(fam, fs(9)), bg=card["bg"], fg=th.get("muted", th["fg"])).pack(anchor="e" if ar else "w")
            tk.Label(card, text=visual(_A(t_en, t_ar)), font=(fam, fs(15), "bold"), bg=card["bg"], fg=th["fg"]).pack(anchor="e" if ar else "w")
            tk.Label(card, text=visual(_A(b_en, b_ar)), font=(fam, fs(11)), bg=card["bg"], fg=th["fg"], wraplength=330,
                     justify="right" if ar else "left").pack(anchor="e" if ar else "w", pady=(4, 10))
            row = tk.Frame(card, bg=card["bg"])
            row.pack(fill="x")
            Btn(row, _A("Next", "التالي") if i < len(steps) - 1 else _A("Done", "تم"), nxt, kind="primary", role="pop", height=30, padx=16).pack(side="left" if ar else "right")
            Btn(row, _A("Skip tour", "تخطّي"), end, kind="ghost", role="pop", height=30, padx=10).pack(side="right" if ar else "left")
            card.update_idletasks()
            cw, ch = card.winfo_reqwidth(), card.winfo_reqheight()
            cx = min(max(10, x0), W - cw - 10)
            cy = y1 + 12 if y1 + 12 + ch < H else max(10, y0 - ch - 12)
            if x1 < 120 and y1 - y0 > 200:                          # tall side bar: put the card beside it
                cx, cy = x1 + 14, max(10, min(y0 + 40, H - ch - 10))
            card.place(x=cx, y=cy)
            card.lift()

        def nxt():
            st["i"] += 1
            show()
        show()


    # ---- Community: chat, games and themes ----
    def open_community(self, tab="chat"):
        old = getattr(self, "_comm", None)
        try:
            if old and old.winfo_exists():
                old.destroy()
        except tk.TclError:
            pass
        th = self.theme
        bg = th["bg"]
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        C = self.cloud
        w = tk.Toplevel(self.root)
        self._comm = w
        bring_front(w, self.root)
        w.title(_A("Community", "المجتمع"))
        w.configure(bg=bg)
        w.geometry("760x700")
        outer = tk.Frame(w, bg=bg, padx=20, pady=16)
        outer.pack(fill="both", expand=True)
        if not Cloud.enabled() or not C.signed_in():
            tk.Label(outer, text=visual(_A("Sign in to join the community.", "سجّل دخول عشان تدخل المجتمع.")), font=(fam, fs(13)), bg=bg, fg=th["fg"]).pack(pady=(10, 14))
            if Cloud.enabled():
                self._login_form(outer, bg, lambda: (self._cloud_start(), self.open_community(tab)))
            return
        tk.Label(outer, text=visual(_A("Community", "المجتمع")), font=(fam, fs(18), "bold"), bg=bg, fg=th["accent"],
                 anchor="e" if ar else "w").pack(fill="x")
        tabs = tk.Frame(outer, bg=bg)
        tabs.pack(fill="x", pady=(8, 8))
        body = tk.Frame(outer, bg=bg)
        body.pack(fill="both", expand=True)
        tb = {}
        names = {}
        adm = {"v": bool(C.s.get("admin"))}

        def got_admin(v):
            C.s["admin"] = bool(v)
            if bool(v) != adm["v"]:
                adm["v"] = bool(v)
                try:
                    if w.winfo_exists() and st_tab.get("k") == "chat":
                        chat()
                except NameError:
                    pass
        C.call(lambda: C._http("POST", "/rest/v1/rpc/is_admin", {}), got_admin, lambda m: None)
        st_tab = {}

        def who(uids, then):
            need = [u for u in set(uids) if u not in names]
            if not need:
                return then()

            def ok(rows):
                for p in rows or []:
                    names[p["id"]] = p["username"]
                then()
            C.call(lambda: C._http("GET", "/rest/v1/profiles?id=in.(%s)&select=id,username" % ",".join(need)), ok, lambda m: then())

        def clear():
            w.__dict__.pop("_poll", None)
            for c in body.winfo_children():
                c.destroy()

        def note(m):
            clear()
            tk.Label(body, text=visual(m), font=(fam, fs(11)), bg=bg, fg=th.get("muted", th["fg"]), wraplength=640).pack(pady=24)

        # chat
        def chat():
            clear()
            t = tk.Text(body, bg=th.get("panel", bg), fg=th["fg"], relief="flat", wrap="word", padx=14, pady=10, font=(fam, fs(11)),
                        cursor="arrow", state="disabled", spacing1=2, spacing3=6)
            t.tag_configure("name", foreground=th["accent"], font=(fam, fs(10), "bold"))
            t.tag_configure("time", foreground=th.get("muted", th["fg"]), font=(fam, fs(8)))
            t.tag_configure("me", foreground=th.get("green", th["accent"]), font=(fam, fs(10), "bold"))
            t.tag_configure("right", justify="right")
            row = tk.Frame(body, bg=bg)
            row.pack(side="bottom", fill="x", pady=(8, 0))
            t.pack(fill="both", expand=True)
            e = self._entry(row, bg)
            st = {"last": 0, "busy": False, "sent": 0.0}

            def add(msgs):
                t.configure(state="normal")
                for m in msgs:
                    mine = m["user_id"] == C.uid
                    tag = ("right",) if ar else ()
                    t.insert("end", "@%s" % names.get(m["user_id"], "?"), ("me" if mine else "name",) + tag)
                    t.insert("end", "   " + (m.get("created_at") or "")[11:16], ("time",) + tag)
                    if mine or adm["v"]:
                        b = tk.Label(t, text=" ✕ " + (_A("delete", "حذف") if adm["v"] and not mine else ""), bg=th.get("panel", bg),
                                     fg=th.get("red", "#ff6b7f"), cursor="hand2", font=(fam, fs(9)))
                        b.bind("<Button-1>", lambda ev, i=m["id"]: delete(i))
                        t.window_create("end", window=b)
                    t.insert("end", "\n" + visual(m["body"]) + "\n", tag)
                    st["last"] = max(st["last"], int(m["id"]))
                t.configure(state="disabled")
                t.see("end")

            def load(first=False):
                if not t.winfo_exists():
                    return
                if st["busy"]:
                    return w.after(3000, load)
                st["busy"] = True
                q = "/rest/v1/community_messages?select=id,user_id,body,created_at&order=id.%s&limit=%d%s" % (
                    "desc" if first else "asc", 80 if first else 50, "" if first else "&id=gt.%d" % st["last"])

                def ok(rows):
                    st["busy"] = False
                    rows = sorted(rows or [], key=lambda r: r["id"])
                    if rows:
                        who([r["user_id"] for r in rows], lambda: add(rows) if t.winfo_exists() else None)
                    if t.winfo_exists():
                        w.after(3000, load)

                def err(m):
                    st["busy"] = False
                    if t.winfo_exists():
                        w.after(8000, load)
                C.call(lambda: C._http("GET", q) or [], ok, err)

            def delete(i):
                C.call(lambda: C._http("DELETE", "/rest/v1/community_messages?id=eq.%d" % i), lambda r: (chat(),), lambda m: self.toast(m, "error"))

            def send(ev=None):
                body_ = e.get().strip()
                if not body_ or time.time() - st["sent"] < 2:
                    return
                st["sent"] = time.time()
                e.delete(0, "end")
                C.call(lambda: C._http("POST", "/rest/v1/community_messages", {"user_id": C.uid, "body": body_[:1000]}), None,
                       lambda m: self.toast(m, "error"))
                w.after(600, load)
            Btn(row, _A("Send", "أرسل"), send, kind="primary", role="bg", height=34, padx=16).pack(side="left" if ar else "right", padx=(8, 0))
            e.pack(side="right" if ar else "left", fill="x", expand=True, ipady=7)
            e.bind("<Return>", send)
            e.focus_set()
            load(True)

        # games / themes
        def posts(kind):
            clear()
            top = tk.Frame(body, bg=bg)
            top.pack(fill="x", pady=(0, 8))
            lst = ScrollFrame(body, bg)
            lst.pack(fill="both", expand=True)
            inner = lst.inner

            def publish():
                if kind == "game":
                    self._publish_game()
                else:
                    self._publish_theme()
            Btn(top, _A("Publish my game", "انشر لعبتي") if kind == "game" else _A("Share my theme", "شارك ثيمي"), publish,
                kind="primary", role="bg", height=32, padx=14).pack(side="left" if ar else "right")

            def render(rows):
                if not inner.winfo_exists():
                    return
                for c in inner.winfo_children():
                    c.destroy()
                if not rows:
                    tk.Label(inner, text=visual(_A("Nothing here yet - be the first!", "ما فيه شي للحين - كن أول واحد!")), font=(fam, fs(11)),
                             bg=bg, fg=th.get("muted", th["fg"])).pack(pady=20)
                    return
                for p in rows:
                    sub = "@%s  ·  %s %d  ·  %s" % (names.get(p["user_id"], "?"), _A("downloads", "تحميل"), p.get("downloads", 0), (p.get("created_at") or "")[:10])
                    r = self._acct_row(inner, p["title"], (p.get("description") or "")[:140] + ("\n" if p.get("description") else "") + sub)
                    self._acct_btn(r, _A("Play", "العب") if kind == "game" else _A("Use", "استخدم"), lambda p=p: get(p), "primary")
                    if p["user_id"] == C.uid or adm["v"]:
                        self._acct_btn(r, _A("Delete", "حذف"), lambda p=p: C.call(lambda: C._http("DELETE", "/rest/v1/community_posts?id=eq.%d" % p["id"]),
                                                                                lambda x: posts(kind), lambda m: self.toast(m, "error")))

            def get(p):
                def work():
                    rows = C._http("GET", "/rest/v1/community_posts?id=eq.%d&select=content,title" % p["id"]) or []
                    try:
                        C._http("POST", "/rest/v1/rpc/post_downloaded", {"p": p["id"]})
                    except CloudError:
                        pass
                    return rows[0] if rows else None

                def ok(row):
                    if not row:
                        return
                    if kind == "game":
                        path = unpack_game(row["content"], row["title"])
                        self.open_engine()
                        self.root.after(400, lambda: self._engine.load(path))
                        self.toast(_A("Game downloaded - press Play", "نزلت اللعبة - اضغط Play"), "success", 4000)
                    else:
                        d = json.loads(row["content"])
                        name = "★ " + row["title"]
                        self.cfg.setdefault("custom_themes", {})[name] = d
                        register_custom_themes(self.cfg)
                        save_config(self.cfg)
                        self.set_theme(name)
                C.call(work, ok, lambda m: self.toast(m, "error"))

            def ok(rows):
                who([r["user_id"] for r in rows or []], lambda: render(rows or []))
            tk.Label(inner, text=visual(_A("Loading…", "يحمّل…")), font=(fam, fs(11)), bg=bg, fg=th.get("muted", th["fg"])).pack(pady=20)
            C.call(lambda: C._http("GET", "/rest/v1/community_posts?kind=eq.%s&select=id,user_id,title,description,downloads,created_at&order=id.desc&limit=100" % kind) or [],
                   ok, note)

        pages = (("chat", _A("Chat", "الدردشة"), chat), ("game", _A("Games", "الألعاب"), lambda: posts("game")),
                 ("theme", _A("Themes", "الثيمات"), lambda: posts("theme")))

        def show(k):
            st_tab["k"] = k
            for kk, b in tb.items():
                b.kind = "primary" if kk == k else "outline"
                try:
                    b.retheme()
                except Exception:
                    b.paint()
            dict((p[0], p[2]) for p in pages)[k]()
        for k, label, fn in pages:
            tb[k] = Btn(tabs, label, lambda k=k: show(k), kind="outline", role="bg", height=32, padx=16)
            tb[k].pack(side="right" if ar else "left", padx=(0, 6))
        show(tab if tab in ("chat", "game", "theme") else "chat")

    def _ask(self, title, fields, ok_text, then):
        """Small form: fields = [(key, label, default, multiline)] -> then(dict)."""
        th = self.theme
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        w = tk.Toplevel(self.root)
        bring_front(w, self.root)
        w.title(title)
        w.configure(bg=th["bg"], padx=22, pady=18)
        vals = {}
        for key, label, default, multi in fields:
            tk.Label(w, text=visual(label), font=(fam, fs(10)), bg=th["bg"], fg=th.get("muted", th["fg"]), anchor="e" if ar else "w").pack(fill="x", pady=(6, 2))
            if multi:
                e = tk.Text(w, height=4, width=46, font=(fam, fs(11)), bg=mix(th["bg"], th["fg"], .06), fg=th["fg"], relief="flat",
                            insertbackground=th["accent"], wrap="word", padx=8, pady=6)
                e.insert("1.0", default)
            else:
                e = self._entry(w, th["bg"])
                e.insert(0, default)
            e.pack(fill="x", ipady=4)
            vals[key] = e

        def go():
            out = {k: (e.get("1.0", "end").strip() if isinstance(e, tk.Text) else e.get().strip()) for k, e in vals.items()}
            w.destroy()
            then(out)
        Btn(w, ok_text, go, kind="primary", role="bg", height=32, padx=18).pack(pady=(14, 0), anchor="w" if ar else "e")

    def _publish_game(self):
        eng = getattr(self, "_engine", None)
        proj = eng.proj if eng is not None and eng.proj else self.cfg.get("engine_project")
        if not proj or not os.path.isfile(os.path.join(proj, "project.lgame")):
            self.toast(_A("Open your game in the Game Engine first", "افتح لعبتك في محرك الألعاب أول"), "warn", 4000)
            return
        if eng is not None and eng.proj == proj:
            eng.save()
        try:
            with open(os.path.join(proj, "project.lgame"), encoding="utf-8") as f:
                pname = json.load(f).get("name", "Game")
        except (OSError, ValueError):
            pname = os.path.basename(proj)

        def go(v):
            try:
                content = pack_game(proj)
            except (OSError, ValueError) as e:
                self.toast(str(e), "error", 5000)
                return
            body = {"user_id": self.cloud.uid, "kind": "game", "title": (v["title"] or pname)[:60], "description": v["desc"][:500], "content": content}
            self.cloud.call(lambda: self.cloud._http("POST", "/rest/v1/community_posts", body),
                            lambda r: (self.toast(_A("Published to the community", "انتشرت في المجتمع"), "success", 4000), self.open_community("game")),
                            lambda m: self.toast(m, "error", 5000))
        self._ask(_A("Publish game", "نشر لعبة"), [("title", _A("Title", "العنوان"), pname, False),
                                                    ("desc", _A("Description (how to play)", "الوصف (طريقة اللعب)"), "", True)], _A("Publish", "انشر"), go)

    def _publish_theme(self):
        mine = self.cfg.get("custom_themes") or {}
        if not mine:
            self.toast(_A("Make a theme first: Tools > Theme editor", "سوّ ثيم أول: Tools ← محرر الثيمات"), "info", 4000)
            self.open_theme_editor()
            return
        cur = self.theme_name if self.theme_name in mine else sorted(mine)[0]

        def go(v):
            d = mine.get(cur)
            body = {"user_id": self.cloud.uid, "kind": "theme", "title": (v["title"] or cur)[:60], "description": v["desc"][:500],
                    "content": json.dumps({k: d[k] for k in d if k != "dark"})}
            self.cloud.call(lambda: self.cloud._http("POST", "/rest/v1/community_posts", body),
                            lambda r: (self.toast(_A("Theme shared", "انشر الثيم"), "success"), self.open_community("theme")),
                            lambda m: self.toast(m, "error", 5000))
        self._ask(_A("Share theme", "مشاركة ثيم"), [("title", _A("Theme name", "اسم الثيم"), cur.lstrip("★ "), False),
                                                     ("desc", _A("Description", "الوصف"), "", True)], _A("Share", "شارك"), go)

    # ---- theme editor ----
    def open_theme_editor(self):
        from tkinter import colorchooser
        th0 = dict(THEMES.get(self.theme_name, THEMES["Legend Dark"]))
        th = self.theme
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        w = tk.Toplevel(self.root)
        bring_front(w, self.root)
        w.title(_A("Theme editor", "محرر الثيمات"))
        w.configure(bg=th["bg"], padx=20, pady=16)
        cur = {k: th0.get(k, "#888888") for k, _, _ in THEME_KEYS}
        top = tk.Frame(w, bg=th["bg"])
        top.pack(fill="x")
        tk.Label(top, text=visual(_A("Name", "الاسم")), font=(fam, fs(10)), bg=th["bg"], fg=th.get("muted", th["fg"])).pack(side="right" if ar else "left")
        name_e = self._entry(top, th["bg"])
        base = self.theme_name if self.theme_name.startswith("★") or self.theme_name in (self.cfg.get("custom_themes") or {}) else "My theme"
        name_e.insert(0, base.lstrip("★ ") if base != "My theme" else _A("My theme", "ثيمي"))
        name_e.pack(side="right" if ar else "left", fill="x", expand=True, padx=8, ipady=4)
        grid = tk.Frame(w, bg=th["bg"])
        grid.pack(fill="both", expand=True, pady=10)
        sw = {}

        def apply(save=False):
            name = "★ " + (name_e.get().strip() or "My theme")
            d = dict(th0)
            d.update(cur)
            for k in ("act", "hover", "dim", "pop", "accent_fg", "dark"):
                d.pop(k, None)
            d.setdefault("panel2", mix(d["panel"], d["fg"], .05))
            d["ln_fg"], d["ln_cur"] = mix(d["bg"], d["fg"], .3), mix(d["bg"], d["fg"], .75)
            self.cfg.setdefault("custom_themes", {})[name] = d
            register_custom_themes(self.cfg)
            self.set_theme(name)
            if save:
                save_config(self.cfg)
                self.toast(_A("Theme saved - share it from Community > Themes", "انحفظ الثيم - تقدر تشاركه من المجتمع ← الثيمات"), "success", 4000)

        def pick(k):
            res = colorchooser.askcolor(cur[k], parent=w, title=k)
            if res and res[1]:
                cur[k] = res[1]
                sw[k].configure(bg=res[1])
                apply()
        for i, (k, en, a) in enumerate(THEME_KEYS):
            r, c = divmod(i, 2)
            cell = tk.Frame(grid, bg=th["bg"])
            cell.grid(row=r, column=c, sticky="ew", padx=6, pady=3)
            grid.columnconfigure(c, weight=1)
            s = tk.Label(cell, width=4, bg=cur[k], relief="flat", cursor="hand2", highlightthickness=1, highlightbackground=th["border"])
            s.pack(side="right" if ar else "left")
            s.bind("<Button-1>", lambda e, k=k: pick(k))
            sw[k] = s
            l = tk.Label(cell, text=visual(_A(en, a)), font=(fam, fs(10)), bg=th["bg"], fg=th["fg"], cursor="hand2")
            l.pack(side="right" if ar else "left", padx=8)
            l.bind("<Button-1>", lambda e, k=k: pick(k))
        row = tk.Frame(w, bg=th["bg"])
        row.pack(fill="x")
        Btn(row, _A("Save theme", "احفظ الثيم"), lambda: apply(True), kind="primary", role="bg", height=32, padx=16).pack(side="left" if ar else "right")
        Btn(row, _A("Share to community", "شاركه في المجتمع"), lambda: (apply(True), self._publish_theme()), kind="outline", role="bg", height=32,
            padx=12).pack(side="left" if ar else "right", padx=6)

    # ---- daily challenge ----
    def _daily_nudge(self):
        st = self._daily_state()
        if st["last"] == daily_today() or self.cfg.get("daily_nudged") == daily_today():
            return
        self.cfg["daily_nudged"] = daily_today()
        save_config(self.cfg)
        t = DAILY_BANK[daily_pick(daily_today())]
        self.toast((_A("Today's challenge: %s", "تحدي اليوم: %s") % _A(t[0], t[1])) + ("  ·  " + _A("streak %d", "السلسلة %d") % st["streak"] if st["streak"] else ""),
                   "info", 8000, action=(_A("Solve", "حلّه"), self.open_daily))

    def _daily_state(self):
        d = self.cfg.setdefault("daily", {})
        d.setdefault("streak", 0)
        d.setdefault("best", 0)
        d.setdefault("last", "")
        today = daily_today()
        yday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        if d["last"] not in (today, yday):
            d["streak"] = 0                                   # missed a day: the streak starts again
        return d

    def open_daily(self):
        th = self.theme
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        anchor, just = ("e", "right") if ar else ("w", "left")
        day = daily_today()
        idx = daily_pick(day)
        t_en, t_ar, d_en, d_ar, tests = DAILY_BANK[idx]
        st = self._daily_state()
        old = getattr(self, "_daily_w", None)
        try:
            if old and old.winfo_exists():
                old.destroy()
        except tk.TclError:
            pass
        w = tk.Toplevel(self.root)
        self._daily_w = w
        bring_front(w, self.root)
        w.title(_A("Daily challenge", "التحدي اليومي"))
        w.configure(bg=th["bg"], padx=24, pady=18)
        w.geometry("600x620")
        done = st["last"] == day
        head = tk.Frame(w, bg=th["bg"])
        head.pack(fill="x")
        tk.Label(head, text=visual(_A("Daily challenge", "التحدي اليومي")) + "  ·  " + day, font=(fam, fs(10), "bold"), bg=th["bg"],
                 fg=th["accent"]).pack(side="right" if ar else "left")
        tk.Label(head, text=visual(_A("Streak: %d days  (best %d)", "السلسلة: %d يوم  (الأفضل %d)") % (st["streak"], st["best"])),
                 font=(fam, fs(10), "bold"), bg=th["bg"], fg=th.get("green", th["accent"]) if done else th["fg"]).pack(side="left" if ar else "right")
        tk.Label(w, text=visual(_A(t_en, t_ar)), font=(fam, fs(20), "bold"), bg=th["bg"], fg=th["fg"], anchor=anchor).pack(fill="x", pady=(10, 4))
        tk.Label(w, text=visual(_A(d_en, d_ar)), font=(fam, fs(12)), bg=th["bg"], fg=th["fg"], anchor=anchor, justify=just,
                 wraplength=540).pack(fill="x")
        ex = tk.Frame(w, bg=th.get("panel", th["bg"]), padx=12, pady=8)
        ex.pack(fill="x", pady=10)
        tk.Label(ex, text=visual(_A("Example", "مثال")), font=(fam, fs(9), "bold"), bg=ex["bg"], fg=th.get("muted", th["fg"]), anchor=anchor).pack(fill="x")
        tk.Label(ex, text="input:\n%s\n\noutput:\n%s" % tests[0], font=self.font, bg=ex["bg"], fg=th["fg"], justify="left", anchor="w").pack(fill="x")
        res = tk.Frame(w, bg=th["bg"])
        row = tk.Frame(w, bg=th["bg"])
        row.pack(fill="x", pady=(4, 8))
        res.pack(fill="both", expand=True)
        starters = {"python": "# %s\nline = input()\n\nprint(line)\n" % t_en,
                    "cpp": "// %s\n#include <iostream>\n#include <string>\nusing namespace std;\n\nint main() {\n    string line;\n    getline(cin, line);\n    cout << line << endl;\n    return 0;\n}\n" % t_en}

        def open_in(lang):
            ed = self.add_editor(None, starters[lang], lang)
            ed.daily = (day, lang)
            self.tabbar.refresh()

        def check():
            ed = self.cur
            if not ed or not getattr(ed, "daily", None):
                eds = [e for e in self.editors if getattr(e, "daily", None) and e.daily[0] == day]
                ed = eds[-1] if eds else None
            if not ed:
                self.toast(_A("Open the challenge in Python or C++ first", "افتح التحدي بـ Python أو C++ أول"), "info")
                return
            for c in res.winfo_children():
                c.destroy()
            tk.Label(res, text=visual(_A("Checking…", "يفحص…")), font=(fam, fs(11)), bg=th["bg"], fg=th.get("muted", th["fg"])).pack(anchor=anchor)
            code, lang = ed.get_text(), ed.daily[1]
            q = queue.Queue()
            threading.Thread(target=lambda: q.put(daily_check(code, lang, tests, self.cfg)), daemon=True).start()

            def wait():
                try:
                    out = q.get_nowait()
                except queue.Empty:
                    return w.after(150, wait) if w.winfo_exists() else None
                if not w.winfo_exists():
                    return
                for c in res.winfo_children():
                    c.destroy()
                if isinstance(out, str):
                    tk.Label(res, text=out, font=self.font, bg=th["bg"], fg=th["red"], justify="left", anchor="w", wraplength=540).pack(fill="x")
                    return
                passed = sum(1 for o in out if o[0])
                for okk, inp, exp, got in out:
                    tk.Label(res, text="%s  %s → %s%s" % ("✓" if okk else "✗", inp.replace("\n", " / ")[:30], exp.replace("\n", " / ")[:30],
                                                         "" if okk else "   (" + _A("got", "طلع") + ": " + got.replace("\n", " / ")[:40] + ")"),
                             font=self.font, bg=th["bg"], fg=th["green"] if okk else th["red"], anchor="w").pack(fill="x")
                if passed == len(out):
                    s = self._daily_state()
                    if s["last"] != day:
                        s["streak"] += 1
                        s["best"] = max(s["best"], s["streak"])
                        s["last"] = day
                        save_config(self.cfg)
                        self.cloud_push_soon(1500)
                    self.toast(_A("Solved! Streak: %d days", "حليته! السلسلة: %d يوم") % s["streak"], "success", 5000)
                    self.root.after(1500, self.open_daily)
            wait()
        Btn(row, "Python", lambda: open_in("python"), kind="outline", role="bg", height=32, padx=14).pack(side="right" if ar else "left")
        Btn(row, "C++", lambda: open_in("cpp"), kind="outline", role="bg", height=32, padx=14).pack(side="right" if ar else "left", padx=6)
        Btn(row, _A("Check my solution", "افحص حلّي"), check, kind="primary", role="bg", height=32, padx=16).pack(side="left" if ar else "right")
        if done:
            tk.Label(res, text=visual(_A("Done for today - come back tomorrow to keep your streak.", "خلصت تحدي اليوم - ارجع بكرة عشان تكمل السلسلة.")),
                     font=(fam, fs(11)), bg=th["bg"], fg=th.get("green", th["accent"]), anchor=anchor).pack(fill="x")

    # ---- Git / GitHub ----
    def open_git(self):
        th = self.theme
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        git = shutil.which("git") or next((p for p in (r"C:\Program Files\Git\cmd\git.exe", "/usr/bin/git", "/opt/homebrew/bin/git", "/usr/local/bin/git")
                                           if os.path.isfile(p)), None)
        w = tk.Toplevel(self.root)
        bring_front(w, self.root)
        w.title(_A("Source control (Git)", "التحكم بالنسخ (Git)"))
        w.configure(bg=th["bg"], padx=20, pady=16)
        w.geometry("680x640")
        if not git:
            tk.Label(w, text=visual(_A("Git isn't installed on this computer.", "Git مو مثبت على هذا الجهاز.")), font=(fam, fs(13)), bg=th["bg"], fg=th["fg"]).pack(pady=(30, 10))
            Btn(w, _A("Download Git", "نزّل Git"), lambda: __import__("webbrowser").open("https://git-scm.com/downloads"), kind="primary", role="bg",
                height=34, padx=16).pack()
            return
        folder = self.cfg.get("folder") or (os.path.dirname(self.cur.path) if self.cur and self.cur.path else "")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        head = tk.Label(w, font=(fam, fs(11), "bold"), bg=th["bg"], fg=th["accent"], anchor="e" if ar else "w")
        head.pack(fill="x")
        out = tk.Text(w, height=12, font=self.font, bg=th.get("panel", th["bg"]), fg=th["fg"], relief="flat", padx=10, pady=8, wrap="word")
        msg_l = tk.Label(w, text=visual(_A("Commit message", "وصف التعديل (commit)")), font=(fam, fs(10)), bg=th["bg"], fg=th.get("muted", th["fg"]),
                         anchor="e" if ar else "w")
        msg = self._entry(w, th["bg"])
        row = tk.Frame(w, bg=th["bg"])
        row2 = tk.Frame(w, bg=th["bg"])

        def run(args, then=None, cwd=None):
            out.insert("end", "$ git %s\n" % " ".join(args))
            out.see("end")

            def work():
                try:
                    cp = subprocess.run([git] + args, cwd=cwd or folder or None, capture_output=True, text=True, timeout=180, creationflags=flags,
                                        env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
                    return cp.returncode, (cp.stdout + cp.stderr).strip()
                except (OSError, subprocess.SubprocessError) as e:
                    return 1, str(e)
            q = queue.Queue()
            threading.Thread(target=lambda: q.put(work()), daemon=True).start()

            def wait():
                try:
                    rc, text = q.get_nowait()
                except queue.Empty:
                    return w.after(120, wait) if w.winfo_exists() else None
                if w.winfo_exists():
                    out.insert("end", (text or ("ok" if rc == 0 else "failed")) + "\n\n")
                    out.see("end")
                if then:
                    then(rc, text)
            wait()

        def refresh(*a):
            if not folder:
                head.configure(text=visual(_A("Open a folder first (File > Open Folder)", "افتح مجلد أول (File ← Open Folder)")))
                return
            head.configure(text=folder)
            run(["status", "--short", "--branch"])

        def commit():
            m = msg.get().strip()
            if not m:
                msg.focus_set()
                self.toast(_A("Write what you changed first", "اكتب وش عدلت أول"), "info")
                return
            run(["add", "-A"], lambda rc, t: run(["commit", "-m", m], lambda rc2, t2: (msg.delete(0, "end"), refresh()) if rc2 == 0 else None))

        def remote():
            def go(v):
                url = v["url"].strip()
                if url:
                    run(["remote", "remove", "origin"], lambda rc, t: run(["remote", "add", "origin", url], lambda rc2, t2: run(["push", "-u", "origin", "HEAD"])))
            self._ask(_A("Connect to GitHub", "اربط مع GitHub"), [("url", _A("Repository URL (make an empty repo on github.com/new first)",
                                                                             "رابط المستودع (سوّ مستودع فاضي في github.com/new أول)"), "https://github.com/", False)],
                      _A("Connect and push", "اربط وارفع"), go)

        def clone():
            def go(v):
                url = v["url"].strip()
                if not url:
                    return
                dst = filedialog.askdirectory(parent=w, title=_A("Clone into which folder?", "وين تحطه؟"))
                if dst:
                    run(["clone", url], lambda rc, t: rc == 0 and self.open_recent_folder(os.path.join(dst, url.rstrip("/").rsplit("/", 1)[-1].replace(".git", ""))), cwd=dst)
            self._ask(_A("Clone a repository", "انسخ مستودع"), [("url", _A("Repository URL", "رابط المستودع"), "https://github.com/", False)], _A("Clone", "انسخ"), go)
        for txt, fn in ((_A("Commit all", "احفظ التعديلات (commit)"), commit), (_A("Push", "ارفع (push)"), lambda: run(["push"])),
                        (_A("Pull", "اسحب (pull)"), lambda: run(["pull"])), (_A("Refresh", "تحديث"), refresh)):
            Btn(row, txt, fn, kind="primary" if fn is commit else "outline", role="bg", height=30, padx=12).pack(side="right" if ar else "left", padx=(0, 6))
        for txt, fn in ((_A("Start Git here (init)", "ابدأ Git هنا (init)"), lambda: run(["init"], lambda rc, t: refresh())),
                        (_A("Connect to GitHub", "اربط مع GitHub"), remote), (_A("Clone…", "انسخ مستودع…"), clone),
                        (_A("History", "السجل"), lambda: run(["log", "--oneline", "-15"]))):
            Btn(row2, txt, fn, kind="ghost", role="bg", height=28, padx=10).pack(side="right" if ar else "left", padx=(0, 4))
        msg_l.pack(fill="x", pady=(10, 2))
        msg.pack(fill="x", ipady=5)
        row.pack(fill="x", pady=8)
        row2.pack(fill="x")
        out.pack(fill="both", expand=True, pady=(8, 0))
        msg.bind("<Return>", lambda e: commit())
        refresh()

    # ---- Python debugger ----
    def debug_current(self):
        ed = self.cur
        if not ed or self.home_visible:
            return self.toast(tr("Open a file first"), "warn")
        if ed.lang != "python":
            return self.toast(_A("The debugger works with Python files for now", "المنقّح يشتغل مع ملفات بايثون حالياً"), "info", 3500)
        src = self._prepare_source(ed)
        if not src:
            return
        import socket
        import tempfile
        stub = os.path.join(tempfile.gettempdir(), "legend_dbg_stub.py")
        with open(stub, "w", encoding="utf-8") as f:
            f.write(DBG_STUB)
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        srv.settimeout(20)
        port = srv.getsockname()[1]
        bps = ed.breakpoints()
        dbg = self._dbg = {"ed": ed, "q": queue.Queue(), "conn": None, "win": None, "alive": True}

        def accept():
            try:
                conn, _ = srv.accept()
            except OSError:
                dbg["q"].put({"ev": "end"})
                return
            finally:
                srv.close()
            dbg["conn"] = conn
            f = conn.makefile("r", encoding="utf-8")
            for line in f:
                try:
                    dbg["q"].put(json.loads(line))
                except ValueError:
                    pass
            dbg["q"].put({"ev": "end"})
        threading.Thread(target=accept, daemon=True).start()
        py = find_python(self.cfg)
        if self.cfg.get("clear_on_run", True):
            self.bottom.term.clear()
        self.show_panel(True, "Terminal")
        self.bottom.term.append("▶ %s  [%s]\n" % (ed.title(), _A("debugging", "تنقيح")), "info")
        self.last_run, self.build_only, self.run_started, self.phase = ed, False, False, "run"
        self.set_state(_A("Debugging…", "ينقّح…"), "yellow")
        self.run_btn.set_enabled(False)
        self.stop_btn.set_enabled(True)
        self._kick_poll()
        self.runner.start([("run", [py, "-u", stub, str(port), src, json.dumps(bps)], os.path.dirname(os.path.abspath(src)))])
        self._debug_window()
        self.root.after(100, self._debug_pump)
        if not bps:
            self.toast(_A("No breakpoints: stopping at the first line. Click left of a line number to add one.",
                          "ما فيه نقاط توقف: بيوقف عند أول سطر. اضغط يسار رقم السطر عشان تضيف نقطة."), "info", 5000)

    def _debug_cmd(self, c):
        dbg = getattr(self, "_dbg", None)
        if not dbg or not dbg.get("conn"):
            return
        try:
            dbg["conn"].sendall((c + "\n").encode())
        except OSError:
            pass
        ed = dbg["ed"]
        ed.dbg_line = None
        ed.text.tag_remove("dbgline", "1.0", "end")
        ed.redraw_ln()
        if dbg.get("status"):
            dbg["status"].configure(text=visual(_A("Running…", "يشتغل…")))

    def _debug_pump(self):
        dbg = getattr(self, "_dbg", None)
        if not dbg or not dbg["alive"]:
            return
        try:
            while True:
                m = dbg["q"].get_nowait()
                if m.get("ev") == "stop":
                    self._debug_show(m)
                elif m.get("ev") == "end":
                    self._debug_end()
                    return
        except queue.Empty:
            pass
        self.root.after(80, self._debug_pump)

    def _debug_show(self, m):
        dbg = self._dbg
        ed = dbg["ed"]
        if ed is not self.cur and ed in self.editors:
            self.switch_to(ed)
        ln = int(m["line"])
        ed.dbg_line = ln
        t = ed.text
        t.tag_configure("dbgline", background=mix(self.theme["bg"], self.theme["yellow"], .22))
        t.tag_remove("dbgline", "1.0", "end")
        t.tag_add("dbgline", "%d.0" % ln, "%d.0" % (ln + 1))
        t.see("%d.0" % ln)
        ed.redraw_ln()
        tree = dbg.get("tree")
        if tree is not None and tree.winfo_exists():
            tree.delete(*tree.get_children())
            for title, d in ((_A("Local variables", "المتغيرات المحلية"), m.get("locals") or {}), (_A("Global variables", "المتغيرات العامة"), m.get("globals") or {})):
                if not d:
                    continue
                node = tree.insert("", "end", text=visual(title), values=("",), open=True)
                for k, v in d.items():
                    tree.insert(node, "end", text=k, values=(v,))
        st = dbg.get("stack_l")
        if st is not None and st.winfo_exists():
            st.configure(text=" › ".join("%s:%d" % (n if n != "<module>" else "main", l) for n, l in m.get("stack") or []))
        if dbg.get("status"):
            dbg["status"].configure(text=visual(_A("Paused at line %d", "متوقف عند السطر %d") % ln))

    def _debug_end(self):
        dbg = getattr(self, "_dbg", None)
        if not dbg:
            return
        dbg["alive"] = False
        ed = dbg["ed"]
        ed.dbg_line = None
        try:
            ed.text.tag_remove("dbgline", "1.0", "end")
            ed.redraw_ln()
        except tk.TclError:
            pass
        w = dbg.get("win")
        try:
            if w and w.winfo_exists():
                w.destroy()
        except tk.TclError:
            pass
        try:
            if dbg.get("conn"):
                dbg["conn"].close()
        except OSError:
            pass
        self._dbg = None

    def _debug_window(self):
        th = self.theme
        fam = self.ui_font.cget("family")
        dbg = self._dbg
        w = tk.Toplevel(self.root)
        dbg["win"] = w
        w.title(_A("Debugger", "المنقّح"))
        w.configure(bg=th["bg"], padx=12, pady=10)
        try:
            w.transient(self.root)
        except tk.TclError:
            pass
        x = self.root.winfo_rootx() + self.root.winfo_width() - 420
        w.geometry("400x460+%d+%d" % (max(0, x), self.root.winfo_rooty() + 90))
        row = tk.Frame(w, bg=th["bg"])
        row.pack(fill="x")
        for txt, c, kind in ((_A("Continue", "كمّل"), "c", "primary"), (_A("Step over", "السطر التالي"), "n", "outline"),
                             (_A("Step into", "ادخل الدالة"), "s", "outline"), (_A("Step out", "اطلع من الدالة"), "r", "outline")):
            Btn(row, txt, lambda c=c: self._debug_cmd(c), kind=kind, role="bg", height=28, padx=8).pack(side="left", padx=(0, 4))
        Btn(row, _A("Stop", "وقّف"), lambda: (self._debug_cmd("q"), self.stop_run()), kind="danger", role="bg", height=28, padx=8).pack(side="right")
        dbg["status"] = tk.Label(w, text=visual(_A("Starting…", "يبدأ…")), font=(fam, fs(10), "bold"), bg=th["bg"], fg=th["accent"], anchor="w")
        dbg["status"].pack(fill="x", pady=(8, 2))
        dbg["stack_l"] = tk.Label(w, font=(fam, fs(9)), bg=th["bg"], fg=th.get("muted", th["fg"]), anchor="w", wraplength=370, justify="left")
        dbg["stack_l"].pack(fill="x", pady=(0, 6))
        tree = ttk.Treeview(w, columns=("v",), height=14, style=lc_tree_style(th))
        tree.heading("#0", text=_A("Name", "الاسم"))
        tree.heading("v", text=_A("Value", "القيمة"))
        tree.column("#0", width=130)
        tree.column("v", width=240)
        tree.pack(fill="both", expand=True)
        dbg["tree"] = tree
        tk.Label(w, text="F5 / F10 / F11", font=(fam, fs(8)), bg=th["bg"], fg=th.get("muted", th["fg"])).pack(anchor="e")
        for key, c in (("<F5>", "c"), ("<F10>", "n"), ("<F11>", "s")):
            w.bind(key, lambda e, c=c: self._debug_cmd(c))
        w.protocol("WM_DELETE_WINDOW", lambda: (self._debug_cmd("q"), self.stop_run()))

    # ---- split editor ----
    def toggle_split(self):
        other = getattr(self, "split_ed", None)
        if other is not None:
            try:
                other.pack_forget()
            except tk.TclError:
                pass
            self.split_ed = None
            if self.cur:
                self.cur.pack_forget()
                self.cur.pack(fill="both", expand=True)
            return
        if not self.cur or len(self.editors) < 2:
            return self.toast(_A("Open two files to split the editor", "افتح ملفين عشان تقسم الشاشة"), "info", 3000)
        i = self.editors.index(self.cur)
        self.split_ed = self.editors[(i + 1) % len(self.editors)]
        self._pack_split()

    def _pack_split(self):
        a, b = self.cur, self.split_ed
        for e in self.editors:
            if e.winfo_ismapped() or e in (a, b):
                e.pack_forget()
        a.pack(side="left", fill="both", expand=True)
        b.pack(side="left", fill="both", expand=True, padx=(2, 0))
        if not getattr(b, "_split_bound", False):
            b._split_bound = True
        for e in (a, b):
            if not getattr(e, "_focus_bound", False):
                e._focus_bound = True
                e.text.bind("<FocusIn>", lambda ev, e=e: self._split_focus(e), add="+")

    def _split_focus(self, e):
        if getattr(self, "split_ed", None) is None or e is self.cur:
            return
        if e is self.split_ed:                       # clicking the right pane makes it the active one; the panes stay put
            self.split_ed, self.cur = self.cur, e
            self.tabbar.refresh()
            e.on_cursor()
            self.update_title()

    # ---- custom shortcuts ----
    def _apply_keymap(self):
        for seq in getattr(self, "_custom_keys", []):
            try:
                self.root.unbind_all(seq)
            except tk.TclError:
                pass
        self._custom_keys = []
        cmds = self._keymap_commands()
        for label, seq in (self.cfg.get("keymap") or {}).items():
            fn = cmds.get(label)
            if fn and seq:
                try:
                    self.root.bind_all(seq, lambda e, fn=fn: (fn(), "break")[1])
                    self._custom_keys.append(seq)
                except tk.TclError:
                    continue

    def _keymap_commands(self):
        out = {}
        for menu in ("File", "Edit", "View", "Run", "AI", "Tools", "Help"):
            try:
                for it in self.menu_items(menu):
                    if it and len(it) >= 3 and callable(it[2]) and not str(it[0]).startswith(("✓", " ")):
                        out["%s › %s" % (menu, it[0])] = it[2]
            except Exception:
                continue
        return out

    def open_keymap(self):
        th = self.theme
        fam = self.ui_font.cget("family")
        w = tk.Toplevel(self.root)
        bring_front(w, self.root)
        w.title(_A("Custom shortcuts", "تخصيص الاختصارات"))
        w.configure(bg=th["bg"], padx=16, pady=12)
        w.geometry("620x620")
        tk.Label(w, text=visual(_A("Pick a command, press Set, then press the keys you want.", "اختر أمر، اضغط تعيين، وبعدها اضغط الأزرار اللي تبيها.")),
                 font=(fam, fs(10)), bg=th["bg"], fg=th.get("muted", th["fg"])).pack(anchor="w")
        filt = self._entry(w, th["bg"])
        filt.pack(fill="x", pady=6, ipady=4)
        tree = ttk.Treeview(w, columns=("k",), height=20, style=lc_tree_style(th))
        tree.heading("#0", text=_A("Command", "الأمر"))
        tree.heading("k", text=_A("Your shortcut", "اختصارك"))
        tree.column("#0", width=380)
        tree.column("k", width=180)
        tree.pack(fill="both", expand=True)
        km = self.cfg.setdefault("keymap", {})
        cmds = self._keymap_commands()

        def fill(*a):
            tree.delete(*tree.get_children())
            q = filt.get().lower()
            for label in cmds:
                if q in label.lower() or q in tr(label).lower():
                    tree.insert("", "end", iid=label, text=tr(label.split(" › ")[0]) + " › " + tr(label.split(" › ", 1)[1]),
                                values=(km.get(label, "").replace("<", "").replace(">", ""),))
        filt.bind("<KeyRelease>", fill)
        row = tk.Frame(w, bg=th["bg"])
        row.pack(fill="x", pady=(8, 0))
        hint = tk.Label(row, font=(fam, fs(10), "bold"), bg=th["bg"], fg=th["accent"])

        def set_key():
            sel = tree.selection()
            if not sel:
                return
            label = sel[0]
            hint.configure(text=visual(_A("Press the keys now…", "اضغط الأزرار الحين…")))
            hint.pack(side="left", padx=10)

            def grab(e):
                if e.keysym in ("Control_L", "Control_R", "Shift_L", "Shift_R", "Alt_L", "Alt_R", "Meta_L", "Meta_R", "Super_L", "Super_R"):
                    return "break"
                mods = []
                if e.state & 0x4:
                    mods.append("Control")
                if e.state & 0x1:
                    mods.append("Shift")
                if e.state & (0x8 if not IS_MAC else 0x10):
                    mods.append("Alt" if not IS_MAC else "Option")
                if IS_MAC and e.state & 0x8:
                    mods.append("Command")
                key = e.keysym if len(e.keysym) > 1 else e.keysym.lower() if "Shift" not in mods else e.keysym.upper()
                seq = "<%s>" % "-".join(mods + [key])
                w.unbind("<Key>")
                km[label] = seq
                save_config(self.cfg)
                self._apply_keymap()
                hint.configure(text=seq)
                fill()
                return "break"
            w.bind("<Key>", grab)
            w.focus_force()

        def clear_key():
            for label in tree.selection():
                km.pop(label, None)
            save_config(self.cfg)
            self._apply_keymap()
            fill()
        Btn(row, _A("Set", "تعيين"), set_key, kind="primary", role="bg", height=30, padx=14).pack(side="left")
        Btn(row, _A("Remove", "إزالة"), clear_key, kind="outline", role="bg", height=30, padx=10).pack(side="left", padx=6)
        fill()

    # ---- classroom ----
    def open_classroom(self):
        th = self.theme
        bg = th["bg"]
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        C = self.cloud
        old = getattr(self, "_class_w", None)
        try:
            if old and old.winfo_exists():
                old.destroy()
        except tk.TclError:
            pass
        w = tk.Toplevel(self.root)
        self._class_w = w
        bring_front(w, self.root)
        w.title(_A("Classroom", "الفصل"))
        w.configure(bg=bg)
        w.geometry("640x620")
        outer = tk.Frame(w, bg=bg, padx=22, pady=16)
        outer.pack(fill="both", expand=True)
        if not Cloud.enabled() or not C.signed_in():
            tk.Label(outer, text=visual(_A("Sign in to use classrooms.", "سجّل دخول عشان تستخدم الفصول.")), font=(fam, fs(13)), bg=bg, fg=th["fg"]).pack(pady=10)
            if Cloud.enabled():
                self._login_form(outer, bg, lambda: (self._cloud_start(), self.open_classroom()))
            return
        tk.Label(outer, text=visual(_A("Classroom", "الفصل")), font=(fam, fs(18), "bold"), bg=bg, fg=th["accent"], anchor="e" if ar else "w").pack(fill="x")
        tk.Label(outer, text=visual(_A("Teachers make a class and share its code. Students type the code to join, then write in their own file - "
                                       "the teacher sees every student's code live and can edit it.",
                                       "الأستاذ يسوي فصل ويعطي الطلاب الكود. الطالب يكتب الكود وينضم ويكتب في ملفه - "
                                       "والأستاذ يشوف كود كل طالب مباشرة ويقدر يعدل عليه.")),
                 font=(fam, fs(10)), bg=bg, fg=th.get("muted", th["fg"]), wraplength=590, justify="right" if ar else "left",
                 anchor="e" if ar else "w").pack(fill="x", pady=(2, 12))
        join = tk.Frame(outer, bg=th.get("panel", bg), padx=12, pady=10)
        join.pack(fill="x")
        tk.Label(join, text=visual(_A("Join with a code", "انضم بالكود")), font=(fam, fs(11), "bold"), bg=join["bg"], fg=th["fg"]).pack(side="right" if ar else "left")
        code_e = self._entry(join, join["bg"])
        code_e.configure(width=10, font=(self.font.cget("family"), fs(14), "bold"), justify="center")

        def do_join(ev=None):
            code = code_e.get().strip().upper()
            if len(code) < 4:
                return
            C.call(lambda: C._http("POST", "/rest/v1/rpc/join_room", {"code": code}), lambda r: (code_e.delete(0, "end"), self._enter_room(r), reload()),
                   lambda m: self.toast(m, "error", 4000))
        Btn(join, _A("Join", "انضم"), do_join, kind="primary", role="panel", height=32, padx=14).pack(side="left" if ar else "right")
        code_e.pack(side="left" if ar else "right", padx=8, ipady=3)
        code_e.bind("<Return>", do_join)
        mk = tk.Frame(outer, bg=bg)
        mk.pack(fill="x", pady=(12, 6))
        name_e = self._entry(mk, bg)
        st = {"lang": "python"}
        lb = Btn(mk, "Python", lambda: None, kind="outline", role="bg", height=32, padx=10)

        def flip():
            st["lang"] = "cpp" if st["lang"] == "python" else "python"
            lb.set_text("C++" if st["lang"] == "cpp" else "Python")
        lb.cmd = flip

        def create(ev=None):
            name = name_e.get().strip()
            if not name:
                name_e.focus_set()
                return
            C.call(lambda: C.create_room(name, st["lang"], "class"), lambda rid: (name_e.delete(0, "end"), reload()), lambda m: self.toast(m, "error", 5000))
        Btn(mk, _A("Create class", "سوّ فصل"), create, kind="primary", role="bg", height=32, padx=14).pack(side="left" if ar else "right", padx=(8, 0))
        lb.pack(side="left" if ar else "right", padx=(8, 0))
        name_e.pack(side="right" if ar else "left", fill="x", expand=True, ipady=5)
        name_e.bind("<Return>", create)
        lst = ScrollFrame(outer, bg)
        lst.pack(fill="both", expand=True, pady=(8, 0))

        def render(rows):
            if not lst.winfo_exists():
                return
            for c in lst.inner.winfo_children():
                c.destroy()
            classes = [r for r in rows if r.get("kind") == "class" and r.get("accepted")]
            if not classes:
                tk.Label(lst.inner, text=visual(_A("No classes yet.", "ما عندك فصول للحين.")), font=(fam, fs(11)), bg=bg,
                         fg=th.get("muted", th["fg"])).pack(pady=16)
            for r in classes:
                if r["owner"]:
                    row = self._acct_row(lst.inner, r["name"], _A("You teach this class  ·  code ", "أنت أستاذ هذا الفصل  ·  الكود ") + (r.get("join_code") or "-")
                                         + ("  ·  " + _A("locked", "مقفل") if r.get("locked") else ""))
                    self._acct_btn(row, _A("Teach", "ادخل كأستاذ"), lambda r=r: self.open_teacher(r), "primary")
                else:
                    row = self._acct_row(lst.inner, r["name"], _A("Student", "طالب"))
                    self._acct_btn(row, _A("My work", "شغلي"), lambda r=r: self._enter_room(dict(r, kind="class")), "primary")
        C.call(C.rooms, render, lambda m: None)

        def reload():
            C.call(C.rooms, render, lambda m: None)

    def _enter_room(self, r):
        """Open a room after joining: a class gives the student their own file (copied from the task), a room opens its file."""
        C = self.cloud
        if r.get("kind") != "class" or r.get("owner") in (True, C.uid):
            return self.open_room({"id": r["id"], "name": r["name"]})

        def work():
            task = C._http("GET", "/rest/v1/room_files?room_id=eq.%s&path=like.task*&select=path,content" % r["id"]) or []
            ext = os.path.splitext(task[0]["path"])[1] if task else ".py"
            mine = "students/%s%s" % (C.uid, ext)
            have = C._http("GET", "/rest/v1/room_files?room_id=eq.%s&path=eq.%s&select=path" % (r["id"], urllib.parse.quote(mine))) or []
            if not have:
                C._http("POST", "/rest/v1/room_files", {"room_id": r["id"], "path": mine, "content": task[0]["content"] if task else "", "rev": 0,
                                                        "updated_by": C.uid})
            return mine, (task[0] if task else None)

        def ok(res):
            mine, task = res
            if task:
                ted = self.add_editor(None, task["content"], detect_lang(task["path"]))
                ted.text.edit_reset()
                ted.dirty = False
                ted.title = lambda: "%s · %s" % (r["name"], _A("task", "المهمة"))
            self.open_room({"id": r["id"], "name": r["name"]}, path=mine, label=_A("my work", "شغلي"))
        C.call(work, ok, lambda m: self.toast(m, "error", 5000))

    def open_teacher(self, r):
        th = self.theme
        bg = th["bg"]
        fam = self.ui_font.cget("family")
        C = self.cloud
        w = tk.Toplevel(self.root)
        bring_front(w, self.root)
        w.title(_A("Teaching: ", "التدريس: ") + r["name"])
        w.configure(bg=bg)
        w.geometry("1060x680")
        top = tk.Frame(w, bg=bg, padx=16, pady=10)
        top.pack(fill="x")
        tk.Label(top, text=r["name"], font=(fam, fs(16), "bold"), bg=bg, fg=th["fg"]).pack(side="left")
        code_l = tk.Label(top, text="  %s  " % (r.get("join_code") or "------"), font=(self.font.cget("family"), fs(20), "bold"), bg=th["accent"],
                          fg=th.get("accent_fg", "#000000"))
        code_l.pack(side="left", padx=16)
        st = {"locked": bool(r.get("locked")), "sel": None, "rows": {}}
        lock_b = Btn(top, "", lambda: None, kind="outline", role="bg", height=30, padx=12)

        def paint_lock():
            lock_b.set_text(_A("Unlock (let students join)", "افتح الانضمام") if st["locked"] else _A("Lock (no new students)", "اقفل الانضمام"))
        paint_lock()

        def toggle_lock():
            v = not st["locked"]
            C.call(lambda: C._http("PATCH", "/rest/v1/rooms?id=eq.%s" % r["id"], {"locked": v}), lambda x: (st.update(locked=v), paint_lock()),
                   lambda m: self.toast(m, "error"))
        lock_b.cmd = toggle_lock
        lock_b.pack(side="left")
        Btn(top, _A("Edit the task", "عدّل المهمة"), lambda: self._open_task(r), kind="primary", role="bg", height=30, padx=12).pack(side="right")
        body = tk.Frame(w, bg=bg)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        left = tk.Frame(body, bg=th.get("panel", bg), width=260)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Label(left, text=visual(_A("Students", "الطلاب")), font=(fam, fs(11), "bold"), bg=left["bg"], fg=th["accent"]).pack(anchor="w", padx=10, pady=(8, 4))
        lb = tk.Listbox(left, bg=left["bg"], fg=th["fg"], relief="flat", highlightthickness=0, font=(fam, fs(11)), activestyle="none",
                        selectbackground=mix(left["bg"], th["accent"], .35))
        lb.pack(fill="both", expand=True, padx=6, pady=(0, 8))
        right = tk.Frame(body, bg=bg)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        info = tk.Label(right, text=visual(_A("Pick a student to see their code live.", "اختر طالب عشان تشوف كوده مباشرة.")), font=(fam, fs(11)),
                        bg=bg, fg=th.get("muted", th["fg"]), anchor="w")
        info.pack(fill="x")
        prev = tk.Text(right, font=self.font, bg=th.get("panel", bg), fg=th["fg"], relief="flat", padx=12, pady=10, wrap="none")
        prev.pack(fill="both", expand=True, pady=6)
        Btn(right, _A("Open and edit with the student", "افتح وعدّل مع الطالب"),
            lambda: st["sel"] and self.open_room({"id": r["id"], "name": r["name"]}, path=st["sel"], label="@" + st["rows"][st["sel"]][0]),
            kind="primary", role="bg", height=32, padx=14).pack(anchor="e")

        def work():
            mem = C._http("GET", "/rest/v1/room_members?room_id=eq.%s&select=user_id" % r["id"]) or []
            ids = [m["user_id"] for m in mem if m["user_id"] != C.uid]      # the teacher isn't one of the students
            names = {}
            if ids:
                for p in C._http("GET", "/rest/v1/profiles?id=in.(%s)&select=id,username" % ",".join(ids)) or []:
                    names[p["id"]] = p["username"]
            files = C._http("GET", "/rest/v1/room_files?room_id=eq.%s&path=like.students*&select=path,content,updated_at" % r["id"]) or []
            return names, files

        def ok(res):
            if not w.winfo_exists():
                return
            names, files = res
            rows = {}
            for f in files:
                uid = os.path.splitext(f["path"].split("/", 1)[-1])[0]
                rows[f["path"]] = (names.get(uid, "?"), f["content"], (f.get("updated_at") or "")[11:19])
            for uid, n in names.items():
                if not any(p.startswith("students/" + uid) for p in rows):
                    rows["students/%s" % uid] = (n, None, "")
            keys = sorted(rows, key=lambda p: rows[p][0].lower())
            sel = st["sel"]
            if [lb.get(i) for i in range(lb.size())] != ["  @%s" % rows[k][0] for k in keys]:
                lb.delete(0, "end")
                for k in keys:
                    lb.insert("end", "  @%s" % rows[k][0])
                if sel in keys:
                    lb.selection_set(keys.index(sel))
            st["rows"], st["keys"] = rows, keys
            if sel in rows and rows[sel][1] is not None:
                cur = prev.get("1.0", "end-1c")
                if cur != rows[sel][1]:
                    top_ = prev.yview()[0]
                    prev.delete("1.0", "end")
                    prev.insert("1.0", rows[sel][1])
                    prev.yview_moveto(top_)
                info.configure(text=visual("@%s  ·  %s %s" % (rows[sel][0], _A("last change", "آخر تعديل"), rows[sel][2])))
            again(1500)

        def again(ms):
            if w.winfo_exists():
                w.after(ms, lambda: w.winfo_exists() and C.call(work, ok, lambda m: again(4000)))

        def pick(ev=None):
            i = lb.curselection()
            if not i or not st.get("keys"):
                return
            k = st["keys"][i[0]]
            st["sel"] = k if st["rows"][k][1] is not None else None
            prev.delete("1.0", "end")
            if st["sel"] is None:
                info.configure(text=visual(_A("This student hasn't opened the class yet.", "الطالب هذا ما فتح الفصل للحين.")))
            else:
                prev.insert("1.0", st["rows"][k][1])
        lb.bind("<<ListboxSelect>>", pick)
        C.call(work, ok, lambda m: (info.configure(text=m), again(4000)))

    def _open_task(self, r):
        C = self.cloud

        def work():
            rows = C._http("GET", "/rest/v1/room_files?room_id=eq.%s&path=like.task*&select=path" % r["id"]) or []
            return rows[0]["path"] if rows else None
        C.call(work, lambda p: p and self.open_room({"id": r["id"], "name": r["name"]}, path=p, label=_A("task", "المهمة")),
               lambda m: self.toast(m, "error"))

    # ---- export a program / game as a stand-alone app (PyInstaller, built on this computer) ----
    def export_current(self):
        ed = self.cur
        if not ed or ed.lang != "python":
            return self.toast(_A("Open a Python file to export it as an app", "افتح ملف بايثون عشان تصدّره كتطبيق"), "info", 3500)
        name = os.path.splitext(os.path.basename(ed.path or ed.title()))[0] or "MyProgram"
        uses_pg = bool(re.search(r"^\s*(import|from)\s+pygame", ed.get_text(), re.M))
        self.export_program(re.sub(r"[^\w\- ]", "", name) or "MyProgram", ed.get_text(), data_dir=None,
                            windowed=uses_pg or bool(re.search(r"^\s*(import|from)\s+tkinter", ed.get_text(), re.M)),
                            needs=["pygame-ce"] if uses_pg else [], data_as=None)

    def export_program(self, name, source, data_dir=None, windowed=False, needs=(), data_as="project"):
        py = find_python(self.cfg)
        if not py:
            return self.toast(tr("Python is not installed"), "error")
        out = os.path.join(HOME, "Desktop", "Legend Apps") if os.path.isdir(os.path.join(HOME, "Desktop")) else os.path.join(HOME, "Legend Apps")
        def work(box):
            return build_app(py, name, source, out, data_dir, windowed, needs, data_as, lambda m: box.__setitem__("msg", m))

        def done(res):
            if isinstance(res, Exception):
                self.toast(_A("Export failed: ", "فشل التصدير: ") + str(res), "error", 9000)
                return
            self.toast(_A("Ready: %s - send it to anyone, they don't need Python", "جاهز: %s - أرسله لأي أحد، ما يحتاج بايثون") % os.path.basename(res),
                       "success", 9000, action=(_A("Show", "اعرض"), lambda: self.reveal_in_os(res)))
        self._bg_job(_A("Exporting %s…", "يصدّر %s…") % name, work, done)

    # ---- admin (only the account listed in the server's admins table; every action is checked by the server) ----
    ADMIN_HASH = "c072145b16e5b564c5d76a33616caaa2186a1a0ef9d7831e0a9991b0e685742b"

    def _check_admin(self):
        if not self.cloud.signed_in():
            return

        def ok(v):
            self.cloud.s["admin"] = bool(v)
            self.cloud._save()
        self.cloud.call(lambda: self.cloud._http("POST", "/rest/v1/rpc/is_admin", {}), ok, lambda m: None)

    def open_admin(self):
        if not (self.cloud.signed_in() and self.cloud.s.get("admin")):
            return
        if getattr(self, "_admin_ok", False):
            return self._admin_window()
        th = self.theme
        fam = self.ui_font.cget("family")
        w = tk.Toplevel(self.root)
        bring_front(w, self.root)
        w.title(_A("Admin", "المدير"))
        w.configure(bg=th["bg"], padx=26, pady=22)
        w.resizable(False, False)
        tk.Label(w, text=visual(_A("Admin password", "كلمة مرور المدير")), font=(fam, fs(13), "bold"), bg=th["bg"], fg=th["fg"]).pack()
        e = self._entry(w, th["bg"], "•")
        e.pack(fill="x", ipady=6, pady=(10, 6))
        msg = tk.Label(w, font=(fam, fs(10)), bg=th["bg"], fg=th.get("red", "#ff6b7f"))
        msg.pack()

        def go(ev=None):
            if hashlib.sha256(("legend-admin:" + e.get()).encode("utf-8")).hexdigest() == self.ADMIN_HASH:
                self._admin_ok = True
                self.root.after(10, lambda: (w.destroy(), self._admin_window()))
            else:
                msg.configure(text=visual(_A("Wrong password", "كلمة المرور غلط")))
                e.delete(0, "end")
        e.bind("<Return>", go)
        Btn(w, _A("Open", "افتح"), go, kind="primary", role="bg", height=32, padx=18).pack(pady=(8, 0))
        w.after(150, e.focus_set)

    def _admin_window(self):
        old = getattr(self, "_admin_w", None)
        try:
            if old and old.winfo_exists():
                old.destroy()
        except tk.TclError:
            pass
        th = self.theme
        bg = th["bg"]
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        C = self.cloud
        w = tk.Toplevel(self.root)
        self._admin_w = w
        bring_front(w, self.root)
        w.title(_A("Admin panel", "لوحة المدير"))
        w.configure(bg=bg)
        w.geometry("720x680")
        outer = tk.Frame(w, bg=bg, padx=22, pady=18)
        outer.pack(fill="both", expand=True)
        tk.Label(outer, text=visual(_A("Admin panel", "لوحة المدير")) + "  ·  @" + C.username, font=(fam, fs(17), "bold"),
                 bg=bg, fg=th["accent"], anchor="e" if ar else "w").pack(fill="x")
        tabs = tk.Frame(outer, bg=bg)
        tabs.pack(fill="x", pady=(10, 8))
        body = tk.Frame(outer, bg=bg)
        body.pack(fill="both", expand=True)
        tb = {}

        def clear():
            for c in body.winfo_children():
                c.destroy()

        def note(m):
            clear()
            tk.Label(body, text=visual(m), font=(fam, fs(11)), bg=bg, fg=th.get("muted", th["fg"]), wraplength=620).pack(pady=20)

        def scroller():
            clear()
            sf = ScrollFrame(body, bg) if "ScrollFrame" in globals() else None
            if sf is None:
                f = tk.Frame(body, bg=bg)
                f.pack(fill="both", expand=True)
                return f
            sf.pack(fill="both", expand=True)
            return sf.inner

        def fail(m):
            note(m)

        def overview():
            def ok(s):
                clear()
                grid = tk.Frame(body, bg=bg)
                grid.pack(fill="x")
                items = ((_A("Users", "المستخدمين"), s.get("users")), (_A("New this week", "جدد هالأسبوع"), s.get("new_7d")),
                         (_A("Active this week", "نشطين هالأسبوع"), s.get("active_7d")), (_A("Rooms", "الغرف"), s.get("rooms")),
                         (_A("Friendships", "الصداقات"), s.get("friendships")), (_A("Synced files", "الملفات المتزامنة"), s.get("files")))
                for i, (label, val) in enumerate(items):
                    card = tk.Frame(grid, bg=th.get("panel", bg), padx=16, pady=12)
                    card.grid(row=i // 3, column=i % 3, sticky="nsew", padx=5, pady=5)
                    grid.columnconfigure(i % 3, weight=1)
                    tk.Label(card, text=str(val), font=(fam, fs(22), "bold"), bg=th.get("panel", bg), fg=th["fg"]).pack(anchor="w")
                    tk.Label(card, text=visual(label), font=(fam, fs(10)), bg=th.get("panel", bg), fg=th.get("muted", th["fg"])).pack(anchor="w")
            note(_A("Loading…", "يحمّل…"))
            C.call(lambda: C._http("POST", "/rest/v1/rpc/admin_stats", {}), ok, fail)

        def users():
            def ok(rows):
                f = scroller()
                tk.Label(f, text=visual(_A("%d users", "%d مستخدم") % len(rows)), font=(fam, fs(10)), bg=bg,
                         fg=th.get("muted", th["fg"])).pack(anchor="e" if ar else "w")
                for u in rows:
                    sub = "%s  ·  %s %s" % (u.get("email") or "", _A("joined", "سجّل"), (u.get("created_at") or "")[:10])
                    r = self._acct_row(f, "@%s" % (u.get("username") or "?"), sub)
                    if u["id"] == C.uid:
                        continue

                    def kill(u=u):
                        if not messagebox.askyesno(_A("Delete user", "حذف مستخدم"),
                                                   _A("Delete @%s and everything they own? This can't be undone.",
                                                      "تحذف @%s وكل شي له؟ ما ينرجع.") % (u.get("username") or u.get("email")), parent=w):
                            return
                        C.call(lambda: C._http("POST", "/rest/v1/rpc/admin_delete_user", {"target": u["id"]}),
                               lambda r: (self.toast(_A("Deleted", "انحذف"), "success"), users()), lambda m: self.toast(m, "error"))
                    self._acct_btn(r, _A("Delete", "حذف"), kill)
            note(_A("Loading…", "يحمّل…"))
            C.call(lambda: C._http("POST", "/rest/v1/rpc/admin_users", {}), ok, fail)

        def rooms():
            def work():
                rs = C._http("GET", "/rest/v1/rooms?select=id,name,owner,created_at&order=created_at.desc") or []
                ids = {r["owner"] for r in rs}
                names = {}
                if ids:
                    for p in C._http("GET", "/rest/v1/profiles?id=in.(%s)&select=id,username" % ",".join(ids)) or []:
                        names[p["id"]] = p["username"]
                return rs, names

            def ok(res):
                rs, names = res
                f = scroller()
                if not rs:
                    note(_A("No rooms yet", "ما فيه غرف للحين"))
                    return
                for room in rs:
                    r = self._acct_row(f, room["name"], "@%s  ·  %s" % (names.get(room["owner"], "?"), (room.get("created_at") or "")[:10]))
                    self._acct_btn(r, _A("Open", "افتح"), lambda rm=room: self.open_room({"id": rm["id"], "name": rm["name"]}), "primary")

                    def drop(rm=room):
                        if messagebox.askyesno(_A("Delete room", "حذف غرفة"), _A("Delete the room \"%s\"?", "تحذف غرفة \"%s\"؟") % rm["name"], parent=w):
                            C.call(lambda: C._http("DELETE", "/rest/v1/rooms?id=eq.%s" % rm["id"]), lambda x: rooms(), lambda m: self.toast(m, "error"))
                    self._acct_btn(r, _A("Delete", "حذف"), drop)
            note(_A("Loading…", "يحمّل…"))
            C.call(work, ok, fail)

        def announce():
            clear()
            tk.Label(body, text=visual(_A("Message to everyone - it pops up in every user's app.", "رسالة للكل - تطلع في تطبيق كل المستخدمين.")),
                     font=(fam, fs(11)), bg=bg, fg=th["fg"], anchor="e" if ar else "w").pack(fill="x")
            t = tk.Text(body, height=5, font=(fam, fs(12)), bg=mix(bg, th["fg"], .06), fg=th["fg"], relief="flat", wrap="word",
                        insertbackground=th["accent"], highlightthickness=1, highlightbackground=th.get("border", th["fg"]), padx=10, pady=8)
            t.pack(fill="x", pady=8)
            lst = tk.Frame(body, bg=bg)

            def load():
                C.call(lambda: C._http("GET", "/rest/v1/announcements?select=id,body,created_at&order=id.desc&limit=20") or [], show, fail)

            def show(rows):
                for c in lst.winfo_children():
                    c.destroy()
                for a in rows:
                    r = self._acct_row(lst, a["body"][:70] + ("…" if len(a["body"]) > 70 else ""), (a.get("created_at") or "")[:16].replace("T", " "))
                    self._acct_btn(r, _A("Delete", "حذف"), lambda i=a["id"]: C.call(lambda: C._http("DELETE", "/rest/v1/announcements?id=eq.%s" % i),
                                                                                   lambda x: load(), lambda m: self.toast(m, "error")))

            def send():
                body_ = t.get("1.0", "end").strip()
                if not body_:
                    return
                C.call(lambda: C._http("POST", "/rest/v1/announcements", {"body": body_[:1000], "created_by": C.uid}),
                       lambda r: (t.delete("1.0", "end"), self.toast(_A("Sent to everyone", "انرسلت للكل"), "success"), load()),
                       lambda m: self.toast(m, "error"))
            Btn(body, _A("Send to everyone", "أرسل للكل"), send, kind="primary", role="bg", height=34, padx=16).pack(anchor="w" if ar else "e")
            lst.pack(fill="both", expand=True, pady=(12, 0))
            load()

        def crashes():
            def ok(rows):
                f = scroller()
                if not rows:
                    note(_A("No crash reports. Nice.", "ما فيه تقارير أعطال."))
                    return
                groups = {}
                for r in rows:
                    tr_ = (r.get("trace") or "").strip().splitlines()
                    key = tr_[-1][:140] if tr_ else "?"
                    groups.setdefault(key, []).append(r)
                tk.Label(f, text=visual(_A("%d reports, %d different errors", "%d تقرير، %d خطأ مختلف") % (len(rows), len(groups))),
                         font=(fam, fs(10)), bg=bg, fg=th.get("muted", th["fg"])).pack(anchor="e" if ar else "w")
                for key, rs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
                    builds = sorted({x.get("build") for x in rs if x.get("build")})
                    r = self._acct_row(f, key, "×%d  ·  build %s  ·  %s" % (len(rs), ",".join(map(str, builds[-4:])), (rs[0].get("os") or "")))

                    def view(rs=rs):
                        v = tk.Toplevel(w)
                        bring_front(v, w)
                        v.title(_A("Crash report", "تقرير عطل"))
                        v.geometry("860x520")
                        t = tk.Text(v, font=self.font, bg=th.get("panel", bg), fg=th["fg"], relief="flat", wrap="none", padx=12, pady=10)
                        t.pack(fill="both", expand=True)
                        t.insert("1.0", rs[0].get("trace") or "")

                    def drop(rs=rs):
                        ids = ",".join(str(x["id"]) for x in rs)
                        C.call(lambda: C._http("DELETE", "/rest/v1/crash_reports?id=in.(%s)" % ids), lambda x: crashes(), lambda m: self.toast(m, "error"))
                    self._acct_btn(r, _A("View", "عرض"), view, "primary")
                    self._acct_btn(r, _A("Fixed - delete", "انصلح - احذف"), drop)
            note(_A("Loading…", "يحمّل…"))
            C.call(lambda: C._http("GET", "/rest/v1/crash_reports?select=id,build,os,trace,created_at&order=id.desc&limit=300") or [], ok, fail)

        def chatmod():
            def work():
                rows = C._http("GET", "/rest/v1/community_messages?select=id,user_id,body,created_at&order=id.desc&limit=150") or []
                ids = {r["user_id"] for r in rows}
                names = {}
                if ids:
                    for p in C._http("GET", "/rest/v1/profiles?id=in.(%s)&select=id,username" % ",".join(ids)) or []:
                        names[p["id"]] = p["username"]
                return rows, names

            def ok(res):
                rows, names = res
                f = scroller()
                top_ = tk.Frame(f, bg=bg)
                top_.pack(fill="x", pady=(0, 6))

                def wipe():
                    if messagebox.askyesno(_A("Delete all chat", "حذف كل الدردشة"), _A("Delete every chat message?", "تحذف كل رسائل الدردشة؟"), parent=w):
                        C.call(lambda: C._http("DELETE", "/rest/v1/community_messages?id=gt.0"), lambda x: chatmod(), lambda m: self.toast(m, "error"))
                Btn(top_, _A("Delete all chat", "احذف كل الدردشة"), wipe, kind="danger", role="bg", height=30, padx=12).pack(side="left" if ar else "right")
                if not rows:
                    note(_A("The chat is empty", "الدردشة فاضية"))
                    return
                for m in rows:
                    r = self._acct_row(f, m["body"][:90], "@%s  ·  %s" % (names.get(m["user_id"], "?"), (m.get("created_at") or "")[:16].replace("T", " ")))
                    self._acct_btn(r, _A("Delete", "حذف"), lambda i=m["id"]: C.call(lambda: C._http("DELETE", "/rest/v1/community_messages?id=eq.%d" % i),
                                                                                   lambda x: chatmod(), lambda e: self.toast(e, "error")))
            note(_A("Loading…", "يحمّل…"))
            C.call(work, ok, fail)

        pages = (("overview", _A("Overview", "نظرة عامة"), overview), ("users", _A("Users", "المستخدمين"), users), ("crashes", _A("Crashes", "الأعطال"), crashes),
                 ("chat", _A("Chat", "الدردشة"), chatmod),
                 ("rooms", _A("All rooms", "كل الغرف"), rooms), ("announce", _A("Announcement", "إعلان"), announce))

        def show(k):
            for kk, b in tb.items():
                b.kind = "primary" if kk == k else "outline"
                try:
                    b.retheme()
                except Exception:
                    b.paint()
            dict((p[0], p[2]) for p in pages)[k]()
        for k, label, fn in pages:
            tb[k] = Btn(tabs, label, lambda k=k: show(k), kind="outline", role="bg", height=32, padx=14)
            tb[k].pack(side="right" if ar else "left", padx=(0, 6))
        show("overview")

    # ---- announcements for everyone (works for guests too) ----
    def _check_announcement(self):
        if not Cloud.enabled():
            return
        C = self.cloud

        def work():
            if C.signed_in():
                return C._http("GET", "/rest/v1/announcements?select=id,body,created_at&order=id.desc&limit=1") or []
            req = urllib.request.Request(SUPA_URL + "/rest/v1/announcements?select=id,body,created_at&order=id.desc&limit=1",
                                         headers={"apikey": SUPA_KEY, "Authorization": "Bearer " + SUPA_KEY, "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read() or b"[]")

        def ok(rows):
            if rows and int(rows[0]["id"]) > int(self.cfg.get("ann_seen", 0) or 0):
                a = rows[0]
                self.cfg["ann_seen"] = int(a["id"])
                save_config(self.cfg)
                self._show_announcement(a["body"])
            self.root.after(10 * 60 * 1000, self._check_announcement)
        C.call(work, ok, lambda m: self.root.after(15 * 60 * 1000, self._check_announcement))

    def _show_announcement(self, text):
        th = self.theme
        ar = _LANG[0] == "ar"
        fam = self.ui_font.cget("family")
        panel = th.get("pop", th.get("panel", th["bg"]))
        shade = tk.Frame(self.root, bg=mix(th["bg"], "#000000", .35))
        shade.place(x=0, y=0, relwidth=1, relheight=1)
        card = tk.Frame(shade, bg=panel, highlightthickness=1, highlightbackground=th.get("border", th["fg"]), padx=28, pady=22)
        card.place(relx=.5, rely=.45, anchor="center", width=520)
        tk.Label(card, text=visual(_A("Message from Legend Code", "رسالة من Legend Code")), font=(fam, fs(11), "bold"), bg=panel,
                 fg=th["accent"], anchor="e" if ar else "w").pack(fill="x")
        tk.Label(card, text=visual(text), font=(fam, fs(13)), bg=panel, fg=th["fg"], wraplength=460, justify="right" if ar else "left",
                 anchor="e" if ar else "w").pack(fill="x", pady=(8, 16))
        Btn(card, _A("OK", "تمام"), shade.destroy, kind="primary", role="pop", height=32, padx=20).pack(side="left" if ar else "right")

    # ---- Account window ----
    def open_account(self, tab="friends"):
        old = getattr(self, "_acct", None)
        try:
            if old and old.winfo_exists():
                old.destroy()
        except tk.TclError:
            pass
        th = self.theme
        bg = th["bg"]
        panel = th.get("panel", bg)
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        anchor = "e" if ar else "w"
        w = tk.Toplevel(self.root)
        self._acct = w
        bring_front(w, self.root)
        w.title(_A("Account", "الحساب"))
        w.configure(bg=bg)
        w.geometry("640x680")
        w.minsize(520, 520)
        w.bind("<Escape>", lambda e: w.destroy())
        outer = tk.Frame(w, bg=bg, padx=24, pady=20)
        outer.pack(fill="both", expand=True)
        if not Cloud.enabled():
            tk.Label(outer, text=visual(_A("Accounts aren't available in this build yet.", "الحسابات مو متوفرة في هذي النسخة للحين.")),
                     font=(fam, fs(13)), bg=bg, fg=th["fg"]).pack(pady=40)
            return
        if not self.cloud.signed_in():
            def signed():
                self.cfg["account_choice"] = "cloud"
                save_config(self.cfg)
                self._cloud_start()
                self.open_account(tab)
            self._login_form(outer, bg, signed)
            return
        # header
        head = tk.Frame(outer, bg=bg)
        head.pack(fill="x")
        av = tk.Canvas(head, width=54, height=54, bg=bg, highlightthickness=0)
        av.pack(side="right" if ar else "left")
        av.create_oval(3, 3, 51, 51, fill=th["accent"], outline="")
        av.create_text(27, 27, text=(self.cloud.username[:1] or "?").upper(), fill="#ffffff", font=(fam, fs(18), "bold"))
        who = tk.Frame(head, bg=bg)
        who.pack(side="right" if ar else "left", padx=12)
        tk.Label(who, text="@" + self.cloud.username, font=(fam, fs(15), "bold"), bg=bg, fg=th["fg"], anchor=anchor).pack(fill="x")
        tk.Label(who, text=self.cloud.email, font=(fam, fs(10)), bg=bg, fg=th.get("muted", th["fg"]), anchor=anchor).pack(fill="x")

        def sign_out():
            self.cloud_push_soon(1)
            self.cloud.sign_out()
            self.cfg["account_choice"] = ""
            save_config(self.cfg)
            w.destroy()
            self.toast(_A("Signed out", "سجلت خروج"), "info")
        Btn(head, _A("Sign out", "خروج"), sign_out, kind="outline", role="bg", height=30, padx=12).pack(side="left" if ar else "right")

        def sync_now():
            data = self._sync_data()

            def work():
                got = self.cloud.pull()
                n = self.cloud.push(data)
                got["sent"] = n
                return got
            self.cloud.call(work, lambda g: (self._apply_pulled(g), self.toast(_A("Synced", "تمت المزامنة"), "success")),
                            lambda m: self.toast(m, "error"))
        Btn(head, _A("Sync now", "زامن الحين"), sync_now, kind="ghost", role="bg", height=30, padx=10).pack(side="left" if ar else "right", padx=6)
        note = tk.Frame(outer, bg=panel, padx=12, pady=8)
        note.pack(fill="x", pady=(14, 10))
        tk.Label(note, text=visual(_A("Files in your \"Legend Cloud\" folder move with your account.",
                                      "الملفات اللي في مجلد \"Legend Cloud\" تنتقل مع حسابك.")),
                 font=(fam, fs(10)), bg=panel, fg=th["fg"], anchor=anchor).pack(side="right" if ar else "left")

        def open_dir():
            os.makedirs(CLOUD_DIR, exist_ok=True)
            self.open_recent_folder(CLOUD_DIR)
        Btn(note, _A("Open folder", "افتح المجلد"), open_dir, kind="outline", role="panel", height=28, padx=10).pack(side="left" if ar else "right")

        def clean():
            if not messagebox.askyesno(_A("Clean synced work", "تنظيف الملفات المتزامنة"),
                                       _A("Remove every file in Legend Cloud/Work from your account and this computer? Your original files stay where they are.",
                                          "تحذف كل ملفات Legend Cloud/Work من حسابك ومن هذا الجهاز؟ ملفاتك الأصلية تبقى مكانها."), parent=w):
                return

            def work():
                self.cloud._http("DELETE", "/rest/v1/user_files?user_id=eq.%s&path=like.Work/*" % self.cloud.uid)
                self.cloud.s["sent"] = {k: v for k, v in self.cloud.s.get("sent", {}).items() if not k.startswith("Work/")}
                self.cloud._save()
                shutil.rmtree(os.path.join(CLOUD_DIR, "Work"), ignore_errors=True)
            self.cloud.call(work, lambda r: self.toast(_A("Cleaned", "تنظفت"), "success"), lambda m: self.toast(m, "error"))
        Btn(note, _A("Clean up", "تنظيف"), clean, kind="ghost", role="panel", height=28, padx=8).pack(side="left" if ar else "right", padx=4)
        # tabs
        tabs = tk.Frame(outer, bg=bg)
        tabs.pack(fill="x", pady=(4, 8))
        body = tk.Frame(outer, bg=bg)
        body.pack(fill="both", expand=True)
        st = {"tab": tab}
        tb = {}

        def show(t):
            st["tab"] = t
            for k, b in tb.items():
                b.kind = "primary" if k == t else "outline"
                try:
                    b.retheme()
                except Exception:
                    b.paint()
            for c in body.winfo_children():
                c.destroy()
            (self._acct_friends if t == "friends" else self._acct_rooms)(body)
        for k, label in (("friends", _A("Friends", "الأصدقاء")), ("rooms", _A("Rooms", "الغرف"))):
            tb[k] = Btn(tabs, label, lambda k=k: show(k), kind="outline", role="bg", height=32, padx=16)
            tb[k].pack(side="right" if ar else "left", padx=(0, 6))
        show(tab)

    def _acct_row(self, parent, text, sub=""):
        th = self.theme
        ar = _LANG[0] == "ar"
        panel = th.get("panel", th["bg"])
        fam = self.ui_font.cget("family")
        r = tk.Frame(parent, bg=panel, padx=12, pady=8)
        r.pack(fill="x", pady=3)
        t = tk.Frame(r, bg=panel)
        t.pack(side="right" if ar else "left", fill="x", expand=True)
        tk.Label(t, text=visual(text), font=(fam, fs(12), "bold"), bg=panel, fg=th["fg"], anchor="e" if ar else "w").pack(fill="x")
        if sub:
            tk.Label(t, text=visual(sub), font=(fam, fs(9)), bg=panel, fg=th.get("muted", th["fg"]), anchor="e" if ar else "w").pack(fill="x")
        return r

    def _acct_btn(self, row, text, fn, kind="outline"):
        b = Btn(row, text, fn, kind=kind, role="panel", height=28, padx=10)
        b.pack(side="left" if _LANG[0] == "ar" else "right", padx=3)
        return b

    def _acct_friends(self, body):
        th = self.theme
        bg = th["bg"]
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        add = tk.Frame(body, bg=bg)
        add.pack(fill="x", pady=(0, 10))
        e = self._entry(add, bg)
        e.insert(0, "@")
        lst = tk.Frame(body, bg=bg)
        lst.pack(fill="both", expand=True)

        def reload():
            self.cloud.call(self.cloud.friends, render, lambda m: status(m))

        def status(m):
            for c in lst.winfo_children():
                c.destroy()
            tk.Label(lst, text=visual(m), font=(fam, fs(11)), bg=bg, fg=th.get("muted", th["fg"])).pack(pady=20)

        def act(fn):
            self.cloud.call(fn, lambda r: reload(), lambda m: self.toast(m, "error"))

        def render(rows):
            if not lst.winfo_exists():
                return
            for c in lst.winfo_children():
                c.destroy()
            if not rows:
                status(_A("No friends yet - add one by their username.", "ما عندك أصدقاء للحين - أضف واحد باسم المستخدم حقه."))
                return
            order = sorted(rows, key=lambda f: (f["status"] != "pending" or not f["incoming"], f["status"] != "accepted", f["username"].lower()))
            for f in order:
                if f["status"] == "accepted":
                    sub = _A("Friend", "صديق")
                elif f["incoming"]:
                    sub = _A("Wants to be your friend", "يبي يضيفك")
                else:
                    sub = _A("Request sent", "أرسلت الطلب")
                r = self._acct_row(lst, "%s  @%s" % (f["name"], f["username"]), sub)
                if f["status"] == "pending" and f["incoming"]:
                    self._acct_btn(r, _A("Accept", "قبول"), lambda i=f["id"]: act(lambda: self.cloud.accept_friend(i)), "primary")
                self._acct_btn(r, _A("Remove", "حذف") if f["status"] == "accepted" else _A("Cancel", "إلغاء"),
                               lambda i=f["id"]: act(lambda: self.cloud.remove_friend(i)))

        def do_add(ev=None):
            name = e.get().strip().lstrip("@")
            if not name:
                return

            def ok(res):
                e.delete(0, "end")
                e.insert(0, "@")
                self.toast({"accepted": _A("You are now friends with @%s", "صرت صديق @%s"),
                            "pending": _A("Request to @%s is already waiting", "طلبك لـ @%s ينتظر"),
                            "sent": _A("Friend request sent to @%s", "أرسلت طلب صداقة لـ @%s")}[res] % name, "success")
                reload()
            self.cloud.call(lambda: self.cloud.add_friend(name), ok, lambda m: self.toast(m, "error", 4000))
        Btn(add, _A("Add friend", "أضف صديق"), do_add, kind="primary", role="bg", height=34, padx=14).pack(side="left" if ar else "right", padx=(8, 0))
        e.pack(side="right" if ar else "left", fill="x", expand=True, ipady=6)
        e.bind("<Return>", do_add)
        status(_A("Loading…", "يحمّل…"))
        reload()

    def _acct_rooms(self, body):
        th = self.theme
        bg = th["bg"]
        fam = self.ui_font.cget("family")
        ar = _LANG[0] == "ar"
        jn = tk.Frame(body, bg=bg)
        jn.pack(fill="x", pady=(0, 8))
        je = self._entry(jn, bg)
        je.configure(width=10, justify="center")

        def join(ev=None):
            code = je.get().strip().upper()
            if len(code) >= 4:
                act(lambda: self.cloud._http("POST", "/rest/v1/rpc/join_room", {"code": code}), lambda r: (je.delete(0, "end"), self._enter_room(r)))
        Btn(jn, _A("Join with code", "انضم بالكود"), join, kind="outline", role="bg", height=30, padx=12).pack(side="left" if ar else "right", padx=(8, 0))
        je.pack(side="left" if ar else "right", ipady=4)
        je.bind("<Return>", join)
        tk.Label(jn, text=visual(_A("Got a room code?", "عندك كود غرفة؟")), font=(fam, fs(10)), bg=bg, fg=th.get("muted", th["fg"])).pack(side="left" if ar else "right", padx=8)
        mk = tk.Frame(body, bg=bg)
        mk.pack(fill="x", pady=(0, 10))
        e = self._entry(mk, bg)
        st = {"lang": "python"}
        lst = tk.Frame(body, bg=bg)
        lst.pack(fill="both", expand=True)

        def status(m):
            for c in lst.winfo_children():
                c.destroy()
            tk.Label(lst, text=visual(m), font=(fam, fs(11)), bg=bg, fg=th.get("muted", th["fg"]), wraplength=460).pack(pady=20)

        def reload():
            self.cloud.call(self.cloud.rooms, render, status)

        def act(fn, after=None):
            self.cloud.call(fn, lambda r: (after(r) if after else None, reload()), lambda m: self.toast(m, "error"))

        def invite(room):
            def pick(friends):
                acc = [f for f in friends if f["status"] == "accepted"]
                if not acc:
                    self.toast(_A("Add a friend first, then invite them", "أضف صديق أول وبعدين ادعه"), "warn")
                    return
                items = [("@%s" % f["username"], "", (lambda f=f: act(lambda: self.cloud.invite(room["id"], f["uid"]),
                                                                       lambda r: self.toast(_A("Invited @%s", "دعيت @%s") % f["username"], "success"))))
                         for f in acc]
                try:
                    x, y = self.root.winfo_pointerxy()
                    PopupMenu(self, items, x, y)
                except Exception:
                    act(lambda: self.cloud.invite(room["id"], acc[0]["uid"]))
            self.cloud.call(self.cloud.friends, pick, lambda m: self.toast(m, "error"))

        def members(room):
            self.cloud.call(lambda: self.cloud.room_members(room["id"]),
                            lambda ms: self.toast(_A("Members: ", "الأعضاء: ") + (", ".join("@%s%s" % (n, "" if a else " (?)") for n, a in ms) or "-"),
                                                  "info", 6000), lambda m: self.toast(m, "error"))

        def more(room):
            """Everything else for a room in one small menu, so the row never gets squashed."""
            items = []
            if room.get("join_code") and room["owner"]:
                items.append((_A("Copy the code ", "انسخ الكود ") + room["join_code"], "",
                              lambda: (self.root.clipboard_clear(), self.root.clipboard_append(room["join_code"]),
                                       self.toast(_A("Code copied", "نسخت الكود"), "success"))))
            if room["owner"]:
                items.append((_A("Unlock (let new people join)", "افتحها (يقدر يدخل ناس جدد)") if room.get("locked") else
                              _A("Lock (no new people)", "اقفلها (ما يدخل أحد جديد)"), "",
                              lambda: act(lambda: self.cloud._http("PATCH", "/rest/v1/rooms?id=eq.%s" % room["id"], {"locked": not room.get("locked")}))))
            items.append((_A("Invite a friend", "ادعُ صديق"), "", lambda: invite(room)))
            items.append((_A("Members", "الأعضاء"), "", lambda: members(room)))
            items.append((_A("Delete the room", "احذف الغرفة") if room["owner"] else _A("Leave the room", "اطلع من الغرفة"), "",
                          lambda: messagebox.askyesno(_A("Room", "الغرفة"), _A("Delete \"%s\" for everyone?", "تحذف \"%s\" عند الكل؟") % room["name"]
                                                      if room["owner"] else _A("Leave \"%s\"?", "تطلع من \"%s\"؟") % room["name"], parent=self._acct)
                          and act(lambda: self.cloud.leave_room(room["id"], room["owner"]))))
            x, y = self.root.winfo_pointerxy()
            PopupMenu(self, items, x, y)

        def render(rows):
            if not lst.winfo_exists():
                return
            for c in lst.winfo_children():
                c.destroy()
            if not rows:
                status(_A("No rooms yet. Make one, invite a friend, and code together.", "ما عندك غرف. سوّ غرفة، ادعُ صديقك، واكتبوا كود مع بعض."))
                return
            for room in sorted(rows, key=lambda r: (r["accepted"], r["name"].lower())):
                if not room["accepted"]:
                    r = self._acct_row(lst, room["name"], _A("Invite from @%s", "دعوة من @%s") % (room.get("inviter") or "?"))
                    self._acct_btn(r, _A("Join", "انضم"), lambda rm=room: act(lambda: self.cloud.accept_room(rm["id"]), lambda x: self.open_room(rm)), "primary")
                    self._acct_btn(r, _A("Decline", "رفض"), lambda rm=room: act(lambda: self.cloud.leave_room(rm["id"], False)))
                    continue
                if room.get("kind") == "class":
                    sub = _A("Class", "فصل") + ("  ·  " + _A("code ", "الكود ") + (room.get("join_code") or "-") if room["owner"] else "")
                elif room["owner"]:
                    sub = _A("Your room", "غرفتك") + "  ·  " + _A("code ", "الكود ") + (room.get("join_code") or "-") + \
                        ("  ·  " + _A("locked", "مقفلة") if room.get("locked") else "")
                else:
                    sub = _A("Member", "عضو")
                r = self._acct_row(lst, room["name"], sub)
                if room.get("kind") == "class":
                    self._acct_btn(r, _A("Teach", "ادخل كأستاذ") if room["owner"] else _A("My work", "شغلي"),
                                   lambda rm=room: self.open_teacher(rm) if rm["owner"] else self._enter_room(rm), "primary")
                else:
                    self._acct_btn(r, _A("Open", "افتح"), lambda rm=room: self.open_room(rm), "primary")
                self._acct_btn(r, _A("More", "المزيد"), lambda rm=room: more(rm))

        def create(ev=None):
            name = e.get().strip()
            if not name:
                e.focus_set()
                return
            act(lambda: self.cloud.create_room(name, st["lang"]), lambda rid: e.delete(0, "end"))
        lb = Btn(mk, "Python", lambda: None, kind="outline", role="bg", height=34, padx=10)

        def flip():
            st["lang"] = "cpp" if st["lang"] == "python" else "python"
            lb.set_text("C++" if st["lang"] == "cpp" else "Python")
        lb.cmd = flip
        Btn(mk, _A("Create room", "سوّ غرفة"), create, kind="primary", role="bg", height=34, padx=14).pack(side="left" if ar else "right", padx=(8, 0))
        lb.pack(side="left" if ar else "right", padx=(8, 0))
        e.pack(side="right" if ar else "left", fill="x", expand=True, ipady=6)
        e.bind("<Return>", create)
        status(_A("Loading…", "يحمّل…"))
        reload()

    def open_room(self, room, path=None, label=None):
        for ed in self.editors:
            if getattr(ed, "room", None) and ed.room.rid == room["id"] and ed.room.alive and (path is None or ed.room.path == path):
                self.switch_to(ed)
                return

        def fetch():
            if path is None:
                return self.cloud.room_file(room["id"])
            rows = self.cloud._http("GET", "/rest/v1/room_files?room_id=eq.%s&path=eq.%s&select=path,content,rev" % (room["id"], urllib.parse.quote(path))) or []
            if not rows:
                raise CloudError(_A("That file isn't in the room", "الملف هذا مو موجود في الغرفة"))
            return rows[0]

        def ok(f):
            ed = self.add_editor(None, f["content"], lang=detect_lang(f["path"]))
            ed.text.edit_reset()
            ed.dirty = False
            rs = RoomSession(self, ed, room["id"], room["name"], f["path"], f["rev"], f["content"])
            if label:
                rs.label = label
            self.tabbar.refresh()
            self.update_title()
            self.toast(_A("Room \"%s\" - everyone's edits appear here live", "غرفة \"%s\" - تعديلات الكل تظهر هنا مباشرة") % room["name"], "success", 4000)
        self.cloud.call(fetch, ok, lambda m: self.toast(m, "error"))



class App(AppCloudMixin):
    MENUS = ("File", "Edit", "View", "Run", "AI", "Tools", "Help")

    def __init__(self, safe=False, watchdog=None):
        self._t0 = time.perf_counter()
        self.safe = safe
        self._watchdog = watchdog
        self._log_buf = []
        if IS_WIN:
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LegendCode.App")
            except Exception:
                pass
            try:
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass
        self.root = tk.Tk()
        self.root.withdraw()                        # stay hidden until the window is fully laid out (no half-drawn flash)
        self.root.title(APP)
        try:                                        # window + taskbar icon (embedded PNGs)
            self._icons = [tk.PhotoImage(data=b) for b in LOGO_ICON_B64]
            self.root.iconphoto(True, *self._icons)
        except Exception:
            pass
        self.cfg = load_config()
        register_custom_themes(self.cfg)
        self._prev_build = self.cfg.get("seen_build", 0 if os.path.exists(CONFIG_PATH) else None)   # None = first start ever
        self.cfg["seen_build"] = APP_BUILD
        if safe:
            if os.path.exists(SESSION_PATH):             # keep the last session safe: it can be restored from Settings > Advanced
                try:
                    shutil.copy(SESSION_PATH, SESSION_PATH + ".prev")
                except OSError:
                    pass
            self.cfg.update(panel_open=False, ai_open=False, animations=False)
        self.ai = AIClient(self.cfg)
        self.ai_q = queue.Queue()
        self.ai_jobs = {}
        self.ai_rid = 0
        self.theme_name = self.cfg["theme"]
        self.theme = make_theme(self.cfg)
        _CUR["theme"] = self.theme
        self.root.geometry(sane_geometry(self.cfg.get("geometry"), self.root.winfo_screenwidth(), self.root.winfo_screenheight()))
        self.root.minsize(980, 560)
        self._make_fonts()
        self.editors = []
        self.cur = None
        self.home_visible = False
        self.popup = None
        self.menu_name = None
        self.runner = Runner()
        self.untitled_count = 0
        self.tmp_map = {}
        self.run_errors = {}
        self.last_run = None
        self.phase = "run"
        self.run_started = False
        self.diags_run, self.diags_syntax, self._diag_keys = [], {}, set()
        self._prob_job = None
        self._poll_job = None
        self._last_save_tick = time.time()
        self._backup_hash = None
        self._run_n = 0
        self.settings_win = None
        os.makedirs(TMP, exist_ok=True)
        self.unbuf_h = os.path.join(TMP, "ide_unbuf.h")
        try:
            with open(self.unbuf_h, "w") as f:
                f.write("#include <stdio.h>\n#if defined(__GNUC__)\nstatic void __attribute__((constructor)) "
                        "ide_unbuffer_stdout(void){ setvbuf(stdout, NULL, _IONBF, 0); }\n#endif\n")
        except Exception:
            pass
        self.root.report_callback_exception = self._on_exc
        self.style = ttk.Style(self.root)
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass
        self.anim = Anim(self.root, self.cfg, on_error=self._on_exc)
        ANIM[0] = self.anim
        self._want = {}
        self._instant = False
        self.anim.force_off = bool(safe)
        set_shape(self.cfg)
        set_lang(self.cfg)
        self.toasts = Toasts(self)
        self.cloud = Cloud(self)
        self.themed = []          # widgets with a retheme() method
        self.roles = []           # (widget, bg-role, fg-role-or-None) simple colour roles
        self._build()
        self.apply_theme()
        self.root.protocol("WM_DELETE_WINDOW", self.on_quit)
        if IS_MAC:                                              # Cmd+Q and Cmd+, in the standard Mac places
            try:
                self.root.createcommand("::tk::mac::Quit", self.on_quit)
                self.root.createcommand("::tk::mac::ShowPreferences", lambda: self.open_settings())
            except tk.TclError:
                pass
        self.root.bind_all("<Button-1>", self._global_click, add="+")
        self._fullscreen = False
        self.root.update_idletasks()
        self._show_main()
        if self.cfg.get("fullscreen_start") and not safe:
            self.root.after(120, lambda: self.toggle_fullscreen(True))
        self.root.after(1, self._boot_stage2)                   # the heavy parts run AFTER the window is on screen

    # ---- start-up stages -------------------------------------------------------
    def _show_main(self):
        try:
            self.root.deiconify()
            if self.anim.on and not self.safe:
                self.root.attributes("-alpha", 0.0)
                target = self.window_alpha()
                tween(("main-fade",), 240, lambda p: self.root.attributes("-alpha", target * p), ease=ease_out)
            else:
                self.root.attributes("-alpha", self.window_alpha())
        except tk.TclError:
            pass

    def window_alpha(self):
        return max(0.6, min(1.0, int(self.cfg.get("opacity", 100)) / 100.0)) if (self.cfg.get("glass") and not self.cfg.get("lite")) else 1.0

    def _boot_stage2(self):
        try:
            self._restore_session()
        except Exception:
            self._on_exc(*sys.exc_info())          # never fail to open just because the last session is odd
            try:
                if not self.editors:
                    self.show_home()
            except Exception:
                pass
        self.ai.refresh_probe(force=True)
        self._kick_poll()
        self.root.after(6000, self._maint_tick)
        self.root.after(1500, self._slow_tick)
        self.root.after(300, self._boot_stage3)

    def _boot_stage3(self):
        boot_end()
        if self._watchdog is not None:
            self._watchdog.set()
        ms = (time.perf_counter() - self._t0) * 1000
        self._startup_ms = ms
        self.log("Started in %.0f ms%s" % (ms, " (safe mode)" if self.safe else ""))
        if self.safe:
            self.toast(tr("Started in safe mode: the last start did not finish. Your files are untouched."), "warn", 6000)
        elif not (self.cfg.get("user_name") or "").strip() and not self.cfg.get("name_asked"):
            self._start_sequence(self._ask_name)
        else:
            self._start_sequence(self._greet)
        self.root.after(1200, self._offer_shortcut)
        self.root.after(8000, self._update_check)
        if not self.safe:
            self.root.after(3500, self._whats_new_check)
        demo = os.environ.get("LEGEND_SHOTS")                 # screenshot automation for the download page (off unless set)
        if demo and os.path.isfile(demo):
            self.root.after(2500, lambda: exec(open(demo, encoding="utf-8").read(), {"app": self, "ns": globals()}))

    def _ask_name(self):
        """First launch: 'What's your name?' on a calm card over the window. Saved once; changeable in Settings > General."""
        th, ar = self.theme, self.cfg.get("ui_lang") == "ar"
        try:
            ov = tk.Frame(self.host, bg=th["bg"])
            ov.place(relx=0, rely=0, relwidth=1, relheight=1)
            tk.Misc.tkraise(ov)
        except tk.TclError:
            return
        card = tk.Frame(ov, bg=th.get("panel", th["bg"]), highlightthickness=1, highlightbackground=th.get("border", th["fg"]), padx=36, pady=28)
        card.place(relx=.5, rely=.46, anchor="center")
        fam = self.ui_font.cget("family")
        tk.Label(card, text=visual(tr("Welcome to Legend Code")), font=(fam, fs(20), "bold"), bg=card["bg"], fg=th["fg"]).pack()
        tk.Label(card, text=visual(tr("What's your name?")), font=(fam, fs(12)), bg=card["bg"], fg=th.get("muted", th["fg"])).pack(pady=(6, 14))
        var = tk.StringVar()
        ent = tk.Entry(card, textvariable=var, font=(fam, fs(13)), width=24, justify="center", relief="flat",
                       bg=th.get("input", th["bg"]), fg=th["fg"], insertbackground=th["fg"], highlightthickness=1,
                       highlightcolor=th["accent"], highlightbackground=th.get("border", th["fg"]))
        ent.pack(ipady=6)
        msg = tk.Label(card, text="", font=(fam, fs(10)), bg=card["bg"], fg=ACCENTS["rose"])
        msg.pack(pady=(6, 0))

        def go(e=None):
            name = " ".join(var.get().split())[:40]
            if not name:
                msg.configure(text=visual(tr("Please type your name")))
                return "break"
            self.cfg["user_name"], self.cfg["name_asked"] = name, True
            save_config(self.cfg)
            ov.destroy()
            self._greet()
            return "break"

        def later():
            self.cfg["name_asked"] = True
            ov.destroy()
            self._greet()
        row = tk.Frame(card, bg=card["bg"])
        row.pack(pady=(14, 0))
        tk.Button(row, text=tr("Continue"), command=go, relief="flat", bg=th["accent"], fg="#ffffff", activebackground=th["accent"],
                  font=(fam, fs(11), "bold"), padx=18, pady=4, cursor="hand2").pack(side="right" if ar else "left")
        tk.Button(row, text=tr("Later"), command=later, relief="flat", bg=card["bg"], fg=th.get("muted", th["fg"]), activebackground=card["bg"],
                  font=(fam, fs(11)), padx=12, pady=4, cursor="hand2").pack(side="left" if ar else "right", padx=8)
        ent.bind("<Return>", go)
        ent.focus_set()

    def _greet(self):
        """Apple-style hello: the word writes itself in the middle of the window, holds, then dissolves. Never blocks."""
        if not self.cfg.get("greeting", True):
            return
        name = " ".join((self.cfg.get("user_name") or "").split())[:40]
        if self.cfg.get("ui_lang") == "ar":
            word = "مرحبًا، %s" % name if name else "مرحبًا"
        else:
            word = "hello, %s" % name if name else "hello"
        per = word.isascii()
        th = self.theme
        try:
            host = self.host
            c = tk.Canvas(host, highlightthickness=0, bd=0, bg=th["bg"])
            c.place(relx=0, rely=0, relwidth=1, relheight=1)
            tk.Misc.tkraise(c)                      # Canvas.lift() means 'raise a canvas item', not the widget
        except tk.TclError:
            return
        fam = self.ui_font.cget("family")
        f = tkfont.Font(family=fam, size=(54 if len(word) < 9 else 44) if IS_MAC else (64 if len(word) < 9 else 52),
                        weight="normal", slant="italic" if (per and not IS_MAC) else "roman")
        cols = [ACCENTS["orange"], ACCENTS["rose"], ACCENTS["violet"], ACCENTS["blue"], ACCENTS["cyan"], ACCENTS["green"]]
        if IS_MAC:                                  # Mac: one clean word (per-letter drawing spaces letters oddly there)
            per = False
        letters = list(word) if per else [word]
        def frame(p):
            if not c.winfo_exists():
                return
            c.delete("all")
            w, h = max(c.winfo_width(), 200), max(c.winfo_height(), 200)
            txt = visual(word)
            total = f.measure(txt)
            x = (w - total) / 2
            n = len(letters)
            for i, ch in enumerate(letters if per else [txt]):
                start, span_ = i / (n + 1.5), 2.5 / (n + 1.5)
                q = max(0.0, min(1.0, (p - start) / span_))
                q = ease_out_expo(q)
                col = mix(th["bg"], cols[i % len(cols)] if per else th["accent"], q)
                c.create_text(x, h / 2 + 18 * (1 - q), text=ch, anchor="w", fill=col, font=f)
                x += f.measure(ch)
        def fade_out():
            def step(p):
                if not c.winfo_exists():
                    return
                for it in c.find_all():
                    pass
                c.configure(bg=th["bg"])
                if p >= 1:
                    c.destroy()
                else:
                    c.move("all", 0, -0.6)
                    for it in c.find_all():
                        try:
                            c.itemconfigure(it, fill=mix(c.itemcget(it, "fill"), th["bg"], .18))
                        except tk.TclError:
                            pass
            tween(("hello-out",), 520, step, lambda: c.winfo_exists() and c.destroy(), ease=ease_in_out)
        tween(("hello",), 1500, frame, lambda: self.root.after(450, fade_out), ease=lambda p: p)
        c.bind("<Button-1>", lambda e: c.destroy())

    # ---- lazily built panels (the window opens first; heavy panels are created when first needed) -------
    def _lz(self, name, factory):
        k = "_L_" + name
        o = self.__dict__.get(k)
        if o is None:
            o = factory()
            self.__dict__[k] = o
            try:
                o.retheme()
            except Exception:
                self._on_exc(*sys.exc_info())
        return o

    def _built(self, name):
        return ("_L_" + name) in self.__dict__

    @property
    def bottom(self):
        return self._lz("bottom", self._make_bottom)

    @property
    def ai_panel(self):
        return self._lz("ai_panel", lambda: AIPanel(self.main, self))

    @property
    def search(self):
        return self._lz("search", self._make_search)

    @property
    def runview(self):
        return self._lz("runview", lambda: RunView(self.sidebar, self))

    @property
    def stdin(self):
        return self.bottom.stdin

    @property
    def stdin_var(self):
        return self.bottom.stdin_var

    def _make_bottom(self):
        b = BottomPanel(self.center, self)
        self.bind_shortcuts(b.stdin)
        for t, tag in self._log_buf:
            b.debug.append(t, tag)
        self._log_buf = []
        tab = self.cfg.get("panel_tab", "Terminal")
        if tab in BottomPanel.TABS:
            b.show_tab(tab)
        self.root.after_idle(self.refresh_problems)
        return b

    def _make_search(self):
        sv = SearchView(self.sidebar, self)
        self.bind_shortcuts(sv.entry)
        return sv

    # ---- fonts ------------------------------------------------------------
    def _make_fonts(self):
        fams = set(tkfont.families())
        ui_fam = next((f for f in ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "Noto Sans", "DejaVu Sans") if f in fams), "TkDefaultFont")
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            try:
                tkfont.nametofont(name).configure(family=ui_fam, size=fs(10))
            except tk.TclError:
                pass
        self.mono_choices = [f for f in ("Cascadia Code", "Cascadia Mono", "JetBrains Mono", "Fira Code", "Consolas", "SF Mono", "Menlo",
                                         "Source Code Pro", "DejaVu Sans Mono", "Liberation Mono", "Courier New") if f in fams]
        fam = self.cfg.get("font_family") if self.cfg.get("font_family") in fams else (self.mono_choices[0] if self.mono_choices else "TkFixedFont")
        size = int(self.cfg.get("font_size", 13))
        self.font = tkfont.Font(family=fam, size=size)
        self.font_i = tkfont.Font(family=fam, size=size, slant="italic")
        self.ui_font = tkfont.Font(family=ui_fam, size=fs(10))
        self.ui_bold = tkfont.Font(family=ui_fam, size=fs(10), weight="bold")

    def set_font(self, family=None, size=None):
        if family is not None:
            self.cfg["font_family"] = family
            fam = family if family else (self.mono_choices[0] if self.mono_choices else "TkFixedFont")
            self.font.configure(family=fam)
            self.font_i.configure(family=fam)
        if size is not None:
            self.cfg["font_size"] = size
            self.font.configure(size=size)
            self.font_i.configure(size=size)
        for ed in self.editors:
            ed.apply_settings()
        self.ai_panel.retheme()

    # ---- error handling -------------------------------------------------------
    def _on_exc(self, exc, val, tb):
        msg = "".join(traceback.format_exception(exc, val, tb))
        try:
            with open(CRASH_LOG, "a", encoding="utf-8") as f:
                f.write("\n--- %s ---\n%s" % (time.ctime(), msg))
        except Exception:
            pass
        try:
            self.log("Internal error (details in %s)" % CRASH_LOG, "err")
            self.set_status("⚠ Internal error - details saved to " + CRASH_LOG)
        except Exception:
            pass

    # ---- small helpers used everywhere -----------------------------------------
    def toast(self, text, kind="info", ms=2600, action=None):
        try:
            self.toasts.show(text, kind, ms, action)
        except Exception:
            pass

    def log(self, text, tag="out"):
        """Write a line to the Debug Console (buffered until the console exists)."""
        line = "[%s] %s\n" % (time.strftime("%H:%M:%S"), text)
        if self._built("bottom"):
            try:
                self.bottom.debug.append(line, tag)
            except Exception:
                pass
        else:
            self._log_buf = (self._log_buf + [(line, tag)])[-200:]

    def copy_text(self, text, msg="Copied"):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.toast(msg, "success", 1400)
        except Exception:
            pass

    def reveal_in_os(self, path):
        try:
            if IS_WIN:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)] if os.path.isfile(path) else ["explorer", os.path.normpath(path)])
            elif IS_MAC:
                subprocess.Popen(["open", "-R", path] if os.path.isfile(path) else ["open", path])
            else:
                subprocess.Popen(["xdg-open", path if os.path.isdir(path) else os.path.dirname(path)])
        except Exception as e:
            self.toast("Could not open the file manager: %s" % e, "error")

    def close_popup(self):
        if self.popup:
            self.popup.close()
        self.popup = None
        self.menu_name = None

    def _global_click(self, e):
        p = self.popup
        if not p:
            return
        try:
            if e.widget.winfo_toplevel() is p.w or getattr(e.widget, "_menu_trigger", False):
                return
        except Exception:
            pass
        self.close_popup()

    # ---- UI construction ---------------------------------------------------------
    def _reg(self, w, bg, fg=None):
        self.roles.append((w, bg, fg))
        return w

    def _build(self):
        r = self.root
        f, fb = self.ui_font, self.ui_bold
        # --- top bar -----------------------------------------------------------------
        self.topbar = self._reg(tk.Frame(r), "bar")
        self.topbar.pack(side="top", fill="x")
        self.status = self._reg(tk.Frame(r), "bar")
        self.status.pack(side="bottom", fill="x")
        self.body = self._reg(tk.Frame(r), "act")
        self.body.pack(fill="both", expand=True)

        self.logo = tk.Canvas(self.topbar, width=34, height=34, highlightthickness=0, bd=0, cursor="hand2")
        self.logo.pack(side="left", padx=(12, 4), pady=8)
        self.logo.bind("<Button-1>", lambda e: self.show_home())
        Tooltip(self.logo, "Home")
        self.brand = TLabel(self.topbar, text="Legend", font=(self.ui_font.cget("family"), fs(12), "bold"), padx=0, cursor="hand2")
        self.brand.pack(side="left")
        self.brand2 = TLabel(self.topbar, text="Code", font=(self.ui_font.cget("family"), fs(12)), padx=4, cursor="hand2")
        self.brand2.pack(side="left", padx=(0, 10))
        for w in (self.brand, self.brand2):
            w.bind("<Button-1>", lambda e: self.show_home())
        self.menu_chips = {}
        for name in self.MENUS:
            c = Chip(self.topbar, name, None, role="bar", font=f, padx=10, pady=5, fg="fg")
            c.cmd = lambda n=name, c=c: self.open_menu(n, c)
            c.configure(cursor="hand2")
            c._menu_trigger = True
            c.bind("<Enter>", lambda e, n=name, c=c: self._menu_hover(n, c), add="+")
            c.pack(side="left")
            self.menu_chips[name] = c
        self.sep1 = self._reg(tk.Frame(self.topbar, width=1, height=22), "border")
        self.sep1.pack(side="left", padx=10, pady=14)
        self.tb_btns = []
        for icon, tip, cmd in (("newfile", "New file (Ctrl+N)", self.new_file), ("open", "Open file (Ctrl+O)", self.open_file),
                               ("save", "Save (Ctrl+S)", self.save)):
            b = IconButton(self.topbar, icon, cmd, tip, size=32, role="bar", isize=8)
            b.pack(side="left", padx=1, pady=9)
            self.tb_btns.append(b)
        self.sep2 = self._reg(tk.Frame(self.topbar, width=1, height=22), "border")
        self.sep2.pack(side="left", padx=10, pady=14)
        self.run_btn = Btn(self.topbar, "Run", self.run_current, icon="run", kind="success", role="bar", height=32, padx=14, tip="Run (F5 or Ctrl+R)")
        self.run_btn.pack(side="left", pady=9)
        self.stop_btn = Btn(self.topbar, "Stop", self.stop_run, icon="stop", kind="danger", role="bar", height=32, padx=12, tip="Stop (Shift+F5 or Ctrl+.)")
        self.stop_btn.pack(side="left", padx=(6, 0), pady=9)
        self.stop_btn.set_enabled(False)
        self.build_btn = Btn(self.topbar, "Build", lambda: self.run_current(build_only=True), icon="build", kind="outline", role="bar",
                             height=32, padx=12, tip="Build / check only (F7)")
        self.build_btn.pack(side="left", padx=(6, 0), pady=9)
        self.engine_btn = Btn(self.topbar, "Game Engine", lambda: self.open_engine(), kind="ai", role="bar", height=32, padx=12,
                              tip="Legend Engine - make 2D games")
        self.engine_btn.pack(side="left", padx=(10, 0), pady=9)
        # right side first, so it keeps its room when the window is narrow
        self.ai_btn = Btn(self.topbar, "Ask AI", self.toggle_ai, icon="ai", kind="ai", role="bar", height=32, padx=12, tip="Assistant (Ctrl+L)")
        self.ai_btn.pack(side="right", padx=(6, 12), pady=9)
        self.gear_btn = IconButton(self.topbar, "gear", lambda: self.open_settings(), "Settings (Ctrl+,)", size=32, role="bar", isize=8)
        self.gear_btn.pack(side="right", pady=9)
        self.pill = TLabel(self.topbar, text=K("Search commands…        Ctrl+Shift+P"), font=f, cursor="hand2", pady=6, bd=0,
                             highlightthickness=1)
        self.pill.pack(side="left", fill="x", expand=True, padx=16, pady=9)
        self.pill.bind("<Button-1>", lambda e: self.palette())
        self.themed += [self.run_btn, self.stop_btn, self.build_btn, self.ai_btn, self.gear_btn] + self.tb_btns + list(self.menu_chips.values())

        # --- activity bar ----------------------------------------------------------------
        self.act = self._reg(tk.Frame(self.body, width=48), "act")
        self.act.pack(side="left", fill="y")
        self.act.pack_propagate(False)
        self.act_btns = {}
        for key, icon, tip, cmd in (("explorer", "files", "Explorer (Ctrl+Shift+E)", lambda: self.activity("explorer")),
                                    ("search", "search", "Search (Ctrl+Shift+F)", lambda: self.activity("search")),
                                    ("run", "run", "Run & Build", lambda: self.activity("run"))):
            b = IconButton(self.act, icon, cmd, tip, size=48, role="act", isize=10, side="right", mark=True, hue=HUES.get({"files": "files", "search": "search", "run": "run"}[icon]))
            b.pack(side="top")
            self.act_btns[key] = b
        self.act_ai = IconButton(self.act, "ai", self.toggle_ai, "Assistant (Ctrl+L)", size=48, role="act", isize=10, side="right", mark=True, hue=HUES["ai"])
        self.act_ai.pack(side="top")
        self.act_set = IconButton(self.act, "gear", lambda: self.open_settings(), "Settings", size=48, role="act", isize=10, side="right", hue=HUES["gear"])
        self.act_set.pack(side="bottom")
        self.act_home = IconButton(self.act, "home", self.show_home, "Home", size=48, role="act", isize=10, side="right", hue=HUES["home"])
        self.act_home.pack(side="bottom")
        self.themed += list(self.act_btns.values()) + [self.act_ai, self.act_set, self.act_home]

        # --- main layout ---------------------------------------------------------------------
        self.main = tk.PanedWindow(self.body, orient="horizontal", sashwidth=4, bd=0, sashrelief="flat", opaqueresize=True)
        self.main.pack(side="left", fill="both", expand=True)
        self.sidebar = tk.Frame(self.main)
        self.explorer = Explorer(self.sidebar, self)
        self.view = None
        self._cv = None
        self.center = tk.PanedWindow(self.main, orient="vertical", sashwidth=4, bd=0, sashrelief="flat", opaqueresize=True)
        self.main.add(self.center, stretch="always", minsize=420)
        self.top = tk.Frame(self.center)
        self.tabbar = TabStrip(self.top, self)
        self.tabbar.pack(side="top", fill="x")
        self.findbar = FindBar(self.top, self)
        self.host = tk.Frame(self.top)
        self.host.pack(fill="both", expand=True)
        self.welcome = WelcomePage(self.host, self)
        self.center.add(self.top, stretch="always", minsize=170)

        # --- status bar --------------------------------------------------------------------------
        self.st_state = Chip(self.status, "●  Ready", None, role="bar", font=fb, padx=12, pady=4, fg="green")
        self.st_state.pack(side="left")
        self.st_prob = Chip(self.status, "✖ 0   ▲ 0", lambda: self.show_panel(True, "Problems"), role="bar", font=f, padx=10, pady=4, tip="Problems")
        self.st_prob.pack(side="left")
        self.st_msg = TLabel(self.status, text="", anchor="w", font=f, padx=10)
        self.st_msg.pack(side="left", fill="x", expand=True)
        self.st_ai = Chip(self.status, "", lambda: self.open_settings("AI"), role="bar", font=f, padx=10, pady=4, tip="AI provider")
        self.st_ai.pack(side="right")
        self.st_credit = Chip(self.status, "© حسان · MATRIX", self.show_about, role="bar", font=f, padx=10, pady=4, tip="About Legend Code")
        self.st_credit.pack(side="right")
        self.st_tool = Chip(self.status, "", lambda: self.open_settings("C/C++"), role="bar", font=f, padx=10, pady=4, tip="Compilers found on this PC")
        self.st_tool.pack(side="right")
        self.st_lang = Chip(self.status, "Python", None, role="bar", font=f, padx=10, pady=4, tip="Language mode")
        self.st_lang.cmd = self._lang_menu
        self.st_lang._menu_trigger = True
        self.st_lang.configure(cursor="hand2")
        self.st_lang.pack(side="right")
        self.st_enc = Chip(self.status, "UTF-8", None, role="bar", font=f, padx=8, pady=4)
        self.st_enc.pack(side="right")
        self.st_spaces = Chip(self.status, "Spaces: 4", lambda: self.open_settings("Editor"), role="bar", font=f, padx=8, pady=4, tip="Indentation")
        self.st_spaces.pack(side="right")
        self.st_pos = Chip(self.status, "", None, role="bar", font=f, padx=10, pady=4)
        self.st_pos.pack(side="right")
        self.st_syn = Chip(self.status, "", None, role="bar", font=f, padx=8, pady=4)
        self.st_syn.pack(side="right")
        self.themed += [self.st_state, self.st_prob, self.st_ai, self.st_tool, self.st_lang, self.st_enc, self.st_spaces, self.st_pos, self.st_syn]

        self.bind_shortcuts(self.root)

    # ---- theme -------------------------------------------------------------------------------
    def apply_theme(self, light=False):
        th = self.theme
        _CUR["theme"] = th
        self.root.configure(bg=th["act"])
        st = self.style
        for orient, side in (("Vertical", "ns"), ("Horizontal", "ew")):
            name = "Legend.%s.TScrollbar" % orient
            st.configure(name, background=mix(th["panel2"], th["fg"], .12), troughcolor=th["bg"], bordercolor=th["bg"],
                         lightcolor=mix(th["panel2"], th["fg"], .12), darkcolor=mix(th["panel2"], th["fg"], .12),
                         arrowcolor=th["bg"], gripcount=0, relief="flat", borderwidth=0, width=11)
            st.map(name, background=[("pressed", th["accent"]), ("active", mix(th["panel2"], th["fg"], .28))])
            try:
                st.layout(name, [("%s.Scrollbar.trough" % orient, {"sticky": side, "children": [
                    ("%s.Scrollbar.thumb" % orient, {"expand": "1", "sticky": "nswe"})]})])
            except tk.TclError:
                pass
        for name, bg in (("Legend.Treeview", th["side"]), ("Legend.Panel.Treeview", th["panel"])):
            st.configure(name, background=bg, fieldbackground=bg, foreground=th["fg"], borderwidth=0, rowheight=26, relief="flat",
                         font=self.ui_font)
            st.map(name, background=[("selected", mix(bg, th["accent"], .22))], foreground=[("selected", th["fg"])])
            try:
                st.layout(name, [("Treeview.treearea", {"sticky": "nswe"})])
                st.layout(name + ".Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
                    ("Treeitem.image", {"side": "left", "sticky": ""}), ("Treeitem.text", {"side": "left", "sticky": ""})]})])
            except tk.TclError:
                pass
        for w, bg, fg in self.roles:
            try:
                w.configure(bg=th[bg])
                if fg:
                    w.configure(fg=th[fg])
            except tk.TclError:
                pass
        self.main.configure(bg=th["act"])
        self.center.configure(bg=th["act"])
        self.sidebar.configure(bg=th["side"])
        self.top.configure(bg=th["bg"])
        self.host.configure(bg=th["bg"])
        self.logo.configure(bg=th["bar"])
        self.logo.delete("all")
        draw_logo(self.logo, 17, 17, 13)
        self.brand.configure(bg=th["bar"], fg=th["fg"])
        self.brand2.configure(bg=th["bar"], fg=th["accent"])
        self.pill.configure(bg=th["panel2"], fg=th["muted"], highlightbackground=th["border"], highlightcolor=th["border"])
        self.st_msg.configure(bg=th["bar"], fg=th["muted"])
        lazy = [self.__dict__[k] for k in ("_L_search", "_L_runview", "_L_ai_panel", "_L_bottom") if k in self.__dict__]
        for w in list(self.themed) + list(self.editors) + [self.explorer, self.findbar, self.tabbar, self.welcome] + lazy:
            if light and w in (self.explorer, self.welcome):
                continue                      # heavy to rebuild: only on the final frame of a cross-fade
            try:
                w.retheme() if hasattr(w, "retheme") else w.apply_theme()
            except Exception:
                self._on_exc(*sys.exc_info())
        self._paint_activity()
        self.update_status()

    def restyle(self, animate=True):
        """Apply a changed theme / accent / colourful / glass / shape setting. The window dips its opacity, swaps the
        colours once and comes back - one cheap, smooth cross-fade instead of re-colouring every widget on every frame."""
        set_shape(self.cfg)
        new = make_theme(self.cfg)
        self.theme_name = self.cfg["theme"]
        target = self.window_alpha()

        def swap():
            self.theme = new
            _CUR["theme"] = new
            self.apply_theme()

        def alpha(v):
            try:
                self.root.attributes("-alpha", max(0.0, min(1.0, v)))
            except tk.TclError:
                pass
        if not (animate and self.anim.on):
            swap()
            alpha(target)
            return
        low = target * 0.55
        tween(("restyle",), 150, lambda p: alpha(target + (low - target) * p), lambda: (swap(), tween(("restyle",), 260, lambda p: alpha(low + (target - low) * p), ease=ease_out)), ease=ease_in)

    def set_theme(self, name):
        name = THEME_ALIAS.get(name, name)
        if name not in THEMES:
            return
        self.cfg["theme"] = name
        self.restyle()
        save_config(self.cfg)
        self.toast(tr("Theme") + ": " + name, "info", 1500)

    def next_theme(self):
        i = THEME_ORDER.index(self.theme_name) if self.theme_name in THEME_ORDER else 0
        self.set_theme(THEME_ORDER[(i + 1) % len(THEME_ORDER)])

    def zoom(self, d):
        size = int(self.font.cget("size"))
        size = int(DEFAULTS["font_size"]) if d == 0 else max(7, min(40, size + d))
        self.set_font(size=size)

    # ---- menus ---------------------------------------------------------------------------------
    def _menu_hover(self, name, chip):
        if self.popup and self.menu_name and self.menu_name != name:
            self.open_menu(name, chip)
            return
        if not self.popup:                       # hover to open: a short pause so passing over the bar doesn't pop menus
            self._menu_hover_job = self.root.after(140, lambda: self._menu_hover_open(name, chip))

    def open_engine(self):
        eng = getattr(self, "_engine", None)
        if eng is None:
            eng = self._engine = EngineView(self)
        try:
            b = self.engine_btn
            origin = (b.winfo_rootx() - self.root.winfo_rootx() + b.winfo_width() // 2, b.winfo_rooty() - self.root.winfo_rooty() + b.winfo_height() // 2)
        except (tk.TclError, AttributeError):
            origin = None
        eng.open(origin)

    def open_academy(self):
        a = getattr(self, "_academy", None)
        try:
            if a and a.w.winfo_exists():
                a.w.deiconify()
                a.w.lift()
                return
        except tk.TclError:
            pass
        self._academy = AcademyWindow(self)

    def show_about(self):
        th = self.theme
        w = tk.Toplevel(self.root)
        w.title(tr("About Legend Code"))
        w.configure(bg=th["bg"])
        w.transient(self.root)
        w.resizable(False, False)
        fam = self.ui_font.cget("family")
        tk.Label(w, text="Legend Code", font=(fam, fs(24), "bold"), bg=th["bg"], fg=th["accent"]).pack(padx=40, pady=(28, 2))
        tk.Label(w, text="%s · build %d" % (VERSION, APP_BUILD), font=(fam, fs(10)), bg=th["bg"], fg=th.get("muted", th["fg"])).pack()
        tk.Label(w, text=visual("صُنع بواسطة حسان") + "  ·  MATRIX", font=(fam, fs(13)), bg=th["bg"], fg=th["fg"]).pack(pady=(16, 2))
        tk.Label(w, text=visual(_A("Tested by Rayan X", "تم تجربته من ريان X")), font=(fam, fs(11)), bg=th["bg"], fg=th.get("muted", th["fg"])).pack(pady=(0, 4))
        tk.Label(w, text="© 2026 MATRIX5578 — github.com/MATRIX5578/legend-code", font=(fam, fs(9)), bg=th["bg"], fg=th.get("muted", th["fg"])).pack(pady=(0, 18))
        Btn(w, "OK", w.destroy, kind="primary", role="bg", height=28, padx=18).pack(pady=(0, 22))
        w.bind("<Escape>", lambda e: w.destroy())
        self.root.update_idletasks()
        w.update_idletasks()
        w.geometry("+%d+%d" % (self.root.winfo_rootx() + (self.root.winfo_width() - w.winfo_reqwidth()) // 2,
                               self.root.winfo_rooty() + (self.root.winfo_height() - w.winfo_reqheight()) // 3))

    def _whats_new_check(self):
        """Once after the app updated itself: a quiet toast with a link to what changed. Never on a first install."""
        prev = getattr(self, "_prev_build", None)
        save_config(self.cfg)                 # the "Enhanced Update" card (AppCloudMixin._whats_new) shows the news now

    def show_whats_new(self):
        return self._whats_new(True)

    def _old_show_whats_new(self):
        th, ar = self.theme, self.cfg.get("ui_lang") == "ar"
        lines = WHATS_NEW.get("ar" if ar else "en") or WHATS_NEW.get("en") or []
        w = tk.Toplevel(self.root)
        w.title(tr("What's New"))
        w.configure(bg=th["bg"])
        w.transient(self.root)
        w.resizable(False, False)
        fam = self.ui_font.cget("family")
        tk.Label(w, text=visual(tr("What's new in build %d") % APP_BUILD), font=(fam, fs(18), "bold"), bg=th["bg"], fg=th["accent"]).pack(padx=36, pady=(26, 12))
        for line in lines:
            row = tk.Frame(w, bg=th["bg"])
            row.pack(fill="x", padx=36, pady=3)
            side, anchor = ("right", "e") if ar else ("left", "w")
            tk.Label(row, text="●", font=(fam, fs(8)), bg=th["bg"], fg=th["accent"]).pack(side=side, anchor="n", pady=(4, 0), padx=(0, 0) if ar else (0, 8))
            tk.Label(row, text=visual(line), font=(fam, fs(11)), bg=th["bg"], fg=th["fg"], wraplength=440, justify="right" if ar else "left",
                     anchor=anchor).pack(side=side, padx=(8, 0) if ar else (0, 0))
        tk.Label(w, text=visual("حسان · MATRIX"), font=(fam, fs(9)), bg=th["bg"], fg=th.get("muted", th["fg"])).pack(pady=(14, 4))
        Btn(w, "OK", w.destroy, kind="primary", role="bg", height=28, padx=18).pack(pady=(4, 22))
        w.bind("<Escape>", lambda e: w.destroy())
        self.root.update_idletasks()
        w.update_idletasks()
        w.geometry("+%d+%d" % (self.root.winfo_rootx() + (self.root.winfo_width() - w.winfo_reqwidth()) // 2,
                               self.root.winfo_rooty() + (self.root.winfo_height() - w.winfo_reqheight()) // 3))
        self._whats_new_win = w

    def _menu_hover_open(self, name, chip):
        try:
            x, y = self.root.winfo_pointerxy()
            inside = chip.winfo_rootx() <= x < chip.winfo_rootx() + chip.winfo_width() and chip.winfo_rooty() <= y < chip.winfo_rooty() + chip.winfo_height()
        except tk.TclError:
            return
        if inside and not self.popup:
            self.open_menu(name, chip)

    def _arm_menu_watch(self):
        if self.popup:
            self._hover_menu = self.popup
            self.root.after(90, self._hover_watch)

    def _hover_watch(self):
        """A menu opened by hovering closes by itself once the pointer has left the menu bar and the menu for a moment.
        Once you click inside it, it behaves like a normal menu."""
        p = self.popup
        dbg = os.environ.get("LEGEND_DEBUG_MENU")
        if not p or p is not getattr(self, "_hover_menu", None) or self.menu_name not in self.menu_chips:
            if dbg:
                print("watch stop:", bool(p), p is getattr(self, "_hover_menu", None), self.menu_name, flush=True)
            return
        try:
            x, y = self.root.winfo_pointerxy()

            def over(w):
                return w.winfo_rootx() - 4 <= x < w.winfo_rootx() + w.winfo_width() + 4 and w.winfo_rooty() - 6 <= y < w.winfo_rooty() + w.winfo_height() + 6
            inside = over(p.w) or any(over(c) for c in self.menu_chips.values())
            if dbg:
                print("watch", x, y, "menu", p.w.winfo_rootx(), p.w.winfo_rooty(), p.w.winfo_width(), p.w.winfo_height(), "inside", inside, flush=True)
        except (tk.TclError, AttributeError) as ex:
            if dbg:
                print("watch error", repr(ex), flush=True)
            return
        if not inside:                            # left the bar and the menu: close right away
            self.close_popup()
            return
        self.root.after(70, self._hover_watch)

    def open_menu(self, name, chip):
        if self.popup and self.menu_name == name:
            if time.perf_counter() - getattr(self, "_menu_opened_at", 0) < 0.9:   # just opened by hover: the click keeps it
                return
            self.close_popup()
            return
        self._menu_opened_at = time.perf_counter()
        items = self.menu_items(name)

        def unpin(chip=chip):
            try:
                chip.pinned = False
                chip.retheme()
            except tk.TclError:
                pass
        chip.pinned = True
        chip.retheme()
        PopupMenu(self, items, chip.winfo_rootx(), chip.winfo_rooty() + chip.winfo_height() + 4, on_close=unpin)
        self.menu_name = name
        if name in getattr(self, "menu_chips", {}):
            # armed only now: on macOS the menu window is drawn with update(), which would run an earlier
            # after(0) before the menu existed - the watch then never started and hover menus never closed
            self.root.after(30, self._arm_menu_watch)

    def _ed(self, fn):
        if self.cur and not self.home_visible:
            return fn(self.cur)

    def _xform(self, fn):
        """Apply a text tool to the selection (or the whole file) as ONE undo step."""
        ed = self.cur
        if not ed or self.home_visible:
            self.toast("Open a file first", "warn")
            return
        t = ed.text
        a, b = ("sel.first", "sel.last") if t.tag_ranges("sel") else ("1.0", "end-1c")
        a, b = t.index(a), t.index(b)
        old = t.get(a, b)
        try:
            new = fn(old)
        except Exception as e:
            self.toast(tr("Could not do that") + ": " + str(e)[:80], "error", 3500)
            return
        if new == old:
            self.toast(tr("Nothing to change"), "info", 1800)
            return
        t.edit_separator()
        t.delete(a, b)
        t.insert(a, new)
        t.edit_separator()
        try:
            ed.on_modified() if hasattr(ed, "on_modified") else None
        except Exception:
            pass

    def _stats(self):
        ed = self.cur
        if not ed or self.home_visible:
            return
        txt = ed.get_text()
        self.toast("%s: %d   %s: %d   %s: %d" % (tr("Lines"), txt.count("\n") + 1, tr("Words"), len(txt.split()), tr("Characters"), len(txt)), "info", 5000)

    def _reveal_file(self):
        p = self.cur.path if self.cur else None
        if not p:
            self.toast(tr("Save the file first"), "warn")
            return
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
            elif IS_MAC:
                subprocess.Popen(["open", "-R", p])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(p)])
        except Exception as e:
            self.toast(str(e)[:80], "error")

    def _tmpl_menu(self):
        x, y = self.root.winfo_pointerx(), self.root.winfo_pointery()
        PopupMenu(self, [(n, "", lambda n=n: self.new_from_template(n)) for n in TEMPLATES], x, y)

    def _recent_menu(self):
        x, y = self.root.winfo_pointerx(), self.root.winfo_pointery()
        items = [(shorten_path(p, 50), "", lambda p=p: self.open_file(p)) for p in self.cfg.get("recent_files", []) if os.path.exists(p)]
        items += [None] if items else []
        items += [(shorten_path(p, 50) + "   (folder)", "", lambda p=p: self.open_recent_folder(p)) for p in self.cfg.get("recent_folders", []) if os.path.isdir(p)]
        PopupMenu(self, items or [("Nothing opened yet", "", None)], x, y)

    def _theme_menu(self):
        x, y = self.root.winfo_pointerx(), self.root.winfo_pointery()
        PopupMenu(self, [(("✓  " if n == self.theme_name else "     ") + n, "", lambda n=n: self.set_theme(n)) for n in THEME_ORDER], x, y)

    MENU_ICON = {"New Python File": "newfile", "New C++ File": "newfile", "New C File": "newfile", "Open File…": "open", "Open Folder…": "openfolder",
                 "Open Recent…": "folder", "Save": "save", "Save As…": "save", "Save All": "save", "Close Tab": "close", "Exit": "close",
                 "Find…": "search", "Replace…": "search", "Go to Line…": "terminal", "Go to Symbol…": "terminal", "Format Document": "files", "Run": "run",
                 "Run without debugging": "run", "Build only": "build", "Stop": "stop", "Show Terminal": "terminal", "Show Problems": "warn",
                 "Compiler & Python settings…": "gear", "Open Assistant": "ai", "Explain last error": "ai", "Ask AI to write code here…": "ai", "Explain this code": "ai",
                 "Fix errors": "ai", "Improve this code": "ai", "Refactor": "ai", "Generate code…": "ai", "Add comments": "ai",
                 "Write tests": "ai", "Stop AI": "stop", "AI settings…": "gear", "Toggle Sidebar": "sidebar", "Toggle Bottom Panel": "panel",
                 "Toggle Assistant": "ai", "Full Screen": "panel", "Home Page": "home", "Explorer": "files", "Search in Files": "search", "Theme…": "gear",
                 "Command Palette": "terminal", "Keyboard Shortcuts": "terminal", "About Legend Code": "home", "What's New": "home", "Open crash log": "warn"}
    ICON_HUE = {"newfile": "files", "open": "files", "openfolder": "files", "folder": "files", "save": "files", "files": "files",
                "search": "search", "run": "run", "build": "run", "stop": "gear", "ai": "ai", "gear": "gear", "home": "home", "close": "gear"}

    def menu_items(self, name):
        """Menu rows with a small icon each (coloured per category when 'colourful' is on)."""
        out = []
        for it in self._menu_items_raw(name):
            if it is None or len(it) > 3:
                out.append(it)
                continue
            ic = self.MENU_ICON.get(it[0])
            out.append((it[0], it[1], it[2], ic, HUES.get(self.ICON_HUE.get(ic))) if ic else it)
        return out

    def _menu_items_raw(self, name):
        ed = self._ed
        if name == "File":
            return [("New Python File", "Ctrl+N", lambda: self.new_file("python")),
                    ("New C++ File", "", lambda: self.new_file("cpp", starter=True)),
                    ("New C File", "", lambda: self.new_file("c", starter=True)),
                    ("New from template…", "", self._tmpl_menu), None,
                    ("Open File…", "Ctrl+O", self.open_file), ("Open Folder…", "Ctrl+Shift+O", self.open_folder),
                    ("Open Recent…", "", self._recent_menu), None,
                    ("Save", "Ctrl+S", self.save), ("Save As…", "Ctrl+Shift+S", self.save_as), ("Save All", "", self.save_all), None,
                    ("Account & friends", "", lambda: self.open_account("friends")), ("Code rooms", "", lambda: self.open_account("rooms")),
                    ("Community", "", self.open_community), ("Classroom", "", self.open_classroom),
                    *([("Admin panel", "", self.open_admin)] if self.cloud.s.get("admin") and self.cloud.signed_in() else []),
                    ("File history…", "", self.open_history), ("Restart Legend Code", "", self.restart_app),
                    None,
                    ("Close Tab", "Ctrl+W", self.close_current), ("Exit", "", self.on_quit)]
        if name == "Edit":
            return [("Undo", "Ctrl+Z", lambda: ed(lambda e: e.text.event_generate("<<Undo>>"))),
                    ("Redo", "Ctrl+Y", lambda: ed(lambda e: e.redo())), None,
                    ("Cut", "Ctrl+X", lambda: ed(lambda e: e.text.event_generate("<<Cut>>"))),
                    ("Copy", "Ctrl+C", lambda: ed(lambda e: e.text.event_generate("<<Copy>>"))),
                    ("Paste", "Ctrl+V", lambda: ed(lambda e: e.text.event_generate("<<Paste>>"))),
                    ("Select All", "Ctrl+A", lambda: ed(lambda e: e.select_all())), None,
                    ("Find…", "Ctrl+F", lambda: self.findbar.show()), ("Replace…", "Ctrl+H", lambda: self.findbar.show(True)),
                    ("Go to Line…", "Ctrl+G", self.goto_line), ("Go to Symbol…", "Ctrl+Shift+R", self.goto_symbol), None,
                    ("Toggle Comment", "Ctrl+/", lambda: ed(lambda e: e.toggle_comment())),
                    ("Duplicate Line", "Ctrl+D", lambda: ed(lambda e: e.duplicate_line())),
                    ("Format Document", "", self.format_document)]
        if name == "View":
            return [("Full Screen", "F11", self.toggle_fullscreen), ("Split editor", "Ctrl+\\", self.toggle_split), None,
                    ("Toggle Sidebar", "Ctrl+B", self.toggle_sidebar), ("Toggle Bottom Panel", "Ctrl+J", self.toggle_panel),
                    ("Toggle Assistant", "Ctrl+L", self.toggle_ai), ("Home Page", "", self.show_home), None,
                    ("Explorer", "Ctrl+Shift+E", lambda: self.activity("explorer", True)),
                    ("Search in Files", "Ctrl+Shift+F", lambda: self.activity("search", True)), None,
                    ("Theme…", "Ctrl+Shift+T", self._theme_menu),
                    ("Word Wrap: " + ("On" if self.cfg.get("word_wrap") else "Off"), "", self.toggle_wrap), None,
                    ("Zoom In", "Ctrl+=", lambda: self.zoom(1)), ("Zoom Out", "Ctrl+-", lambda: self.zoom(-1)),
                    ("Reset Zoom", "Ctrl+0", lambda: self.zoom(0)), None,
                    ("Fold All", "", lambda: ed(lambda e: e.fold_all())), ("Unfold All", "", lambda: ed(lambda e: e.unfold_all()))]
        if name == "Run":
            return [("Run", "F5  ·  Ctrl+R", self.run_current), ("Debug", "F6", self.debug_current),
                    ("Toggle breakpoint", "F9", lambda: ed(lambda e: e.toggle_breakpoint())), ("Run without debugging", "Ctrl+F5", self.run_current),
                    ("Build only", "F7", lambda: self.run_current(build_only=True)), ("Stop", "Shift+F5  ·  Ctrl+.", self.stop_run), None,
                    ("Show Terminal", "", lambda: self.show_panel(True, "Terminal")),
                    ("Show Problems", "", lambda: self.show_panel(True, "Problems")), None,
                    ("Compiler & Python settings…", "", lambda: self.open_settings("Python"))]
        if name == "AI":
            q = lambda k: self.ai_panel.quick(k)
            return [("Open Assistant", "Ctrl+L", self.toggle_ai), ("Ask AI to write code here…", "Ctrl+K", self.ai_inline), None,
                    ("Explain this code", "", lambda: q("explain")), ("Fix errors", "", lambda: q("fix")), ("Explain last error", "", lambda: q("error_help")),
                    ("Improve this code", "", lambda: q("improve")), ("Refactor", "", lambda: q("refactor")),
                    ("Generate code…", "", lambda: q("generate")), ("Add comments", "", lambda: q("comment")),
                    ("Write tests", "", lambda: q("tests")), None,
                    ("Stop AI", "", lambda: (self.ai_cancel(), self.ai_panel.busy and self.ai_panel.stop())),
                    ("AI settings…", "", lambda: self.open_settings("AI"))]
        if name == "Tools":
            X = self._xform
            return [("Game Engine", "", self.open_engine), ("Legend Academy", "", self.open_academy),
                    ("Live preview (HTML / Markdown)", "Ctrl+Shift+V", self.live_preview), ("Export as an app (.exe / .app)", "", self.export_current), None,
                    ("Community", "", self.open_community), ("Classroom", "", self.open_classroom), ("Daily challenge", "", self.open_daily),
                    ("Theme editor", "", self.open_theme_editor), ("Source control (Git)", "", self.open_git), ("Custom shortcuts", "", self.open_keymap),
                    ("Take the tour again", "", self.start_tour), None, ("Sort lines", "", lambda: X(lambda t: "\n".join(sorted(t.split("\n"))))),
                    ("Remove duplicate lines", "", lambda: X(lambda t: "\n".join(dict.fromkeys(t.split("\n"))))),
                    ("Trim trailing spaces", "", lambda: X(lambda t: "\n".join(l.rstrip() for l in t.split("\n")))),
                    ("Tabs to spaces", "", lambda: X(lambda t: t.expandtabs(int(self.cfg.get("tab_size", 4))))), None,
                    ("UPPER CASE", "", lambda: X(str.upper)), ("lower case", "", lambda: X(str.lower)),
                    ("Format JSON", "", lambda: X(lambda t: json.dumps(json.loads(t), indent=2, ensure_ascii=False))), None,
                    ("Insert date and time", "", lambda: ed(lambda e: e.text.insert("insert", time.strftime("%Y-%m-%d %H:%M")))),
                    ("File statistics", "", self._stats),
                    ("Open file location", "", self._reveal_file)]
        return [("About Legend Code", "", self.show_about), None, ("Keyboard Shortcuts", "", self.show_help), ("Command Palette", "Ctrl+Shift+P", self.palette),
                ("Home Page", "", self.show_home), None,
                ("What's New", "", self.show_whats_new), ("Open crash log", "", self.open_crash_log)]

    def editor_menu(self, ed, ev):
        t = ed.text
        if not t.tag_ranges("sel"):
            try:
                t.mark_set("insert", "@%d,%d" % (ev.x, ev.y))
            except tk.TclError:
                pass
        has = bool(t.tag_ranges("sel"))
        q = lambda k: self.ai_panel.quick(k)
        items = [("Cut", "Ctrl+X", (lambda: t.event_generate("<<Cut>>")) if has else None),
                 ("Copy", "Ctrl+C", (lambda: t.event_generate("<<Copy>>")) if has else None),
                 ("Paste", "Ctrl+V", lambda: t.event_generate("<<Paste>>")),
                 ("Select All", "Ctrl+A", ed.select_all), None,
                 ("Toggle Comment", "Ctrl+/", ed.toggle_comment), ("Indent", "Tab", lambda: ed.indent_selection(1)),
                 ("Outdent", "Shift+Tab", lambda: ed.indent_selection(-1)), ("Format Document", "", self.format_document), None,
                 ("Fold / Unfold block", "Ctrl+[", lambda: ed.toggle_fold(int(t.index("insert").split(".")[0]))), None,
                 ("Ask AI about " + ("selection" if has else "this file"), "", lambda: q("explain")),
                 ("Fix with AI", "", lambda: q("fix")), ("Improve with AI", "", lambda: q("improve")),
                 ("Ask AI to write here…", "Ctrl+K", self.ai_inline), None,
                 ("Go to Line…", "Ctrl+G", self.goto_line), ("Go to Symbol…", "Ctrl+Shift+R", self.goto_symbol)]
        PopupMenu(self, items, ev.x_root, ev.y_root)

    def tab_menu(self, ed, ev):
        items = [("Close", "Ctrl+W", lambda: self.close_tab(ed)), ("Close Others", "", lambda: self.close_others(ed)),
                 ("Close All", "", self.close_all), None, ("Save", "Ctrl+S", lambda: self.save(ed))]
        if ed.path:
            items += [None, ("Copy path", "", lambda: self.copy_text(ed.path, "Path copied")),
                      ("Reveal in file manager", "", lambda: self.reveal_in_os(ed.path))]
        PopupMenu(self, items, ev.x_root, ev.y_root)

    def _lang_menu(self):
        c = self.st_lang
        PopupMenu(self, [(v, "", lambda k=k: self._ed(lambda e: (e.set_lang(k), self.update_status()))) for k, v in LANG_LABEL.items()],
                  c.winfo_rootx(), c.winfo_rooty() - 130)

    def open_crash_log(self):
        if os.path.exists(CRASH_LOG):
            try:
                self.open_file(CRASH_LOG)
            except Exception:
                pass
        else:
            self.toast("No crash log - everything has been running smoothly.", "success")

    def create_shortcut(self, silent=False):
        """Desktop + Start-menu shortcut with the Legend Code logo (Windows). Windows shows Python's icon for .pyw files,
        a shortcut is the way to get our own icon."""
        if not IS_WIN:
            if not silent:
                self.toast(tr("Shortcuts with a custom icon are for Windows."), "info")
            return False
        try:
            d = app_data_dir()
            os.makedirs(d, exist_ok=True)
            ico = os.path.join(d, "legend-code.ico")
            with open(ico, "wb") as f:
                f.write(ico_bytes())
            q = lambda t: t.replace("'", "''")
            ps = ("$w=New-Object -ComObject WScript.Shell; foreach($f in @('Desktop','Programs')){$p=[Environment]::GetFolderPath($f);"
                  "$s=$w.CreateShortcut($p+'\\Legend Code.lnk');$s.TargetPath='%s';$s.Arguments='\"%s\"';$s.WorkingDirectory='%s';"
                  "$s.IconLocation='%s';$s.Description='Legend Code';$s.Save()}" %
                  (q(gui_python()), q("" if FROZEN else SCRIPT_PATH), q(os.path.dirname(SCRIPT_PATH)), q(sys.executable if FROZEN else ico)))
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True,
                               timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
            ok = r.returncode == 0
        except Exception:
            ok = False
        if not ok:                                   # fall back to Windows Script Host
            try:
                vbs = os.path.join(app_data_dir(), "shortcut.vbs")
                lines = ['Set w = CreateObject("WScript.Shell")', 'For Each f In Array("Desktop","Programs")',
                         '  Set s = w.CreateShortcut(w.SpecialFolders(f) & "\\Legend Code.lnk")',
                         '  s.TargetPath = "%s"' % gui_python(), '  s.Arguments = Chr(34) & "%s" & Chr(34)' % SCRIPT_PATH,
                         '  s.WorkingDirectory = "%s"' % os.path.dirname(SCRIPT_PATH), '  s.IconLocation = "%s"' % os.path.join(app_data_dir(), "legend-code.ico"),
                         '  s.Save', 'Next']
                with open(vbs, "w", encoding="utf-16") as f:
                    f.write("\r\n".join(lines))
                ok = subprocess.run(["cscript", "//nologo", vbs], capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0
            except Exception:
                ok = False
        if not silent:
            self.toast(tr("Shortcut created on your Desktop") if ok else tr("Could not create the shortcut"), "success" if ok else "error")
        return ok

    def _offer_shortcut(self):
        if not IS_WIN or self.cfg.get("shortcut_offered") or self.safe:
            return
        self.cfg["shortcut_offered"] = True
        self.toast(tr("Add the Legend Code icon to your Desktop?"), "info", 9000, action=(tr("Add"), self.create_shortcut))

    def reply_ar(self):
        r = self.cfg.get("ai_reply", "Arabic")
        return r == "Arabic" or (r == "Same as me" and self.cfg.get("ui_lang") == "ar")

    def last_error_text(self):
        """Text of the last build / run, for the assistant's error help."""
        if not self._built("bottom"):
            return ""
        out, term = self.bottom.output.get_all().strip(), self.bottom.term.get_all().strip()
        txt = out if (self.phase == "build" and not self.run_started and out) else (term or out)
        return txt[-4000:]

    def assistant_error_help(self):
        self.show_ai(True)
        self.ai_panel.quick("error_help")

    def toggle_fullscreen(self, force=None):
        try:
            want = (not bool(self.root.attributes("-fullscreen"))) if force is None else bool(force)
            self.root.attributes("-fullscreen", want)
        except tk.TclError:
            return
        self._fullscreen = want
        self.cfg["fullscreen"] = want
        if want:
            self.toast(tr("Full screen - press F11 or Esc to leave"), "info", 2200)

    def apply_chrome(self):
        """Show / hide the status bar and the activity bar."""
        try:
            if self.cfg.get("show_status", True):
                if not self.status.winfo_ismapped():
                    self.status.pack(side="bottom", fill="x", before=self.body)
            else:
                self.status.pack_forget()
            if self.cfg.get("show_activity", True):
                if not self.act.winfo_ismapped():
                    self.act.pack(side="left", fill="y", before=self.main)
            else:
                self.act.pack_forget()
        except tk.TclError:
            pass

    def restart(self):
        """Start a fresh copy of the app (used after a language change) and close this one."""
        try:
            save_config(self.cfg)
            argv = [sys.executable] if FROZEN else [gui_python(), SCRIPT_PATH]
            subprocess.Popen(argv, cwd=os.path.dirname(SCRIPT_PATH),
                             creationflags=(subprocess.CREATE_NO_WINDOW if IS_WIN else 0))
        except Exception as e:
            self.toast("Could not restart: %s" % e, "error")
            return
        self.on_quit()

    def reset_layout(self):
        self.cfg.update(sidebar_w=260, ai_w=410, panel_h=220)
        if self.panel_visible():
            self.show_panel(False)
        if self.ai_visible():
            self.show_ai(False)
        self.show_sidebar(True)
        self.toast(tr("Panels reset"), "success", 1800)

    def recover_unsaved(self):
        prev = SESSION_PATH + ".prev"
        n = self._recover_backup(prev if os.path.exists(prev) else None) if (os.path.exists(prev) or os.path.exists(SESSION_PATH)) else 0
        self.toast((tr("Recovered %d unsaved file(s)") % n) if n else tr("No unsaved work to recover"), "success" if n else "info")

    # ---- shortcuts -----------------------------------------------------------------------------------
    _VK_SYM = {186: "semicolon", 187: "equal", 188: "comma", 189: "minus", 190: "period", 191: "slash", 219: "bracketleft", 221: "bracketright", 192: "grave"}

    _CTRL_VIRT = {"v": "<<Paste>>", "c": "<<Copy>>", "x": "<<Cut>>", "z": "<<Undo>>", "y": "<<Redo>>", "a": "<<SelectAll>>"}

    def _ctrl_hook(self, w):
        """Widget-level hook (runs before the widget's own <KeyPress> handler, which would otherwise swallow the key)."""
        if sys.platform == "win32":
            try:
                w.bind("<Control-KeyPress>", self._ctrl_any_layout, add="+")
            except tk.TclError:
                pass

    def _ctrl_any_layout(self, e):
        """On Windows with a non-Latin layout (Arabic...) Tk reports Ctrl+V as 'Arabic_...' so no shortcut fires.
        The key code is the physical key: map it back to the Latin key and call that shortcut directly."""
        kc, ks = getattr(e, "keycode", 0), e.keysym or ""
        if e.state & 0x20000:                      # AltGr / Alt held: a character, not a shortcut
            return None
        shift = bool(e.state & 1)
        if 65 <= kc <= 90:
            want = chr(kc) if shift else chr(kc + 32)
        elif 48 <= kc <= 57:
            want = chr(kc)
        else:
            want = self._VK_SYM.get(kc)
        if not want or ks == want or ks.lower() == want.lower() or (len(ks) == 1 and ks.isascii() and ks.isalnum()):
            return None
        w = e.widget
        try:
            fn = getattr(w, "_ctrl_fns", {}).get(want)
            if fn is not None:
                fn(e)
                return "break"
            virt = self._CTRL_VIRT.get(want.lower()) if not shift or want.lower() == "z" else None
            if virt and isinstance(w, (tk.Text, tk.Entry)):
                w.event_generate("<<Redo>>" if (want == "Z") else virt)
                return "break"
            fn = getattr(self, "_app_ctrl", {}).get(want)
            if fn is not None:
                fn()
                return "break"
        except (tk.TclError, AttributeError):
            return None
        return "break"

    def bind_shortcuts(self, w):
        if sys.platform == "win32" and not getattr(self, "_ctrl_any_bound", False):
            self._ctrl_any_bound = True
            for cls in ("Text", "Entry", "TEntry"):
                try:
                    self.root.bind_class(cls, "<Control-KeyPress>", self._ctrl_any_layout, add="+")
                except tk.TclError:
                    pass
            try:
                self.root.bind_all("<Control-KeyPress>", self._ctrl_any_layout, add="+")
            except tk.TclError:
                pass
        mods = ["Control"] + (["Command"] if IS_MAC else [])
        table = [("o", self.open_file), ("s", self.save), ("n", self.new_file), ("w", self.close_current),
                 ("f", lambda: self.findbar.show()), ("h", lambda: self.findbar.show(True)), ("g", self.goto_line),
                 ("b", self.toggle_sidebar), ("j", self.toggle_panel), ("e", lambda: self.activity("explorer", True)),
                 ("E", lambda: self.activity("explorer", True)), ("F", lambda: self.activity("search", True)),
                 ("O", self.open_folder), ("S", self.save_as), ("P", self.palette), ("T", self._theme_menu_center),
                 ("equal", lambda: self.zoom(1)), ("plus", lambda: self.zoom(1)), ("minus", lambda: self.zoom(-1)),
                 ("0", lambda: self.zoom(0)), ("comma", lambda: self.open_settings()), ("r", self.run_current), ("R", self.goto_symbol), ("V", self.live_preview), ("period", self.stop_run), ("l", self.toggle_ai), ("k", self.ai_inline)]
        self._app_ctrl = {k: fn for k, fn in table}
        for mod in mods:
            for key, fn in table:
                seq = "<%s-%s>" % (mod, key if len(key) > 1 or key.islower() or key.isdigit() else "Shift-" + key)
                try:
                    w.bind(seq, lambda e, fn=fn: (fn(), "break")[1])
                except tk.TclError:
                    pass
        for seq, fn in (("<F5>", self.run_current), ("<Control-F5>", self.run_current), ("<F7>", lambda: self.run_current(build_only=True)),
                        ("<Shift-F5>", self.stop_run), ("<Control-Tab>", lambda: self.cycle_tab(1)),
                        ("<Control-Shift-Tab>", lambda: self.cycle_tab(-1))):
            try:
                w.bind(seq, lambda e, fn=fn: (fn(), "break")[1])
            except tk.TclError:
                pass
        w.bind("<Escape>", lambda e: "break" if self._esc() else None, add="+")
        try:
            w.bind("<F11>", lambda e: (self.toggle_fullscreen(), "break")[1])
        except tk.TclError:
            pass

    def _esc(self):
        if self.popup:
            self.close_popup()
            return True
        if getattr(self, "_fullscreen", False):
            self.toggle_fullscreen(False)
            return True
        return False

    def _theme_menu_center(self):
        self._theme_menu()

    # ---- layout toggles ---------------------------------------------------------------------------------
    def _paint_activity(self):
        for k, b in self.act_btns.items():
            b.set_active(self.sidebar_visible() and self.view == k)
        self.act_ai.set_active(self.ai_visible())
        self.act_home.set_active(self.home_visible)

    def sidebar_visible(self):
        return self._want.get("sidebar", pane_shown(self.main, self.sidebar))

    def ai_visible(self):
        return self._want.get("ai", False)

    def panel_visible(self):
        return self._want.get("bottom", False)

    def set_pane(self, name, paned, w, visible, size, minsize, opt, before=None):
        """Open / close a docked panel with a short slide (instant while restoring the session or with animations off)."""
        key = ("pane", name)
        self._want[name] = visible
        shown = pane_shown(paned, w)
        cur = (w.winfo_width() if opt == "width" else w.winfo_height()) if shown else 1
        if visible:
            if not shown:
                kw = {opt: 1, "minsize": 0, "stretch": "never"}
                if before is not None:
                    kw["before"] = before
                paned.add(w, **kw)
                cur = 1
            else:
                paned.paneconfigure(w, minsize=0)

            def step(p):
                paned.paneconfigure(w, **{opt: max(1, int(cur + (size - cur) * p))})

            def done():
                paned.paneconfigure(w, minsize=minsize, **{opt: size})
            tween(key, 0 if self._instant else 300, step, done, ease_out_expo)
        elif shown:
            paned.paneconfigure(w, minsize=0)

            def step(p):
                paned.paneconfigure(w, **{opt: max(1, int(cur + (1 - cur) * p))})

            def done():
                try:
                    paned.forget(w)
                except tk.TclError:
                    pass
            tween(key, 0 if self._instant else 220, step, done, ease_in_out)

    def activity(self, key, force_open=False):
        if self.sidebar_visible() and self.view == key and not force_open:
            self.show_sidebar(False)
            return
        self.show_view(key)
        self.show_sidebar(True)
        if key == "search":
            self.search.focus_entry()
        elif key == "run":
            self.runview.refresh()

    def show_view(self, key):
        if self._cv is not None:
            self._cv.pack_forget()
        w = {"explorer": lambda: self.explorer, "search": lambda: self.search, "run": lambda: self.runview}.get(key, lambda: self.explorer)()
        w.pack(fill="both", expand=True)
        self._cv = w
        self.view = key
        self.cfg["sidebar_view"] = key
        self._paint_activity()

    def show_sidebar(self, show):
        if show != self.sidebar_visible():
            if not show:
                self._save_layout()
            k = self.ui_k()
            self.set_pane("sidebar", self.main, self.sidebar, show, max(int(self.cfg.get("sidebar_w", 260)), int(285 * k)),
                          int(240 * k), "width", before=self.center)
        self.cfg["sidebar_open"] = show
        self._paint_activity()

    def ui_k(self):
        """Display scale (1.0 at 96 dpi, 1.25 at 125 %...): panel widths are pixels, text grows with the scale."""
        try:
            return max(1.0, min(3.0, self.root.winfo_fpixels("1i") / 96.0))
        except tk.TclError:
            return 1.0

    def toggle_sidebar(self):
        self.show_sidebar(not self.sidebar_visible())

    def show_panel(self, show, tab=None):
        if show != self.panel_visible():
            if not show:
                self._save_layout()
            self.set_pane("bottom", self.center, self.bottom, show, int(self.cfg.get("panel_h", 220)), 90, "height")
        if show and tab:
            self.bottom.show_tab(tab)
        self.cfg["panel_open"] = show

    def hide_panel(self):
        self.show_panel(False)

    def toggle_panel(self):
        self.show_panel(not self.panel_visible())

    def show_ai(self, show):
        if show != self.ai_visible():
            if not show:
                self._save_layout()
            k = self.ui_k()
            self.set_pane("ai", self.main, self.ai_panel, show, max(int(self.cfg.get("ai_w", 410)), int(380 * k)), int(330 * k), "width")
            if show:
                self.ai.refresh_probe(force=True)
        if show:
            self.ai_panel.refresh_ready()
        self.cfg["ai_open"] = show
        self._paint_activity()

    def hide_ai(self):
        self.show_ai(False)

    def toggle_ai(self):
        shown = self.ai_visible()
        self.show_ai(not shown)
        if not shown:
            self.ai_panel.focus_input()

    def toggle_wrap(self):
        self.cfg["word_wrap"] = not self.cfg.get("word_wrap")
        self.apply_editor_settings()
        self.toast("Word wrap " + ("on" if self.cfg["word_wrap"] else "off"), "info", 1400)

    def apply_editor_settings(self):
        for ed in self.editors:
            ed.apply_settings()
        self.update_status()

    def _save_layout(self):
        try:
            busy = lambda n: ("pane", n) in self.anim.jobs
            if self.sidebar_visible() and not busy("sidebar") and self.sidebar.winfo_width() > 60:
                self.cfg["sidebar_w"] = self.sidebar.winfo_width()
            if self.ai_visible() and self._built("ai_panel") and not busy("ai") and self.ai_panel.winfo_width() > 60:
                self.cfg["ai_w"] = self.ai_panel.winfo_width()
            if self.panel_visible() and self._built("bottom") and not busy("bottom") and self.bottom.winfo_height() > 40:
                self.cfg["panel_h"] = self.bottom.winfo_height()
        except tk.TclError:
            pass

    # ---- status ------------------------------------------------------------------------------------------------
    def set_status(self, msg):
        self.st_msg.configure(text=msg)

    def set_state(self, text, color_key):
        self.st_state.configure(text="●  " + tr(text))
        target = self.theme[color_key]
        start = self.st_state.fg_override or target

        def step(p):
            self.st_state.fg_override = mix(start, target, p)
            self.st_state.retheme()
        tween(("state",), 280, step)

    def update_title(self):
        if self.cur and not self.home_visible:
            self.root.title("%s%s — %s" % (self.cur.title(), " *" if self.cur.dirty else "", APP))
        else:
            self.root.title(APP)

    def update_status(self):
        ed = self.cur if not self.home_visible else None
        if not ed:
            self.st_pos.configure(text="")
            self.st_syn.configure(text="")
            self.st_lang.configure(text="")
        else:
            try:
                ln, col = ed.text.index("insert").split(".")
            except Exception:
                return
            self.st_pos.configure(text="Ln %s, Col %d" % (ln, int(col) + 1))
            self.st_lang.configure(text=LANG_LABEL[ed.lang])
            self.st_spaces.configure(text="Spaces: %d" % len(ed.tab))
            if ed.syn_msg:
                self.st_syn.fg_override = self.theme["red"]
                self.st_syn.configure(text="⛔ " + ed.syn_msg[:60])
            else:
                self.st_syn.fg_override = self.theme["green"] if ed.lang == "python" else None
                self.st_syn.configure(text="✔ No syntax errors" if ed.lang == "python" else "")
            self.st_syn.retheme()
        if self.ai_visible():
            self.ai_panel.refresh_context()

    def toolchain(self, force=False):
        """(python, g++, gcc) - cached for 30 s because PATH lookups are slow on some Windows machines."""
        key = (self.cfg.get("python"), self.cfg.get("cxx"))
        c = getattr(self, "_tc", None)
        if force or not c or c[0] != key or time.time() - c[1] > 30:
            c = (key, time.time(), (find_python(self.cfg), find_cxx(self.cfg), find_cc(self.cfg)))
            self._tc = c
        return c[2]

    def _slow_tick(self):
        """Cheap housekeeping every few seconds (AI chip, compiler chip). Nothing here touches the disk or network."""
        try:
            self.ai.refresh_probe()
            self.st_ai.configure(text="✦ " + self.ai.describe())
            if self.ai_visible():
                self.ai_panel.refresh_ready()
            _, cxx, cc = self.toolchain()
            tools = ["C++ ✔" if cxx else "C++ ✖"]
            if cc:
                tools.append("C ✔")
            self.st_tool.configure(text="Python ✔   " + "  ".join(tools))
            if self._built("runview"):
                self.runview.stop_b.set_enabled(self.runner.running)
            if not self.runner.q.empty() or not self.ai_q.empty():
                self._kick_poll()
        except Exception:
            pass
        self.root.after(4000, self._slow_tick)

    # ---- tabs & files --------------------------------------------------------------------------------------------
    def add_editor(self, path=None, content="", lang=None):
        ed = Editor(self.host, self, path, content, lang)
        if not path:
            self.untitled_count += 1
            ed.untitled_n = self.untitled_count
        self.editors.append(ed)
        self.switch_to(ed)
        return ed

    def show_home(self):
        if self.home_visible:
            return
        self.home_visible = True
        if self.cur:
            self.cur.popup.hide()
            self.cur.pack_forget()
        self.welcome.retheme()
        self.welcome.pack(fill="both", expand=True)
        self.welcome.play_intro()
        self.tabbar.refresh()
        self.update_title()
        self.update_status()
        self._paint_activity()

    def switch_to(self, ed):
        was_home = self.home_visible
        if was_home:
            self.welcome.pack_forget()
            self.home_visible = False
        if self.cur is ed and not was_home:
            self.tabbar.refresh()
            return
        sp = getattr(self, "split_ed", None)
        if sp is not None and sp not in self.editors:
            self.split_ed = sp = None
        if sp is not None:
            if ed is sp:                                   # the right pane becomes active, the left one stays visible
                self.split_ed, self.cur = self.cur, ed
            else:
                if self.cur and self.cur is not ed:
                    self.cur.popup.hide()
                self.cur = ed
            self._pack_split()
            ed.text.focus_set()
            self.tabbar.refresh()
            ed.on_cursor()
            self.update_title()
            return
        if self.cur and self.cur is not ed:
            self.cur.popup.hide()
            self.cur.pack_forget()
        self.cur = ed
        ed.pack(fill="both", expand=True)
        ed.text.focus_set()
        if self.cfg.get("anim_level") == "expressive" and self.anim.on and not self._instant:
            try:                                               # a soft curtain slides away to reveal the tab
                old = getattr(self, "_wipe_cov", None)
                if old is not None and old.winfo_exists():
                    old.destroy()                              # a quick second switch must not leave the first curtain behind
                cov = self._wipe_cov = tk.Frame(ed, bg=mix(self.theme["bg"], self.theme["accent"], .10))
                cov.place(relx=0, rely=0, relwidth=1, relheight=1)
                tween(("tab-wipe",), 260, lambda p: cov.winfo_exists() and cov.place_configure(relx=p),
                      lambda: cov.winfo_exists() and cov.destroy(), ease_out_expo)
            except tk.TclError:
                pass
        self.tabbar.refresh()
        ed.on_cursor()
        self.update_title()
        self.explorer.reveal(ed.path)
        self._paint_activity()
        if self.findbar.shown:
            self.findbar.refresh_matches()

    def cycle_tab(self, d):
        if len(self.editors) > 1 and self.cur:
            i = (self.editors.index(self.cur) + d) % len(self.editors)
            self.switch_to(self.editors[i])

    def new_file(self, lang=None, starter=False):
        if not isinstance(lang, str):          # called from a button/menu without arguments
            lang = self.cfg.get("new_lang", "python")
        content = ""
        if starter:
            key = {"cpp": "C++ — Hello", "c": "C — Hello", "python": "Python — Hello"}[lang]
            content = TEMPLATES[key][1]
        ed = self.add_editor(None, content, lang)
        if content:
            ed.dirty = False
            self.tabbar.refresh()
        return ed

    def new_from_template(self, name):
        lang, code = TEMPLATES[name]
        self.add_editor(None, code, lang)

    def open_file(self, path=None):
        if not isinstance(path, str):
            path = filedialog.askopenfilename(title="Open file", filetypes=[
                ("Code", "*.py *.pyw *.cpp *.cc *.cxx *.c *.h *.hpp *.txt"), ("All files", "*.*")])
        if not path:
            return
        norm = os.path.normcase(os.path.abspath(path))
        for ed in self.editors:
            if ed.path and os.path.normcase(os.path.abspath(ed.path)) == norm:
                self.switch_to(ed)
                return ed
        try:
            if os.path.getsize(path) > 5_000_000:
                messagebox.showwarning(APP, "File is too large to open here (>5 MB).")
                return
            self.set_status("Opening %s…" % os.path.basename(path))
            with open(path, "rb") as f:
                raw = f.read()
            try:
                content = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                content = raw.decode("latin-1")
        except Exception as e:
            messagebox.showerror(APP, "Could not open file:\n%s" % e)
            return
        content = content.replace("\r\n", "\n").replace("\r", "\n")
        if len(self.editors) == 1 and not self.editors[0].path and not self.editors[0].dirty \
                and not self.editors[0].get_text().strip():
            self._destroy_editor(self.editors[0])
        push_recent(self.cfg, "recent_files", os.path.abspath(path))
        ed = self.add_editor(path, content)
        self.set_status("")
        return ed

    def _destroy_editor(self, ed):
        if ed in self.editors:
            self.editors.remove(ed)
        if self.cur is ed:
            self.cur = None
        self.diags_syntax.pop(ed, None)
        self._sched_problems()
        ed.popup.hide()
        ed.destroy()

    def save(self, ed=None):
        ed = ed if isinstance(ed, Editor) else self.cur
        if not ed or (ed is self.cur and self.home_visible):
            return False
        if getattr(ed, "room", None) and ed.room.alive:
            ed.room.push()
            ed.dirty = False
            self.tabbar.refresh()
            self.toast(_A("Shared with the room", "انرسل للغرفة"), "success", 1400)
            return True
        if not ed.path:
            return self.save_as(ed)
        return self._write(ed, ed.path)

    def save_as(self, ed=None):
        ed = ed if isinstance(ed, Editor) else self.cur
        if not ed:
            return False
        ext = LANG_EXT.get(ed.lang, ".txt")
        path = filedialog.asksaveasfilename(title="Save as", defaultextension=ext, initialfile=ed.title(),
                                            filetypes=[("Code", "*" + ext), ("All files", "*.*")])
        if not path:
            return False
        ok = self._write(ed, path)
        if ok:
            ed.path = path
            ed.lang = detect_lang(path) if detect_lang(path) != "text" else ed.lang
            ed.highlight()
            ed.check_python()
            ed.refresh_folds()
            push_recent(self.cfg, "recent_files", os.path.abspath(path))
            self.tabbar.refresh()
            self.update_title()
            if self.explorer.root_path:
                self.explorer.refresh_dir(os.path.dirname(path))
        return ok

    def _write(self, ed, path, quiet=False):
        try:
            data = ed.get_text()
            if self.cfg.get("trim_ws"):
                data = "\n".join(l.rstrip() for l in data.split("\n"))
            if self.cfg.get("final_newline") and not data.endswith("\n"):
                data += "\n"
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(data)
        except Exception as e:
            messagebox.showerror(APP, "Could not save:\n%s" % e)
            return False
        ed.dirty = False
        self.tabbar.refresh()
        self.update_title()
        try:
            history_add(path, ed.get_text())
        except Exception:
            pass
        try:
            self.cloud_push_soon(2000)                   # signed in: your saved work goes to your account
        except Exception:
            pass
        if not quiet:
            self.toast("Saved " + os.path.basename(path), "success", 1500)
            self.set_status("Saved " + path)
        return True

    def save_all(self):
        n = 0
        for ed in list(self.editors):
            if ed.dirty:
                if not self.save(ed):
                    return
                n += 1
        self.toast("Saved %d file%s" % (n, "" if n == 1 else "s") if n else "Nothing to save", "success" if n else "info", 1500)

    def close_current(self):
        if self.cur and not self.home_visible:
            self.close_tab(self.cur)
        elif self.home_visible and self.editors:
            self.switch_to(self.cur or self.editors[0])

    def close_tab(self, ed):
        if ed.dirty and (ed.path or ed.get_text().strip()):
            self.switch_to(ed)
            ans = messagebox.askyesnocancel(APP, "Save changes to %s?" % ed.title())
            if ans is None:
                return False
            if ans and not self.save(ed):
                return False
        i = self.editors.index(ed)
        was_cur = self.cur is ed
        self._destroy_editor(ed)
        if was_cur and not self.home_visible:
            if self.editors:
                self.switch_to(self.editors[min(i, len(self.editors) - 1)])
            else:
                self.cur = None
                self.show_home()
        if not self.editors and not self.home_visible:
            self.show_home()
        self.tabbar.refresh()
        self.update_title()
        self.update_status()
        return True

    def close_others(self, keep):
        for ed in list(self.editors):
            if ed is not keep and not self.close_tab(ed):
                return

    def close_all(self):
        for ed in list(self.editors):
            if not self.close_tab(ed):
                return

    def on_path_renamed(self, old, new):
        o = os.path.normcase(os.path.abspath(old))
        for ed in self.editors:
            if not ed.path:
                continue
            p = os.path.normcase(os.path.abspath(ed.path))
            if p == o or p.startswith(o + os.sep):
                ed.path = os.path.join(new, os.path.relpath(ed.path, old)) if p != o else new
                ed.lang = detect_lang(ed.path) if detect_lang(ed.path) != "text" else ed.lang
                ed.highlight()
        self.tabbar.refresh()
        self.update_title()

    def on_path_deleted(self, path):
        o = os.path.normcase(os.path.abspath(path))
        for ed in self.editors:
            if ed.path:
                p = os.path.normcase(os.path.abspath(ed.path))
                if p == o or p.startswith(o + os.sep):
                    ed.path = None            # keep the text open as an untitled, unsaved buffer
                    ed.dirty = True
                    self.untitled_count += 1
                    ed.untitled_n = self.untitled_count
        self.tabbar.refresh()
        self.update_title()

    def open_folder(self):
        d = filedialog.askdirectory(title="Open folder")
        if d:
            self.open_recent_folder(d)

    def open_recent_folder(self, d):
        if not os.path.isdir(d):
            self.toast("That folder no longer exists", "warn")
            return
        d = os.path.abspath(d)
        self.cfg["folder"] = d
        push_recent(self.cfg, "recent_folders", d)
        self.explorer.set_root(d)
        self.activity("explorer", True)
        self.toast("Opened folder " + os.path.basename(d), "success", 1500)

    def goto_line(self):
        if not self.cur or self.home_visible:
            return
        ed = self.cur
        total = int(ed.text.index("end-1c").split(".")[0])

        def check(v):
            return None if v.isdigit() and 1 <= int(v) <= total else "Enter a line number from 1 to %d." % total
        v = quick_input(self, "Go to line", "Line number (1 - %d)" % total, "", check, "Go")
        if v:
            ed.goto(int(v))

    def goto_symbol(self):
        if not self.cur or self.home_visible:
            return
        ed = self.cur
        syms = find_symbols(ed.text.get("1.0", "end-1c"), ed.lang)
        if not syms:
            self.toast("No functions or classes in this file", "info", 1800)
            return
        kinds = {"def": "function", "function": "function", "class": "class", "struct": "struct",
                 "enum": "enum", "namespace": "namespace"}
        word = lambda w: w if _LANG[0] == "en" else STR_AR.get("sym:" + w, w)
        rows = [(name, "%s  ·  %s %d" % (word(kinds.get(kind, kind)), word("line"), line),
                 (lambda line=line: ed.goto(line))) for name, kind, line in syms]
        CommandPalette(self, rows, hint="Type a function or class name…", empty="No matching symbols",
                       foot="↑ ↓ to choose · Enter to jump · Esc to close", raw=True)

    def format_document(self):
        if self.cur and not self.home_visible:
            n = self.cur.format_document()
            self.toast("Formatted %d line%s" % (n, "" if n == 1 else "s") if n else "Already tidy", "success" if n else "info", 1600)

    # ---- running ---------------------------------------------------------------------------------------------------
    def _prepare_source(self, ed):
        if ed.path:
            if ed.dirty and self.cfg.get("autosave_on_run", True):
                if not self.save(ed):
                    return None
            return ed.path
        ext = LANG_EXT.get(ed.lang, ".txt")
        p = os.path.join(TMP, "untitled_%d%s" % (ed.untitled_n or 1, ext))
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(ed.get_text())
        self.tmp_map[os.path.normcase(os.path.abspath(p))] = ed
        return p

    def run_current(self, build_only=False):
        if not isinstance(build_only, bool):
            build_only = False
        ed = self.cur
        if not ed or self.home_visible:
            self.toast("Open a file first", "warn")
            return
        if ed.lang not in ("python", "cpp", "c"):
            self.toast("Pick a language (Python / C++ / C) from the status bar first.", "warn", 3500)
            return
        src = self._prepare_source(ed)
        if not src:
            return
        for e in self.editors:
            e.clear_run_errors()
        self.run_errors = {}
        self.diags_run, self._diag_keys = [], set()
        self._sched_problems()
        if self.cfg.get("clear_on_run", True):
            self.bottom.term.clear()
            self.bottom.output.clear()
        cwd = os.path.dirname(os.path.abspath(src))
        stem = os.path.splitext(os.path.basename(src))[0]
        args = []
        try:
            args = shlex.split(self.cfg.get("run_args", "") or "", posix=not IS_WIN)
        except ValueError:
            pass
        steps = []
        if ed.lang == "python":
            if build_only:
                ed.check_python()
                self.toast(("Syntax error: " + ed.syn_msg) if ed.syn_msg else "No syntax errors", "error" if ed.syn_msg else "success")
                return
            py = find_python(self.cfg)
            if FROZEN and not (os.path.isabs(py) and os.path.exists(py)) and not shutil.which(py):
                self.show_panel(True, "Output")
                self.bottom.output.append(tr("Python is needed to run Python files. Install it from python.org, then press Run again.") + "\n", "warn")
                self.toast(tr("Python is not installed"), "error", 6000, action=(tr("Download"), lambda: webbrowser.open("https://www.python.org/downloads/")))
                return
            steps.append(("run", [py, "-u", src] + args, cwd))
        else:
            is_cpp = ed.lang == "cpp"
            comp = find_cxx(self.cfg) if is_cpp else find_cc(self.cfg)
            if not comp:
                self.show_panel(True, "Output")
                self.bottom.output.append(self._no_compiler_help(is_cpp), "warn")
                if IS_WIN:
                    self.toast(tr("No C/C++ compiler yet - install it with one click"), "warn", 12000, action=(tr("Install"), self.install_compiler))
                else:
                    self.toast("No %s compiler found" % ("C++" if is_cpp else "C"), "error")
                return
            self._run_n = (self._run_n + 1) % 6          # rotate names: a still-exiting old build never blocks the new one
            exe = os.path.join(TMP, "%s_%d%s" % (stem, self._run_n, ".exe" if IS_WIN else ""))
            try:
                os.remove(exe)
            except OSError:
                pass
            flags = shlex.split(self.cfg.get("cxxflags" if is_cpp else "cflags", ""), posix=not IS_WIN)
            cmd = [comp] + flags
            if self.cfg.get("unbuffered", True) and os.path.exists(self.unbuf_h):
                cmd += ["-include", self.unbuf_h]
            cmd += [src, "-o", exe]
            if not is_cpp and not IS_WIN:
                cmd.append("-lm")
            steps.append(("compile", cmd, cwd))
            if not build_only:
                steps.append(("run", [exe] + args, cwd))
        self.last_run = ed
        self.build_only = build_only
        self.run_started = False
        self.phase = "build" if steps[0][0] == "compile" else "run"
        if self.phase == "build":
            self.show_panel(True, "Output")
            self.bottom.output.append("▶ Building %s  [%s]\n" % (ed.title(), LANG_LABEL[ed.lang]), "info")
        else:
            self.show_panel(True, "Terminal")
            self.bottom.term.append("▶ %s  [%s]\n" % (ed.title(), LANG_LABEL[ed.lang]), "info")
        self.set_state("Building…" if self.phase == "build" else "Running…", "yellow")
        self.run_btn.set_enabled(False)
        self.stop_btn.set_enabled(True)
        self.log("%s %s" % ("Build" if build_only else "Run", src))
        self._kick_poll()
        self.runner.start(steps)
        if re.search(r"\binput\s*\(|\bcin\b|\bscanf\b|\bgetline\b|\bgets\b|\bgetchar\b|\bfgets\b", ed.get_text()):
            self.stdin.focus_set()

    def _bg_job(self, label, work, done):
        """Run work() on a thread, show live status, then call done(result_or_exception) on the UI thread."""
        box = {"msg": label}

        def run():
            try:
                box["res"] = work(box)
            except Exception as e:
                box["res"] = e
        threading.Thread(target=run, daemon=True).start()

        def poll():
            if "res" in box:
                self.set_state("Ready", "green")
                done(box["res"])
            else:
                self.set_state(box["msg"], "yellow")
                self.root.after(300, poll)
        poll()

    def pip_install(self, pkg, after=None):
        py = find_python(self.cfg)
        if not py:
            self.toast(tr("Python is not installed"), "error")
            return

        def work(box):
            box["msg"] = tr("Installing %s…") % pkg
            # pygame has no ready build for the newest Pythons; pygame-ce is the maintained drop-in (same 'import pygame')
            for name in ([pkg, "pygame-ce"] if pkg == "pygame" else [pkg]):
                box["msg"] = tr("Installing %s…") % name
                r = subprocess.run([py, "-m", "pip", "install", "--user", "--prefer-binary", name], capture_output=True, text=True,
                                   creationflags=subprocess.CREATE_NO_WINDOW if IS_WIN else 0, timeout=600)
                if r.returncode == 0:
                    break
            if r.returncode != 0:
                # the installed Python is too new for this package (no ready build): use Legend Code's own Python 3.12
                me = os.path.abspath(globals().get("__file__") or "")
                rt = os.path.join(os.path.dirname(os.path.dirname(me)), "runtime", "python.exe")
                if IS_WIN and os.path.isfile(rt) and os.path.abspath(rt) != os.path.abspath(py):
                    for name in (["pygame-ce", pkg] if pkg == "pygame" else [pkg]):
                        box["msg"] = tr("Installing %s…") % name
                        r = subprocess.run([rt, "-m", "pip", "install", "--prefer-binary", name], capture_output=True, text=True,
                                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=600)
                        if r.returncode == 0:
                            return rt
            if r.returncode != 0:
                raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1][:160] if (r.stderr or r.stdout).strip() else "pip failed")
            return True

        def done(res):
            if isinstance(res, Exception):
                self.toast(tr("Could not install %s") % pkg + ": " + str(res), "error", 8000)
            else:
                if isinstance(res, str):                     # switched to the built-in Python 3.12
                    self.cfg["python"] = res
                    self.toolchain(force=True)
                    self.toast(tr("Your Python is too new for %s - using Legend Code's built-in Python 3.12 (Settings > Python to change)") % pkg, "info", 8000)
                else:
                    self.toast(tr("%s installed - running again") % pkg, "success")
                (after or self.run_current)()
        self._bg_job(tr("Installing %s…") % pkg, work, done)

    def install_compiler(self):
        """Windows: download the free MinGW-w64 (GCC) build from WinLibs into %LOCALAPPDATA%\\LegendCode - no admin, no PATH edits."""
        if getattr(self, "_installing_cc", False):
            return
        self._installing_cc = True
        dest = os.path.join(LC_TOOLS, "mingw64")

        def work(box):
            import zipfile
            box["msg"] = tr("Finding the latest C++ compiler…")
            req = urllib.request.Request("https://api.github.com/repos/brechtsanders/winlibs_mingw/releases/latest", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                rel = json.loads(r.read().decode("utf-8"))
            assets = [a for a in rel.get("assets", []) if a["name"].endswith(".zip") and "x86_64" in a["name"] and "posix-seh" in a["name"]
                      and "llvm" not in a["name"].lower()]
            assets.sort(key=lambda a: ("ucrt" not in a["name"], a["size"]))
            if not assets:
                raise RuntimeError("no download found")
            a = assets[0]
            os.makedirs(LC_TOOLS, exist_ok=True)
            tmp = os.path.join(LC_TOOLS, "mingw-download.zip")
            with urllib.request.urlopen(urllib.request.Request(a["browser_download_url"], headers={"User-Agent": UA}), timeout=60) as r, open(tmp, "wb") as f:
                total, got = a["size"] or 1, 0
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    box["msg"] = tr("Downloading C++ compiler… %d%%") % (got * 100 // total)
            box["msg"] = tr("Unpacking C++ compiler…")
            shutil.rmtree(dest, ignore_errors=True)
            with zipfile.ZipFile(tmp) as z:
                z.extractall(LC_TOOLS)                # the zip holds a top folder 'mingw64'
            os.remove(tmp)
            gxx = os.path.join(dest, "bin", "g++.exe")
            if not os.path.isfile(gxx):
                raise RuntimeError("g++.exe missing after unpacking")
            return gxx

        def done(res):
            self._installing_cc = False
            if isinstance(res, Exception):
                self.toast(tr("Compiler install failed") + ": " + str(res)[:120], "error", 9000,
                           action=(tr("Download page"), lambda: webbrowser.open("https://winlibs.com")))
            else:
                self.cfg["cxx"] = ""
                self.toolchain(force=True)
                self.toast(tr("C/C++ is ready - running your code"), "success", 4000)
                self.run_current()
        self.toast(tr("Installing the C/C++ compiler (about 250 MB, one time only)…"), "info", 5000)
        self._bg_job(tr("Finding the latest C++ compiler…"), work, done)

    def _no_compiler_help(self, is_cpp):
        name = "g++" if is_cpp else "gcc"
        if IS_WIN:
            how = ("Windows: click 'Install' on the message at the bottom - Legend Code downloads the free GCC compiler for you "
                   "(one time, no admin needed). Or set your own compiler path in Settings > C/C++.")
        elif IS_MAC:
            how = "macOS: run  xcode-select --install  in Terminal."
        else:
            how = "Linux: run  sudo apt install build-essential  (or your distro's equivalent)."
        return "⚠ No %s compiler found.\n%s\n" % (name, how)

    def stop_run(self):
        if self.runner.running:
            self.runner.stop()
            self._kick_poll()
            (self.bottom.term if self.run_started or self.phase == "run" else self.bottom.output).append("\n■ Stopped\n", "warn")
            self._run_finished()
            self.set_state("Stopped", "yellow")

    def _run_finished(self):
        self.run_btn.set_enabled(True)
        self.stop_btn.set_enabled(False)
        self.runview.stop_b.set_enabled(False)

    def send_stdin(self):
        line = self.stdin_var.get()
        if not self.runner.running:
            return
        if self.runner.send(line + "\n"):
            self.bottom.term.append(line + "\n", "in")
        self.stdin_var.set("")

    def close_stdin(self):
        self.runner.close_stdin()
        if self.runner.running:
            self.toast("Input closed (EOF sent)", "info", 1400)

    def clear_view(self, name):
        if name == "Terminal":
            self.bottom.term.clear()
        elif name == "Output":
            self.bottom.output.clear()
        elif name == "Problems":
            self.diags_run, self._diag_keys = [], set()
            self.run_errors = {}
            for e in self.editors:
                e.clear_run_errors()
            self._sched_problems()
        else:
            self.bottom.debug.clear()

    def last_run_dir(self):
        ed = self.last_run
        if ed and ed.path:
            return os.path.dirname(os.path.abspath(ed.path))
        return TMP

    def _find_editor(self, path):
        norm = os.path.normcase(os.path.abspath(path))
        for ed in self.editors:
            if ed.path and os.path.normcase(os.path.abspath(ed.path)) == norm:
                return ed
        return self.tmp_map.get(norm)

    def _mark_run_errors(self):
        for path, lines in self.run_errors.items():
            ed = self._find_editor(path)
            if ed and ed in self.editors:
                ed.set_run_errors(lines)

    def goto_file(self, path, line, col=1):
        ed = self._find_editor(path)
        if ed and ed not in self.editors:
            ed = None
        if not ed and os.path.exists(path):
            ed = self.open_file(path)
        if ed:
            self.switch_to(ed)
            ed.goto(line, col)

    def goto_diag(self, d):
        ed = d.get("ed")
        if ed is not None and ed in self.editors:
            self.switch_to(ed)
            ed.goto(d["line"], d["col"])
        else:
            self.goto_file(d["path"], d["line"], d["col"])

    # ---- problems -----------------------------------------------------------------------------------------------------
    def add_diag(self, kind, path, line, col, msg):
        key = (os.path.normcase(os.path.abspath(path)), line, kind, msg)
        if key in self._diag_keys:
            return
        self._diag_keys.add(key)
        self.diags_run.append(dict(kind=kind, path=path, line=line, col=col, msg=msg))
        if kind == "error":
            self.run_errors.setdefault(os.path.normcase(os.path.abspath(path)), set()).add(line)
            self._mark_run_errors()
        self._sched_problems()

    def update_problems_syntax(self, ed):
        if ed not in self.editors:
            return
        lst = []
        if ed.syn_line:
            lst.append(dict(kind="error", path=ed.path or ed.title(), line=ed.syn_line, col=1, ed=ed,
                            msg=re.sub(r"\s*\(line \d+\)$", "", ed.syn_msg)))
        for ln, c0, c1, kind, msg in getattr(ed, "lint", []):
            if kind != "hint":
                lst.append(dict(kind="error" if kind == "error" else "warning", path=ed.path or ed.title(), line=ln, col=c0 + 1, ed=ed, msg=msg))
        if lst:
            self.diags_syntax[ed] = lst
        else:
            self.diags_syntax.pop(ed, None)
        self._sched_problems()

    def _sched_problems(self):
        if self._prob_job is None:
            self._prob_job = self.root.after(120, self.refresh_problems)

    def refresh_problems(self):
        self._prob_job = None
        diags = list(self.diags_run) + [d for v in self.diags_syntax.values() for d in (v if isinstance(v, list) else [v])]
        errs = sum(1 for d in diags if d["kind"] == "error")
        warns = len(diags) - errs
        if self._built("bottom"):
            self.bottom.problems.refresh(diags)
            self.bottom.set_problem_count(errs, warns)
        self.st_prob.configure(text="✖ %d   ▲ %d" % (errs, warns))
        self.st_prob.fg_override = self.theme["red"] if errs else (self.theme["yellow"] if warns else None)
        self.st_prob.retheme()

    def _poll(self):
        self._poll_ai()
        try:
            for _ in range(400):
                gen, kind, *rest = self.runner.q.get_nowait()
                if gen != self.runner.gen and kind != "done":
                    continue
                view = self.bottom.term if (self.run_started or self.phase == "run") else self.bottom.output
                if kind == "out":
                    view.append(rest[0], rest[1])
                elif kind == "info":
                    view.append(rest[0], "info")
                elif kind == "started":
                    self.run_started = True
                    self.phase = "run"
                    self.stdin.configure(state="normal")
                    self.show_panel(True, "Terminal")
                    self.bottom.term.append("▶ Running\n", "info")
                    self.set_state("Running…", "yellow")
                elif kind == "missing":
                    view.append("⚠ Could not start the program: %s\n" % rest[0], "err")
                    if "No such file" in rest[0] or "cannot find" in rest[0].lower():
                        view.append("Check the interpreter/compiler path in Settings.\n", "warn")
                elif kind == "done":
                    if gen != self.runner.gen:
                        continue
                    rc, secs = rest
                    ok = rc == 0
                    if self.run_started or self.phase == "run":
                        self.bottom.term.append("\n%s Process finished with exit code %s in %.2fs\n" % ("✔" if ok else "✖", rc, secs),
                                                "info" if ok else "err")
                        self.set_state("Finished" if ok else "Exited with code %s" % rc, "green" if ok else "red")
                        if not ok:
                            mm = re.search(r"No module named '([\w]+)", self.last_error_text())
                            if mm:
                                pkg = {"cv2": "opencv-python", "PIL": "pillow", "sklearn": "scikit-learn", "yaml": "pyyaml"}.get(mm.group(1), mm.group(1))
                                self.toast(tr("Package '%s' is missing") % pkg, "warn", 9000, action=(tr("Install"), lambda p=pkg: self.pip_install(p)))
                            else:
                                self.toast("Program exited with code %s" % rc, "error", 5000, action=(tr("Explain"), self.assistant_error_help))
                    else:
                        if ok:
                            self.set_state("Build OK", "green")
                            self.toast("Build successful", "success")
                        else:
                            self.set_state("Build failed", "red")
                            self.toast("Build failed - click an error to jump to it", "error", 6000, action=(tr("Explain"), self.assistant_error_help))
                            self.show_panel(True, "Output")
                    self._run_finished()
        except queue.Empty:
            pass
        if self.runner.running or self.ai_jobs or not self.runner.q.empty() or not self.ai_q.empty():
            self._poll_job = self.root.after(20, self._poll)
        else:
            self._poll_job = None            # nothing running: no timer at all (an idle IDE wakes up almost never)

    def _kick_poll(self):
        if self._poll_job is None:
            self._poll_job = self.root.after(5, self._poll)

    # ---- AI glue -----------------------------------------------------------------------------------------------------
    def ai_request(self, system, messages, on_delta=None, on_done=None, on_error=None, max_tokens=1800, chat=False):
        if not self.ai.ready():
            self.open_settings("AI")
            return None
        self.ai_rid += 1
        rid = self.ai_rid
        cancel = threading.Event()
        self.ai_jobs[rid] = dict(delta=on_delta, done=on_done, error=on_error, cancel=cancel)
        self.ai.start(system, messages, self.ai_q, rid, cancel, max_tokens, chat)
        self._kick_poll()
        self.set_status("✦ " + tr("Assistant") + "…")
        self.log("AI request via %s" % self.ai.describe())
        return rid

    def ai_cancel(self, rid=None):
        if rid is None:
            for j in self.ai_jobs.values():
                j["cancel"].set()
            self.ai_jobs.clear()
        else:
            j = self.ai_jobs.pop(rid, None)
            if j:
                j["cancel"].set()

    def _poll_ai(self):
        try:
            for _ in range(300):
                rid, kind, data = self.ai_q.get_nowait()
                job = self.ai_jobs.get(rid)
                if not job:
                    continue
                if kind == "delta":
                    if job["delta"]:
                        job["delta"](data)
                else:
                    self.ai_jobs.pop(rid, None)
                    if kind == "done" and job["done"]:
                        job["done"]()
                    elif kind == "error" and job["error"]:
                        job["error"](data)
        except queue.Empty:
            pass

    def ai_review(self, code, ctx=None):
        """Show exactly what the AI would change (red = removed, green = added) and apply only on 'Apply'."""
        import difflib
        ctx = ctx or {}
        ed = ctx.get("ed") if ctx.get("ed") in self.editors else self.cur
        if not ed:
            return
        t, old = ed.text, None
        marks = ctx.get("sel")
        if marks and ed is ctx.get("ed"):
            try:
                old = t.get(marks[0], marks[1])
            except tk.TclError:
                old = None
        if old is None:
            old = t.get("sel.first", "sel.last") if t.tag_ranges("sel") else ed.get_text()
        diff = list(difflib.unified_diff(old.splitlines(), code.splitlines(), "before", "after", n=2, lineterm=""))[2:]
        if not diff:
            self.toast(tr("No changes: the code is already the same"), "info", 2400)
            return
        th = self.theme
        w = tk.Toplevel(self.root)
        w.title(tr("Review AI changes"))
        w.configure(bg=th["bg"])
        w.transient(self.root)
        self.root.update_idletasks()
        ww, wh = min(900, max(560, int(self.root.winfo_width() * .6))), min(620, max(380, int(self.root.winfo_height() * .62)))
        w.geometry("%dx%d+%d+%d" % (ww, wh, self.root.winfo_rootx() + (self.root.winfo_width() - ww) // 2,
                                    self.root.winfo_rooty() + (self.root.winfo_height() - wh) // 2))
        add = sum(1 for l in diff if l.startswith("+"))
        rem = sum(1 for l in diff if l.startswith("-"))
        tk.Label(w, text="+%d   −%d" % (add, rem), bg=th["bg"], fg=th["fg"], font=self.ui_font, anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        bar = tk.Frame(w, bg=th["bg"])
        bar.pack(side="bottom", fill="x", padx=12, pady=10)
        box = tk.Text(w, bg=th.get("editor", th["bg"]), fg=th["fg"], font=self.font,
                      bd=0, highlightthickness=0, wrap="none", padx=10, pady=8)
        box.pack(fill="both", expand=True, padx=12)
        box.tag_configure("add", background=mix(th["bg"], ACCENTS["green"], .22))
        box.tag_configure("rem", background=mix(th["bg"], ACCENTS["rose"], .22))
        box.tag_configure("hunk", foreground=th.get("muted", th["fg"]))
        for l in diff:
            box.insert("end", l + "\n", "add" if l.startswith("+") else "rem" if l.startswith("-") else "hunk" if l.startswith("@@") else "")
        box.configure(state="disabled")

        def apply_():
            w.destroy()
            self.ai_apply(code, "replace", ctx)
        Btn(bar, "Apply", apply_, kind="primary", role="bg", height=28, padx=14).pack(side="right")
        Btn(bar, "Cancel", w.destroy, kind="outline", role="bg", height=28, padx=12).pack(side="right", padx=6)
        w.bind("<Escape>", lambda e: w.destroy())
        w.bind("<Return>", lambda e: apply_())
        w.focus_set()

    def ai_apply(self, code, mode, ctx=None):
        ctx = ctx or {}
        ed = ctx.get("ed")
        if ed not in self.editors:
            ed = self.cur
        if not ed:
            return
        t = ed.text
        t.edit_separator()
        if mode == "insert":
            t.insert("insert", code)
        else:
            marks = ctx.get("sel")
            done = False
            if marks and ed is ctx.get("ed"):
                try:
                    t.delete(marks[0], marks[1])
                    t.insert(marks[0], code)
                    done = True
                except tk.TclError:
                    done = False
            if not done:
                if t.tag_ranges("sel"):
                    a = t.index("sel.first")
                    t.delete("sel.first", "sel.last")
                    t.insert(a, code)
                else:
                    t.delete("1.0", "end-1c")
                    t.insert("1.0", code)
                    t.mark_set("insert", "1.0")
                    t.see("insert")
        t.edit_separator()
        self.switch_to(ed)
        self.toast("AI code applied - Ctrl+Z to undo", "success", 2400)

    def ai_fix_error(self):
        if self.cur and not self.home_visible:
            self.show_ai(True)
            self.ai_panel.quick("fix")
        else:
            self.toast("Open the file with the error first", "warn")

    def ai_inline(self):
        ed = self.cur
        if not ed or self.home_visible:
            return
        th = self.theme
        t = ed.text
        bb = t.bbox("insert")
        w = tk.Toplevel(self.root)
        borderless(w)
        w.geometry("+%d+%d" % (t.winfo_rootx() + (bb[0] if bb else 40), t.winfo_rooty() + (bb[1] + bb[3] + 6 if bb else 40)))
        w.configure(bg=th["accent"])
        inner = tk.Frame(w, bg=th["pop"])
        inner.pack(padx=1, pady=1)
        TLabel(inner, text="✦ Ask the assistant   ·   Enter = run   ·   Esc = cancel   ·   empty = continue the code",
                 bg=th["pop"], fg=th["muted"], font=self.ui_font, padx=10, pady=6, anchor="w").pack(fill="x")
        e = tk.Entry(inner, width=64, font=self.font)
        style_entry(e, "panel2")
        e.pack(padx=10, pady=(0, 10), ipady=5)

        def go(ev=None):
            prompt = e.get().strip()
            w.destroy()
            self._ai_inline_run(ed, prompt)
            return "break"

        def cancel(ev=None):
            w.destroy()
            ed.text.focus_set()
            return "break"
        e.bind("<Return>", go)
        e.bind("<Escape>", cancel)
        self.root.after(10, lambda: e.winfo_exists() and e.focus_force())

    def _ai_inline_run(self, ed, prompt):
        t = ed.text
        self.ai_panel.mark_n += 1
        na, nb = "ai_ia%d" % self.ai_panel.mark_n, "ai_ib%d" % self.ai_panel.mark_n
        has_sel = bool(t.tag_ranges("sel"))
        if has_sel:
            a, b = t.index("sel.first"), t.index("sel.last")
            sel = t.get(a, b)
        else:
            a = b = t.index("insert")
            sel = ""
        t.mark_set(na, a)
        t.mark_gravity(na, "left")
        t.mark_set(nb, b)
        t.mark_gravity(nb, "right")
        before = t.get("1.0", a)[-5000:]
        after = t.get(b, "end-1c")[:2500]
        if has_sel:
            user = ("Instruction: %s\n\nCode before the selection:\n```\n%s\n```\n\nSelected code to rewrite:\n```\n%s\n```"
                    "\n\nCode after the selection:\n```\n%s\n```" % (prompt or "Improve this code", before, sel, after))
        else:
            user = ("Instruction: %s\n\nCode before the cursor:\n```\n%s\n```\n\nCode after the cursor:\n```\n%s\n```"
                    % (prompt or "Continue the code naturally from the cursor.", before, after))
        buf = []

        def done():
            code = extract_code("".join(buf))
            if not code.strip():
                self.toast("The AI returned nothing", "warn")
                return
            try:
                t.edit_separator()
                t.delete(na, nb)
                t.insert(na, code)
                t.edit_separator()
            except tk.TclError:
                return
            self.toast("AI code inserted - Ctrl+Z to undo", "success", 2400)
            self.set_status("")

        def error(msg):
            self.set_status("⚠ " + msg)
            self.toast(msg, "error", 5000)
        self.ai_request(AI_INLINE_SYSTEM.format(lang=LANG_LABEL[ed.lang]), [{"role": "user", "content": user}],
                        on_delta=buf.append, on_done=done, on_error=error, max_tokens=2048)

    # ---- dialogs ---------------------------------------------------------------------------------------------------------
    def palette(self):
        CommandPalette(self)

    def open_settings(self, page="General"):
        if not isinstance(page, str):
            page = "General"
        if self.settings_win is not None:
            try:
                if self.settings_win.top.winfo_exists():
                    self.settings_win.show_page(page)
                    self.settings_win.top.lift()
                    self.settings_win.top.focus_force()
                    return
            except tk.TclError:
                pass
        self.settings_win = SettingsWindow(self, page)

    def show_help(self):
        th = self.theme
        w = tk.Toplevel(self.root)
        w.title("Keyboard shortcuts")
        w.geometry("560x600")
        w.configure(bg=th["pop"])
        w.transient(self.root)
        t = tk.Text(w, bg=th["pop"], fg=th["fg"], bd=0, padx=22, pady=16, font=self.font, wrap="word", highlightthickness=0, spacing1=1)
        t.pack(fill="both", expand=True)
        t.tag_configure("h", foreground=th["accent"], font=self.ui_bold, spacing1=10, spacing3=2)
        for head, body in (
                ("RUN", "  F5 / Ctrl+F5   Run            F7   Build only / check errors\n  Shift+F5        Stop"),
                ("FILES", "  Ctrl+N / O / S      New / Open / Save\n  Ctrl+Shift+S        Save as\n  Ctrl+Shift+O        Open folder\n  Ctrl+W              Close tab\n  Ctrl+Tab            Next tab"),
                ("EDITING", "  Tab / Shift+Tab     Indent / outdent (also snippets: main, for, cp ...)\n  Ctrl+/              Toggle comment\n  Ctrl+D              Duplicate line\n  Ctrl+Shift+K        Delete line\n  Alt+Up / Alt+Down   Move line\n  Ctrl+Space          Autocomplete\n  Ctrl+[              Fold / unfold block\n  Ctrl+F / H          Find / Replace\n  Ctrl+G              Go to line\n  Ctrl+Shift+R        Go to function / class"),
                ("VIEW", "  Ctrl+B              Toggle sidebar\n  Ctrl+J              Toggle bottom panel\n  Ctrl+Shift+E / F    Explorer / Search\n  Ctrl+Shift+P        Command palette\n  Ctrl+Shift+T        Change theme\n  Ctrl+,              Settings\n  Ctrl + / - / 0      Zoom"),
                ("AI", "  Ctrl+L              Open the AI chat\n  Ctrl+K              Ask the AI to write code at the cursor\n  Fix with AI         Button in the bottom panel")):
            t.insert("end", head + "\n", "h")
            t.insert("end", K(body) + "\n")
        t.configure(state="disabled")
        w.bind("<Escape>", lambda e: w.destroy())

    # ---- session ---------------------------------------------------------------------------------------------------------------
    def _autosave_step(self):
        try:
            if self.cfg.get("autosave"):
                if time.time() - self._last_save_tick >= max(5, int(self.cfg.get("autosave_secs", 30))):
                    self._last_save_tick = time.time()
                    n = 0
                    for ed in self.editors:
                        if ed.dirty and ed.path and self._write(ed, ed.path, quiet=True):
                            n += 1
                    if n:
                        self.set_status("Auto-saved %d file%s" % (n, "" if n == 1 else "s"))
        except Exception:
            pass


    def _snapshot(self):
        tabs = []
        for e in self.editors:
            if getattr(e, "room", None) is not None:
                continue                                   # shared room tabs come from the room, not the session file
            txt = e.get_text()
            keep = (e.dirty or not e.path) and len(txt) < 3_000_000
            try:
                cur, y = e.text.index("insert"), e.text.yview()[0]
            except tk.TclError:
                cur, y = "1.0", 0.0
            tabs.append(dict(path=e.path, lang=e.lang, text=txt if keep else None, dirty=bool(e.dirty), cursor=cur, y=y, n=e.untitled_n))
        plain = [e for e in self.editors if getattr(e, "room", None) is None]
        return dict(v=2, tabs=tabs, active=plain.index(self.cur) if self.cur in plain else 0, home=self.home_visible)

    def save_session(self, force=False):
        """Write the open tabs (including unsaved text, cursor and scroll) so the next start continues exactly here."""
        if self.safe and not self.editors:
            return
        sig = (tuple((e.path, e.dirty, e.rev) for e in self.editors), self.editors.index(self.cur) if self.cur in self.editors else -1)
        if not force and sig == self._backup_hash:
            return
        self._backup_hash = sig
        try:
            tmp = SESSION_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._snapshot(), f, ensure_ascii=False)
            os.replace(tmp, SESSION_PATH)
        except Exception:
            pass

    def _backup_step(self):
        self.save_session()

    def _update_check(self):
        """Background self-update: if the latest GitHub release has a newer build, download it, check its hash and that it
        compiles, then swap the file. It takes effect on the next start; a failed check never touches the working copy."""
        if not self.cfg.get("auto_update", True):
            return
        me = os.path.abspath(globals().get("__file__") or "")
        if os.path.basename(me) != "legend_code_main.py":
            return                                         # running from source / tests: nothing to update

        def work():
            import hashlib
            try:
                best, base = None, UPDATE_BASE
                for b in ([BETA_BASE] if self.cfg.get("beta") else []) + [UPDATE_BASE]:
                    try:
                        with urllib.request.urlopen(urllib.request.Request(b + "version.json", headers={"User-Agent": UA}), timeout=15) as r:
                            inf = json.loads(r.read().decode("utf-8"))
                    except Exception:
                        continue
                    if best is None or int(inf.get("build", 0)) > int(best.get("build", 0)):
                        best, base = inf, b
                if best is None:
                    return
                info = best
                build = int(info.get("build", 0))
                if build <= APP_BUILD:
                    return
                with urllib.request.urlopen(urllib.request.Request(base + "legend_code_main.py", headers={"User-Agent": UA}), timeout=60) as r:
                    data = r.read()
                if hashlib.sha256(data).hexdigest() != info.get("sha256"):
                    raise RuntimeError("update hash mismatch")
                compile(data.decode("utf-8"), "legend_code_main.py", "exec")
                tmp = me + ".new"
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, me)
                for p in glob.glob(os.path.join(os.path.dirname(me), "__pycache__", "legend_code_main*.pyc")):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
                self._update_ready = info.get("notes") or str(build)
            except Exception as e:
                self._update_err = str(e)[:200]
        threading.Thread(target=work, daemon=True).start()

    def _maint_tick(self):
        if getattr(self, "_update_ready", None) and not getattr(self, "_update_told", False):
            self._update_told = True
            self.toast(tr("Legend Code was updated. Restart it to use the new version."), "info", 15000,
                       action=(_A("Restart now", "أعد التشغيل"), self.restart_app))
        self._autosave_step()
        self.save_session()
        try:                                                  # settings are written whenever they changed
            sig = json.dumps(self.cfg, sort_keys=True, default=str)
            if sig != getattr(self, "_cfg_sig", None):
                self._cfg_sig = sig
                save_config(self.cfg)
        except Exception:
            pass
        self.root.after(6000, self._maint_tick)

    def _recover_backup(self, path=None):
        """Re-open the tabs of the last session, with unsaved text, cursor and scroll position. Returns how many tabs came back."""
        try:
            with open(path or SESSION_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return 0
        if isinstance(data, list):                          # format of older versions: just the unsaved buffers
            data = dict(tabs=[dict(path=i.get("path"), lang=i.get("lang"), text=i.get("text"), dirty=bool(i.get("dirty")), cursor="1.0", y=0.0)
                              for i in data if isinstance(i, dict)], active=0)
        opened = []
        for t in data.get("tabs", []):
            try:
                p, text = t.get("path"), t.get("text")
                ed = None
                if p and os.path.isfile(p):
                    ed = self.open_file(p)
                if ed is None and text is not None:
                    ed = self.add_editor(None, text, t.get("lang") or "python")
                    ed.dirty = bool(t.get("dirty", True))
                    if t.get("n"):
                        ed.untitled_n = t["n"]
                elif ed is not None and text is not None and ed.get_text() != text:
                    ed.text.delete("1.0", "end-1c")
                    ed.text.insert("1.0", text)
                    ed.dirty = True
                if ed is None:
                    continue
                try:
                    ed.text.mark_set("insert", t.get("cursor") or "1.0")
                    ed.text.yview_moveto(float(t.get("y") or 0.0))
                except (tk.TclError, ValueError):
                    pass
                opened.append(ed)
            except Exception:
                continue
        if opened:
            idx = max(0, min(int(data.get("active", 0) or 0), len(opened) - 1))
            self.switch_to(opened[idx])
            self.tabbar.refresh()
        return len(opened)

    def _restore_session(self):
        self._instant = True
        try:
            self._restore_session_inner()
        finally:
            self._instant = False

    def _restore_session_inner(self):
        mode = "welcome" if self.safe else self.cfg.get("startup", "restore")
        recovered = 0
        if mode == "restore":
            if self.cfg.get("hot_exit", True) and os.path.exists(SESSION_PATH):
                self._recover_backup()
                recovered = sum(1 for e in self.editors if e.dirty)
            if not self.editors:
                for p in self.cfg.get("files", []):
                    if os.path.isfile(p):
                        self.open_file(p)
        if self.cfg.get("folder") and os.path.isdir(self.cfg["folder"]) and not self.safe:
            self.explorer.set_root(self.cfg["folder"])
        for p in sys.argv[1:]:
            if isinstance(p, str) and os.path.isfile(p):
                try:
                    self.open_file(os.path.abspath(p))
                except Exception:
                    pass
        if mode == "new" and not self.editors:
            self.new_file()
        if self.editors:
            idx = int(self.cfg.get("active", 0)) if mode == "restore" else 0
            self.switch_to(self.editors[min(max(idx, 0), len(self.editors) - 1)])
        else:
            self.show_home()
        self.view = self.cfg.get("sidebar_view", "explorer")
        self.show_view(self.view)
        if self.cfg.get("sidebar_open", True):
            self.show_sidebar(True)
        if self.cfg.get("panel_open") and not self.safe:
            self.show_panel(True, self.cfg.get("panel_tab", "Terminal"))
        if self.cfg.get("ai_open") and not self.safe:
            self.show_ai(True)
        if self.cfg.get("maximized") and not self.safe:
            try:
                self.root.state("zoomed")
            except tk.TclError:
                pass
        self.refresh_problems()
        self.set_state(tr("Ready"), "green")
        self.set_status(tr("Press F5 to run"))
        self._slow_tick_once()
        if recovered:
            self.toast(tr("Continued where you left off (unsaved changes included)"), "success", 3200)
        self.apply_chrome()

    def _slow_tick_once(self):
        try:
            self.st_ai.configure(text="✦ " + self.ai.describe())
        except Exception:
            pass

    def on_quit(self):
        if self.cfg.get("confirm_exit") and not messagebox.askyesno(APP, "Close Legend Code?"):
            return
        if self.runner.running and not messagebox.askyesno(APP, "A program is still running. Stop it and quit?"):
            return
        hot = self.cfg.get("hot_exit", True)
        for ed in ([] if hot else list(self.editors)):
            if ed.dirty and (ed.path or ed.get_text().strip()):
                self.switch_to(ed)
                ans = messagebox.askyesnocancel(APP, "Save changes to %s?" % ed.title())
                if ans is None:
                    return
                if ans and not self.save(ed):
                    return
                if not ans:
                    ed.dirty = False           # the user chose to discard it
        self._save_layout()
        if not (self.safe and not self.editors):                # a safe start must not wipe the saved session
            self.cfg["files"] = [e.path for e in self.editors if e.path]
            self.cfg["active"] = self.editors.index(self.cur) if self.cur in self.editors else 0
        try:
            st = self.root.state()
            self.cfg["maximized"] = st == "zoomed"
            if st == "normal" and not getattr(self, "_fullscreen", False):                    # a minimised window reports (-32000,-32000): never store that
                self.cfg["geometry"] = self.root.geometry()
        except tk.TclError:
            pass
        save_config(self.cfg)
        if hot:
            self.save_session(force=True)
        else:
            try:
                if os.path.exists(SESSION_PATH):
                    os.remove(SESSION_PATH)
            except Exception:
                pass
        if self._built("ai_panel"):
            save_chat(self.ai_panel.msgs)
        self.ai_cancel()
        self.runner.stop(wait=True)
        if getattr(self, "_restart_after", False):
            self._spawn_again()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ----------------------------------------------------------------------------
#  Command palette (Ctrl+Shift+P)
# ----------------------------------------------------------------------------
_SYM_PY = re.compile(r"^([ \t]*)(?:async[ \t]+)?(def|class)[ \t]+([A-Za-z_]\w*)")
_SYM_C_TYPE = re.compile(r"^[ \t]*(?:template[ \t]*<[^>]*>[ \t]*)?(class|struct|enum(?:[ \t]+class)?|namespace)[ \t]+([A-Za-z_]\w*)")
_SYM_C_FN = re.compile(r"^[ \t]*(?:[A-Za-z_][\w:<>,]*[ \t\*&]+)+\**&?([A-Za-z_~][\w:~]*)[ \t]*\(")
_C_NOT_FN = {"if", "for", "while", "switch", "return", "else", "do", "case", "sizeof", "catch", "new", "delete", "throw"}


def find_symbols(src, lang):
    """Functions and classes in one file, as (name, kind, line) in file order. Pure: easy to test."""
    out, lines = [], src.split("\n")
    if lang == "python":
        stack, in_str = [], None                     # stack of (indent, name) for Class.method names
        for i, ln in enumerate(lines, 1):
            if in_str:
                if in_str in ln:
                    in_str = None
                continue
            m = _SYM_PY.match(ln)
            if not m:
                st = ln.strip()
                for q in ('"""', "'''"):
                    if st.count(q) % 2 == 1:
                        in_str = q
                        break
                continue
            ind = len(m.group(1).expandtabs(4))
            while stack and stack[-1][0] >= ind:
                stack.pop()
            name = ".".join([n for _, n in stack] + [m.group(3)])
            out.append((name, m.group(2), i))
            stack.append((ind, m.group(3)))
        return out
    if lang in ("c", "cpp"):
        in_cmt = False
        for i, ln in enumerate(lines, 1):
            code = ln
            if in_cmt:
                if "*/" not in code:
                    continue
                code, in_cmt = code.split("*/", 1)[1], False
            if "/*" in code and "*/" not in code.split("/*", 1)[1]:
                code, in_cmt = code.split("/*", 1)[0], True
            code = code.split("//", 1)[0]
            st = code.strip()
            if not st or st.startswith("#"):
                continue
            m = _SYM_C_TYPE.match(code)
            if m and (not st.endswith(";") or "{" in st):      # skip forward declarations only
                out.append((m.group(2), m.group(1).split()[0], i))
                continue
            m = _SYM_C_FN.match(code)
            if not m or m.group(1) in _C_NOT_FN or st.endswith(";"):
                continue
            nxt = ""
            for j in range(i, min(i + 3, len(lines))):        # the body may open on a following line
                if lines[j].strip():
                    nxt = lines[j].strip()
                    break
            if "{" in code or nxt.startswith("{") or (code.rstrip().endswith(",") or nxt.startswith(":")):
                out.append((m.group(1), "function", i))
        return out
    return out


def build_commands(app):
    ed = app._ed
    q = lambda k: app.ai_panel.quick(k)
    C = [("New Python File", "Ctrl+N", lambda: app.new_file("python")),
         ("New C++ File", "", lambda: app.new_file("cpp", starter=True)),
         ("New C File", "", lambda: app.new_file("c", starter=True)),
         ("Open File", "Ctrl+O", app.open_file), ("Open Folder", "Ctrl+Shift+O", app.open_folder),
         ("Save", "Ctrl+S", app.save), ("Save As", "Ctrl+Shift+S", app.save_as), ("Save All", "", app.save_all),
         ("Close Tab", "Ctrl+W", app.close_current),
         ("Run", "F5", app.run_current), ("Run without debugging", "Ctrl+F5", app.run_current),
         ("Build", "F7", lambda: app.run_current(build_only=True)), ("Stop", "Shift+F5", app.stop_run),
         ("Full Screen", "F11", app.toggle_fullscreen), ("Toggle Sidebar", "Ctrl+B", app.toggle_sidebar), ("Toggle Terminal / Bottom Panel", "Ctrl+J", app.toggle_panel),
         ("Toggle AI", "Ctrl+L", app.toggle_ai),
         ("Show Explorer", "Ctrl+Shift+E", lambda: app.activity("explorer", True)),
         ("Search in Files", "Ctrl+Shift+F", lambda: app.activity("search", True)),
         ("Show Problems", "", lambda: app.show_panel(True, "Problems")),
         ("Show Output", "", lambda: app.show_panel(True, "Output")),
         ("Show Debug Console", "", lambda: app.show_panel(True, "Debug Console")),
         ("Settings", "Ctrl+,", app.open_settings), ("Change Theme", "Ctrl+Shift+T", app._theme_menu),
         ("Find", "Ctrl+F", lambda: app.findbar.show()), ("Replace", "Ctrl+H", lambda: app.findbar.show(True)),
         ("Go to Line", "Ctrl+G", app.goto_line), ("Go to Symbol", "Ctrl+Shift+R", app.goto_symbol),
         ("Format Document", "", app.format_document),
         ("Toggle Comment", "Ctrl+/", lambda: ed(lambda e: e.toggle_comment())),
         ("Fold All", "", lambda: ed(lambda e: e.fold_all())), ("Unfold All", "", lambda: ed(lambda e: e.unfold_all())),
         ("Toggle Word Wrap", "", app.toggle_wrap),
         ("Zoom In", "Ctrl+=", lambda: app.zoom(1)), ("Zoom Out", "Ctrl+-", lambda: app.zoom(-1)), ("Reset Zoom", "Ctrl+0", lambda: app.zoom(0)),
         ("Home Page", "", app.show_home), ("Keyboard Shortcuts", "", app.show_help),
         ("AI: Explain Code", "", lambda: q("explain")), ("AI: Fix Errors", "", lambda: q("fix")),
         ("AI: Improve Code", "", lambda: q("improve")), ("AI: Refactor", "", lambda: q("refactor")),
         ("AI: Generate Code", "", lambda: q("generate")), ("AI: Add Comments", "", lambda: q("comment")),
         ("AI: Write Tests", "", lambda: q("tests")), ("AI: Ask Inline at Cursor", "Ctrl+K", app.ai_inline),
         ("AI Settings", "", lambda: app.open_settings("AI"))]
    for n in THEME_ORDER:
        C.append(("Theme: " + n, "", lambda n=n: app.set_theme(n)))
    for n in TEMPLATES:
        C.append(("New from Template: " + n, "", lambda n=n: app.new_from_template(n)))
    return C


def fuzzy_score(q, s):
    """Lower is better; None = no match (every query letter must appear in order)."""
    q, s = q.lower(), s.lower()
    if q in s:
        return -10 + s.index(q) * .1
    i, score, last = 0, 0.0, -2
    for ch in q:
        j = s.find(ch, i)
        if j < 0:
            return None
        score += (0 if j == last + 1 else 1) + j * .01
        last, i = j, j + 1
    return score


class CommandPalette:
    MAXROWS = 9

    def __init__(self, app, cmds=None, hint="Type a command…", empty="No matching commands",
                 foot="↑ ↓ to choose · Enter to run · Esc to close", raw=False):
        app.close_popup()
        self.app = app
        th = T()
        self.cmds = build_commands(app) if cmds is None else cmds
        self.empty, self.raw = empty, raw                # raw: names are code, never translate them
        self.shown = []
        self.sel = 0
        w = tk.Toplevel(app.root)
        self.w = w
        w.withdraw()
        borderless(w)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        w.configure(bg=th["border"])
        body = tk.Frame(w, bg=th["pop"])
        body.pack(padx=1, pady=1, fill="both", expand=True)
        self.var = tk.StringVar()
        self.entry = tk.Entry(body, textvariable=self.var, font=(app.ui_font.cget("family"), fs(12)))
        style_entry(self.entry, "pop")
        self.entry.configure(highlightthickness=0)
        self.entry.pack(fill="x", padx=16, pady=(14, 10), ipady=4)
        self.hint = TLabel(body, text=hint, bg=th["pop"], fg=th["dim"], font=(app.ui_font.cget("family"), fs(12)))
        self.hint.place(x=20, y=17)
        self.hint.bind("<Button-1>", lambda e: self.entry.focus_set())
        self.var.trace_add("write", lambda *a: self.hint.place_forget() if self.var.get() else self.hint.place(x=20, y=17))
        tk.Frame(body, height=1, bg=th["border"]).pack(fill="x")
        self.list = tk.Frame(body, bg=th["pop"])
        self.list.pack(fill="x", padx=6, pady=6)
        self.foot = TLabel(body, text=foot, bg=th["pop"], fg=th["dim"], font=app.ui_font, anchor="w", padx=16, pady=6)
        self.foot.pack(fill="x")
        W = 600
        app.root.update_idletasks()
        x = app.root.winfo_rootx() + (app.root.winfo_width() - W) // 2
        y = app.root.winfo_rooty() + 70
        self.W = W
        show_window(w, x, y, dy=-14, ms=190)
        self.var.trace_add("write", lambda *a: self.refill())
        self.entry.bind("<Down>", lambda e: self.move(1))
        self.entry.bind("<Up>", lambda e: self.move(-1))
        self.entry.bind("<Return>", lambda e: self.run())
        self.entry.bind("<Escape>", lambda e: self.close())
        self.entry.bind("<FocusOut>", lambda e: app.root.after(150, self._maybe_close))
        self.refill()
        app.root.after(10, self._focus)
        app.popup = self

    def _focus(self):
        try:
            self.entry.focus_force()
        except Exception:
            pass

    def _maybe_close(self):
        if self.app.popup is not self:
            return
        try:
            f = self.app.root.focus_get()
            if f is None or f.winfo_toplevel() is not self.w:
                self.close()
        except Exception:
            self.close()

    def refill(self):
        th, app = T(), self.app
        for c in self.list.winfo_children():
            c.destroy()
        q = self.var.get().strip()
        if q:
            scored = [(fuzzy_score(q, c[0] if self.raw else c[0] + " " + tr(c[0])), c) for c in self.cmds]
            self.shown = [c for s, c in sorted((x for x in scored if x[0] is not None), key=lambda x: x[0])][:self.MAXROWS]
        else:
            self.shown = self.cmds[:self.MAXROWS]
        self.rows = []
        for i, (name, key, fn) in enumerate(self.shown):
            row = tk.Frame(self.list, bg=th["pop"], cursor="hand2")
            row.pack(fill="x", pady=1)
            a = (tk.Label if self.raw else TLabel)(row, text=name, bg=th["pop"], fg=th["fg"], font=app.ui_font, anchor="w", padx=12, pady=6)
            a.pack(side="left", fill="x", expand=True)
            b = TLabel(row, text=K(key), bg=th["pop"], fg=th["muted"], font=app.ui_font, anchor="e", padx=12)
            b.pack(side="right")
            for wd in (row, a, b):
                wd.bind("<Enter>", lambda e, i=i: self.select(i))
                wd.bind("<ButtonRelease-1>", lambda e, i=i: (self.select(i), self.run()))
            self.rows.append((row, a, b))
        if not self.shown:
            TLabel(self.list, text=self.empty, bg=th["pop"], fg=th["muted"], font=app.ui_font, pady=14).pack()
        try:                                                 # the window is exactly as tall as its content
            self.w.update_idletasks()
            self.w.geometry("%dx%d" % (self.W, self.w.winfo_reqheight()))
        except (tk.TclError, AttributeError):
            pass
        self.sel = 0
        self.select(0)

    def select(self, i):
        th = T()
        for k, (row, a, b) in enumerate(self.rows):
            col = mix(th["pop"], th["accent"], .20) if k == i else th["pop"]
            for wd in (row, a, b):
                wd.configure(bg=col)
        self.sel = i

    def move(self, d):
        if self.rows:
            self.select((self.sel + d) % len(self.rows))
        return "break"

    def run(self):
        if not self.shown:
            return "break"
        fn = self.shown[self.sel][2]
        self.close()
        self.app.root.after(30, fn)
        return "break"

    def close(self):
        try:
            self.w.destroy()
        except Exception:
            pass
        if self.app.popup is self:
            self.app.popup = None
        return "break"


# ----------------------------------------------------------------------------
#  Settings window
# ----------------------------------------------------------------------------
class ScrollFrame(tk.Frame):
    def __init__(self, master, bg):
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=bg)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Legend.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.sw = SmoothWheel(self.canvas, "canvas", bind=False)
        # Bound on the window itself (every child passes its events up there), so the wheel and the trackpad work over
        # any row, field or label - not only while the pointer happens to sit on the bare background.
        top = self.winfo_toplevel()
        top.bind("<MouseWheel>", self._wheel, add="+")
        top.bind("<Button-4>", lambda e: self._mine(e) and self.sw.add_lines(-3), add="+")
        top.bind("<Button-5>", lambda e: self._mine(e) and self.sw.add_lines(3), add="+")
        try:
            top.bind("<TouchpadScroll>", lambda e: self.sw.on_touchpad(e) if self._mine(e) else None, add="+")
        except tk.TclError:
            pass

    def _mine(self, e):
        w = e.widget if not isinstance(e.widget, str) else None
        while w is not None:
            if w is self:
                return True
            w = getattr(w, "master", None)
        return False

    def _wheel(self, e):
        if not self._mine(e):
            return None
        return self.sw.on_wheel(e)


class ThemeGallery(tk.Canvas):
    """Every theme as a little preview card; click one to switch (colours cross-fade)."""
    CW, CH, GAP, COLS, LAB = 126, 76, 12, 4, 20

    def __init__(self, master, value, command, role="pop"):
        super().__init__(master, width=3 * (self.CW + self.GAP), height=self._height(3), highlightthickness=0, bd=0, cursor="hand2")
        self.cmd, self.role, self.hot = command, role, None
        self.COLS = 3
        self.bind("<Configure>", self._resize)
        self.sel = {k: 1.0 if k == value else 0.0 for k in THEME_ORDER}
        self.bind("<Motion>", self._move)
        self.bind("<Leave>", lambda e: self._set_hot(None))
        self.bind("<ButtonRelease-1>", self._click)
        self.paint()

    def _height(self, cols):
        rows = (len(THEME_ORDER) + cols - 1) // cols
        return rows * (self.CH + self.GAP + self.LAB)

    def _resize(self, e):
        cols = max(2, min(6, (e.width + self.GAP) // (self.CW + self.GAP)))
        if cols != self.COLS:
            self.COLS = cols
            self.configure(height=self._height(cols))
            self.paint()

    def _at(self, x, y):
        c, r = int(x // (self.CW + self.GAP)), int(y // (self.CH + self.GAP + self.LAB))
        i = r * self.COLS + c
        return THEME_ORDER[i] if 0 <= c < self.COLS and 0 <= i < len(THEME_ORDER) else None

    def _set_hot(self, name):
        if name != self.hot:
            self.hot = name
            self.paint()

    def _move(self, e):
        self._set_hot(self._at(e.x, e.y))

    def _click(self, e):
        n = self._at(e.x, e.y)
        if not n:
            return
        start = dict(self.sel)

        def step(p):
            for k in self.sel:
                self.sel[k] = start[k] + ((1.0 if k == n else 0.0) - start[k]) * p
            self.paint()
        tween(("gal-sel", id(self)), 260, step, ease=ease_out_quint)
        self.cmd(n)

    def paint(self):
        th = T()
        self.delete("all")
        self._imgs = []
        self.configure(bg=th[self.role])
        f = tkfont.nametofont("TkDefaultFont")
        for i, name in enumerate(THEME_ORDER):
            t2 = THEMES[name]
            x0 = (i % self.COLS) * (self.CW + self.GAP)
            y0 = (i // self.COLS) * (self.CH + self.GAP + self.LAB) - (2 if name == self.hot else 0)
            sel = self.sel[name]
            aa_round_rect(self, x0, y0, x0 + self.CW, y0 + self.CH, R(12), t2["bg"], line=mix(t2["border"], th["accent"], sel), lw=2 if sel > .5 else 1)
            aa_round_rect(self, x0 + 8, y0 + 8, x0 + 30, y0 + self.CH - 8, R(6), t2["panel"])
            for k, (col, w) in enumerate(((t2["kw"], 40), (t2["fn"], 56), (t2["st"], 34), (t2["cm"], 48))):
                aa_round_rect(self, x0 + 40, y0 + 12 + k * 14, x0 + 40 + w, y0 + 19 + k * 14, 3, col)
            aa_circle(self, x0 + self.CW - 16, y0 + 15, 5, t2["accent"])
            self.create_text(x0 + 2, y0 + self.CH + 10, text=name, anchor="w", fill=mix(th["muted"], th["fg"], max(sel, .6 if name == self.hot else 0)), font=f)

    retheme = paint


class Swatches(tk.Canvas):
    """Row of colour dots: the accent-colour picker ('A' = the theme's own colour)."""

    def __init__(self, master, value, command, theme_name, role="pop"):
        self.names = ["auto"] + list(ACCENTS)
        super().__init__(master, width=len(self.names) * 36 + 4, height=36, highlightthickness=0, bd=0, cursor="hand2")
        self.cmd, self.role, self.theme_name = command, role, theme_name
        self.sel = {n: 1.0 if n == value else 0.0 for n in self.names}
        self.hov = {n: 0.0 for n in self.names}
        self.bind("<Motion>", self._move)
        self.bind("<Leave>", lambda e: self._hover(None))
        self.bind("<ButtonRelease-1>", self._click)
        self.paint()

    def _at(self, x):
        i = int((x - 2) // 36)
        return self.names[i] if 0 <= i < len(self.names) else None

    def _hover(self, name):
        for n in self.names:
            want = 1.0 if n == name else 0.0
            if abs(self.hov[n] - want) > .01:
                a = self.hov[n]
                tween(("sw-h", id(self), n), 140, lambda p, n=n, a=a, want=want: (self.hov.__setitem__(n, a + (want - a) * p), self.paint()))

    def _move(self, e):
        self._hover(self._at(e.x))

    def _click(self, e):
        n = self._at(e.x)
        if n is None:
            return
        start = dict(self.sel)

        def step(p):
            for k in self.names:
                self.sel[k] = start[k] + ((1.0 if k == n else 0.0) - start[k]) * p
            self.paint()
        tween(("sw-sel", id(self)), 260, step, ease=ease_out_quint)
        self.cmd(n)

    def paint(self):
        th = T()
        self.delete("all")
        self._imgs = []
        self.configure(bg=th[self.role])
        for i, n in enumerate(self.names):
            cx, cy = 20 + i * 36, 18
            col = ACCENTS[n] if n in ACCENTS else THEMES.get(self.theme_name, THEMES["Legend Dark"])["accent"]
            r = 10 + 1.5 * self.hov[n]
            if self.sel[n] > .01:
                aa_circle(self, cx, cy, 15, th[self.role], line=mix(th[self.role], th["fg"], self.sel[n]), lw=2)
            aa_circle(self, cx, cy, r, col)
            if n == "auto":
                self.create_text(cx, cy, text="A", fill="#14110a" if not is_dark(col) else "#ffffff", font=(tkfont.nametofont("TkDefaultFont").cget("family"), 9, "bold"))

    retheme = paint


class ShapePicker(tk.Canvas):
    """Little buttons that show each corner style: sharp / soft / round / squircle / pill."""
    OPTS = (("sharp", "Sharp", 2), ("soft", "Soft", 9), ("round", "Round", 15), ("squircle", "Squircle", 14), ("pill", "Pill", 40))

    def __init__(self, master, value, command, role="pop"):
        super().__init__(master, width=5 * 88 + 4, height=44, highlightthickness=0, bd=0, cursor="hand2")
        self.cmd, self.role = command, role
        self.sel = {k: 1.0 if k == value else 0.0 for k, _, _ in self.OPTS}
        self.bind("<ButtonRelease-1>", self._click)
        self.paint()

    def _click(self, e):
        i = int((e.x - 2) // 88)
        if not 0 <= i < len(self.OPTS):
            return
        n = self.OPTS[i][0]
        start = dict(self.sel)

        def step(p):
            for k in self.sel:
                self.sel[k] = start[k] + ((1.0 if k == n else 0.0) - start[k]) * p
            self.paint()
        tween(("shape-sel", id(self)), 240, step, ease=ease_out_quint)
        self.cmd(n)

    def paint(self):
        th = T()
        self.delete("all")
        self._imgs = []
        self.configure(bg=th[self.role])
        f = tkfont.nametofont("TkDefaultFont")
        for i, (k, label, r) in enumerate(self.OPTS):
            x0 = 2 + i * 88
            sel = self.sel[k]
            aa_round_rect(self, x0, 2, x0 + 82, 42, r, mix(th["panel2"], th["accent"], .22 * sel), line=mix(th["border"], th["accent"], sel),
                          n=SHAPES[k][1])
            self.create_text(x0 + 41, 22, text=visual(tr(label)), fill=mix(th["muted"], th["fg"], sel), font=f)

    retheme = paint


class SettingsWindow:
    PAGES = ("General", "Appearance", "Editor", "Python", "C/C++", "AI", "Advanced")
    SUB = {"General": "Language, start-up and saving.", "Appearance": "Colours, shapes, glass and motion.", "Editor": "How the code editor behaves.",
           "Python": "The interpreter and how programs are run.", "C/C++": "Compilers and build flags.",
           "AI": "The assistant works out of the box: no account, no key, no cost. Everything here is optional.",
           "Advanced": "Performance, safety and diagnostics."}

    def __init__(self, app, page="General"):
        self.app = app
        th = T()
        self.top = tk.Toplevel(app.root)
        self.top.title("Settings — " + APP)
        self.top.transient(app.root)
        self.top.minsize(780, 540)
        self.top.configure(bg=th["pop"])
        app.root.update_idletasks()
        W, H = 920, 660
        x = app.root.winfo_rootx() + max(0, (app.root.winfo_width() - W) // 2)
        y = app.root.winfo_rooty() + max(0, (app.root.winfo_height() - H) // 3)
        self.top.geometry("%dx%d+%d+%d" % (W, H, x, y))
        self.top.protocol("WM_DELETE_WINDOW", self.close)
        self.top.bind("<Escape>", lambda e: self.close())
        self.page = page if page in self.PAGES else "General"
        self._save_job = None
        self._pulling = False
        self._pull_cancel = None
        self._pull_model = recommended_local_model()
        self._closed = False
        self._pq = queue.Queue()
        self.build()
        app.root.after(150, self._pump)

    # ---- scaffolding -----------------------------------------------------------
    def close(self):
        self._closed = True
        if self._pull_cancel:
            self._pull_cancel.set()
        self._flush()
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        self.app.settings_win = None

    def _flush(self):
        if self._save_job:
            try:
                self.top.after_cancel(self._save_job)
            except Exception:
                pass
            self._save_job = None
        save_config(self.app.cfg)

    def changed(self, key, value, apply=None):
        self.app.cfg[key] = value
        if self._save_job:
            self.top.after_cancel(self._save_job)
        self._save_job = self.top.after(500, self._flush)
        if apply:
            apply()

    def _rebuild_open(self):
        if not self._closed:
            try:
                self.build()
            except tk.TclError:
                pass

    def show_page(self, page):
        self.page = page if page in self.PAGES else "General"
        self.build()

    def build(self):
        th, app = T(), self.app
        for c in self.top.winfo_children():
            c.destroy()
        self.top.configure(bg=th["pop"])
        nav = tk.Frame(self.top, width=200, bg=th["panel"])
        nav.pack(side="left", fill="y")
        nav.pack_propagate(False)
        TLabel(nav, text="Settings", bg=th["panel"], fg=th["fg"], font=(app.ui_font.cget("family"), fs(14), "bold"), anchor="w", padx=20, pady=18).pack(fill="x")
        for name in self.PAGES:
            on = name == self.page
            row = tk.Frame(nav, bg=mix(th["panel"], th["accent"], .16) if on else th["panel"], cursor="hand2")
            row.pack(fill="x", padx=10, pady=1)
            tk.Frame(row, width=3, bg=th["accent"] if on else row.cget("bg")).pack(side="left", fill="y")
            lab = TLabel(row, text=name, bg=row.cget("bg"), fg=th["fg"] if on else th["muted"], font=app.ui_bold if on else app.ui_font,
                           anchor="w", padx=14, pady=9, cursor="hand2")
            lab.pack(side="left", fill="x", expand=True)
            for wd in (row, lab):
                wd.bind("<Button-1>", lambda e, n=name: self.show_page(n))
        foot = tk.Frame(nav, bg=th["panel"])
        foot.pack(side="bottom", fill="x", padx=14, pady=14)
        Btn(foot, "Reset settings", self.reset, kind="outline", role="panel", height=30, padx=12).pack(anchor="w")
        TLabel(foot, text="Changes are saved automatically.", bg=th["panel"], fg=th["dim"], font=app.ui_font, anchor="w", justify="left", wraplength=165).pack(anchor="w", pady=(10, 0))
        right = tk.Frame(self.top, bg=th["pop"])
        right.pack(side="left", fill="both", expand=True)
        TLabel(right, text=self.page, bg=th["pop"], fg=th["fg"], font=(app.ui_font.cget("family"), fs(18), "bold"), anchor="w").pack(fill="x", padx=30, pady=(22, 0))
        TLabel(right, text=self.SUB[self.page], bg=th["pop"], fg=th["muted"], font=app.ui_font, anchor="w", wraplength=560, justify="left").pack(fill="x", padx=30, pady=(2, 8))
        sf = ScrollFrame(right, th["pop"])
        sf.pack(fill="both", expand=True, pady=(0, 10))
        self.body = sf.inner
        getattr(self, "page_" + {"C/C++": "cpp"}.get(self.page, self.page.lower()))()

    def reset(self):
        if not messagebox.askyesno(APP, "Reset all settings to their defaults?\n(Your files, folders and recent lists are kept.)", parent=self.top):
            return
        keep = {"files", "active", "recent_files", "recent_folders", "folder", "geometry"}
        for k, v in DEFAULTS.items():
            if k not in keep:
                self.app.cfg[k] = json.loads(json.dumps(v))
        self._flush()
        self.app.set_theme(self.app.cfg["theme"])
        self.app.set_font(family="", size=int(self.app.cfg["font_size"]))
        self.app.apply_editor_settings()
        self.build()
        self.app.toast("Settings reset", "info")

    # ---- row builders -------------------------------------------------------------
    def _row(self, label, hint=None):
        th, app = T(), self.app
        r = tk.Frame(self.body, bg=th["pop"])
        r.pack(fill="x", padx=30, pady=9)
        r.grid_columnconfigure(0, minsize=250)
        r.grid_columnconfigure(1, weight=1)
        left = tk.Frame(r, bg=th["pop"])
        left.grid(row=0, column=0, sticky="nw")
        TLabel(left, text=label, bg=th["pop"], fg=th["fg"], font=app.ui_font, anchor="w", justify="left", wraplength=230).pack(anchor="w")
        if hint:
            TLabel(left, text=hint, bg=th["pop"], fg=th["dim"], font=app.ui_font, anchor="w", justify="left", wraplength=230).pack(anchor="w", pady=(2, 0))
        right = tk.Frame(r, bg=th["pop"])
        right.grid(row=0, column=1, sticky="w")
        return right

    def section(self, text):
        th, app = T(), self.app
        f = tk.Frame(self.body, bg=th["pop"])
        f.pack(fill="x", padx=30, pady=(20, 2))
        TLabel(f, text=text, bg=th["pop"], fg=th["accent"], font=app.ui_bold, anchor="w").pack(side="left")
        tk.Frame(f, height=1, bg=th["border"]).pack(side="left", fill="x", expand=True, padx=(12, 0), pady=(2, 0))

    def switch(self, label, key, hint=None, apply=None, default=False):
        sw = Switch(self._row(label, hint), self.app.cfg.get(key, default), lambda v: self.changed(key, v, apply), role="pop")
        sw.pack(anchor="w")

    def select(self, label, key, options, hint=None, apply=None, width=24, cast=None):
        """options: list of display strings, or list of (display, value) pairs."""
        pairs = [(o, o) if not isinstance(o, tuple) else o for o in options]
        cur = self.app.cfg.get(key)
        shown = next((d for d, v in pairs if v == cur or str(v) == str(cur)), pairs[0][0])
        by = dict(pairs)
        sel = Select(self._row(label, hint), self.app, [d for d, v in pairs], shown,
                     lambda d: self.changed(key, by[d], apply), width=width, role="panel2")
        sel.pack(anchor="w")
        return sel

    def entry(self, label, key, hint=None, width=40, show=None, browse=False, apply=None, default=""):
        th, app = T(), self.app
        r = self._row(label, hint)
        var = tk.StringVar(value=str(app.cfg.get(key, default) or ""))
        e = tk.Entry(r, textvariable=var, width=width, font=app.ui_font, show=show or "")
        style_entry(e)
        e.pack(side="left", ipady=5)
        var.trace_add("write", lambda *a: self.changed(key, var.get().strip() if key != "cxxflags" and key != "cflags" else var.get(), apply))
        if browse:
            Btn(r, "Browse…", lambda: var.set(filedialog.askopenfilename(parent=self.top) or var.get()), kind="outline", role="pop", height=30, padx=12).pack(side="left", padx=8)
        return var

    def note(self, text, color="muted"):
        th, app = T(), self.app
        lab = TLabel(self.body, text=text, bg=th["pop"], fg=th[color], font=app.ui_font, anchor="w", justify="left", wraplength=600)
        lab.pack(fill="x", padx=30, pady=(4, 4))
        return lab

    # ---- pages --------------------------------------------------------------------------
    def _look(self):
        """Apply an appearance change now, then recolour this window once the cross-fade has finished."""
        self.app.restyle()
        self.app.root.after(420, self._rebuild_open)

    def _lang_changed(self):
        self.app.toast(tr("Restart to apply the language"), "info", 9000, action=(tr("Restart"), self.app.restart))

    def page_general(self):
        app = self.app
        self.section("Language")
        self.select("Interface language", "ui_lang", [("English", "en"), ("العربية", "ar"), ("Español", "es"), ("Français", "fr")], "The interface changes after a restart.", width=18, apply=self._lang_changed)
        self.section("Start")
        self.switch("Remember my work when I close", "hot_exit", "Open tabs, unsaved text, cursor positions and the chat come back next time, without asking to save.", default=True)
        self.switch("Start in full screen", "fullscreen_start")
        self.select("New files are", "new_lang", [("Python", "python"), ("C++", "cpp"), ("C", "c")], width=14)
        self.select("When Legend starts", "startup", [("Reopen my last files", "restore"), ("Show the Home page", "welcome"), ("Start with a new file", "new")], width=26)
        self.entry("Your name", "user_name", "Used in the welcome message and by the assistant.", width=24)
        self.switch("Short welcome message", "greeting", "One quiet line when the app opens. Never blocks or slows the start.", default=True)
        self.switch("Automatic updates", "auto_update", "Downloads new versions quietly; they apply the next time you open the app.", default=True)
        self.switch("Beta updates", "beta", "Get new versions early, before everyone else. They may have bugs - tell us about them.")
        self.switch("Send crash reports", "crash_reports", "If the app hits an error, send only the error text (no code or files) so it gets fixed.", default=True)
        self.switch("Live error checking", "live_errors", "Underline mistakes while you type: red for errors, yellow for likely mistakes.", default=True)
        self.section("Saving")
        self.switch("Autosave", "autosave", "Saves files that already have a name.")
        self.select("Autosave every", "autosave_secs", [("15 seconds", 15), ("30 seconds", 30), ("1 minute", 60), ("2 minutes", 120)], width=14)
        self.switch("Confirm before closing", "confirm_exit", "Always ask before Legend Code quits. (Unsaved changes are always asked about.)")
        self.section("Windows")
        r = self._row("Desktop icon", "Adds a Legend Code shortcut that shows the logo (Windows shows Python's icon for .pyw files).")
        Btn(r, "Create shortcut", lambda: app.create_shortcut(), icon="open", kind="outline", role="pop", height=32, padx=14).pack(anchor="w")

    def page_appearance(self):
        app = self.app
        self.section("Look")
        th = T()
        box = tk.Frame(self.body, bg=th["pop"])
        box.pack(fill="x", padx=30, pady=(9, 4))
        TLabel(box, text="Theme", bg=th["pop"], fg=th["fg"], font=app.ui_font, anchor="w").pack(anchor="w")
        TLabel(box, text="%d themes. Colours cross-fade smoothly." % len(THEME_ORDER), bg=th["pop"], fg=th["dim"], font=app.ui_font, anchor="w").pack(anchor="w", pady=(2, 8))
        ThemeGallery(box, app.cfg.get("theme"), lambda v: self.changed("theme", v, self._look)).pack(fill="x")
        r = self._row("Accent colour", "Colour of highlights, buttons and selections.")
        Swatches(r, app.cfg.get("accent", "auto"), lambda v: self.changed("accent", v, self._look), app.cfg.get("theme")).pack(anchor="w")

        def pick():
            from tkinter import colorchooser
            cur = app.cfg.get("accent", "auto")
            col = colorchooser.askcolor(color=ACCENTS.get(cur, cur if str(cur).startswith("#") else T()["accent"]),
                                        title=tr("Custom colour"), parent=self.win if hasattr(self, "win") else app.root)
            if col and col[1]:
                self.changed("accent", col[1].upper(), self._look)
        Btn(r, "Custom colour…", pick, kind="outline", role="pop", height=30, padx=12).pack(anchor="w", pady=(8, 0))
        self.switch("Colourful interface", "colorful", "Gives each part its own colour: sidebar icons, menus and the home cards.", apply=self._look)
        r = self._row("Shapes", "The corner style of buttons, cards and menus.")
        ShapePicker(r, app.cfg.get("shape", "soft"), lambda v: self.changed("shape", v, self._look)).pack(anchor="w")
        self.section("Glass")
        self.switch("Liquid Glass", "glass", "Apple-style glass: see-through controls with a lit rim that bend the colours behind them.", apply=self._look)
        self.select("Window transparency", "opacity", [("None (100%)", 100), ("Slight (95%)", 95), ("Medium (90%)", 90), ("Strong (85%)", 85), ("Very strong (80%)", 80)],
                    "Used together with Glass style.", apply=lambda: app.root.attributes("-alpha", app.window_alpha()), width=20)
        self.section("Layout")
        self.switch("Show the activity bar", "show_activity", "The icon column on the far left.", apply=app.apply_chrome, default=True)
        self.switch("Show the status bar", "show_status", apply=app.apply_chrome, default=True)
        r = self._row("Full screen", "Press F11 any time (Esc leaves it).")
        Btn(r, "Toggle full screen", app.toggle_fullscreen, kind="outline", role="pop", height=32, padx=14).pack(anchor="w")
        self.section("Motion")
        self.switch("Smooth animations", "animations", "Gentle fades, glides and springs.", default=True)
        self.switch("Smooth scrolling", "smooth_scroll", "Eased mouse-wheel scrolling.", default=True)
        self.select("Scroll speed", "scroll_lines", [("Slow (2 lines)", 2), ("Normal (3 lines)", 3), ("Fast (5 lines)", 5), ("Very fast (8 lines)", 8)], width=20)
        self.select("Animation style", "anim_level", [("Expressive (strongest)", "expressive"), ("Smooth (richer)", "smooth"), ("Subtle (shorter)", "subtle")], width=22)
        self.section("Editor text")
        self.select("Editor font", "font_family", [("Auto", "")] + [(f, f) for f in app.mono_choices],
                    "Monospaced fonts found on this PC.", apply=lambda: app.set_font(family=app.cfg["font_family"]))
        self.select("Font size", "font_size", [str(n) for n in range(10, 25)], width=8, cast=int,
                    apply=lambda: app.set_font(size=int(app.cfg["font_size"])))

    def page_advanced(self):
        app = self.app
        self.section("Performance")
        self.switch("Lite mode", "lite", "Turns off animations and glass: the lightest and fastest feel.", apply=self._look)
        self.section("Safety")
        r = self._row("Unsaved work", "If Legend ever closes unexpectedly, your unsaved text is kept safely.")
        Btn(r, "Recover unsaved work", app.recover_unsaved, kind="outline", role="pop", height=32, padx=14).pack(anchor="w")
        r = self._row("Panels", "Brings the side panels back to their normal size.")
        Btn(r, "Reset layout", app.reset_layout, kind="outline", role="pop", height=32, padx=14).pack(anchor="w")
        r = self._row("Crash log", "Where errors are written (send it if something breaks).")
        Btn(r, "Open crash log", app.open_crash_log, kind="outline", role="pop", height=32, padx=14).pack(anchor="w")
        self.section("Information")
        ms = getattr(app, "_startup_ms", None)
        self.note("Started in %s" % ("%.0f ms" % ms if ms else "…") + ("  (safe mode)" if app.safe else ""))
        self.note("Version %s  ·  %s" % (VERSION, SCRIPT_PATH))

    def page_editor(self):
        app = self.app
        ap = app.apply_editor_settings
        self.section("Typing")
        self.select("Tab size", "tab_size", [("2 spaces", 2), ("4 spaces", 4), ("8 spaces", 8)], width=12, apply=ap)
        self.switch("Autocomplete", "autocomplete", "Suggest variables, functions and keywords as you type (Ctrl+Space any time).", default=True)
        self.switch("Auto-close brackets and quotes", "auto_pair", "Typing ( [ { or a quote adds the closing one.", default=True)
        self.select("Cursor", "cursor_style", [("Line", "line"), ("Thick line", "thick"), ("Block", "block")], width=14, apply=ap)
        self.switch("Blinking cursor", "cursor_blink", apply=ap, default=True)
        self.select("Line spacing", "line_spacing", [("Tight", 0), ("Normal", 1), ("Relaxed", 3), ("Airy", 5)], width=14, apply=ap)
        self.section("Saving files")
        self.switch("Remove trailing spaces when saving", "trim_ws")
        self.switch("End files with a new line", "final_newline")
        self.section("Display")
        self.switch("Word wrap", "word_wrap", apply=ap)
        self.switch("Line numbers", "line_numbers", apply=ap, default=True)
        self.switch("Highlight current line", "highlight_line", apply=ap, default=True)
        self.switch("Bracket matching", "bracket_match", "Highlights the partner of the bracket next to the cursor.", apply=ap, default=True)

    def page_python(self):
        app = self.app
        self.section("Interpreter")
        self.entry("Python executable", "python", "Leave empty to auto-detect.", browse=True, apply=lambda: self._refresh_detect())
        self.det = self.note("")
        self._refresh_detect()
        self.section("Running")
        self.entry("Program arguments", "run_args", "Passed to your program (same box as the Run sidebar).", width=40)
        self.switch("Save the file before running", "autosave_on_run", default=True)
        self.switch("Clear the terminal on each run", "clear_on_run", default=True)

    def page_cpp(self):
        self.section("Compiler")
        self.entry("C++ compiler (g++)", "cxx", "Leave empty to auto-detect (also finds MinGW on Windows).", browse=True, apply=lambda: self._refresh_detect())
        self.det = self.note("")
        self._refresh_detect()
        self.section("Flags")
        self.entry("C++ flags", "cxxflags", "Example: -std=c++17 -O2 -Wall", width=40)
        self.entry("C flags", "cflags", "Example: -std=c17 -O2 -Wall", width=40)
        self.switch("Unbuffered output", "unbuffered", "Makes prompts appear immediately in the terminal.", default=True)

    def _refresh_detect(self):
        try:
            cfg = self.app.cfg
            self.det.configure(text="Detected   Python: %s\n                  C++: %s\n                  C: %s" % (
                find_python(cfg), find_cxx(cfg) or "NOT FOUND", find_cc(cfg) or "NOT FOUND"))
        except Exception:
            pass

    def page_ai(self):
        th, app = T(), self.app
        cfg, ai = app.cfg, app.ai

        def refresh_ai():
            app.ai_panel.refresh_ready()
            app._slow_tick_once()
            try:
                self.using.configure(text="Using right now:  " + ai.describe())
            except tk.TclError:
                pass
        self.section("Provider")
        self.select("AI provider", "ai_provider", [("Auto (recommended)", "auto"), ("Free online - no account", "free"),
                                                   ("Local model - Ollama", "ollama"), ("Claude - needs an API key", "anthropic")],
                    "Auto uses a local model when one is running, otherwise the free online model.", apply=refresh_ai, width=28)
        self.using = self.note("Using right now:  " + ai.describe(), "accent")
        self.select("Reply language", "ai_reply", [("Arabic", "Arabic"), ("English", "English"), ("Same as my question", "Same as me")], width=22)
        self.row_test = self._row("Check that it works")
        Btn(self.row_test, "Test the assistant", self.test_ai, kind="primary", role="pop", height=32, padx=16).pack(side="left")
        self.test_res = TLabel(self.row_test, text="", bg=th["pop"], fg=th["muted"], font=app.ui_font, anchor="w", justify="left", wraplength=360)
        self.test_res.pack(side="left", padx=12)

        self.section("Local AI - private, offline, free")
        self.note("Runs on your own PC with Ollama. Your code never leaves your computer, and there are no limits.")
        r = self._row("Ollama status")
        self.local_l = TLabel(r, text="Checking…", bg=th["pop"], fg=th["muted"], font=app.ui_font, anchor="w", justify="left", wraplength=360)
        self.local_l.pack(side="left")
        r2 = self._row("Set up")
        Btn(r2, "1. Get Ollama", lambda: webbrowser.open("https://ollama.com/download"), kind="outline", role="pop", height=30, padx=12).pack(side="left")
        rec = recommended_local_model()
        self.pull_b = Btn(r2, "2. Download %s" % rec, lambda: self.start_pull(rec), kind="primary", role="pop", height=30, padx=12)
        self.pull_b.pack(side="left", padx=8)
        Btn(r2, "Check again", self.refresh_local, kind="ghost", role="pop", height=30, padx=10).pack(side="left")
        self.note("Recommended for this PC (%.0f GB RAM): %s" % (total_ram_gb(), rec))
        r3 = self._row("Download progress")
        self.bar = ttk.Progressbar(r3, orient="horizontal", length=300, mode="determinate", style="Legend.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(side="left")
        self.pull_l = TLabel(r3, text="", bg=th["pop"], fg=th["muted"], font=app.ui_font, padx=10)
        self.pull_l.pack(side="left")
        self.entry("Ollama address", "ollama_url", width=34, apply=lambda: (ai.refresh_probe(force=True), self.refresh_local()))
        self.entry("Ollama model", "ollama_model", "Use the name from 'ollama list'.", width=34)
        try:
            app.style.configure("Legend.Horizontal.TProgressbar", troughcolor=th["panel2"], background=th["accent"], bordercolor=th["panel2"],
                                lightcolor=th["accent"], darkcolor=th["accent"], thickness=8)
        except tk.TclError:
            pass

        self.section("Free online model")
        self.note("Used when no local model is running. Your questions and code are sent to this free service. It can be slow or "
                  "busy at times; the address can be changed here if the service moves.")
        rk = self._row(_A("Free personal key", "مفتاح مجاني خاص"))
        for name, url, keypage, _ in KEY_PRESETS:
            Btn(rk, name, lambda u=url, k=keypage: self._use_preset(u, k), kind="outline", role="pop", height=30, padx=10).pack(side="left", padx=(0, 6))
        self.note(_A("Faster and no shared limit: pick a service, sign in on the page that opens, create a free key and paste it below.",
                     "أسرع وبدون حد مشترك: اختر خدمة، سجّل دخول في الصفحة اللي تنفتح، سوّ مفتاح مجاني والصقه تحت."))
        self._fu = self.entry("Service address", "free_url", "Empty = built-in default.", width=44)
        self._fk = self.entry(_A("Service key", "مفتاح الخدمة"), "free_key", _A("Only for the address above.", "للعنوان اللي فوق بس."), width=44, show="•")
        self._fm = self.entry("Model name", "free_model", _A("Empty = picked automatically.", "فارغ = يختار تلقائي."), width=24)

        self.section("Claude (optional)")
        self.note("Only if you already have an Anthropic API key. Not needed for the assistant to work.")
        self.entry("API key", "ai_key", "Stored as plain text in ~/.legend_ide.json", width=44, show="•", apply=refresh_ai)
        self.entry("Claude model", "ai_model", width=28)
        self.refresh_local()

    def _use_preset(self, url, keypage):
        self.app.cfg.pop("free_auto_model", None)
        self._fu.set(url)
        self._fm.set("")
        if self.app.cfg.get("free_key_url") != url:            # a key belongs to one service
            self._fk.set("")
        self.app.cfg["free_key_url"] = url
        webbrowser.open(keypage)
        self.app.toast(_A("Paste your key in 'Service key' below.", "الصق مفتاحك في خانة 'مفتاح الخدمة' تحت."), "info", 6000)

    # ---- AI page actions -------------------------------------------------------------------
    def _pump(self):
        """Main-thread poll for results coming from worker threads (local check, model download)."""
        if self._closed:
            return
        try:
            while True:
                item = self._pq.get_nowait()
                kind = item[0]
                if kind == "local":
                    self._show_local(item[1])
                elif kind == "progress":
                    if item[1] is not None:
                        self.bar.configure(value=item[1])
                    self.pull_l.configure(text=item[2])
                elif kind == "done":
                    self._pulling = False
                    self.bar.configure(value=100)
                    self.pull_l.configure(text="Ready ✔")
                    self.pull_b.set_text("2. Download %s" % self._pull_model)
                    self.changed("ollama_model", item[1])
                    self.app.ai.refresh_probe(force=True)
                    self.app.toast("Local AI model is ready - the assistant will use it automatically", "success", 4500)
                    self.refresh_local()
                elif kind == "error":
                    self._pulling = False
                    self.pull_l.configure(text=item[1])
                    self.pull_b.set_text("2. Download %s" % self._pull_model)
        except queue.Empty:
            pass
        except tk.TclError:
            pass                       # the page was rebuilt; widgets of the old page are gone
        self.app.root.after(150, self._pump)

    def refresh_local(self):
        url = self.app.cfg.get("ollama_url", "http://localhost:11434")
        try:
            self.local_l.configure(text="Checking…")
        except tk.TclError:
            pass
        q = self._pq
        threading.Thread(target=lambda: q.put(("local", ollama_models(url, 1.5))), daemon=True).start()

    def _show_local(self, models):
        th = T()
        if models is None:
            self.local_l.configure(text="Not running. Install Ollama (free), start it, then press 'Check again'.", fg=th["muted"])
        elif not models:
            self.local_l.configure(text="Running ✔  but no model yet - press 'Download' below.", fg=th["yellow"])
        else:
            self.local_l.configure(text="Running ✔  Models: " + ", ".join(models[:4]) + ("…" if len(models) > 4 else ""), fg=th["green"])

    def start_pull(self, model):
        if self._pulling:
            if self._pull_cancel:
                self._pull_cancel.set()
            return
        url = self.app.cfg.get("ollama_url", "http://localhost:11434")
        self._pulling = True
        self._pull_model = model
        self._pull_cancel = cancel = threading.Event()
        self.pull_b.set_text("Cancel download")
        self.pull_l.configure(text="Starting…")
        q = self._pq

        def work():
            try:
                if ollama_models(url, 1.5) is None:
                    q.put(("error", "Ollama isn't running. Install it from ollama.com, start it, then try again."))
                    return
                last = [None]

                def cb(status, done, total):
                    if total:
                        q.put(("progress", done * 100.0 / total, "%s  %.1f / %.1f GB" % (status[:24], done / 2 ** 30, total / 2 ** 30)))
                    elif status != last[0]:
                        last[0] = status
                        q.put(("progress", None, status[:50]))
                ok = ollama_pull(url, model, cb, cancel)
                q.put(("done", model) if ok else ("error", "Download cancelled."))
            except Exception as e:
                q.put(("error", "Download failed: %s" % e))
        threading.Thread(target=work, daemon=True).start()

    def test_ai(self):
        q = queue.Queue()
        cancel = threading.Event()
        buf = []
        self.test_res.configure(text="Testing…", fg=T()["muted"])
        self.app.ai.refresh_probe(force=True)
        self.app.ai.start("Reply with the single word OK.", [{"role": "user", "content": "ping"}], q, 0, cancel, 32)
        self._poll_test(q, buf, cancel, time.time())

    def _poll_test(self, q, buf, cancel, t0):
        th = T()
        if self._closed:
            cancel.set()
            return
        try:
            while True:
                rid, kind, data = q.get_nowait()
                if kind == "delta":
                    buf.append(data)
                elif kind == "done":
                    self.test_res.configure(text="✔ Works  (%s) - it answered: %s" % (self.app.ai.describe(), "".join(buf).strip()[:40] or "(empty)"), fg=th["green"])
                    return
                elif kind == "error":
                    self.test_res.configure(text="✖ " + data, fg=th["red"])
                    return
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if time.time() - t0 > 60:
            cancel.set()
            self.test_res.configure(text="✖ Timed out.", fg=th["red"])
            return
        self.app.root.after(120, self._poll_test, q, buf, cancel, t0)


# ----------------------------------------------------------------------------
def main():
    safe = boot_begin()
    wd = start_watchdog(12)
    try:
        App(safe=safe, watchdog=wd).run()
    except Exception:
        msg = traceback.format_exc()
        try:
            with open(CRASH_LOG, "a", encoding="utf-8") as f:
                f.write("\n--- %s ---\n%s" % (time.ctime(), msg))
        except Exception:
            pass
        try:
            messagebox.showerror(APP, "Legend Code crashed:\n\n" + msg[-1500:])
        except Exception:
            print(msg, file=sys.stderr)


if __name__ == "__main__":
    main()
