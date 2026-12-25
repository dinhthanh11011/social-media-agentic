# Social Media Agentic: thiết kế

Ngày: 2026-12-25 · Trạng thái: đã duyệt (2026-12-25)

## 1. Mục đích và lý do

Một app macOS tự vận hành nhiều kênh mạng xã hội để kiếm tiền. Bắt đầu với TikTok.

- Mỗi kênh có một chủ đề riêng (động lực sống, khoa học, kinh tế, kể chuyện, lịch sử, phim…) và một ngôn ngữ (tiếng Việt hoặc tiếng Anh).
- Video theo kiểu "AI Daily": motion graphics 9:16, không lộ mặt, có giọng đọc, phụ đề karaoke, hình minh họa, nhạc nền và hiệu ứng âm thanh.
- App tự chạy cả vòng: tìm chủ đề hot → viết kịch bản → dựng video → đăng → tương tác → đọc số liệu → rút kinh nghiệm → làm video sau tốt hơn.
- App tự học: định kỳ tự tìm hiểu công cụ, kỹ thuật hay xu hướng mới và đề xuất nâng cấp chính nó.
- Kiếm tiền chủ yếu qua TikTok Shop affiliate và quảng cáo (gắn sản phẩm khi kênh đủ điều kiện). Creator Rewards là phần thêm nếu đủ điều kiện, không phải mục tiêu.
- "Kênh tăng trưởng" đo bằng view, tim, follower thật và số video viral.

Người dùng là chủ app (một người). Họ muốn chỉnh mọi thứ qua config và theo dõi được từng bước app đang làm.

## 2. Mục tiêu, không phải mục tiêu, phản mục tiêu

**Mục tiêu (v1)**
- Một kênh TikTok chạy tự động hoàn toàn: tự ra video, tự đăng, tự trả lời bình luận, tự đọc số liệu.
- Hỗ trợ nhiều tài khoản và nhiều kênh ngay từ thiết kế dữ liệu. Giao diện v1 đã quản lý được N kênh.
- Config nhiều tầng (toàn cục → nền tảng → tài khoản → kênh) cho mọi tham số vận hành.
- Trang Workflows: quản lý các quy trình (bước, thứ tự, tham số) và xem trực tiếp từng lần chạy đang ở bước nào, bao nhiêu %, log, file sinh ra, chi phí.
- App nhẹ và mượt: giao diện native, tiến trình nền chạy 24/7 kể cả khi đóng cửa sổ.

**Không phải mục tiêu (v1)**
- Facebook, YouTube, Instagram. Thiết kế phải chừa chỗ cắm thêm nhưng v1 không làm.
- Video quay thật, avatar AI nói chuyện, lộ mặt.
- Chạy trên Windows/Linux, đa người dùng, cloud.
- Bán khóa học.

**Phản mục tiêu (dù chạy được vẫn tính là thất bại)**
- Các kênh của mình like, follow hoặc comment chéo nhau để bơm số liệu. App không có chức năng này.
- Giả quốc gia cư trú để lách điều kiện nhận tiền.
- Video "AI slop" rập khuôn giống hệt nhau giữa các kênh. Mỗi kênh phải có giọng điệu, quan điểm và hình ảnh riêng.
- App tự sửa code hoặc skill của chính nó mà không qua duyệt, rồi tự làm hỏng mình lúc không ai trông.
- Tiêu vượt ngân sách AI đã đặt.
- Một tài khoản bị khóa kéo theo các tài khoản khác (profile hoặc cookie dùng chung).

## 3. Ràng buộc

