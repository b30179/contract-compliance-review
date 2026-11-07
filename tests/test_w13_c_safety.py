from pathlib import Path

from PIL import Image, ImageDraw
import pytest

from scripts import w13_desensitize as redact
from scripts import w13_seed_review_dataset as seed


def test_image_masks_account_when_ocr_joins_label_words(tmp_path, monkeypatch):
    source = tmp_path / "fixture-original.png"
    image = Image.new("RGB", (320, 100), "white")
    ImageDraw.Draw(image).text((20, 32), "Account number: 000000001234", fill="black")
    image.save(source)
    line = redact.TextLine("Accountnumber:000000001234", ((18, 28, 195, 46),))
    monkeypatch.setattr(redact, "_ocr_lines", lambda _: [line])
    manifest = redact.redact_image(source, tmp_path / "output")
    assert manifest["kinds"] == ["bank_account"]
    hit = manifest["hits"][0]
    assert hit["location"] == {"origin": "ocr", "line": 1, "start": 14, "end": 26}
    assert "000000001234" not in str(manifest)
    assert source.name not in str(manifest)
    with Image.open(tmp_path / "output" / "redacted.png") as copy:
        assert copy.getpixel((190, 36)) == (0, 0, 0)


def test_unrecognized_nonblank_image_is_not_copied(tmp_path, monkeypatch):
    source = tmp_path / "fixture.png"
    image = Image.new("RGB", (80, 60), "white")
    ImageDraw.Draw(image).line((0, 0, 50, 50), fill="black")
    image.save(source)
    monkeypatch.setattr(redact, "_ocr_lines", lambda _: [])
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="未识别到文字"):
        redact.redact_image(source, output)
    assert not output.exists()


def test_cli_rejects_a_destination_inside_the_repository(tmp_path, monkeypatch):
    monkeypatch.setattr(redact, "ROOT", tmp_path)
    source = tmp_path / "source.png"
    Image.new("RGB", (10, 10), "white").save(source)
    output = tmp_path / "output"
    with pytest.raises(SystemExit) as error:
        redact.main([str(source), "--out-dir", str(output)])
    assert error.value.code == 2
    assert not output.exists()


def test_template_import_is_empty_and_incompatible_header_cannot_write(tmp_path):
    template = Path(__file__).resolve().parents[1] / (
        "docs/reports/evidence/W13/annotation_template_20261106/annotation_template.csv"
    )
    target = tmp_path / "labels.csv"
    assert seed.main([str(template), "--target", str(target)]) == 0
    assert not target.exists()

    invalid = tmp_path / "invalid.csv"
    invalid.write_text("sample_id,clause\n", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        seed.main([str(invalid), "--target", str(target), "--confirm-human"])
    assert error.value.code == 2
    assert not target.exists()
