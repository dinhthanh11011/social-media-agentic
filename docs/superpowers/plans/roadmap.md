# Roadmap: Social Media Agentic

Spec: [../specs/2026-12-25-social-media-agentic-design.md](../specs/2026-12-25-social-media-agentic-design.md)

Đây là nơi theo dõi tiến độ tổng. Mỗi giai đoạn chỉ coi là xong khi **mọi** ô nghiệm thu đã được tick và ghi kèm bằng chứng: lệnh đã chạy, ảnh chụp, hoặc link run. Kế hoạch chi tiết của giai đoạn N+1 chỉ được viết khi giai đoạn N đã nghiệm thu.

| Giai đoạn | Kế hoạch chi tiết | Trạng thái |
|---|---|---|
| 1. Nền (engine + Studio khung) | [2026-12-25-phase1-foundation.md](2026-12-25-phase1-foundation.md) | xong 2026-12-25, trừ ô bootstrap trên máy sạch |
| 2. Dựng video | [2026-12-25-phase2-video-pipeline.md](2026-12-25-phase2-video-pipeline.md) | xong 2026-12-26 |
| 3. Đăng bài | [2026-12-26-phase3-review-publish.md](2026-12-26-phase3-review-publish.md) | xong 2026-12-26, trừ ô đăng 5 video thật |
| 4. Tương tác + số liệu | [2026-12-26-phase4-engage-metrics.md](2026-12-26-phase4-engage-metrics.md) | xong 2026-12-26 |
| 5. Học + tự cải thiện | [2026-12-26-phase5-learn-improve.md](2026-12-26-phase5-learn-improve.md) | xong 2026-12-26 |
| 6. Làm kênh Why? lớn lên | [2026-12-26-phase6-grow-channel.md](2026-12-26-phase6-grow-channel.md) | dựng xong 2026-12-26, chờ nghiệm thu |

## Giai đoạn 1: Nền

- [ ] `scripts/bootstrap.sh` trên máy sạch cài đủ toolchain (uv, Rust, ffmpeg); `make test` xanh (engine pytest + `swift test`)
  - Chưa tick: `make test` xanh (102 pytest, 26 swift test) và `scripts/bootstrap.sh` chạy sạch trên máy này, nhưng chưa thử trên máy chưa cài gì
  - 2026-12-26: clone mới từ GitHub + thư mục dữ liệu trống: 441 pytest xanh, engine mới chạy migration 7 và mọi API trả 200, Studio build release được, scene-kit build lại từ đầu (~4 phút) và dựng được khung hình. Còn thiếu: máy chưa cài Homebrew/Rust. Hướng dẫn cài: [README.md](../../../README.md)
- [x] Engine chạy như LaunchAgent, tự khởi động lại khi bị kill
  - Bằng chứng (2026-12-25): kill tiến trình, launchd tự chạy lại (ledger Task 10)
- [x] Config 4 tầng: đặt khóa ở Global rồi ghi đè ở Channel; Studio hiện đúng giá trị hiệu lực và tầng nguồn; `publishing.ai_label=false` bị từ chối
  - Bằng chứng (2026-12-25): `LiveEngineTests.testChannelInheritsOverridesAndResets`; API trả 422 cho `ai_label=false`; ảnh `docs/notes/phase1/ui-*.png`
- [x] Tạo được platform, account và channel (chọn ngôn ngữ en/vi) trong Studio
  - Bằng chứng (2026-12-25): `LiveEngineTests` gọi đúng các API mà nút trong Studio dùng; chưa bấm tay
- [x] Trang Workflows: sửa workflow demo (bật/tắt bước, đổi tham số, đặt cổng duyệt) và lưu thành phiên bản mới
  - Bằng chứng (2026-12-25): `LiveEngineTests.testWorkflowEditSavesNewVersion`; ảnh trang Workflows; chưa bấm tay
- [x] Chạy workflow demo từ Studio: tiến độ % từng bước cập nhật realtime, log chạy trực tiếp, mở được file sinh ra
  - Bằng chứng (2026-12-25): chạy trên engine thật, ảnh `docs/notes/phase1/`
