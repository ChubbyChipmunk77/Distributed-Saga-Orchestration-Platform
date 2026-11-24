from shared.router import create_service

app, _ = create_service("Payment Service", "payment_db", prefix="/payment",
    action="charge", undo="refund")
