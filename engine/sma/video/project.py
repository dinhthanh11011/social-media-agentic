"""The files of one video. This is the only place that knows where they are; scene-kit uses the same names."""
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from .. import paths


@dataclass
class VideoProject:
    root: Path

    def __post_init__(self):
        r = self.root
        self.chunks, self.caps, self.scenes, self.brand = (r / f"{n}.json" for n in ("chunks", "caps", "scenes", "brand"))
        self.vo_dir, self.images_dir, self.sfx_dir, self.out_dir = r / "vo", r / "images", r / "sfx", r / "out"
        self.vo, self.words = self.vo_dir / "vo.json", r / "words.json"
        self.music = r / "music" / "bed.mp3"

    @classmethod
    def of_run(cls, run_dir: Path) -> "VideoProject":
        return cls(run_dir / "video")

    def video(self, fmt: str) -> Path:
        return self.out_dir / ("video.mp4" if fmt == "9x16" else f"video-{fmt}.mp4")

    def strip(self, fmt: str) -> Path:
        return self.out_dir / ("strip.png" if fmt == "9x16" else f"strip-{fmt}.png")

    def ensure(self) -> "VideoProject":
        for d in (self.vo_dir, self.images_dir, self.sfx_dir, self.out_dir, self.music.parent):
            d.mkdir(parents=True, exist_ok=True)
        for f in (paths.skills_dir() / "scene-kit" / "sfx").glob("*.wav"):
            shutil.copy2(f, self.sfx_dir / f.name)
        return self

    @staticmethod
    def write_json(path: Path, data) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")

    @staticmethod
    def read_json(path: Path):
        return json.loads(path.read_text())
