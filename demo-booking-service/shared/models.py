from sqlalchemy import Column, Integer, String

from shared.db import Base

class BookingModel(Base):
    __tablename__ = "bookings"

    key = Column(String, primary_key=True)  # saga_id:step
    saga_id = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False)  # NEW, APPLIED or CANCELLED
    reference = Column(String)

class StockModel(Base):
    __tablename__ = "stock"

    id = Column(Integer, primary_key=True)
    available = Column(Integer, nullable=False)
