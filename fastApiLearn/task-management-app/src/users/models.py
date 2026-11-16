from sqlalchemy import Column, Integer, String, DateTime, Boolean
from src.utils.db import Base
from sqlalchemy import UniqueConstraint

class UserModel(Base):
    __tablename__  = "user_table"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String)
    username = Column(String, nullable=False)
    hash_password = Column(String, nullable=False)
    email = Column(String)

    #unique table constraint mentioned like this.
    __table_args__ = (
        UniqueConstraint(username, name="uq_user_username"),
        UniqueConstraint(email, name="uq_user_email")
    )