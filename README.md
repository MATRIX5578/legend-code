<div align="center">

<img src="release/logo.png" width="96" alt="Legend Code logo">

# Legend Code

**See your code think.** A free code editor for Python, C/C++ and the web, with an X-ray view, an AI agent and a game engine inside.

English · العربية · Español · Français

[![Download for Windows](https://img.shields.io/badge/Download-Windows-F2B84B?style=for-the-badge&logo=windows&logoColor=black)](https://github.com/MATRIX5578/legend-code/releases/latest/download/Legend-Code-Windows.zip)
&nbsp;
[![Download for Mac](https://img.shields.io/badge/Download-macOS-1f2430?style=for-the-badge&logo=apple&logoColor=white)](#install)
&nbsp;
[![Latest release](https://img.shields.io/github/v/release/MATRIX5578/legend-code?style=for-the-badge&label=version&color=2d333b)](https://github.com/MATRIX5578/legend-code/releases/latest)

[بالعربي](#بالعربي) · [Install](#install) · [What's inside](#whats-inside) · [Shortcuts](#shortcuts)

<img src="docs/screenshots/xray.gif" alt="X-ray playing a bubble sort: bars move as the code runs" width="88%">

<sub><b>X-ray</b> playing a bubble sort, one line at a time</sub>

</div>

## X-ray: watch the code run

Press `Ctrl+Shift+X` on any Python file. Legend Code records the whole run, then lets you move through it like a video, forward and back.
Lists become bars, `i` and `j` become arrows under them, function calls stack up, and every change lights up. It explains loops, sorting and recursion better than a page of text.

## Legend Agent: describe it, get it

Write what you want in plain words. The agent writes the files, runs the program, reads its own errors and tries to fix them (up to three times).
Nothing is written or run until you press **Save and run**, and **Undo everything** puts your files back.

<img src="docs/screenshots/agent.jpg" alt="Legend Agent" width="62%">

> The AI needs a model. The built-in free one works without an account, but its limit is small and shared, so it is often busy.
> For steady use, add your own free key (Gemini, Groq or OpenRouter) in **Settings > AI**, or run a local model with Ollama.

## Code Studio: pictures and typing videos

Turn code into a clean image or an animated typing video for YouTube, Shorts, TikTok or Instagram. It is made in your browser and nothing is uploaded.

<img src="docs/screenshots/studio.jpg" alt="Code Studio" width="88%">

## Errors in your language

The explanation sits at the end of the line, while you type. No searching.

<img src="docs/screenshots/errors.jpg" alt="An error explained at the end of its line" width="100%">

## What's inside

| | |
|---|---|
| **Run** | Python, C, C++, JavaScript and Java with `F5`. HTML and Markdown open in a live preview. |
| **Understand** | X-ray, a step-by-step debugger, and a daily challenge. |
| **Write** | Autocomplete, minimap, rename (`F2`), go to definition (`F12`), split view, snippets, 28 themes. |
| **Create** | Legend Engine for 2D games and simple 3D mazes. Export a game or program as a real app. |
| **Together** | Live code rooms, classrooms for teachers, a community for games and themes. |
| **Grow** | Levels, achievements and a map of your coding days. |
| **Safe** | Autosave, file history, deleted files go to the bin, changes made outside are never overwritten. |

<table>
<tr>
<td width="50%"><img src="docs/screenshots/home.jpg" alt="Home screen"><br><sub>Home</sub></td>
<td width="50%"><img src="docs/screenshots/power.jpg" alt="Power mode"><br><sub>Power mode: sparks and a combo while you type</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/game-engine.jpg" alt="Legend Engine"><br><sub>Legend Engine</sub></td>
<td><img src="docs/screenshots/progress.jpg" alt="Progress page with sample data"><br><sub>My progress (sample data)</sub></td>
</tr>
</table>

## Install

**Windows:** [download the zip](https://github.com/MATRIX5578/legend-code/releases/latest/download/Legend-Code-Windows.zip), unzip the whole folder, open `Legend Code.exe`. Python is included.
Windows may say *"Windows protected your PC"* because the app is new and not signed yet: choose **More info**, then **Run anyway**.

**macOS 11 or newer** (Apple Silicon and Intel): open **Terminal**, paste this and press Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/MATRIX5578/legend-code/main/mac/install-mac.sh | bash
```

It installs Legend Code, with Python included, and opens it. [Guide with pictures](mac/install-guide.html), also inside the Mac zip.

C and C++ need a compiler: on Windows the app offers to install one, on a Mac run `xcode-select --install`. JavaScript needs Node.js and Java needs a JDK.
The app updates itself. If a new version can't start, the one before it comes back.

## Shortcuts

| Key | Does |
|---|---|
| `F5` | Run |
| `F6` / `F9` | Debug / breakpoint |
| `Ctrl+Shift+X` | X-ray |
| `Ctrl+Shift+A` | Legend Agent |
| `Ctrl+L` / `Ctrl+K` | Assistant / write code here |
| `F2` / `F12` | Rename / go to definition |
| `Ctrl+Shift+P` | Every command |

On a Mac, use `⌘` instead of `Ctrl`. You can set your own in **Tools > Custom shortcuts**.

## Privacy

Your code stays on your computer unless you sign in to sync it, join a room, publish something, or ask an online AI. Crash reports hold only the error text and can be turned off in Settings.

---

<div dir="rtl">

## بالعربي

**شف كودك كيف يفكر.** محرر أكواد مجاني لبايثون و C/C++ والويب، وواجهته عربية كاملة.

- **الأشعة:** تسجّل تشغيل برنامجك وتمشي فيه خطوة خطوة مثل الفيديو. القوائم تصير أعمدة تتحرك، وكل متغير يتغير ينوّر.
- **Legend Agent:** اوصف البرنامج اللي تبيه، يكتبه ويشغّله ويحاول يصلّح أغلاطه. ما ينكتب شي إلا بموافقتك، وتقدر تتراجع عن كل شي.
- **Code Studio:** حوّل كودك لصورة أو فيديو كتابة لليوتيوب والشورتس والتيك توك.
- **الأخطاء بلغتك:** الشرح يطلع بجنب السطر وأنت تكتب.
- **محرك ألعاب** 2D ومتاهات 3D بسيطة، وتصدّر لعبتك كتطبيق.
- **غرف وفصول:** تبرمج مع أخوياك مباشرة، والأستاذ يشوف كود كل طالب.
- **مستويات وإنجازات** وخريطة لأيام برمجتك.

**التحميل على الويندوز:** اضغط زر Download فوق، فك الضغط عن المجلد كامل، وافتح `Legend Code.exe`. إذا طلع تنبيه اختر **More info** ثم **Run anyway**.

**على الماك:** افتح Terminal والصق الأمر اللي في قسم Install.

**الذكاء الاصطناعي:** المجاني المدمج يشتغل بدون حساب، بس حدّه صغير ومشترك وكثير يكون مزحوم. حط مفتاحك المجاني من الإعدادات أو شغّل نموذج على جهازك.

</div>

---

<div align="center">

Made by **حسان / MATRIX** · تم تجربته من **ريان X**

</div>
