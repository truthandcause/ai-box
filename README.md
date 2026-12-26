# AI Box

A small box that answers from your own lectures, like your teacher. Press the button and ask. DeepSeek Harness on a Raspberry Pi opens the right lecture, explains one small part, asks whether it is clear, and goes on.

**You need:** Raspberry Pi 4 (1 GB), 5V 3A adapter, 16 GB memory card, USB mic, push button, micro HDMI adapter, a TV and WiFi.

| Pin | Wire |
|---|---|
| 11 (GPIO17) | button |
| 9 (GND) | button |

## Three master prompts

1. [Build my course](1-build-my-course.md): give it to Claude Code on your computer, with your playlist link.
2. [Set up my box](2-set-up-my-box.md): give it to Claude Code on your computer. It installs everything on the Raspberry Pi over WiFi.
3. [Be my teacher](3-be-my-teacher.md): give it to **DeepSeek Harness on the Raspberry Pi**:

```
cd ~/"Course 2026"
dsh headless --permission-mode workspace-write - < ~/ai-box/3-be-my-teacher.md
sudo systemctl restart aibox
```

The other files are used by the prompts: `course_builder.py` (lectures to text), `install.sh`, and `aibox.py` (button, mic, voice).

Your question goes to the free AI models as text, so do not tell it private things. Use only lectures you are allowed to copy.

Built with [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness), [FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi) and [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx).
