"""Thu N ban cho moi cau, moi ban mot phien Live rieng (de chon ban dung tong bang tools/pick_takes.py).

  ~/coding/python/gemini-live-bot/.venv/bin/python tools/takes.py lines.json out/takes --n 3 [--voice Orus] [--only 3,5]
-> out/takes/t<i>-<k>.wav + out/takes/takes.json [{i, k, dur, sim, said, wav}]  (giu ban cu, chi thu them cho du N)
Vi sao: moi phien Live chon tong/nang luong khac nhau (lech 5,4 nua cung giua cac cau), con mot phien dai thi tong troi len
hon mot quang tam sau ~2 phut. Chon ban gan tong muc tieu nhat moi giu duoc mot giong xuyen suot.
"""
import argparse, asyncio, difflib, json, os, re, sys, wave
sys.path.insert(0, os.path.expanduser('~/coding/python/gemini-live-bot'))
from google import genai
from google.genai import types
from common import load_key

ap = argparse.ArgumentParser()
ap.add_argument('lines'); ap.add_argument('out'); ap.add_argument('--n', type=int, default=3)
ap.add_argument('--voice', default='Orus'); ap.add_argument('--model', default='gemini-3.8-live'); ap.add_argument('--only', default='')
ap.add_argument('--persona', default='Bạn là người dẫn kênh công nghệ trên YouTube, giọng nam trầm ấm, điềm tĩnh và chắc chắn, nói tiếng Việt tự nhiên như đang kể cho bạn bè nghe.')
a = ap.parse_args()
LINES = json.load(open(a.lines)); only = {int(x) for x in a.only.split(',') if x}
SYS = a.persona + ' Đọc to văn bản người dùng gửi, ĐÚNG từng chữ, không thêm không bớt, không chào hỏi, không bình luận.'
norm = lambda s: re.sub(r'[\W_]', '', s.lower())

async def take(c, text):
    cfg = types.LiveConnectConfig(response_modalities=['AUDIO'],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=a.voice))),
        system_instruction=types.Content(parts=[types.Part(text=SYS)]), output_audio_transcription=types.AudioTranscriptionConfig())
    pcm, said = bytearray(), ''
    async with c.aio.live.connect(model=a.model, config=cfg) as s:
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
    c = genai.Client(api_key=load_key()); os.makedirs(a.out, exist_ok=True)
    mp = os.path.join(a.out, 'takes.json'); meta = json.load(open(mp)) if os.path.exists(mp) else []
    for i, text in enumerate(LINES):
        if not text or (only and i not in only): continue
        have = [m for m in meta if m['i'] == i and m['text'] == text]
        for k in range(len(have), a.n):
            for net in range(4):
                try: pcm, said = await take(c, text); break
                except (TimeoutError, OSError) as e: print(f'{i}.{k} connect failed, retry'); await asyncio.sleep(3 * (net + 1))
            else: continue
            dur = len(pcm) / 48000; sim = difflib.SequenceMatcher(None, norm(text), norm(said)).ratio() if said else None
            w = f't{i}-{k}.wav'
            with wave.open(os.path.join(a.out, w), 'wb') as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000); f.writeframes(pcm)
            meta = [m for m in meta if not (m['i'] == i and m['k'] == k)] + [{'i': i, 'k': k, 'dur': round(dur, 2), 'sim': sim, 'said': said, 'text': text, 'wav': w}]
            json.dump(sorted(meta, key=lambda m: (m['i'], m['k'])), open(mp, 'w'), ensure_ascii=False, indent=1)
            print(f'{i}.{k} {dur:.1f}s sim={sim if sim is None else round(sim, 2)}', flush=True)
asyncio.run(main())
