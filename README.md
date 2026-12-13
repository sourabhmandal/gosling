# workflow

1. Transcribe the audio with timecode
```bash
python scripts/transcribe.py project.json --model small.en
# output: 03_analysis/*.words.json
```

2. Edit decisions list with AI
```bash
python tools/agent_edit.py project.json --style "punchy, no filler, hook first" --broll broll.txt
# output: 05_edl_xml/edl.json
# output: 05_edl_xml/edl.resolved.json
```

3. Build the timeline
```bash
python scripts/build_otio.py project.json 05_edl_xml/edl.resolved.json -o 06_timeline/ep01
# output: 06_timeline/ep01.otio
# output: 06_timeline/ep01.xml
```