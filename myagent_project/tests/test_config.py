from myagent.config import Settings


def test_default_model_is_deepseek_v4_flash():
    assert Settings.model_fields["model_name"].default == "deepseek-v4-flash"
