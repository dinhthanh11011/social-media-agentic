from sma import cli
from sma.publish import youtube


def test_youtube_channel_command_fills_in_the_channel(monkeypatch, tmp_path, capsys):
    seen = {}

    async def fake(self, account_id, **k):
        seen.update(k, account_id=account_id)
        return "UC1"

    monkeypatch.setattr(youtube.YouTubeAdapter, "set_branding", fake)
    about = tmp_path / "about.txt"
    about.write_text("Everyday science.\n")
    banner = tmp_path / "b.png"
    banner.write_bytes(b"png")
    assert cli.main(["youtube-channel", "2", "--about", str(about), "--keywords", "science, science explained ,why",
                     "--language", "en", "--banner", str(banner)]) == 0
    assert seen == {"account_id": 2, "description": "Everyday science.", "keywords": ["science", "science explained", "why"],
                    "language": "en", "banner": banner}
    assert "UC1" in capsys.readouterr().out
