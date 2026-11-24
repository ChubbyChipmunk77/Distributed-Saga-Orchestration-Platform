from shared.router import create_service

# limited rooms: reserving can fail with "Sold out"
app, _ = create_service("Hotel Service", "hotel_db", prefix="/hotel",
    action="reserve", undo="release", stock=1000)
