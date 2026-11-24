from shared.router import create_service

app, _ = create_service("Inventory Service", "inventory_db", prefix="/inventory",
    action="reserve", undo="release", stock=1000)
