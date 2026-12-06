import pytest
from hypothesis import given
from hypothesis import strategies as st

from wardlight.domain.lifecycle import (
    POST_GAME_TIMEOUT_S,
    GamePhase,
    Observation,
    live_game_possible,
    next_phase,
)

IDLE, CHAMP, LOADING, IN_GAME, POST = (
    GamePhase.IDLE,
    GamePhase.CHAMP_SELECT,
    GamePhase.LOADING,
    GamePhase.IN_GAME,
    GamePhase.POST_GAME,
)


@pytest.mark.parametrize(
    ("current", "client", "game_time", "expected"),
    [
        (IDLE, "Lobby", None, IDLE),
        (IDLE, "Matchmaking", None, IDLE),
        (IDLE, "ChampSelect", None, CHAMP),
        (CHAMP, "Lobby", None, IDLE),  # dodge
        (CHAMP, "GameStart", None, LOADING),
        (LOADING, "InProgress", 0.0, LOADING),  # loading screen: clock at zero
        (LOADING, "InProgress", 12.5, IN_GAME),
        (IN_GAME, "InProgress", None, LOADING),  # reconnecting
        (IN_GAME, "WaitingForStats", None, POST),
        (POST, "EndOfGame", None, POST),
        (POST, "None", None, POST),  # back home, review still relevant
        (POST, "Lobby", None, IDLE),  # new lobby
        (IDLE, "SomethingNew", None, IDLE),  # unknown phase: keep the last one
        (CHAMP, "SomethingNew", None, CHAMP),
    ],
)
def test_with_the_client(
    current: GamePhase, client: str, game_time: float | None, expected: GamePhase
) -> None:
    assert next_phase(current, Observation(client, game_time), 1.0) is expected


@pytest.mark.parametrize(
    ("current", "game_time", "seconds", "expected"),
    [
        (IDLE, None, 1.0, IDLE),
        (IDLE, 30.0, 1.0, IN_GAME),
        (IN_GAME, None, 1.0, POST),
        (POST, None, 1.0, POST),
        (POST, None, POST_GAME_TIMEOUT_S, IDLE),
        (CHAMP, None, 1.0, IDLE),
    ],
)
def test_without_the_client(
    current: GamePhase, game_time: float | None, seconds: float, expected: GamePhase
) -> None:
    assert next_phase(current, Observation(None, game_time), seconds) is expected


def test_post_game_times_out_at_home() -> None:
    assert next_phase(POST, Observation("None", None), POST_GAME_TIMEOUT_S) is IDLE


phases = st.sampled_from(list(GamePhase))
client_phases = st.one_of(
    st.none(),
    st.sampled_from(["None", "Lobby", "ChampSelect", "GameStart", "InProgress", "EndOfGame"]),
    st.text(max_size=12),
)


@given(phases, client_phases, st.floats(min_value=0.001, max_value=1e5), st.floats(0, 1e6))
def test_a_running_game_always_means_in_game(
    current: GamePhase, client: str | None, game_time: float, seconds: float
) -> None:
    assert next_phase(current, Observation(client, game_time), seconds) is IN_GAME


@given(phases, client_phases, st.one_of(st.none(), st.floats(0, 1e5)), st.floats(0, 1e6))
def test_always_returns_a_phase(
    current: GamePhase, client: str | None, game_time: float | None, seconds: float
) -> None:
    assert isinstance(next_phase(current, Observation(client, game_time), seconds), GamePhase)


@given(phases, client_phases, st.one_of(st.none(), st.floats(0, 1e5)), st.floats(0, 1e6))
def test_an_announced_end_always_means_post_game(
    current: GamePhase, client: str | None, game_time: float | None, seconds: float
) -> None:
    """The end screen keeps the clock running; the game's end event wins over it."""
    observation = Observation(client, game_time, game_ended=True)
    assert not observation.game_running
    assert next_phase(current, observation, seconds) is POST


@pytest.mark.parametrize(
    ("client", "possible"),
    [
        (None, True),  # no client: only the game can tell
        ("None", False),
        ("Lobby", False),
        ("ReadyCheck", False),
        ("ChampSelect", False),
        ("GameStart", True),
        ("InProgress", True),
        ("Reconnect", True),
        ("WaitingForStats", True),
        ("SomethingNew", True),
    ],
)
def test_the_game_is_asked_only_when_one_may_run(client: str | None, possible: bool) -> None:
    assert live_game_possible(client) is possible