- Chỉ chạy trên macOS (Apple Silicon). Máy hiện có Swift 6.4, uv, Homebrew.
- Người dùng chấp nhận điều khiển trình duyệt thay cho API chính thức. Rủi ro bị khóa hoặc giảm reach là có thật: TikTok phát hiện trình duyệt headless và có báo cáo video đăng từ web bị 0 view. Vì vậy phần đăng bài phải thay được (trình duyệt / API chính thức / điện thoại Android).
- API chính thức (Content Posting API) khi chưa qua audit chỉ đăng được ở chế độ riêng tư. Đây là đường cho sau này, không phải v1.
- TikTok Shop affiliate ở Mỹ cần khoảng 1.000 follower, dưới 5.000 follower bị giới hạn 30 ngày. Điều kiện cho Việt Nam phải kiểm trên TikTok Shop VN. App phải theo dõi mốc follower và trạng thái affiliate của từng kênh.
- Video AI phải gắn nhãn "AI-generated" khi đăng.
- Có thể tận dụng skill `make-video/` (nằm trong repo): kit fframes 9:16 cho AI Daily, gồm Gemini TTS cả bài một lần, cắt theo cảnh, căn phụ đề MMS_FA, trộn nhạc và hiệu ứng âm thanh, render khoảng 1 phút cho 2,5 phút video. Với kit này, mỗi cảnh là code Rust do agent viết.

## 4. Các cách đã cân nhắc

| | Cách | Được | Mất |
|---|---|---|---|
| **A (đã chọn)** | Giao diện SwiftUI + tiến trình nền Python | Giao diện native, nhẹ, mượt. Phần não (agent SDK, Playwright/Camoufox, TTS, căn phụ đề) ở trong hệ Python mạnh nhất. Tiến trình nền chạy độc lập với giao diện. | Hai ngôn ngữ, viết giao diện tốn công hơn web |
| B | Tauri (Rust + web UI) + tiến trình Node | Làm giao diện nhanh, vẽ biểu đồ dễ | Kém "Mac", vẫn phải kèm Python vì script make-video → ba ngôn ngữ |
| C | Python + web UI mở trong trình duyệt | Làm nhanh nhất | Không phải app thật, độ mượt kém nhất |

Người dùng chọn A.

## 5. Kiến trúc

```
┌────────────────────────────┐        HTTP + WebSocket (localhost, token)
│  Studio.app (SwiftUI)      │ ◄─────────────────────────────────────────┐
│  - dashboard, workflows    │                                           │
│  - config editor, review   │                                           │
└────────────────────────────┘                                           │
                                                                         ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ engine (Python 3.12, uv) — chạy bằng launchd, 24/7                       │
│  api/        FastAPI REST + WS event stream                              │
│  scheduler/  lịch (nhịp đăng, cửa sổ giờ, research định kỳ)              │
│  workflow/   bộ chạy workflow: DAG bước, trạng thái, retry, cổng duyệt   │
│  steps/      các loại bước (trend, script, voice, visuals, render, ...)  │
│  agents/     Claude Agent SDK + skills của app                           │
│  adapters/   platform: tiktok.browser | tiktok.api | tiktok.android      │
│  providers/  llm, tts, image, stock, music (có thể thay)                 │
│  config/     config nhiều tầng + kiểm schema                             │
│  budget/     ghi nhận chi phí, chặn khi vượt hạn mức                     │
└──────────────────────────────────────────────────────────────────────────┘
        │ SQLite (WAL)  ~/Library/Application Support/SocialAgentic/app.db
        │ files        ~/Library/Application Support/SocialAgentic/{runs,profiles,assets,skills}
        │ secrets      macOS Keychain
```

- **Studio.app:** SwiftUI, macOS 15+. Chỉ hiển thị và điều khiển, không chứa logic nghiệp vụ. Có menu bar item cho trạng thái nhanh (đang chạy gì, lỗi, cần duyệt).
- **engine:** gói Python quản lý bằng uv, chạy như LaunchAgent. Studio cài, khởi động và dừng engine. Mọi thay đổi trạng thái được phát thành sự kiện qua WebSocket để giao diện cập nhật realtime.
- **Bảo mật cục bộ:** API chỉ nghe `127.0.0.1`. Token ngẫu nhiên lưu trong Keychain, Studio gửi kèm mỗi request.
- **Dữ liệu:** SQLite là nguồn sự thật duy nhất. File lớn (ảnh, audio, video, profile trình duyệt) nằm trên đĩa, DB chỉ lưu đường dẫn.

