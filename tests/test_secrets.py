"""Secrets must never reach a model or an index: these are the guards at the very start."""
from askbaquiano.secrets import REDACTED, is_secret_path, redact

# Fake keys are assembled at runtime so no secret scanner flags this file
FAKE_ANTHROPIC = "sk-ant-" + "a1B2" * 10
FAKE_GITHUB = "ghp_" + "Z9y8" * 9


def test_secret_files_are_skipped():
    assert is_secret_path(".env")
    assert is_secret_path("composeApp/google-services.json")
    assert is_secret_path("certs/server.pem")
    assert not is_secret_path("composeApp/src/commonMain/kotlin/Main.kt")
    assert not is_secret_path("docs/README.md")


def test_provider_keys_are_redacted():
    text, n = redact(f"export KEY={FAKE_ANTHROPIC}\ntoken: {FAKE_GITHUB}")
    assert FAKE_ANTHROPIC not in text and FAKE_GITHUB not in text
    assert REDACTED in text and n == 2


def test_key_like_assignments_are_redacted():
    text, n = redact('API_KEY="Ab12Cd34Ef56Gh78Ij90"')
    assert "Ab12Cd34Ef56Gh78Ij90" not in text and n == 1


def test_ordinary_code_is_left_alone():
    code = "val contentKey = item.id\nval tokenizer = Tokenizer(locale)"
    assert redact(code) == (code, 0)


def test_none_is_an_empty_string():
    assert redact(None) == ("", 0)