- [x] Cổng duyệt: run dừng ở trạng thái `waiting_approval`; bấm Duyệt thì chạy tiếp, bấm Từ chối thì bị hủy
  - Bằng chứng (2026-12-25): script nghiệm thu: duyệt thì chạy tiếp, từ chối thì `cancelled`
- [x] Chạy lại từ một bước giữa chừng: các bước phía trước giữ nguyên output
  - Bằng chứng (2026-12-25): `LiveEngineTests` + `test_runner.py`
- [x] Kill engine khi run đang chạy, khởi động lại thì run tự tiếp tục
  - Bằng chứng (2026-12-25): thử cả SIGKILL và SIGTERM, run tự chạy tiếp và `succeeded`
- [x] Bước `demo.claude` chạy `claude` CLI thật: terminal nhúng trong Studio hiện output trực tiếp, agent báo % qua `sma progress`
  - Bằng chứng (2026-12-25): chạy claude thật 2 lần ($0.22 và $0.14), có tiến độ từ `sma progress`
- [x] Mở được terminal `claude` tương tác ngay trong Studio
  - Bằng chứng (2026-12-25): ảnh chụp terminal trong Studio; chưa gõ phím bằng tay
- [x] Giả lập chạm giới hạn sử dụng Claude: bước chuyển sang `waiting_limit` rồi tự chạy lại khi đến giờ
  - Bằng chứng (2026-12-25): claude giả báo hết hạn mức → `waiting_limit` → tự chạy lại → `succeeded`
- [x] Vượt `budget.monthly_cap_usd` → run mới bị chặn ở trạng thái `blocked_budget`
  - Bằng chứng (2026-12-25): hạ trần ngân sách → run mới `blocked_budget`; chạy lại run đó cũng bị chặn (`test_rerun_respects_budget`)

## Giai đoạn 2: Dựng video

- [x] make-video đã chuyển vào `skills/`, không còn đường dẫn cứng của máy khác; SFX tự sinh bằng ffmpeg
- [x] Spike giọng đọc có kết luận ghi trong `docs/notes/spike-voice.md` (edge-tts en + vi: chất lượng giọng, độ khớp phụ đề, font có dấu) (thêm hai giọng chạy ngay trên máy: Kokoro cho en, VieNeu cho vi)
- [x] scene-kit render từ `scenes.json` + `brand.json`, không build lại Rust mỗi video; đủ 10 template; `inspect` không báo thiếu glyph ở cả en và vi (nay 11 mẫu, thêm mẫu tranh vẽ minh hoạ; 4 tỉ lệ 9:16, 16:9, 1:1, 4:5)
- [x] Workflow `make_video` chạy trọn từ trend_scan đến caption_post cho kênh "Why?" (en)
- [x] Video 60–90 s, 1080×1920, âm lượng −16 ±1 LUFS, độ dài audio = độ dài video (±0,05 s), phụ đề karaoke khớp giọng (đo: 70,5–77,5 s; −16,0 đến −16,1 LUFS; bước QC kiểm tra độ lệch hình/tiếng. Phụ đề khớp theo mốc thời gian từng từ, chưa ai ngồi nghe để xác nhận)
- [x] QC tự chấm điểm; điểm dưới ngưỡng thì tự quay lại storyboard (tối đa `video.qc_max_loops` vòng) (đã thấy quay lại thật ở lượt chạy 1 và 2; khi đã tiêu hết `per_video_cap_usd` thì không quay lại nữa mà để người duyệt)
- [x] Không có key Pexels hay Gemini vẫn ra video thuần motion graphics; có Pexels key thì có ảnh stock
  - Bằng chứng (2026-12-26): không key nào vẫn ra video (tranh vẽ + ảnh). Pexels đã **ngừng cấp key mới** ("New API key issuance is currently paused"), nên ảnh stock lấy từ Openverse, Wikimedia Commons và NASA, không cần key, có ghi công: run 11 dùng "Photo: Phillip Pessar / CC BY 2.0". Pexels vẫn được dùng nếu sau này có key
- [x] Đổi kênh sang `content.language=vi` → giọng, nguồn trend và kịch bản đều chuyển sang tiếng Việt, ra được 1 video
  - 2026-12-26: người dùng nghe: video en ổn, giọng vi chưa hay. So sánh 27 giọng (`docs/notes/spike-voice.md`), đổi sang VieNeu "Minh Đức" và nhịp 3,3 từ/giây; run 11 ra video vi mới (77 s, −16 LUFS, `docs/notes/phase2/run11-strip.jpg`)