## 6. Mô hình dữ liệu (rút gọn)

- `platform`: tiktok (sau này facebook, youtube…)
- `account`: tài khoản đăng nhập trên một platform; profile trình duyệt riêng, proxy (tùy chọn), trạng thái sức khỏe (ok / cần đăng nhập lại / bị hạn chế)
- `channel`: một kênh nội dung gắn với một account. Gồm chủ đề, ngôn ngữ, persona (giọng điệu, quan điểm, từ cấm), brand (màu, logo, font, giọng đọc, nhạc), playbook (bài học tích lũy, dạng markdown)
- `config_layer`: (scope = global | platform | account | channel, scope_id, JSON)
- `workflow`: mẫu quy trình (tên, danh sách bước, tham số mặc định, phiên bản)
- `run`: một lần chạy workflow cho một kênh (trạng thái, bước hiện tại, tiến độ, chi phí, thời gian)
- `step_run`: một bước trong một run (trạng thái, %, log, input/output JSON, file sinh ra, chi phí, số lần thử)
- `content`: một video (chủ đề, kịch bản, file, trạng thái duyệt, run tạo ra nó)
- `post`: một lần đăng (content, account, thời gian, URL, nhãn AI, sản phẩm gắn)
- `metric_snapshot`: số liệu của post hoặc kênh tại một thời điểm (view, like, comment, share, follower, thời gian xem…)
- `trend_item`: chủ đề/hashtag/âm thanh hot thu được (nguồn, quốc gia, điểm, thời gian)
- `experiment`: thử nghiệm A/B (biến thể, kết quả)
- `proposal`: đề xuất cải tiến từ agent (loại: soft | skill | code; diff/bản xem trước; trạng thái chờ duyệt / đã áp dụng / bị từ chối)
- `cost_entry`: chi phí theo provider, run, kênh

## 7. Config nhiều tầng

**Thứ tự ưu tiên:** `channel` > `account` > `platform` > `global` > mặc định trong code. Mỗi khóa lấy giá trị ở tầng cụ thể nhất có đặt.

**Giao diện config:**
- Hiện giá trị đang có hiệu lực và tầng mà nó lấy từ đó (ví dụ "kế thừa từ Global").
- Mỗi khóa có nút "ghi đè ở tầng này" và "bỏ ghi đè".
- Schema định nghĩa một lần (Pydantic) và xuất JSON Schema cho Studio tự sinh form.

**Các nhóm khóa v1** (giá trị trong ngoặc là mặc định do người thiết kế chọn):

