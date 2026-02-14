from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import DateTime, Column, func
from datetime import datetime
import zoneinfo

class Base(AsyncAttrs, DeclarativeBase):
    __abstract__ = True
    date_created = Column(DateTime(timezone=True), server_default=func.now())
    date_modified = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
