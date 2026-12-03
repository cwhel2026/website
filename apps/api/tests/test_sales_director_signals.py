from sqlalchemy.dialects import postgresql
from app.services.business_director import SIGNAL_ACTIONS, customer_sales_signal_queries


def test_sales_signals_compile_and_route():
    queries = customer_sales_signal_queries()
    assert set(queries) == {"customer_email_review", "overdue_sales_followups"}
    for key, query in queries.items():
        sql = str(query.compile(dialect=postgresql.dialect()))
        assert "customers.is_test IS false" in sql
        assert "enquiries.is_test IS false" in sql
        assert key in SIGNAL_ACTIONS
    assert SIGNAL_ACTIONS["customer_email_review"][0] == "personal_assistant"
    assert SIGNAL_ACTIONS["overdue_sales_followups"][0] == "marketing"
