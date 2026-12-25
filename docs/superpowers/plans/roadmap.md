# Roadmap: Social Media Agentic

Spec: [../specs/2026-12-25-social-media-agentic-design.md](../specs/2026-12-25-social-media-agentic-design.md)

Đây là nơi theo dõi tiến độ tổng. Mỗi giai đoạn chỉ coi là xong khi **mọi** ô nghiệm thu đã được tick và ghi kèm bằng chứng: lệnh đã chạy, ảnh chụp, hoặc link run. Kế hoạch chi tiết của giai đoạn N+1 chỉ được viết khi giai đoạn N đã nghiệm thu.

| Giai đoạn | Kế hoạch chi tiết | Trạng thái |
|---|---|---|
| 1. Nền (engine + Studio khung) | [2026-12-25-phase1-foundation.md](2026-12-25-phase1-foundation.md) | xong 2026-12-25, trừ ô bootstrap trên máy sạch |
| 2. Dựng video | [2026-12-25-phase2-video-pipeline.md](2026-12-25-phase2-video-pipeline.md) | dựng xong và chạy trọn; còn mở: nghe duyệt video, Pexels key, chi phí |
| 3. Đăng bài | [2026-12-26-phase3-review-publish.md](2026-12-26-phase3-review-publish.md) | chưa bắt đầu; Task 6 cần người dùng quyết định |
| 4. Tương tác + số liệu | viết sau khi xong GĐ 3 | — |
| 5. Học + tự cải thiện | viết sau khi xong GĐ 4 | — |
| 6. Nhiều kênh + kênh tiếng Việt | viết sau khi xong GĐ 5 | — |

## Giai đoạn 1: Nền

- [ ] `scripts/bootstrap.sh` trên máy sạch cài đủ toolchain (uv, Rust, ffmpeg); `make test` xanh (engine pytest + `swift test`)
  - Chưa tick: `make test` xanh (102 pytest, 26 swift test) và `scripts/bootstrap.sh` chạy sạch trên máy này, nhưng chưa thử trên máy chưa cài gì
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
- [ ] Không có key Pexels hay Gemini vẫn ra video thuần motion graphics; có Pexels key thì có ảnh stock → **còn thiếu:** phần không có key đã chạy đúng (tranh vẽ + ảnh miễn phí); phần có Pexels key chưa thử vì chưa có key
- [x] Đổi kênh sang `content.language=vi` → giọng, nguồn trend và kịch bản đều chuyển sang tiếng Việt, ra được 1 video
- [ ] Đo trên 3 video liên tiếp: thời gian trung bình ≤ 15 phút mỗi video, chi phí ghi nhận ≤ $1 mỗi video → **đạt thời gian, chưa đạt chi phí:** en 8,6 / 7,9 / 8,8 phút, $1,82 / $1,60 / $1,72 (hai video chạy cùng lúc). Trước khi có tranh vẽ là $1,01–1,29. Tranh vẽ tốn khoảng $0,75 mỗi video; đổi người vẽ sang Sonnet còn $1,35
- [ ] Chế độ `auto`: cảnh hook do agent viết riêng (bespoke), build và render được trong slot riêng → **gần xong:** agent thật đã viết và dựng được cảnh mở đầu (chế độ `bespoke`, thêm khoảng $1,2 và 4 phút), nhưng lượt đó bị loại oan vì cảnh báo ở cảnh khác; đã sửa, chưa chạy lại trọn vẹn. Với mức $1, chế độ `auto` luôn bỏ qua bước này vì tranh vẽ đã tiêu hết ngân sách

## Giai đoạn 3: Đăng bài (tiêu chí sơ bộ)

- [ ] Spike Camoufox và Patchright với TikTok Studio web, chọn một và ghi lý do
- [ ] Onboarding tài khoản: Studio mở profile riêng, người dùng tự tạo hoặc đăng nhập tài khoản, app lưu profile và chạy làm nóng `publishing.warmup_days` ngày
- [ ] Adapter `tiktok.browser.publish` đăng được video kèm caption, hashtag và nhãn AI; gặp CAPTCHA thì dừng, đánh dấu account và gửi thông báo
- [ ] Trang Review (xem video, sửa caption, duyệt / từ chối / làm lại) và trang Calendar
- [ ] Scheduler tôn trọng `cadence` (N video mỗi D ngày, khung giờ đăng, khoảng cách tối thiểu)
- [ ] Đăng thật 5 video lên kênh "Why?" và ghi lại reach (theo dõi rủi ro 0 view khi đăng từ web)

## Giai đoạn 4: Tương tác + số liệu (tiêu chí sơ bộ)

- [ ] `collect_metrics` lấy số liệu từng video ở mốc 1 h, 24 h, 72 h, 7 ngày và số liệu kênh hằng ngày
- [ ] Trang Analytics và Dashboard có số liệu thật
- [ ] `engage` trả lời bình luận trên video của mình theo persona, trong hạn mức; hoạt động trong ngách (xem, like) trong hạn mức
- [ ] Thông báo qua macOS và Telegram cho các sự kiện cần người

## Giai đoạn 5: Học + tự cải thiện (tiêu chí sơ bộ)

- [ ] `learn` cập nhật playbook của kênh, và playbook được đưa vào prompt script/storyboard
- [ ] Thử nghiệm A/B: tạo biến thể, đăng xen kẽ, kết luận trên số liệu 72 h
- [ ] Trang Proposals; đề xuất loại skill/code tạo trên git branch, chạy test, duyệt thì merge, engine khởi động lại và tự rollback nếu lỗi
- [ ] `rnd_scout` chạy hằng tuần và tạo đề xuất có nguồn

## Giai đoạn 6: Nhiều kênh + kênh tiếng Việt (tiêu chí sơ bộ)

- [ ] 3 kênh chạy song song trong giới hạn slot và ngân sách
- [ ] Kênh tiếng Việt chạy thật; theo dõi trạng thái affiliate TikTok Shop VN
- [ ] Proxy riêng cho từng account (tùy chọn) và cảnh báo khi các account dùng chung IP
- [ ] Bước `character` (khi `video.characters=recurring`): nhân vật nhất quán qua các video
- [ ] Gắn sản phẩm khi kênh đủ điều kiện, tối đa `publishing.max_shoppable_per_day` video mỗi ngày

## Nhật ký

| Ngày | Ghi chú |
|---|---|
| 2026-12-25 | Duyệt spec. Kênh đầu: "Why?" (en). Viết roadmap và kế hoạch GĐ 1–2 |
| 2026-12-25 | Nghiệm thu GĐ 1; review tìm ra 12 lỗi, đã sửa hết kèm test. Còn 1 ô: thử bootstrap trên máy sạch. Bắt đầu GĐ 2 |
| 2026-12-26 | Chạy nghiệm thu GĐ 2: 4 video en (QC 6,5 / 6 / 6,5 / 6,5) và 1 video vi (QC 7). Review độc lập tìm ra 12 điểm, đã sửa kèm test. Thêm tranh vẽ riêng cho từng cảnh |
