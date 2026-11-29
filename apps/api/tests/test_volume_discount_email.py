from app.services.quote_conversion import estimate_email_text


def test_customer_email_displays_frozen_volume_saving():
    body = estimate_email_text(
        customer_name="Test Customer", postcode="PR1 2HE",
        total_gbp="4056.00", original_total_gbp="5070.00",
        discount_percent="20", saving_gbp="1014.00",
        included=["Washing", "Recolouring"],
    )
    assert "£5,070.00" in body
    assert "20%\n" in body
    assert "£1,014.00" in body
    assert "£4,056.00" in body
    assert "Washing" in body
    assert "measurement on site" not in body.lower()


def test_no_discount_leaves_savings_off_email():
    body = estimate_email_text(
        customer_name="Test Customer", postcode="PR1 2HE",
        total_gbp="505.00", included=["Washing", "Sanding", "Sealing"],
    )
    assert "Your saving" not in body
    assert "Larger-area discount" not in body
