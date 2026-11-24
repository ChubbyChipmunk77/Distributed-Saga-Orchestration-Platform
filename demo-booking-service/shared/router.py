from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from shared import controller
from shared.db import Base, make_get_db
from shared.dtos import chaosSchema, stepRequest
from shared.models import StockModel
from shared.security import signed_step_call

def create_service(title: str, database: str, prefix: str, action: str,
    undo: str | None = None, stock: int | None = None) -> tuple[FastAPI, object]:
    engine, get_db = make_get_db(database)
    Base.metadata.create_all(engine)
    uses_stock = stock is not None
    if uses_stock:
        with Session(engine) as db:
            if not db.get(StockModel, 1):
                db.add(StockModel(id=1, available=stock))
                db.commit()

    app = FastAPI(title=title)

    @app.post(f"{prefix}/{action}", dependencies=[Depends(signed_step_call)])
    def do_action(body: stepRequest, db: Session = Depends(get_db)):
        return controller.apply_action(body, db, uses_stock)

    if undo:
        @app.post(f"{prefix}/{undo}", dependencies=[Depends(signed_step_call)])
        def do_undo(body: stepRequest, db: Session = Depends(get_db)):
            return controller.undo_action(body, db, uses_stock)

    # demo only, no auth: these services listen on 127.0.0.1
    @app.post("/admin/chaos")
    def set_chaos(body: chaosSchema):
        return controller.set_chaos(body)

    @app.get("/admin/state")
    def state(saga_id: str | None = None, db: Session = Depends(get_db)):
        return controller.service_state(db, saga_id, uses_stock)

    return app, get_db