| Nhóm | Khóa ví dụ |
|---|---|
| `content` | `language`: en \| vi (en). Đặt ở tầng kênh, quyết định giọng đọc mặc định, quốc gia nguồn trend (en→US, vi→VN), ngôn ngữ prompt, kịch bản, caption, hashtag, và tốc độ đọc dùng để tính độ dài |
| `autonomy` | `publish_mode`: auto \| review (review) · `engage_mode`: auto \| review \| off (auto) · `review_timeout_hours`: hết hạn thì bỏ qua hay tự đăng (bỏ qua) |
| `self_improve` | `soft_changes`: auto \| propose \| off (auto) · `skill_changes`: propose \| off (propose) · `code_changes`: propose \| off (propose) · `experiments_enabled` (true) · `rnd_schedule` (hằng tuần) |
| `cadence` | `videos`: N video mỗi D ngày (1/1) · `posting_windows`: các khung giờ theo timezone kênh · `min_gap_minutes` · `max_per_day` |
| `budget` | `monthly_cap_usd` cho toàn app và theo kênh · `per_video_cap_usd` · `on_exceed`: pause \| downgrade_models (pause) |
| `models` | model cho từng bước (research, script, scene_code, reply, analyst, rnd) · `llm_auth`: claude_cli \| api_key (claude_cli) |
| `video` | `min_seconds` (60) · `max_seconds` (90) · `render_mode`: kit \| bespoke \| auto (auto) · `tts_provider`: edge \| gemini (edge cho đến khi có Gemini key) · `voice` · `tts_tempo` · `music` (on) · `sfx_policy` · `visual_sources`: ai_image \| stock \| both (both) · `characters`: off \| recurring (off) |
| `research` | nguồn (tiktok_creative_center, google_trends, reddit, news, youtube) · `country` · `refresh_hours` |
| `engagement` | `reply_own_comments` (true) · `replies_per_day` · `in_niche_activity` (watch, like) với hạn mức/ngày · `human_delay_range` |
| `publishing` | `adapter`: browser \| api \| android (browser) · `warmup_days` trước video đầu (3) · `max_shoppable_per_day` (3, theo luật TikTok Shop VN) · `ai_label` (luôn true, không tắt được) · `attach_products` (khi đủ điều kiện affiliate) |
| `notifications` | macOS notification · Telegram (tùy chọn) · loại sự kiện cần báo |

Ngân sách và số video mỗi ngày người dùng chưa chốt, nên đều là config. Mặc định ở trên là lựa chọn của người thiết kế.

## 8. Workflow engine và trang Workflows

**Workflow** là một danh sách bước có thứ tự, có thể rẽ nhánh song song đơn giản (DAG). Mẫu workflow lưu trong DB, xuất/nhập được dạng YAML. Người dùng trên trang Workflows có thể:
- bật/tắt, sắp xếp lại bước
- đổi tham số và model của từng bước
- đặt "cổng duyệt" sau một bước bất kỳ (ví dụ duyệt kịch bản trước khi dựng)
- nhân bản workflow để thử biến thể

**Workflow mặc định v1:**

1. `make_video` (cho một kênh):
   - `trend_scan`: lấy chủ đề hot theo chủ đề và quốc gia của kênh
   - `topic_pick`: chọn chủ đề, tránh trùng các video gần đây, có ghi lý do
   - `research_facts`: thu thập dữ kiện và nguồn để kịch bản không bịa
   - `script`: kịch bản theo persona và playbook của kênh, gồm hook, chunks.json, lời gọi hành động
   - `storyboard`: chia cảnh, mỗi cảnh có loại cảnh, hình cần có, nhấn mạnh gì
   - `character`: chỉ khi `video.characters = recurring`, giữ nhân vật nhất quán qua các video
   - `voice`: Gemini TTS cả bài → tách theo cảnh → vo.json
   - `captions`: căn từng từ (MMS_FA) → caps.json
   - `visuals`: tạo ảnh AI hoặc lấy ảnh stock cho từng cảnh
   - `scenes`: dựng cảnh (kit: điền dữ liệu vào mẫu cảnh; bespoke: agent viết code Rust cho cảnh)
   - `render`: fframes → mp4, chuẩn âm lượng −16 LUFS
   - `qc`: kiểm thời lượng, âm thanh, khung hình mẫu, chữ tràn; agent xem contact sheet và chấm điểm, dưới ngưỡng thì quay lại bước liên quan
   - `caption_post`: caption, hashtag, nhãn AI, sản phẩm gắn (nếu có)
   - cổng duyệt (theo `autonomy.publish_mode`)
   - `publish`: đăng theo khung giờ trong `cadence`
2. `engage` (định kỳ cho mỗi tài khoản): đọc bình luận mới → trả lời theo persona → hoạt động trong ngách theo hạn mức
3. `collect_metrics` (định kỳ): lấy số liệu mỗi video ở mốc 1h, 24h, 72h, 7 ngày, và số liệu kênh hằng ngày
4. `learn` (hằng ngày cho mỗi kênh): phân tích số liệu → cập nhật playbook → đề xuất hoặc tự áp dụng thay đổi "mềm" → tạo thử nghiệm
5. `rnd_scout` (hằng tuần, toàn app): tìm công cụ, model, kỹ thuật, skill mới → tạo `proposal`