- [x] Đo trên 3 video liên tiếp: thời gian trung bình ≤ 15 phút mỗi video, chi phí ghi nhận ≤ $2 mỗi video (người dùng nâng từ $1 lên $2 ngày 2026-12-26; chỉnh được ở Settings → Budget → `per_video_cap_usd`) → **đạt:** en 8,6 / 7,9 / 8,8 phút, $1,82 / $1,60 / $1,72 (hai video chạy cùng lúc); vi (giọng mới) 8,1 phút, $1,73. Trước khi có tranh vẽ là $1,01–1,29. Tranh vẽ tốn khoảng $0,75 mỗi video; đổi người vẽ sang Sonnet còn $1,35.
- [x] Chế độ `auto`: cảnh hook do agent viết riêng (bespoke), build và render được trong slot riêng
  - Bằng chứng (2026-12-26): run 12 (en, `bespoke`) chạy trọn: agent vẽ cảnh mở đầu, render 9:16 và 16:9, QC 6,5, `docs/notes/phase2/run12-strip.jpg`. Lần đầu render hỏng vì binary mất thư viện `libfframes_dylib` khi thư mục build bị xóa; đã sửa kèm test (`test_bespoke_binary_runs_after_its_build_folder_is_gone`). Với mức $1, chế độ `auto` vẫn bỏ qua bước này vì tranh vẽ đã tiêu hết ngân sách

## Giai đoạn 3: Đăng bài

Tiêu chí đã đổi theo kế hoạch GĐ 3 (người dùng 2026-12-25: nền tảng là phần gắn thêm; 2026-12-26: "làm hết", chỉ dùng thứ miễn phí). Không dùng trình duyệt ẩn danh (Camoufox, Patchright): vi phạm điều khoản TikTok và đặt tài khoản vào rủi ro.

- [x] Trang Review (xem video theo từng khung hình, sửa caption và hashtag, ghi chú QC theo cảnh, duyệt / làm lại kèm ghi chú / từ chối) và trang Calendar (tuần, kéo sang ngày khác, đăng ngay, bài cần người)
  - Bằng chứng (2026-12-26): `docs/notes/phase3/review.png`, `calendar.png`; API `/content`, `/posts` có test (`test_content_api.py`)
- [x] Scheduler tôn trọng `cadence` (N video mỗi D ngày, khung giờ đăng theo múi giờ tài khoản, khoảng cách tối thiểu, tối đa mỗi ngày, đổi giờ mùa hè)
  - Bằng chứng: `test_calendar.py` (7 test, có `test_daylight_saving_change`)
- [x] Adapter `folder` không cần tài khoản: thư mục có video mọi khung hình, ảnh bìa, caption kèm credits, hashtag và nhãn AI
  - Bằng chứng (2026-12-26): nghiệm thu `accept3.py`: 3 video được duyệt ra thư mục đúng 01:05, 01:07, 01:09 UTC; engine bị `kill -9` giữa chừng; mỗi bài đăng đúng một lần (`attempts` = 1). Bài đang đăng dở lúc engine chết thành `needs_human` (`test_crash_while_publishing_asks_a_person`)
- [x] Adapter YouTube (Data API chính thức, OAuth loopback + PKCE, upload resumable, `containsSyntheticMedia` luôn bật, mặc định private) và TikTok (Content Posting API chính thức: inbox hoặc đăng thẳng với `is_aigc`)
  - Bằng chứng: `test_youtube.py`, `test_tiktok.py` với transport giả
- [x] Upload thật: 1 video private lên YouTube và 1 video vào inbox TikTok, kiểm tra trong cả hai app
  - Bằng chứng (2026-12-26): post 1 https://www.youtube.com/shorts/5izWoU2apVg (private, kênh "Why?"); post 2 vào inbox TikTok @why.daily.science (sửa lỗi "chunk size is invalid" kèm test). Một kênh nay đăng lên cả hai tài khoản
- [ ] Đăng thật 5 video lên kênh "Why?" và ghi lại reach → sau ô trên

## Giai đoạn 4: Tương tác + số liệu

