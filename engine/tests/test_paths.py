from sma import paths


def test_home_respects_env(tmp_path, monkeypatch):
    monkeypatch.setenv("SMA_HOME", str(tmp_path / "x"))
    assert paths.home() == tmp_path / "x"
    assert (tmp_path / "x").is_dir()


def test_subdirs_under_home():
    assert paths.runs_dir().parent == paths.home()
    assert paths.profiles_dir().parent == paths.home()
    assert paths.assets_dir().parent == paths.home()
    assert paths.db_path() == paths.home() / "app.db"


def test_skills_dir_is_repo_skills():
    assert paths.skills_dir().name == "skills"
    assert (paths.skills_dir().parent / "engine").is_dir()
