# Brief cho agent dựng cảnh: Mercury 3, short dọc 9:16 (AI Daily)

Bạn dựng một nhóm cảnh của video motion-graphics tiếng Việt, khung 1080×1920. Video phân tích model Mercury 3 của Inception theo giọng điệu phản biện.
- Giọng đọc, phụ đề karaoke, nền, header, chương, chuyển cảnh và SFX đều đã có sẵn.
- Việc của bạn: làm phần **hình của từng cảnh** sao cho đẹp, rõ, chuyển động mượt và khớp lời đọc. Chất lượng mong muốn: "pro".

## Đọc trước (bắt buộc)
- `base.css`: token màu (`--acc` mint, `--crit` cam san hô cho phản biện, `--dim`…) và các class dùng chung: `.glass .glow .glow.c .k .k.c .k.d .shim .kt .abs .center .h .sub .bars .bar .t .track .fill(.m/.o/.r) .badge(.c) .a .c`.
- `fx.js`: các helper.
  - `pop(sel, lt, a, {dy, d, s0, blur})`: hiện lên có lò xo.
  - `popAll(sel, lt, a, step)`.
  - `reveal(sel, lt, a, step)`: chữ hiện từng từ, dùng với phần tử có class `kt`.
  - `grow(sel, lt, a, frac, d)`: thanh chạy dài ra.
  - `count(sel, lt, a, to, d, dec, pre, suf)`: số đếm lên.
  - `prog`, `out3`, `back`, `lerp`, `hash`, `fmt`.
  - `gauge(svgSel, opts)`: đồng hồ, có `.set(v)`, `.band(v0, v1, o)`, `.marker(v, label, o)`.
  - `at(scene, chunk, word)`: thời điểm (giây trong cảnh) của một từ trong lời đọc.
  - `op(el, o)`, `$`, `esc`, `blink` (từ engine).
  - `run()` tự lo nền, chuyển cảnh, karaoke và chương.
- `../engine.js`: `draw(lt, c)` nhận `lt` là thời gian trong cảnh, và `c` có các hàm sau.
  - `c.mark(n, sel, label, a, b, 'above' | 'right' | 'below')`: khung đỏ kèm nhãn. Slot `n` từ 0 đến 2, mỗi nhãn một slot.
  - `c.typed(str, a, d)`: chữ đánh máy dần.
  - `c.vis(a, b)`.
- `timeline.txt`: độ dài từng cảnh, kèm thời điểm từng chunk và **chỉ số từng từ** trong lời đọc.
- `brief.md`: nguồn của mọi con số. **Không bịa số.** Chỉ dùng số có trong brief hoặc trong mô tả cảnh bên dưới.
- `chunks.json`: lời đọc của từng cảnh.
- **KHÔNG mở `../v3/guide.html`.** Hãy tự thiết kế.

## Định dạng file: mỗi cảnh một file `parts/sNN.html` (NN = 2 chữ số)
```html
<style>
  /* MỌI selector phải bắt đầu bằng #sN (ví dụ #s7 .row, #s7-price) */
</style>
<div id="sN" class="scene el">
  <!-- mọi id bên trong có tiền tố sN- (ví dụ id="s7-price"); dùng class base.css thoải mái -->
</div>
<script>
SCENE_DEFS[N] = { min: 4, cursor: false, crit: false, chap: ['03', 'Điểm mạnh'], cam: PUSH,
  fx: [[at(N, 1, 2), 'pop', .5]],          // tuỳ chọn: âm 'pop' | 'click' | 'typing' tại thời điểm trong cảnh
  draw: (lt, c) => { op('#sN', 1); /* … */ } };
</script>
```
- `draw` phải là **hàm thuần của `lt`**: không CSS transition hay animation, không timer, không `Math.random` (dùng `hash`). Mỗi frame phải đặt lại trạng thái từ đầu.
- Mọi khoảnh khắc phải **khớp lời** thông qua `at(N, chunk, word)`. Trong `timeline.txt`, chỉ số từ bắt đầu từ 0.
- Đặt nội dung trong vùng **y 200 → 1150** của stage 900×1600, lề trái phải 44 px. Phía trên là header, phía dưới là karaoke.
- Không dùng `filter: blur` hay `backdrop-filter` trên phần tử lớn (render rất chậm). `pop`/`reveal` có làm mờ ngắn lúc hiện ra thì không sao.
- Một cảnh không nên chỉ là chữ: hãy có một hình chính (biểu đồ, bảng, đồng hồ, so sánh, trích dẫn có nguồn…), và mọi thứ hiện ra theo lời đọc.
- Âm thanh: tối đa **một** `fx` 'pop' cho mỗi cảnh, đặt ở khoảnh khắc quan trọng nhất. fx.js tự lọc còn khoảng 1 âm nhấn mỗi 20 giây. Người xem thấy pop dày là khó chịu.
- Bố cục tiêu đề thống nhất: kicker `.k` + tiêu đề `.h` căn giữa ở y 200–300. Đừng mỗi cảnh một kiểu.
- Cảnh phản biện (8–13): `crit: true`, `chap: ['!', 'Phản biện · <chủ đề>']`, màu `--crit`, dùng `.glow.c`.