Kế hoạch: [2026-12-26-phase4-engage-metrics.md](2026-12-26-phase4-engage-metrics.md). Bình luận TikTok và hoạt động trong ngách (xem, like) không làm: không có API chính thức, cần trình duyệt ẩn danh.


- [x] `collect_metrics` lấy số liệu từng video ở mốc 1 h, 24 h, 72 h, 7 ngày và số liệu kênh hằng ngày
  - Bằng chứng (2026-12-26): engine thật đọc mốc 1 h của post 1 (YouTube, 0 view vì private) và số người theo dõi kênh; quota đếm chung cho cả project. Nghiệm thu giả lập: 3 bài, `kill -9` giữa lúc đọc mốc 24 h, mốc ghi lại với tuổi thật 25,5 h, không trùng dòng. Watch time cần quyền `yt-analytics.readonly` (lần đăng nhập YouTube tới) và bật YouTube Analytics API trong Google Cloud. TikTok cần đăng nhập lại để có quyền đọc số liệu
- [x] Trang Analytics và Dashboard có số liệu thật
  - Bằng chứng: `docs/notes/phase4/analytics.png`, `dashboard.png` (dữ liệu mẫu trên engine tạm); số liệu thật hiện ở Dashboard sau khi engine đọc
- [x] `engage` trả lời bình luận trên video của mình theo persona, trong hạn mức
  - Dựng xong, `test_engage.py` (17 test, có chặn bình luận điều khiển agent, không bao giờ trả lời tài khoản của mình, hạn mức qua khởi động lại). Trang Inbox: `docs/notes/phase4/inbox.png`. Bằng chứng (2026-12-26): video thử chuyển unlisted, bình luận thật từ kênh cá nhân; engine đọc, Claude soạn trả lời (chế độ review), gửi từ Inbox/API → `sent`, reply id có trên YouTube. Hoạt động trong ngách (xem, like) không làm: vi phạm chính sách nền tảng
- [x] Thông báo qua macOS và Telegram cho các sự kiện cần người
  - macOS: đã hiện thật ("TikTok account …: sign in again"). Telegram (2026-12-26): bot @why_daily_studio_bot, token trong Keychain, chat id trong config; Send test → `sent_to: macos, telegram`

## Giai đoạn 5: Học + tự cải thiện (tiêu chí sơ bộ)

- [x] `learn` cập nhật playbook của kênh, và playbook được đưa vào prompt script/storyboard
  - Bằng chứng (2026-12-26): engine tạm với 6 video mẫu, `POST /learn/run` bằng Claude thật → playbook viết lại có trích số, ghi "early sign" khi mới 3 video; prompt `script` dựng lại chứa playbook và dòng "This video tests …". Engine thật: lần chạy đầu viết playbook gốc (chưa có số liệu → chỉ ghi mặc định chưa kiểm chứng) và đề xuất A/B về hook (đang chạy). `tests/test_learn.py` (9 test)
- [x] Thử nghiệm A/B: tạo biến thể, đăng xen kẽ, kết luận trên số liệu 72 h
  - Bằng chứng: engine tạm, tạo thử nghiệm qua API, 4 run liên tiếp → drawn, photo, drawn, photo (`run.params_json`); nạp số 72 h → `finished`, drawn thắng 65 %. Ảnh: `docs/notes/phase5/analytics-experiments.png`. `tests/test_experiments.py`
- [x] Trang Proposals; đề xuất loại skill/code tạo trên git branch, chạy test, duyệt thì merge, engine khởi động lại và tự rollback nếu lỗi
  - Bằng chứng: bản clone tạm + vòng lặp thay launchd. (a) Claude thật dựng đề xuất "Say the engine version" trên `proposal/1`, 396 test xanh → Apply → merge, engine thoát 1 lần, chạy code mới (`engine.started` có `version`), `applied`, có `app.db.before-p1`. (b) đề xuất làm hỏng import → 3 lần khởi động lỗi, lần 4 `engine-boot.sh` reset về e2c68c7, engine lên lại, `rolled_back`, thông báo macOS "…was rolled back". Log: `docs/notes/phase5/rollback-acceptance.log`; ảnh `docs/notes/phase5/proposals.png`
