from app.services.telegram.command_centre import command_keyboard, readable_report, utf16_length


def test_keyboard_contains_read_only_commands():
    commands = [b["text"] for row in command_keyboard()["keyboard"] for b in row]
    assert "/briefing" in commands
    assert "/approvals" in commands
    assert all("approve " not in c for c in commands)


def test_report_nested_and_bounded():
    report = readable_report("TEST", {"jobs": [{"reference": "ABC", "weather": None}], "large": ["😀" * 5000]})
    assert "ABC" in report
    assert "unknown" in report
    assert "More detail" in report
    assert utf16_length(report) <= 3900
