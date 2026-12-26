# Voice comparison (Phase 2, Task 2)

Measured 2026-12-26 on an M-series Mac with 16 GB, four lines per language. Nobody has judged the sound by ear yet:
the samples are in `~/Library/Application Support/SocialAgentic/assets/voice-samples/`.

| Voice | Language | Match with the text | Words/s at +0 % | Pitch spread | Speed |
|---|---|---|---|---|---|
| edge en-US-AndrewNeural | en | 0.929 | 3.13 | 2.9 st | online, 1–30 s a scene |
| edge en-US-AndrewMultilingualNeural | en | 0.923 | 2.78 | 3.0 st | online |
| Kokoro am_michael | en | 0.939 | 2.60 | 2.0 st | 10x real time |
| Kokoro am_fenrir | en | 0.927 | 2.85 | 3.9 st | 9x |
| Kokoro af_heart | en | 0.921 | 2.88 | 4.5 st | 9x |
| Kokoro bm_george | en | 0.933 | 2.58 | 2.7 st | 7x |
| edge vi-VN-HoaiMyNeural | vi | 0.886 | 3.26 | 3.9 st | online |
| edge vi-VN-NamMinhNeural | vi | 0.892 | 3.26 | 2.0 st | online |
| VieNeu v3 Turbo Mai Anh | vi | 0.845 | 3.81 | 4.5 st | 2.7x |
| VieNeu v3 Turbo Hải Đăng | vi | 0.825 | 4.35 | 2.3 st | 2.9x |
| VieNeu v3 Turbo Thiện Minh | vi | 0.841 | 4.24 | 2.4 st | 2.3x |

"Match" is the mean score of a forced alignment (MMS_FA): how clearly the expected letters are heard. It favours slow, even
speech, so it does not rank naturalness. "Pitch spread" is the standard deviation of the pitch in semitones: higher is livelier.

Decisions:

- `video.tts_provider` = `auto`: Vietnamese uses VieNeu (48 kHz, livelier), English uses edge. When one fails, the other speaks.
  This is needed: during the test edge-tts timed out for whole scenes several times.
- Word times: edge reports its own (38 of 38 words found). MMS_FA puts the same words 66 to 92 ms later, evenly; the local worker
  subtracts 70 ms. A `video.caption_align` setting would change nothing a viewer can see, so there is none.
- The defaults for words per second follow the real voices: 3.0 (en) and 3.9 (vi).
- Gemini TTS was left out: it needs a key, costs money and reports no word times.
- Qwen3-TTS (1.7 B) was not tested: its download did not finish on this network.

## Vietnamese, second round (2026-12-26)

The user listened to the sample videos: English is fine, the Vietnamese voice is not good enough.

- The Vietnamese video used VieNeu "Mai Anh", a news-style voice that already reads at 3.8 words/s, and `video.tts_rate` = +8 %
  speeds it up further with ffmpeg (about 4.1 words/s; edge reads at 2.8). Speed is likely part of the problem.
- VieNeu v3 Turbo has 25 preset voices, not 3. All 25, plus edge HoaiMy and NamMinh, read the same opening of the "siêu trăng"
  video; whisper-small word error rate and pitch spread were measured (whisper-small's Vietnamese baseline is noisy: edge scores
  0.14). Shortlist: Thiền Tâm Đức (storytelling, pitch 4.1 st, 3.0 w/s), Minh Đức (lowest error among VieNeu), Thiện Minh,
  Thái Sơn, Ngọc Huyền, Mỹ Duyên, Adam (TikTok-style). Quang Sơn, Ngọc Trân, Thùy Dung, Minh Triết were misheard most.
- Web research (vendor-heavy, no independent listening test): ElevenLabs v3 (5 Vietnamese voices, emotion tags) and Vbee are
  most often named as the most natural paid options; FPT.AI "Ban Mai" is common for reviews; the "Adam" voice is a TikTok trend.
- Decision (the user left the choice to Claude): `video.local_voice.vi` = **Minh Đức**. It is the clearest VieNeu voice (whisper
  heard every sentence break and almost every word, where Mai Anh ran sentences together and was misheard twice), has the
  second-widest pitch, reads at a calm 3.3 words/s, and is a male narrator like the English Andrew, so the "Why?" brand sounds
  the same in both languages. `content.words_per_second.vi` 3.9 → 3.3 to match (measured 3.37 through LocalTTS at +8 %).
  A channel can still pick another preset at its own layer.