## Tự kiểm tra (bắt buộc trước khi báo xong)
```bash
cd ~/coding/video/mercury3-guide/v4
python3 assemble.py --out preview-<tên bạn>.html          # cảnh thiếu thành placeholder; báo DUPLICATE IDS nếu trùng
node ~/.claude/skills/make-video/scripts/render.mjs preview-<tên bạn>.html --size 900x1600 --vo vo/vo.json \
  --stills <3–4 thời điểm tuyệt đối MỖI cảnh, lấy từ timeline.txt: đầu, giữa, cuối> --dir out/<tên bạn>
```
Sau đó dùng Read mở **từng PNG** để kiểm: chữ không đè nhau, không tràn khỏi vùng 200–1150, không lệch mép, mọi thứ hiện đúng lúc. Sửa xong render lại. Xoá file `preview-<tên bạn>.html` khi xong. Không chạy render video đầy đủ.

## Chương (`chap`) theo cảnh
0: null (mở đầu) · 1: ['01','Cách hoạt động'] · 2: ['02','Vì sao nhanh'] · 3–5: ['03','Điểm mạnh'] · 6: ['04','Thông số'] ·
7: ['05','Giá ra mắt'] · 8–13: phản biện · 14: ['06','Dùng ở đâu'] · 15: ['07','Hợp với việc gì'] · 16: ['08','Kết luận'] ·
17: ['?','Còn bạn'] · 18: null (màn kết)

## Nội dung từng cảnh (số liệu được phép dùng)
- **Cảnh 0 luôn là INTRO của series** (pill "Hãng · ngày", tên model cỡ lớn, luận điểm, chip số; hiện rõ từ khung 0). Người điều phối thường tự viết cảnh này; agent không làm lại.
- **0 Hook:** Inception nói 1.068 token/giây, nhanh gấp 4–8× Haiku 5.5 và GPT-6 Luna → "đo ngoài thực tế, câu chuyện khác hẳn". Gợi sự nghi ngờ ở chunk 2.
- **1 Khuếch tán:** tự hồi quy viết từng token trái → phải; khuếch tán phác cả câu rồi khử nhiễu qua vài lượt. Hãy minh hoạ.
- **2 Vì sao nhanh:** mỗi lượt sửa nhiều token cùng lúc, GPU tận dụng tốt hơn; nhanh nhất khi phục vụ từng người dùng một. Nếu vẽ số lượt cụ thể thì ghi rõ "minh hoạ".
- **3 Bảng 12 bài đo (Inception tự chạy, mức medium)**, cột Mercury 3 / GPT-6 Luna / Haiku 5.5:
  GDPval Elo 1237,2/1204,0/1225,0 · τ³-bench Banking 30,24/23,00/13,06 · MultiChallenge 60,35/51,49/52,48 · AA-Omniscience 46,44/46,94/37,22 ·
  IFBench 76,84/61,82/54,65 · GPQA Diamond 89,23/86,36/84,51 · AA-LCR 77,67/78,30/74,70 · MRCR v2 75,50/62,72/78,40 ·
  SWE-Bench Atlas 51,08/33,33/32,26 · DeepSWE 46,31/37,76/51,62 · BrowseComp+ 55,18/50,50/45,78 · DeepSearchQA 71,33/60,00/65,22.
  Mercury đứng đầu 8/12. Lời đọc nhấn IFBench (76,8 so với 61,8 và 54,7).
