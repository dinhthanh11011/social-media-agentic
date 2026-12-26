"""Writes the fixtures: one scene per template, silent voice (3 s each), captions, a generated test picture.

  python3 fixtures/make.py        then, in fixtures/<lang>:  scene-kit strip -n 10 --columns 5 --width 300
"""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
SEA = [
    {"kind": "rect", "w": 1000, "h": 860, "fill": "#16345c", "fill2": "#6fa0c4"},
    {"kind": "circle", "x": 800, "y": 170, "r": 75, "fill": "#ffe9a8", "glow": True, "move": {"kind": "pulse", "cx": 800, "cy": 170}},
    {"kind": "path", "d": "M0 860 V420 Q150 260 330 430 T620 620 V860 Z", "fill": "#8a7b6c", "fill2": "#4d443c"},
    {"kind": "path", "d": "M260 380 C360 470 420 560 640 640", "stroke": "acc", "width": 34},
    {"kind": "path", "d": "M260 380 C360 470 420 560 640 640", "stroke": "white", "width": 7, "opacity": 0.8, "move": {"kind": "flow", "seconds": 2}},
    {"kind": "rect", "x": 560, "y": 630, "w": 440, "h": 230, "fill": "acc", "fill2": "#123a63"},
    {"kind": "group", "x": 690, "y": 720, "at": 0, "move": {"kind": "float", "dy": 8}, "shapes": [
        {"kind": "rect", "x": 0, "y": 0, "w": 34, "h": 34, "r": 6, "fill": "white"}, {"kind": "rect", "x": 110, "y": 50, "w": 28, "h": 28, "r": 6, "fill": "white"}]},
    {"kind": "label", "x": 830, "y": 600, "text": "35 g", "fill": "white", "size": 60}]

