from shared.router import create_service

app, _ = create_service("Flight Service", "flight_db", prefix="/flight",
    action="reserve", undo="release")