- **4 SWE-Bench Atlas** (sửa lỗi phần mềm): 51,1 so với 33,3 (Luna) và 32,3 (Haiku), tức ≈1,5×. Hãng tự chạy.
- **5 τ³-bench Banking** (agent ngân hàng): 30,2 so với 23,0 (Luna) và 13,1 (Haiku). Hãng tự chạy.
- **6 Thông số:** ngữ cảnh 1M token (Mercury 2.5: 260K, ≈3,8×); trả ra tối đa 131.072 token.
- **7 Giá ra mắt / 1M token:** vào $0.10, ra $0.35, đầu vào đã cache $0.01. Đây là giá giảm 50%, cảnh này nên "cài" ý để lát nữa quay lại.
- **8 Phản biện tốc độ:** 1.068 là Inception tự đo. OpenRouter đo thực tế khoảng 200–330 tok/s; Bito và người dùng Hacker News cũng ra cỡ đó.
- **9 Phản biện "4–8×":** 1.068 ÷ 240 ≈ 4,5× và 1.068 ÷ 130 ≈ 8,2× (đối thủ lấy theo biểu đồ của hãng). Đo cùng cách trên OpenRouter (25/10): Mercury ~297 tok/s, Haiku 5.5 166 tok/s, ≈1,8×.
- **10 Phản biện benchmark:** 12/12 bài hãng tự chạy, chỉ ở mức medium, Artificial Analysis chưa có trang. Ngay trong bảng của hãng vẫn thua Haiku ở DeepSWE (46,3 so với 51,6) và MRCR v2, bài ngữ cảnh dài (75,5 so với 78,4).
- **11 Phản biện việc dài:** Bito xếp nó sau Haiku 5.5 ở phiên code dài. MindStudio thấy nó lặp vòng và gọi tool lỗi. Đồng sáng lập Inception (Hacker News): "chưa thay được Opus hay Fable làm agent chính".
- **12 Phản biện giá:** khuyến mãi chưa có ngày kết thúc. Giá niêm yết / 1M: Mercury 3 vào $0.20, ra $0.70; GPT-6 Luna $0.10 / $0.50; Haiku 5.5 $0.10 / $0.50.
- **13 Phản biện model đóng:** không công bố số tham số, không có trọng số. Trên OpenRouter chỉ có 1 nhà cung cấp là chính Inception.
- **14 Dùng ở đâu:** Inception API, OpenRouter, Baseten, Vercel. Tương thích chuẩn OpenAI, chỉ cần đổi `base_url="https://openrouter.ai/api/v1"` và `model="inception/mercury-3"`. Một khung code Python ngắn có gõ chữ là hợp.
- **15 Hợp với việc gì:** chatbot chăm sóc khách hàng, trợ lý giọng nói, tìm kiếm thời gian thực (việc cần trả lời ngay).
- **16 Kết luận:** nhanh thật và đáng thử; nhưng nhanh hơn Haiku chưa tới 2× chứ không phải 8×, và giá rẻ mới chỉ là khuyến mãi. Đo trên chính việc của bạn.
- **17 CTA:** hết khuyến mãi, bạn chọn Mercury 3 hay Haiku 5.5? (Mercury: nhanh hơn ~1,8×, ra $0.70; Haiku: ra $0.50.) Mời bình luận.
- **18 Màn kết (không lời, dài 5 s, `min: 5`):**
  - logo "AI" + "AI Daily" + tagline "Model AI mới — nói thật, có số đo".
  - Nút "Đăng ký kênh": con trỏ bấm vào lúc ~1,7 s (`cur`, `clicks: [1.7]`, `fx: [[1.7, 'click', .7]]`, bỏ `cursor: false`), sau đó nút đổi thành "✓ Đã đăng ký".
  - Dòng nguồn nhỏ: "Nguồn: Inception · OpenRouter · Bito · MindStudio · Hacker News · The Decoder · eesel — benchmark do Inception tự công bố".