**Hiển thị lần chạy (run):** mỗi bước có trạng thái (chờ / đang chạy / xong / lỗi / bỏ qua / chờ duyệt), % tiến độ (agent báo qua tool `report_progress`), log trực tiếp, file sinh ra xem được ngay (kịch bản, audio, ảnh, khung hình, video), thời gian, chi phí. Có các nút: dừng, chạy lại từ bước này, sửa output rồi chạy tiếp, duyệt hoặc từ chối.

Phác thảo trang chi tiết một run:

```
Workflows ▸ make_video ▸ Run #142 — Kênh "Science Bites" (EN)      ⏸ Dừng  ↻ Chạy lại từ…
────────────────────────────────────────────────────────────────────────────
✔ trend_scan        12s   $0.01   12 chủ đề
✔ topic_pick         4s   $0.01   "Why octopuses have 3 hearts"
✔ research_facts    48s   $0.06   7 nguồn
✔ script            31s   $0.04   [xem kịch bản]
● scenes            62%  ▓▓▓▓▓▓░░░  cảnh 8/13 — đang build Rust…     [log ▾]
○ render
○ qc
○ caption_post
◇ duyệt trước khi đăng
○ publish (dự kiến 19:30)
────────────────────────────────────────────────────────────────────────────
Tổng: 4m12s · $0.31 / hạn mức $1.50
```

**Bộ chạy:**
- Mỗi bước là một hàm Python có input/output kiểu rõ ràng, có thể chạy lại (idempotent) và ghi trạng thái vào `step_run` trước và sau khi chạy.
- Engine khởi động lại thì run đang dở tiếp tục từ bước chưa xong.
- Giới hạn song song: số render cùng lúc, số agent cùng lúc, số phiên trình duyệt cùng lúc. Tất cả đều có trong config.

## 9. Lớp agent và skills

- **Claude Agent SDK (Python)** cho các bước cần suy nghĩ: script, storyboard, scenes bespoke, qc, reply, learn, rnd_scout, và làm "người lái" trình duyệt khi selector cố định bị hỏng.
- **`models.llm_auth = claude_cli` (mặc định):**
  - Engine chạy `claude -p --output-format stream-json` trong một PTY, dùng gói Claude mà người dùng đã đăng nhập ở terminal.
  - Mỗi phiên agent hiện ra một tab terminal nhúng trong Studio (SwiftTerm), xem trực tiếp được. Người dùng cũng mở được terminal `claude` tương tác ngay trong app.
  - Có giới hạn số phiên chạy song song (`models.concurrency`, mặc định 2).
  - Khi gặp thông báo chạm giới hạn sử dụng: tạm dừng các bước cần LLM, ghi thời điểm reset, tự chạy lại sau đó.
- **`api_key`:** dùng Claude Agent SDK với khóa Anthropic. Để dành, không làm trước.
- **Skills của app** nằm trong `skills/` của repo, được copy hoặc symlink vào thư mục dữ liệu app:
  - `make-video` (có sẵn; phần fframes-short là lõi dựng video)
  - `trend-scout`, `script-writer` (persona, hook, giữ chân người xem), `scene-kit` (thư viện mẫu cảnh có tham số cho chế độ kit), `tiktok-publish`, `tiktok-engage`, `channel-analyst`, `rnd-scout`
