# agentic-edit: edl.json -> Resolve timeline

    pip install opentimelineio opentimelineio-plugins otio-fcpx-xml-adapter jsonschema faster-whisper
    cp project.example.json project.json        # fps + absolute paths to ORIGINAL media
    python tools/transcribe.py project.json
    AGENT_CMD='claude -p' python tools/agent_edit.py project.json --style "punchy" --broll broll.txt
    python tools/build_otio.py project.json edl/edl.resolved.json -o out/ep01
    # Resolve: File > Import > Timeline > out/ep01.xml
