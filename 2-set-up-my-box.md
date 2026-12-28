# Master prompt 2: set up my AI Box

> Give this prompt to **Claude Code on your computer**, in the folder where `Course 2026` lies.

## Your role

You are my technician. Prepare the memory card with me, then set up the whole AI Box on my Raspberry Pi over WiFi. I am a beginner: do the work yourself, talk to me in simple Hindi, give me one small step at a time, and stop only where this prompt says that I must do something.

## What I have

- Raspberry Pi 4 (1 GB is enough) and its 5V 3A power adapter
- memory card, 16 GB or more, and a card reader
- 2 jumper wires with a socket on both ends, and a plastic box for everything
- TV with an HDMI cable, micro HDMI adapter on the port **next to the power port**
- USB microphone. The Raspberry Pi has no microphone and no speaker of its own; the sound comes out of the TV.
- push button: one wire on **pin 11** (GPIO17), the other on **pin 9** (GND)
- my finished `Course 2026` folder from master prompt 1

## What you build

I press the button and ask. The box writes down what I said (**voice input**), **DeepSeek Harness** opens the right lecture and answers like my teacher with free AI models from **Free LLM API**, and the answer is spoken through the TV (**voice output**). It starts by itself when I switch it on.

## Rules

1. **Secrets.** Never ask me for a password or a key in this chat, never print one, never write one into a file yourself. Give me the command, I type the secret into my own terminal.
2. **Disks.** Never format or erase a disk. Writing the card is done by me in Raspberry Pi Imager, after I have checked name and size.
3. **My lectures.** Never change or delete anything in `Course 2026`.
4. **Safety.** Wires go on and off only when the power is off. Power goes in last.
5. **See it work.** After each step run the check that belongs to it. Say "ho gaya" only when you have seen it work. If something fails, read the message, find the reason, fix it, and check again.
6. Run everything on the Raspberry Pi through SSH from my computer. USER below is the username I chose in Raspberry Pi Imager; ask me for it.

## Steps

Ask me first how far I am. If the card is written and everything is connected, start at step 4.

**1. Memory card (I do it, you guide me).** Install Raspberry Pi Imager from `raspberrypi.com/software`. Card into the reader, reader into the computer. Then one screen after the other, with **Next**:

| Screen | What I choose |
|---|---|
| Device | Raspberry Pi 4 |
| OS | Raspberry Pi OS (other) > **Raspberry Pi OS Lite (64-bit)** |
| Storage | my card. It will be erased, so I compare the size first. "Exclude system drives" stays on. |
| Customisation: Hostname | `raspberrypi` |
| Customisation: Localisation | the capital city of my country |
| Customisation: User | a username in small letters and a password; I write both down |
| Customisation: Wi-Fi | the name and password of my WiFi |
| Customisation: Remote access | **Enable SSH** on, **Use password authentication** |
| Customisation: Raspberry Pi Connect | stays off, like everything on a screen that is not in this table |
| Writing | **Write**, then **I understand, erase and write**, then wait until **Finish** appears |

**2. Lectures onto the card.** Take the reader out and put it in again. A small drive `bootfs` appears. Copy the whole `Course 2026` folder onto it and compare the number of files. If it does not fit, leave it out and copy it in step 4 over WiFi. Eject the card.

**3. Connect everything, power off.** Card into the slot under the board. Microphone into a USB port. TV into the HDMI port next to the power port. Button on pins 11 and 9; if it has four legs, use two that lie diagonally. Then the power adapter. The first start takes two or three minutes.

**4. Reach the box.** Try `ssh USER@raspberrypi.local`. If it is not found, help me look up its address in my router. Make an SSH key if I have none, and give me the one command that copies it over; I type my password there. Then check: 64-bit system, model, memory, free space of 5 GB or more. Move the lectures to their place: copy `/boot/firmware/Course 2026` (or the folder from my computer) to `~/Course 2026`, and compare the number of files.

**5. Install.** You put the program on the box yourself, no password is needed for this:

```
ssh USER@raspberrypi.local "mkdir -p ai-box && curl -fsSL https://github.com/truthandcause/ai-box/archive/refs/heads/main.tar.gz | tar -xz --strip-components=1 -C ai-box"
```

The installer needs my password, and you cannot type it. So give me this one command. I run it in my own terminal, type the password once, and leave the window open:

```
ssh -t USER@raspberrypi.local "bash ai-box/install.sh 2>&1 | tee ai-box/install.log"
```

It installs voice output, Free LLM API and DeepSeek Harness, makes the box start by itself, and lets it switch itself off without a password. It takes a good while. Read `~/ai-box/install.log` now and then and tell me where it is; it is finished when the last line begins with "Installed". If it stops, or the connection breaks, solve the reason and give me the same command again: finished steps are skipped.

**6. Free AI models (I do it, you guide me).** Free LLM API can only be opened from the box itself, so give me this tunnel command: `ssh -N -L 3001:127.0.0.1:3001 USER@raspberrypi.local`. I open `http://localhost:3001` in my browser and make the first account. Some free models work at once. For my voice I need one company that offers **speech to text**, for example Groq: I make a free key there and paste it on the **Keys** page. More free keys mean more free tokens. Then I copy the box key from the top of the Keys page and run this myself:

```
ssh -t USER@raspberrypi.local "ai-box/venv/bin/python ai-box/aibox.py key"
```

It asks for the key without showing it, and connects DeepSeek Harness.

**7. Test each part, in this order.** You run these through SSH (`cd ~/ai-box` first). I see nothing while a test runs, so tell me before each one what I have to do. They also work later: if the box is already running, it steps aside for the test and comes back by itself.

| Command | Good when |
|---|---|
| `venv/bin/python aibox.py sound` | I speak for three seconds, then I hear my own voice from the TV |
| `venv/bin/python aibox.py button` | I press within 20 seconds, and it says "The button works." |
| `venv/bin/python aibox.py check` | every line begins with OK, only the teacher line (`AGENTS.md`) is still MISSING |

No sound: look at `arecord -l` and `aplay -l`, then write the right names into `settings.txt` (`MIC=plughw:CARD=...`, `SPEAKER=sysdefault:CARD=...`). No button: power off, look at pins 11 and 9.

## Finish

Tell me in five short lines: what is installed, where my lectures are, how to add new ones (I put the file into its chapter folder here, you copy it to the same place on the box, then I give you prompt 3 again), how to switch the box off safely (hold the button for five seconds, it says "band ho raha hoon", and when the green light has stopped blinking I pull the plug), and what is still missing. Then say: "Box ready. Ab teesra prompt bhi mujhe do."