- **Chế độ dựng `kit`:** thư viện mẫu cảnh viết một lần bằng Rust trong kit fframes-short (tiêu đề lớn, số liệu đếm, so sánh 2 cột, danh sách, ảnh + chú thích, timeline, trích dẫn, biểu đồ…). Agent chỉ chọn mẫu và điền dữ liệu, nên không cần build lại Rust cho mỗi video. Nhanh và rẻ.
- **Chế độ `bespoke`:** agent viết cảnh mới như cách make-video đang làm. Đẹp hơn nhưng chậm và tốn hơn.
- **Chế độ `auto`:** dùng kit, và chỉ bespoke cho cảnh hook đầu video hoặc khi kit không có mẫu phù hợp.
- Cảnh bespoke đạt điểm QC cao có thể được rnd/learn đề xuất đưa vào kit (`proposal` loại skill).

## 10. Đăng bài và tương tác

**Interface `PlatformAdapter`:** `login_check`, `publish(video, caption, options)`, `fetch_comments`, `reply`, `fetch_post_metrics`, `fetch_account_metrics`, `niche_activity(limits)`.

**`tiktok.browser` (v1):**
- Camoufox hoặc Patchright, mỗi account một profile riêng.
- Người dùng đăng nhập tay lần đầu qua cửa sổ trình duyệt mà Studio mở.
- Chạy có cửa sổ (headful) nhưng ẩn hoặc thu nhỏ. Thao tác có độ trễ như người thật.
- Đăng qua TikTok Studio web.
- Gặp CAPTCHA hoặc yêu cầu xác minh → dừng, đánh dấu account "cần người", gửi thông báo.

**`tiktok.api`, `tiktok.android`:** chừa interface, chưa làm ở v1. Để dành cho trường hợp đăng từ web bị giảm reach.

**Tương tác:**
- Chỉ trả lời bình luận trên video của mình, cộng hoạt động nhẹ trong ngách (xem, like) theo hạn mức.
- Không có tương tác chéo giữa các tài khoản của mình.

## 11. Học và tự cải thiện

- **Playbook mỗi kênh:** markdown gồm cái gì hiệu quả, cái gì không, hook mẫu tốt, giờ đăng tốt. Do `learn` cập nhật và được đưa vào prompt của script và storyboard.
- **Thử nghiệm:** `learn` tạo biến thể (hook, độ dài, nhịp, kiểu hình). Lịch đăng xen kẽ các biến thể, so sánh trên số liệu 72 giờ.
- **Phân loại thay đổi:**
  - soft (tham số, prompt, playbook) → tự áp dụng hoặc đề xuất, tùy config
  - skill (file trong `skills/`) và code → luôn tạo `proposal` có diff
  - Người dùng duyệt trong trang Proposals. Khi áp dụng, app commit git trong thư mục skills để rollback được.
- **rnd_scout:** tìm kiếm web và đọc repo/trang mới, ghi tóm tắt kèm đánh giá "có đáng thử không" vào Proposals.

## 12. Các trang của Studio

1. **Dashboard:** tổng view/follower theo kênh, video đang chạy, việc cần duyệt, lỗi, chi phí tháng
2. **Channels:** danh sách kênh và tài khoản; chi tiết kênh gồm persona, brand, playbook, lịch, số liệu, video
3. **Workflows:** mẫu workflow (sửa bước) + danh sách run (lọc theo kênh/trạng thái) + chi tiết run (mục 8)
4. **Review:** hàng chờ duyệt (xem video, sửa caption, duyệt/từ chối/làm lại)
5. **Calendar:** lịch đăng theo kênh
6. **Analytics:** biểu đồ tăng trưởng, top video, kết quả thử nghiệm
7. **Trends:** chủ đề hot đang theo dõi
8. **Proposals:** đề xuất cải tiến từ learn và rnd
9. **Settings:** config theo tầng, khóa API, tài khoản, đường dẫn, engine (bật/tắt, log)

## 13. Cấu trúc repo

```
social-media-agentic/
  apps/studio/            # Xcode/SwiftPM project, SwiftUI
  engine/                 # Python package (uv), pyproject.toml, tests/
  skills/                 # skills của app (make-video chuyển vào đây)
  workflows/              # YAML workflow mặc định
  docs/superpowers/specs/ # thiết kế
```

