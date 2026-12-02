from copy import deepcopy

from scenes import SceneLibrary


def make_coordinator(apply=None):
    from scene_coordinator import SceneCoordinator
    library = SceneLibrary({"models": [{"id": "m", "name": "model"}], "active_model": 0,
                            "target_language": "zh"})
    target = library.create("Target")
    state = {"settings": deepcopy(library.settings), "running": True, "events": []}
    def apply_settings(settings):
        state["events"].append(("apply", settings["active_scene_id"]))
        state["settings"] = deepcopy(settings)
        return apply(settings) if apply else True
    def pause():
        state["events"].append("pause")
        state["running"] = False
    def resume():
        state["events"].append("resume")
        state["running"] = True
    c = SceneCoordinator(library, lambda: state["settings"], apply_settings, pause, resume,
                         lambda: state["running"], lambda: state["events"].append("invalidate"))
    return c, library, target, state


def test_switch_commits_only_after_success_and_restores_running():
    c, library, target, state = make_coordinator()
    events = []
    c.busy_changed.connect(events.append)
    assert c.switch(target["id"]) is True
    assert library.settings["active_scene_id"] == target["id"]
    assert state["running"]
    assert state["events"][:2] == ["pause", "invalidate"]
    assert events == [True, False]


def test_failed_target_restores_all_settings_not_merely_ready_worker():
    c, library, target, state = make_coordinator()
    old = deepcopy(state["settings"])
    c.apply_settings = lambda settings: state.update(settings=deepcopy(settings)) or settings["active_scene_id"] != target["id"]
    assert c.switch(target["id"]) is False
    assert state["settings"] == old
    assert library.settings["active_scene_id"] == old["active_scene_id"]
    assert state["running"]


def test_nested_switch_rejected_before_modal_apply():
    c, library, target, state = make_coordinator()
    old = library.settings["active_scene_id"]
    nested = []
    def apply(settings):
        nested.append(c.switch(old))
        assert c.busy
        return True
    c.apply_settings = apply
    assert c.switch(target["id"])
    assert nested == [False]


def test_missing_reference_rejected_without_pausing():
    c, library, target, state = make_coordinator()
    library._scene(target["id"])["translation_model_id"] = "missing"
    assert not c.switch(target["id"])
    assert state["events"] == []
    assert state["running"]


def test_failed_restore_stays_paused_and_reports_error():
    c, library, target, state = make_coordinator(lambda settings: False)
    errors = []
    c.result.connect(lambda scene_id, success, error: errors.append((success, error)))
    assert not c.switch(target["id"])
    assert not state["running"]
    assert "restore" in errors[-1][1].lower()


def test_paused_switch_does_not_start_capture():
    c, library, target, state = make_coordinator()
    state["running"] = False
    assert c.switch(target["id"])
    assert not state["running"]
    assert "resume" not in state["events"]
