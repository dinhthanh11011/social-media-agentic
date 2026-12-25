"""Ca kich ban trong MOT request Gemini 3.8 Flash TTS (model TTS giu mot giong suot bai nhieu phut, khong troi nhu Live).

  ~/coding/python/gemini-live-bot/.venv/bin/python tools/tts_whole.py lines.json out/tts.wav [--voice Orus] [--model gemini-3.8-flash-tts]
Moi cau mot text part cung mot style (speech_metadata). Cat ra tung cau bang tools/split_take.py.
Free tier ~10 request/ngay/model TTS: dung lai file da co, dung goi lai bua bai.
"""
import argparse, base64, json, os, sys, time
sys.path.insert(0, os.path.expanduser('~/coding/python/gemini-live-bot'))
from google import genai
from common import load_key

ap = argparse.ArgumentParser(); ap.add_argument('lines'); ap.add_argument('out')
ap.add_argument('--voice', default='Orus'); ap.add_argument('--model', default='gemini-3.8-flash-tts')
ap.add_argument('--parts', default='one', choices=['one', 'per-line'], help='one = ca bai mot text part (mot style); per-line = moi cau mot part')
ap.add_argument('--style', default='warm, calm male Vietnamese tech YouTuber talking to a friend; natural, steady energy, brisk pace')
a = ap.parse_args()
lines = [l for l in json.load(open(a.lines)) if l]
c = genai.Client(api_key=load_key())
t0 = time.time()
r = c.interactions.create(model=a.model,
    input=[{'type': 'user_input', 'content': [{'type': 'text', 'text': l, 'annotations': [{'type': 'speech_metadata', 'style': a.style}]}
                                              for l in (['\n\n'.join(lines)] if a.parts == 'one' else lines)]}],
    response_format={'type': 'audio'}, generation_config={'speech_config': [{'voice': a.voice}]})
data = base64.b64decode(r.output_audio.data)
os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
open(a.out, 'wb').write(data)
print(f'{a.out}: {len(data) / 48000:.1f}s approx, {time.time() - t0:.0f}s request, RIFF={data[:4] == b"RIFF"}')