## 14. Thứ tự làm (gợi ý)

1. **Nền:** engine (DB, config nhiều tầng, workflow engine, event stream) + Studio khung (Settings, Workflows, Run detail). Chạy được một workflow giả có tiến độ realtime.
2. **Dựng video:** các bước make_video với chế độ bespoke trước (dựa trên make-video có sẵn), rồi đến kit. Bấm tay ra được video 60–90 giây cho một kênh.
3. **Đăng:** adapter tiktok.browser, Review, Calendar, scheduler.
4. **Tương tác và số liệu:** engage, collect_metrics, Analytics.
5. **Học:** learn, experiments, Proposals, rnd_scout.
6. **Nhiều kênh:** chạy song song, kiểm soát ngân sách, kênh tiếng Việt + tiếng Anh.

## 15. Các quyết định của người thiết kế (sau vòng review)

- **Phạm vi v1:**
  - Engine an toàn cho nhiều kênh ngay từ giai đoạn 1: scheduler phân xử giữa các kênh, có slot giới hạn cho render, agent và trình duyệt.
  - Mục tiêu nghiệm thu đầu tiên là một kênh chạy trọn vòng.
  - Giai đoạn 6 chỉ là mở rộng, tinh chỉnh và chạy thật nhiều kênh.
- **Chi phí và thời gian mỗi video:**
  - Mục tiêu ≤ 15 phút và ≤ $1 mỗi video ở chế độ `auto`.
  - Vì vậy giai đoạn 2 làm `kit` trước. `bespoke` chỉ dùng cho cảnh hook và khi kit thiếu mẫu.
  - Mỗi run đều ghi nhận thời gian và chi phí để đo lại.
- **Phân phối:**
  - Bản dùng cá nhân, chạy từ repo. `make dev` build Studio bằng SwiftPM/xcodebuild ra `.app` ký ad-hoc. Engine chạy bằng `uv run` qua LaunchAgent trỏ vào repo.
  - Không notarize, không nhúng Python/Rust. Script `scripts/bootstrap.sh` cài toolchain (uv, Rust, ffmpeg, Camoufox, model MMS_FA).
- **make-video:**
  - Chuyển vào `skills/make-video/` thành bản thuộc app, được phép sửa đường dẫn.
  - Mỗi slot render dùng một `CARGO_TARGET_DIR` riêng, clone APFS từ target gốc như skill đã mô tả. Nhờ vậy nhiều run chạy song song không đụng nhau.
  - Bản gốc ngoài `~/.claude/skills` không bị đụng tới.
- **Đề xuất loại code:**
  - Agent sửa trên một git branch riêng trong repo này và chạy test.
  - Trang Proposals hiện diff và kết quả test. Người dùng duyệt thì merge vào `main`, rồi engine tự khởi động lại; lỗi khi khởi động thì tự rollback về commit trước.
  - Skill và workflow cũng theo cơ chế git này.

- **Kế hoạch và theo dõi tiến độ:**
  - Có một roadmap tổng phủ đủ 6 giai đoạn, với checklist nghiệm thu cho từng giai đoạn (`docs/superpowers/plans/roadmap.md`).
  - Kế hoạch chi tiết đến mức từng task chỉ viết cho giai đoạn 1–2 trước. Giai đoạn sau chỉ viết khi giai đoạn trước xong, vì phụ thuộc vào kết quả thực tế (Camoufox hay Patchright, reach khi đăng từ web, cách đọc số liệu).
- **Cô lập tài khoản:**
  - v1 hỗ trợ cấu hình proxy riêng cho mỗi account, cùng kiểm tra IP và fingerprint khi mở profile.
  - Có mua proxy hay không là quyết định của người dùng. Không có proxy thì các account dùng chung IP nhà, và app cảnh báo rủi ro.

## 16. Bối cảnh người dùng và các quyết định thêm (sau vòng hỏi đáp)

