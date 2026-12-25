"""Voice-over lines with Gemini Live (reads each line verbatim; the Live API has no TTS-model daily quota).

  ~/coding/python/gemini-live-bot/.venv/bin/python narrate.py lines.json out/vo [--voice Kore] [--only 1,4] [--lang vi]
    -> out/vo-<i>.wav (24 kHz mono) + out/vo.json [{i, dur, text, wav}]

lines.json: one entry per scene, in scene order; null (or "") = that scene has no voice.
Lines whose text did not change are kept from the previous vo.json, so editing one line re-records only that one
(--only forces re-recording those indexes). Needs the gemini-live-bot venv: google-genai + its API key (common.load_key).
Write for the ear: spell acronyms ("M C P"), numbers as words ("twenty-two point fifteen"), names phonetically.
"""
import argparse, asyncio, difflib, json, os, re, sys, wave

BOT = os.path.expanduser('~/coding/python/gemini-live-bot')
sys.path.insert(0, BOT)
from google import genai
from google.genai import types
from common import load_key

ap = argparse.ArgumentParser()
ap.add_argument('lines'); ap.add_argument('out', help='output prefix, e.g. out/vo')
ap.add_argument('--voice', default='Kore', help='prebuilt voice: Kore (firm), Puck (upbeat), Charon (informative), Aoede, Zephyr …')
ap.add_argument('--only', default='', help='comma-separated line indexes to re-record')
ap.add_argument('--lang', default='en', help='language of the lines, for the instruction')
ap.add_argument('--model', default='gemini-3.8-live')
ap.add_argument('--persona', default='', help='who is speaking, prepended to the instruction; a host persona sounds far more natural '
                'than a bare "read exactly" (e.g. "Bạn là người dẫn kênh công nghệ trên YouTube, nói tự nhiên như kể cho bạn bè nghe.")')
args = ap.parse_args()

LINES = json.load(open(args.lines))
SYS = (args.persona + ' ' if args.persona else '') + (f'You are a voice-over narrator for a short software tutorial (language: {args.lang}). Read the user\'s text aloud EXACTLY as '
       'written, word for word, in a clear, friendly, unhurried voice. Do not add, skip or change any word. No greeting, no comments.')
norm = lambda s: re.sub(r'[\W_]', '', s.lower())   # letters only: "M C P" may come back as "MCP"


async def take(client, text):
    cfg = types.LiveConnectConfig(
        response_modalities=['AUDIO'],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=args.voice))),
        system_instruction=types.Content(parts=[types.Part(text=SYS)]),
        output_audio_transcription=types.AudioTranscriptionConfig())
    pcm, said = bytearray(), ''
    async with client.aio.live.connect(model=args.model, config=cfg) as s:
        await s.send_client_content(turns=types.Content(role='user', parts=[types.Part(text=text)]), turn_complete=True)
        async for m in s.receive():
            sc = m.server_content
            if not sc: continue
            for p in (sc.model_turn.parts if sc.model_turn else []) or []:
                if p.inline_data and p.inline_data.data: pcm += p.inline_data.data
            if sc.output_transcription and sc.output_transcription.text: said += sc.output_transcription.text
            if sc.turn_complete: break
    return bytes(pcm), said.strip()


async def main():
    client = genai.Client(api_key=load_key())
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    meta_path, base = args.out + '.json', os.path.basename(args.out)
    old = {m['i']: m for m in json.load(open(meta_path))} if os.path.exists(meta_path) else {}
    only = {int(x) for x in args.only.split(',') if x}
    meta = []
    for i, text in enumerate(LINES):
        if not text: continue
        if i not in only and i in old and old[i]['text'] == text and os.path.exists(args.out + f'-{i}.wav'):
            meta.append(old[i]); continue
        best = None
        for attempt in range(3):   # a take can stop early or drift from the text: keep one that matches
            for net in range(4):   # the Live handshake times out now and then: retry the connection, not the take
                try: pcm, said = await take(client, text); break
                except (TimeoutError, OSError) as e:
                    print(f'{i} connection failed ({e.__class__.__name__}), retrying', flush=True); await asyncio.sleep(3 * (net + 1))
            else: sys.exit(f'line {i}: Live API unreachable')
            dur = len(pcm) / 2 / 24000
            sim = difflib.SequenceMatcher(None, norm(text), norm(said)).ratio() if said else 0
            ok = dur >= len(text) / 25 and (sim >= .85 or not said)   # the transcript is sometimes empty: judge by length
            print(f'{i} try{attempt} {dur:.1f}s sim={sim:.2f} "{said[:70]}"', flush=True)
            if ok and (best is None or sim > best[2]): best = (pcm, dur, sim)
            if ok and sim >= .85: break
        if not best: sys.exit(f'line {i}: no good take after 3 tries')
        with wave.open(args.out + f'-{i}.wav', 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(best[0])
        meta.append({'i': i, 'dur': round(best[1], 2), 'text': text, 'wav': f'{base}-{i}.wav'})
        json.dump(meta + [m for k, m in old.items() if k > i and LINES[k:k+1] == [m['text']]], open(meta_path, 'w'), indent=1, ensure_ascii=False)   # keep progress if a later line dies
    json.dump(meta, open(meta_path, 'w'), indent=1, ensure_ascii=False)
    print(f'{meta_path}: {len(meta)} lines, {sum(m["dur"] for m in meta):.1f} s of voice')

asyncio.run(main())