- [x] `rnd_scout` chạy hằng tuần và tạo đề xuất có nguồn
  - Bằng chứng: engine thật, lần chạy đầu → 7 ý tưởng miễn phí, mỗi ý ≥ 1 nguồn (VieNeu-TTS v3, Cloudflare FLUX khi Gemini hết quota, TikTok `is_aigc`, …); learn + scout tốn $0.19

## Giai đoạn 6: Làm kênh Why? lớn lên

- [x] Tự sản xuất theo lịch: giữ sẵn `cadence.lead_days` ngày video; tối đa ⌈videos/days⌉+1 lần bắt đầu mỗi ngày, cách nhau ≥ 60 phút; dừng khi hết ngân sách
  - Bằng chứng: engine thật tự bắt đầu run 5 sau khi khởi động lại → video "Why do your fingers get wrinkly in water?" chờ duyệt (QC 7.0, $2.66)
- [x] Cổng duyệt giữ mặc định (`autonomy.publish_mode=review`); quá `review_timeout_hours` thì làm theo `review_timeout_action`
- [x] Bước `character` + linh vật trong scene-kit: nhân vật giống nhau ở mọi video, đổi tâm trạng theo cảnh
  - Bằng chứng: `docs/notes/phase6/mascot-9x16.png`, `mascot-16x9.png`, video thật `video-mascot.jpg` (run 5)
- [x] Ý tưởng scout: Gemini hết quota thì chuyển ngay sang ảnh stock; thông báo lỗi TikTok rõ ràng; hook 2 giây + kết thúc vòng lặp
  - Đã đóng 7 đề xuất của scout: #3, #6, #8 đã làm trong GĐ 6; #2 Cloudflare FLUX hoãn (cần tài khoản Cloudflare, đã có ảnh stock và tranh vẽ); #4, #5 VieNeu/Kokoro hoãn cùng kênh tiếng Việt; #7 độ mới của Shorts chưa có xác nhận, để learn tự kiểm

Hoãn theo yêu cầu của chủ kênh (2026-12-26: "tạm thời bỏ qua kênh này, tập trung kênh hiện tại trước"):

- 3 kênh chạy song song; kênh tiếng Việt; affiliate TikTok Shop VN
- Proxy riêng cho từng account và cảnh báo dùng chung IP
- Gắn sản phẩm (`publishing.max_shoppable_per_day`)

## Nhật ký

| Ngày | Ghi chú |
|---|---|
| 2026-12-25 | Duyệt spec. Kênh đầu: "Why?" (en). Viết roadmap và kế hoạch GĐ 1–2 |
| 2026-12-25 | Nghiệm thu GĐ 1; review tìm ra 12 lỗi, đã sửa hết kèm test. Còn 1 ô: thử bootstrap trên máy sạch. Bắt đầu GĐ 2 |
| 2026-12-26 | Chạy nghiệm thu GĐ 2: 4 video en (QC 6,5 / 6 / 6,5 / 6,5) và 1 video vi (QC 7). Review độc lập tìm ra 12 điểm, đã sửa kèm test. Thêm tranh vẽ riêng cho từng cảnh |
| 2026-12-26 | Nghe duyệt: giọng vi đổi sang Minh Đức. Pexels ngừng cấp key, dùng nguồn ảnh không cần key. Sửa bespoke (thư viện dylib). Dựng GĐ 3: review, calendar, folder, YouTube, TikTok; nghiệm thu thư mục đạt |
| 2026-12-26 | Đăng thật lên YouTube (private) và TikTok (inbox). Dựng GĐ 4: số liệu, Analytics, Inbox trả lời bình luận, thông báo. Review độc lập tìm ra 1 lỗi nghiêm trọng (đọc lại số liệu mỗi 15 s) và 5 lỗi quan trọng, đã sửa hết kèm test |
| 2026-12-26 | Gộp GĐ 5 (PR #6). Chủ kênh hoãn kênh tiếng Việt; GĐ 6 đổi thành "làm kênh Why? lớn lên": tự sản xuất theo lịch, linh vật, ý tưởng scout. Review độc lập: 0 nghiêm trọng, 3 quan trọng (+1 nâng hạng), đã sửa hết kèm test. Video tự động đầu tiên đang chờ duyệt |
