from pathlib import Path
import pytest
from scripts.w30_demo import verify_offline,main


@pytest.mark.parametrize('markup',['<script>alert(1)</script>','<img src="https://example.com/private">'])
def test_demo_verifier_rejects_active_resources_before_browser_launch(tmp_path,markup):
    path=tmp_path/'unsafe.html';path.write_bytes(markup.encode())
    with pytest.raises(ValueError,match='主动或外链'):verify_offline(path,0)


def test_demo_cannot_target_original_data(tmp_path):
    with pytest.raises(SystemExit) as error:main(['--out','data/processed'])
    assert error.value.code==2
