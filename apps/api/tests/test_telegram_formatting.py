from app.services.telegram.formatting import format_owner_reply


def test_dense_reply_is_split_without_changing_words():
    original = " ".join(["The estimated quotation is £850.00 and the recorded costs are £310.00."] * 5)
    result = format_owner_reply(original)
    assert "\n\n" in result
    assert result.replace("\n\n", " ") == original


def test_structured_and_short_replies_unchanged():
    for original in ["Alex: Done.", "Job details\n\n• Cost: £310.00\n• Reference: SC-123", "https://example.com/" + "a" * 250]:
        assert format_owner_reply(original) == original
