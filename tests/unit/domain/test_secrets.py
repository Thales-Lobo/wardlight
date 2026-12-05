import pytest

from wardlight.domain.secrets import (
    MASK,
    InvalidSecretError,
    SecretName,
    mask,
    validate_secret,
)

RIOT_KEY = "RGAPI-00000000-0000-0000-0000-000000000000"  # gitleaks-allowlisted placeholder


def test_env_var_names() -> None:
    assert SecretName.RIOT_API_KEY.env_var == "WARDLIGHT_RIOT_API_KEY"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        (SecretName.RIOT_API_KEY, f"  {RIOT_KEY}\n"),
        (SecretName.RIOT_API_KEY, RIOT_KEY.replace("0", "A")),
        (SecretName.ANTHROPIC_API_KEY, "sk-ant-canary_value_for_the_tests"),
        (SecretName.OPENAI_API_KEY, "openai-canary-value-for-tests"),
    ],
)
def test_valid_secrets_are_trimmed(name: SecretName, value: str) -> None:
    assert validate_secret(name, value) == value.strip()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        (SecretName.RIOT_API_KEY, ""),
        (SecretName.RIOT_API_KEY, "RGAPI-not-a-uuid-shaped-value"),
        (SecretName.RIOT_API_KEY, RIOT_KEY + " extra"),
        (SecretName.ANTHROPIC_API_KEY, "sk-other-canary_value_for_the_tests"),
        (SecretName.OPENAI_API_KEY, "short"),
        (SecretName.OPENAI_API_KEY, "x" * 600),
    ],
)
def test_invalid_secrets_never_echo_the_value(name: SecretName, value: str) -> None:
    with pytest.raises(InvalidSecretError) as error:
        validate_secret(name, value)
    if value:
        assert value not in str(error.value)
        assert value not in error.value.reason


def test_mask_shows_at_most_the_last_four_characters_of_long_values() -> None:
    assert mask("short-value") == MASK
    assert mask(RIOT_KEY) == MASK + "0000"
    assert RIOT_KEY[:-4] not in mask(RIOT_KEY)
