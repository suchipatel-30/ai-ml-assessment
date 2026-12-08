from fileengine.cli import main


def test_process_success_and_failure(sample_dir, tmp_path, capsys):
    out_dir = tmp_path / "o"
    code = main(
        ["process", str(sample_dir / "notes.txt"), "--output-dir", str(out_dir)]
    )
    assert code == 0 and (out_dir / "notes.processed.json").exists()

    code = main(["process", str(tmp_path / "missing.csv")])
    assert code == 1 and "INPUT_FILE_ERROR" in capsys.readouterr().err


def test_bad_environment_variable_gives_usage_error(monkeypatch, sample_dir):
    monkeypatch.setenv("FILEENGINE_ENV", "nowhere")
    assert main(["process", str(sample_dir / "notes.txt")]) == 2
