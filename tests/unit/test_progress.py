import pytest

from vingo_agent.agents.orchestrator import progress_step


@pytest.mark.parametrize(
    ("tool", "step"),
    [
        ("search_events", "SEARCHING"),
        ("get_availability", "READING"),
        ("list_my_orders", "READING"),
        ("propose_hold_seats", "PROPOSING"),
        ("propose_create_venue", "PROPOSING"),
        ("confirm_pending_action", "EXECUTING"),
        ("reject_pending_action", "EXECUTING"),
    ],
)
def test_progressStep_groupsToolsByWhatTheyDo(tool, step):
    assert progress_step(tool) == step
