# AI Box

A small box that answers from your own lectures, like your teacher. Press the button and ask. DeepSeek Harness on a Raspberry Pi opens the right lecture, explains one small part, asks whether it is clear, and goes on.

**Parts:** Raspberry Pi 4 (1 GB), 5V 3A adapter (Type C), 16 GB memory card, card reader, USB mic, micro HDMI adapter, push button, 2 jumper wires with a socket on both ends, a plastic box.

**From home:** a TV with HDMI, an HDMI cable, WiFi, and a computer with Claude Code (it needs a paid Claude plan).

| Pin | Wire |
|---|---|
| 11 (GPIO17) | button |
| 9 (GND) | button |

**The button:** press it once, wait for the beep, ask. Press it while the box speaks: it stops and listens to your new question. Hold it for five seconds: the box says "band ho raha hoon" and switches off. Pull the plug when the green light has stopped blinking.

## Three master prompts

1. [Build my course](1-build-my-course.md): give it to Claude Code on your computer, with your playlist link.
2. [Set up my box](2-set-up-my-box.md): give it to Claude Code on your computer. It installs everything on the Raspberry Pi over WiFi.
3. [Be my teacher](3-be-my-teacher.md): give it to Claude Code on your computer too. It passes it on to **DeepSeek Harness on the Raspberry Pi**.

The other files are used by the prompts: `course_builder.py` (lectures to text), `install.sh`, and `aibox.py` (button, mic, voice).

The recording of your question and its text go to free AI services on the internet, so do not tell it private things. Use only lectures you are allowed to copy.

Built with [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness), [FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi) and [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx).
