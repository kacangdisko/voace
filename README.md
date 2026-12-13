# Voace

Voace is a presentation coach that runs on your own laptop. You rehearse a talk out loud and Voace
listens: it shows live captions, tells you when you speak too fast, counts filler words such as "um" and
"eh", notices long pauses and keeps time. After each run you get a report, and over several runs you can
see how you are improving.

Voace works in English and in Bahasa campur (Indonesian with English words mixed in). Everything runs on
your computer: your voice is never sent to the internet, and once Voace is installed it works offline.

## What Voace does

- **Live captions** of what you say, with words the recognizer was unsure about underlined.
- **Pace**: your speaking speed in words per minute, with a gentle "slow down" nudge when you stay above
  your target for 10 seconds.
- **Filler words**: counts "um", "uh", "eh", "emm" and spoken fillers such as "you know" or "jadi". Words
  like "so" or "jadi" only count when they are used as a filler, not inside a normal sentence. You can
  edit the list.
- **Pauses**: tells good pauses apart from long ones, and nudges you when you freeze.
- **Timer**: time spoken against your target duration, overall and per slide.
- **Slides**: upload your deck as PDF or PowerPoint and move through it while you rehearse. Names and
  technical terms on your slides help Voace recognize them correctly.
- **Teleprompter** (optional): show your speaker notes, or a full script that follows along and marks
  the lines you skipped.
- **Feedback level**: Full (captions, meters and nudges), Minimal (timer and nudges only) or Silent
  (timer only, everything else in the report).
- **Report** after each run: the full transcript with fillers marked, pace over time, pauses, filler
  breakdown, time per slide and practical suggestions.
- **Progress**: how your pace, fillers and timing change from run to run.
- **Profiles**: several people can use one laptop, each with their own talks and history.

## What you need

- A laptop with Windows 10 or 11, or macOS 14 or later on Apple silicon (Linux also works).
- At least 8 GB of memory and about 3 GB of free disk space.
- The laptop's built-in microphone is enough.
- Google Chrome, Microsoft Edge or Safari. Firefox does not work with Voace's microphone input.
- An internet connection only while installing.

English mode runs smoothly even on older laptops: on a 2016 laptop with a dual-core processor, words
appear on screen about 0.8 seconds after you say them. Bahasa campur mode needs more processing power;
on a recent laptop words appear about 3 seconds after you say them, and on older laptops it can fall
behind.

## Install

Installing takes about 5 to 15 minutes, depending on your internet connection. You do not need to install
Python or anything else first.

**Windows.** Open PowerShell (press the Start button, type `PowerShell` and press Enter), paste this line
and press Enter:

```powershell
irm https://raw.githubusercontent.com/kacangdisko/voace/main/install.ps1 | iex
```

**macOS.** Open Terminal (press Command and Space, type `Terminal` and press Enter), paste this line and
press Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/kacangdisko/voace/main/install.sh | bash
```

The installer:

1. downloads the latest version of Voace into a folder named `Voace` in your home folder,
2. sets up its own copy of Python with the packages Voace needs, separate from anything else on your
   computer,
3. downloads the speech recognition models (about 1 GB),
4. puts a **Voace** shortcut on your Desktop.

## Start Voace

Double-click **Voace** on your Desktop. A small window opens; keep it open while you use Voace and close
it when you are done. After a few seconds Voace opens in your browser. If it does not, go to
http://localhost:8000 yourself.

The first time you start a rehearsal, the browser asks for permission to use the microphone. Choose
Allow.

## Your first rehearsal

1. **Create a profile.** Type your name. Your talks and results are saved under this profile.
2. **Set up your talk** on the Setup page:
   - give the talk a name and set the target duration,
   - upload your slides (optional),
   - paste your script (optional, for the teleprompter),
   - choose the language: English or Bahasa campur,
   - choose a teleprompter mode and a feedback level,
   - check that the microphone meter at the bottom moves when you speak.
3. **Rehearse.** Press **Start rehearsal** and give your talk as you would in front of an audience. Move
   to the next slide with the right arrow key, the space bar or Page Down, and go back with the left arrow
   key. Use **Pause** if you need a break.
4. **See your report.** Press **End & see report** when you finish.
5. **Track your progress.** After a few runs, the Progress page shows how your pace, fillers and timing
   change.

For the most accurate results, rehearse in a reasonably quiet room and speak at your normal volume.

## Languages

- **English**: for talks given in English.
- **Bahasa campur**: for talks in Indonesian, including the English terms most technical talks use.
  Voace keeps English words in English spelling, and whole English sentences are written in
  English rather than translated. Fillers such as "eh", "emm", "jadi" and "gitu" are counted. The first
  rehearsal in this mode takes a few extra seconds to start while the model loads.

## Your privacy

Voace runs completely on your laptop. The audio of your rehearsals is analyzed on your computer and is
not saved or uploaded anywhere; only the transcript and the results are kept, in the `data` folder inside
the Voace folder.

## Update or uninstall

**Update:** run the same install command again. Your profiles, talks and results are kept.

**Uninstall:** delete the `Voace` folder in your home folder (on Windows: `C:\Users\<your name>\Voace`)
and the Voace shortcut on your Desktop. This also deletes your saved talks and results.

## Troubleshooting

**The page does not open.** Make sure the Voace window is still open, then go to http://localhost:8000 in
Chrome, Edge or Safari.

**No captions appear, or the microphone meter does not move.** Allow microphone access in the browser
(the icon at the left of the address bar). On macOS, also check System Settings, Privacy and Security,
Microphone, and turn it on for your browser. On the Setup page, check that the right microphone is
selected.

**Captions fall more and more behind.** Plug in the charger, close other heavy programs and keep the
browser in front. Windows can slow down programs it thinks are in the background. On an older laptop,
English mode is much lighter than Bahasa campur.

**The Bahasa campur button is greyed out.** Its speech model is missing. Run the install command again.

**PowerPoint slides do not upload.** Reading PowerPoint files needs the free LibreOffice
(https://www.libreoffice.org). You can also save your slides as PDF and upload the PDF instead.

**The Voace window shows an error about port 8000.** Voace is probably already running in another window.
Close the other window, or use the browser tab that is already open.

## How accurate is it?

We tested Voace with four speakers rehearsing technical talks on their laptops' built-in microphones.

| | English | Bahasa campur |
| --- | --- | --- |
| Words recognized correctly | about 92% | about 87% |
| Filler words caught | 82% | 69% |
| Delay before a word appears | under 1 second | about 3 seconds |

Names and technical terms are the hardest words. Uploading your slides, or adding the key terms of your
talk, improves them.

## About

Voace was built as the final project for the Speech Recognition course (COMP6822001) at BINUS University.
It uses NVIDIA Nemotron Speech Streaming for English and OpenAI Whisper for Bahasa campur, both running
locally.

To work on the code, run the experiments or publish a new release, see [DEVELOPMENT.md](DEVELOPMENT.md).
