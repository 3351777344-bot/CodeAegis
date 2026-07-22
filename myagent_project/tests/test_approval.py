from harness.approval import activate_approval_handler, prompt_user_for_approval


def test_context_approval_handler_is_scoped_and_cli_fallback_survives(monkeypatch):
    decisions = []

    def approve(tool_name, arguments):
        decisions.append((tool_name, arguments))
        return True

    monkeypatch.setattr("harness.approval.console.input", lambda _prompt: "n")

    with activate_approval_handler(approve):
        assert prompt_user_for_approval("write_file", {"path": "index.html"}) is True

    assert decisions == [("write_file", {"path": "index.html"})]
    assert prompt_user_for_approval("write_file", {"path": "index.html"}) is False
