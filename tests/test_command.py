from server import command, live, scenario
from server.store import get_store, reset_singleton


def test_reroute_needs_dispatch_approval_then_medic_confirm():
    reset_singleton()
    store = get_store()
    store.reset()
    crew, desk = scenario.user("ravi"), scenario.user("meera")
    store.choose_destination("vbgh", crew)
    command.set_diversion("vbgh", True, desk)
    proposal = command.view()["reroute"]
    assert proposal["status"] == "proposed" and proposal["to_id"] != "vbgh"
    assert command.medic_reply("confirm", crew) is None  # not approved by dispatch yet
    command.approve_reroute(desk)
    assert store.get()["destination"]["facility_id"] == "vbgh"
    assert live.command("Confirm.", crew)["intent"] == "reroute"
    assert store.get()["destination"]["facility_id"] == proposal["to_id"]
    assert store.get()["alerts"][-1]["facility_id"] == proposal["to_id"]
    assert store.hospital_view("vbgh")["diverted_away"]