T = {
    "en": dict(
        brand={"name": "Why?", "lang": "en", "logo": {"text": "?"}, "watermark": True},
        scenes=[
            ("hook_title", None, {"pill": "Everyday science", "line1": "Why is the ocean", "keyword": "SALTY?", "icon": "drop",
                                  "sub_runs": [["…when every river tastes ", "fg"], ["fresh", "acc"]],
                                  "chips": [["35 g", "salt per litre"], ["97%", "of all water"]]}),
            ("fact_card", ["01", "The cause"], {"kicker": "It starts with rain", "title": "Rain slowly dissolves rock", "icon": "atom",
                                                "body": "Raindrops are slightly acidic, so they pull minerals out of stone."}),
            ("big_number", ["01", "The cause"], {"value": 4, "unit": "billion tonnes a year", "label": "Salt that rivers carry to the sea",
                                                 "note": "That is about 11 million tonnes every single day."}),
            ("compare_2", ["02", "The trick"], {"left": {"title": "River water", "value": "0.1 g", "note": "of salt in every litre"},
                                                "right": {"title": "Sea water", "value": "35 g", "note": "of salt in every litre"},
                                                "verdict": "The sea is 350 times saltier"}),
            ("drawing", ["02", "The trick"], {"title": "Rivers carry the salt down", "shapes": SEA}),
            ("list_3", ["02", "The trick"], {"title": "How the salt gets trapped", "items": ["Rivers bring in dissolved minerals",
                                             "The sun evaporates only the water", "The salt stays behind, year after year"]}),
            ("image_caption", ["03", "The proof"], {"image": "test.png", "caption": "Salt flats are what an old sea leaves behind",
                                                    "credit": "Photo: Test Photographer / Pexels"}),
            ("timeline", ["03", "The proof"], {"title": "Four billion years of salt", "points": [
                {"year": "4 bn years ago", "text": "The first oceans form, nearly fresh"},
                {"year": "3.8 bn", "text": "Rain and volcanoes add minerals"}, {"year": "500 m", "text": "Saltiness settles near today's level"},
                {"year": "Today", "text": "Salt in equals salt out"}]}),
            ("myth_fact", ["04", "The myth"], {"myth": "The sea gets saltier every year", "fact": "Its salt level has been stable for millions of years"}),
            ("quote", ["04", "The myth"], {"text": "The cure for anything is salt water: sweat, tears or the sea.", "author": "Isak Dinesen, writer"}),
            ("end_card", None, {"cta": "Follow for one why a day", "handle": "@why.daily", "next_hint": "Next: why is the sky blue, but sunsets red?"}),
        ]),
    "vi": dict(
        brand={"name": "Vì sao?", "lang": "vi", "logo": {"text": "?"}, "watermark": True},
        scenes=[
            ("hook_title", None, {"pill": "Giải thích khoa học", "line1": "Vì sao nước biển", "keyword": "MẶN?", "icon": "drop",
                                  "sub_runs": [["…trong khi nước sông thì ", "fg"], ["ngọt", "acc"]],
                                  "chips": [["35 g", "muối mỗi lít"], ["97%", "lượng nước Trái Đất"]]}),
            ("fact_card", ["01", "Nguyên nhân"], {"kicker": "Bắt đầu từ cơn mưa", "title": "Nước mưa hòa tan đá từng chút một", "icon": "atom",
                                                  "body": "Hạt mưa có tính axit nhẹ, nên kéo được khoáng chất ra khỏi những tảng đá nghìn năm tuổi."}),
            ("big_number", ["01", "Nguyên nhân"], {"value": 39.7, "decimals": 1, "unit": "nghìn ki-lô-mét khối nước", "label": "Lượng nước sông đổ ra biển mỗi năm",
                                                   "note": "Nước đó mang theo khoảng bốn tỷ tấn muối khoáng hòa tan."}),
            ("compare_2", ["02", "Bí quyết"], {"left": {"title": "Nước sông", "value": "0,1 g", "note": "muối trong mỗi lít nước"},
                                               "right": {"title": "Nước biển", "value": "35 g", "note": "muối trong mỗi lít nước"},
                                               "verdict": "Nước biển mặn hơn gấp 350 lần"}),
            ("drawing", ["02", "Bí quyết"], {"title": "Sông mang muối từ núi đá xuống biển", "shapes": SEA}),
            ("list_3", ["02", "Bí quyết"], {"title": "Muối bị giữ lại như thế nào?", "items": ["Sông mang khoáng chất hòa tan ra biển",
                                            "Mặt trời chỉ làm bốc hơi phần nước", "Muối ở lại, tích tụ qua hàng triệu năm",
                                            "Đáy biển phun thêm khoáng chất từ các miệng núi lửa ngầm"]}),
            ("image_caption", ["03", "Bằng chứng"], {"image": "test.png", "caption": "Cánh đồng muối là dấu vết của một vùng biển cổ đã cạn khô",
                                                     "credit": "Ảnh: Test Photographer / Pexels"}),
            ("timeline", ["03", "Bằng chứng"], {"title": "Bốn tỷ năm tích muối", "points": [
                {"year": "4 tỷ năm trước", "text": "Đại dương đầu tiên hình thành, gần như nước ngọt"},
                {"year": "3,8 tỷ năm", "text": "Mưa và núi lửa bổ sung khoáng chất"}, {"year": "500 triệu năm", "text": "Độ mặn ổn định gần mức hiện nay"},
                {"year": "Ngày nay", "text": "Muối vào bằng muối ra"}, {"year": "Tương lai", "text": "Gần như không thay đổi"}]}),
            ("myth_fact", ["04", "Lầm tưởng"], {"myth": "Nước biển mỗi năm một mặn thêm", "fact": "Độ mặn đã ổn định suốt hàng trăm triệu năm, nhờ đáy biển hấp thụ bớt muối"}),
            ("quote", ["04", "Lầm tưởng"], {"text": "Điều kỳ diệu là những thứ quen thuộc nhất lại thường khó giải thích nhất.", "author": "Nguyễn Khuyết Danh, nhà nghiên cứu"}),
            ("end_card", None, {"cta": "Theo dõi để mỗi ngày một câu vì sao", "handle": "@visao.moingay", "next_hint": "Tiếp theo: vì sao bầu trời xanh mà hoàng hôn lại đỏ?"}),
        ]),
}
CAPS = {"en": "this line shows where the captions sit", "vi": "dòng này cho thấy vị trí của phụ đề"}

for lang, d in T.items():
    out = HERE / lang
    (out / "vo").mkdir(parents=True, exist_ok=True)
    (out / "images").mkdir(exist_ok=True)
    scenes = [{"template": t, "chap": chap, "crit": t == "myth_fact", "data": data}
              | ({"bg": "test.png"} if t == "quote" else {}) for t, chap, data in d["scenes"]]
    words = CAPS[lang].split()
    caps = [[{"sub": CAPS[lang], "a": 0.1, "b": 2.6, "w": [round(0.1 + 2.4 * i / len(words), 2) for i in range(len(words))]}] for _ in scenes]
    dump = lambda p, v: (out / p).write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n")
    dump("brand.json", d["brand"])
    dump("scenes.json", scenes)
    dump("vo/vo.json", [{"i": i, "dur": 3.0} for i in range(len(scenes))])
    dump("caps.json", caps)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "mandelbrot=s=900x1600:start_scale=0.6:end_scale=0.6",
                    "-frames:v", "1", str(out / "images/test.png")], check=True)