- **Người dùng ở Việt Nam.**
  - Kênh tiếng Việt kiếm tiền qua TikTok Shop VN affiliate: cần 1.000 follower, từ 18 tuổi, xác minh CCCD gắn chip (NFC), mã số thuế là số định danh 12 số.
  - Kênh tiếng Anh ở v1 chỉ nhắm tăng trưởng (view, follower). Cách kiếm tiền cho kênh tiếng Anh tính sau.
  - Chưa rõ một CCCD được làm affiliate cho bao nhiêu tài khoản. App theo dõi trạng thái affiliate theo từng kênh, không giả định gì.
- **Kênh đầu tiên (người dùng chốt 2026-12-25):** **tiếng Anh**, chủ đề **"Why?": khoa học đời sống**.
  - Dựa trên kit và brand "Vì sao" của make-video, đổi tên, nhận diện và ngôn ngữ sang tiếng Anh.
  - Mục tiêu v1 của kênh này là tăng trưởng: view, tim, follower thật, video viral. Chưa gắn affiliate, vì người dùng ở VN và TikTok Shop Mỹ yêu cầu cư trú tại Mỹ.
  - Kênh tiếng Việt (có affiliate TikTok Shop VN) làm ở giai đoạn 6.
  - Giọng mặc định: edge-tts `en-US-AndrewNeural` / `en-US-AvaNeural`. Căn phụ đề bằng mốc thời gian từng từ của edge-tts, hoặc MMS_FA. Research dùng Creative Center với `country=US`.
- **Giọng đọc:** chưa có Gemini key, nên mặc định dùng `edge` TTS (edge-tts, miễn phí, giọng vi-VN-HoaiMyNeural / NamMinhNeural).
  - edge-tts trả về mốc thời gian từng từ, nên có thể dùng luôn cho phụ đề và chỉ chạy MMS_FA khi cần.
  - Có Gemini key thì đổi `tts_provider` sang gemini.
  - Spike đầu giai đoạn 2: so chất lượng hai giọng, độ chính xác căn phụ đề có dấu, và font có dấu trong fframes.
- **Hình ảnh:**
  - Không có key nào thì chế độ kit vẫn ra video thuần motion graphics.
  - Có Pexels key (miễn phí) thì thêm ảnh và video stock. Có Gemini key (gói miễn phí ở AI Studio) thì thêm ảnh AI.
  - Studio có trang hướng dẫn lấy key và lưu vào Keychain.
- **Tài khoản TikTok:**
  - Mỗi kênh một tài khoản mới, do người dùng tự tạo bằng email hoặc số điện thoại riêng, trong cửa sổ profile mà Studio mở. App **không** tự động tạo tài khoản.
  - Sau khi đăng nhập, app chạy giai đoạn "làm nóng" (`warmup_days`, mặc định 3 ngày): lướt và xem trong ngách, chưa đăng bài. Đây là kinh nghiệm cộng đồng, không phải quy định chính thức.
  - Nếu một tài khoản bị khóa, app **không** tạo tài khoản mới để lách. Hướng dẫn cộng đồng của TikTok cho phép khóa luôn mọi tài khoản của cùng chủ sở hữu khi phát hiện hành vi lách.

## 17. Để người làm tự quyết

- Thư viện cụ thể: Camoufox hay Patchright (thử cả hai với TikTok Studio, chọn cái ổn định hơn), APScheduler hay tự viết scheduler, GRDB hay chỉ gọi API cho Studio.
- Thiết kế hình ảnh chi tiết của Studio (theo phong cách macOS native, sidebar + nội dung).
- Danh sách mẫu cảnh cụ thể của kit và brand mặc định cho từng chủ đề.
- Nhà cung cấp ảnh AI (Gemini image, hoặc khác) và stock (Pexels/Pixabay), miễn đi qua interface `providers`.
- Cách đọc số liệu TikTok (trang Studio analytics, hoặc chặn bắt network).
