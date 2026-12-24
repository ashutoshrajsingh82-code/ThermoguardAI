from datetime import datetime
from sqlalchemy import String, Float, DateTime, ForeignKey, JSON, Boolean, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base
class Equipment(Base):
    __tablename__="equipment"
    id: Mapped[int]=mapped_column(primary_key=True); tag: Mapped[str]=mapped_column(String(80),unique=True,index=True)
    name: Mapped[str]=mapped_column(String(160)); equipment_type: Mapped[str]=mapped_column(String(80)); area: Mapped[str]=mapped_column(String(100)); status: Mapped[str]=mapped_column(String(30),default="online")
class Telemetry(Base):
    __tablename__="telemetry"
    id: Mapped[int]=mapped_column(primary_key=True); equipment_id: Mapped[int]=mapped_column(ForeignKey("equipment.id"),index=True)
    metric: Mapped[str]=mapped_column(String(80)); value: Mapped[float]=mapped_column(Float); unit: Mapped[str]=mapped_column(String(24)); recorded_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    __table_args__=(Index("ix_telemetry_metric_time","metric","recorded_at"),)
class Prediction(Base):
    __tablename__="predictions"
    id: Mapped[int]=mapped_column(primary_key=True); module: Mapped[str]=mapped_column(String(40)); metric: Mapped[str]=mapped_column(String(80)); predicted_value: Mapped[float]=mapped_column(Float); horizon: Mapped[str]=mapped_column(String(40)); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=datetime.utcnow)
class Alert(Base):
    __tablename__="alerts"
    id: Mapped[int]=mapped_column(primary_key=True); equipment_id: Mapped[int|None]=mapped_column(ForeignKey("equipment.id"),nullable=True); severity: Mapped[str]=mapped_column(String(20)); title: Mapped[str]=mapped_column(String(160)); details: Mapped[str]=mapped_column(String(500)); acknowledged: Mapped[bool]=mapped_column(Boolean,default=False); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=datetime.utcnow)
class Recommendation(Base):
    __tablename__="recommendations"
    id: Mapped[int]=mapped_column(primary_key=True); module: Mapped[str]=mapped_column(String(40)); title: Mapped[str]=mapped_column(String(160)); description: Mapped[str]=mapped_column(String(500)); estimated_savings_kwh: Mapped[float]=mapped_column(Float,default=0); status: Mapped[str]=mapped_column(String(24),default="proposed"); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=datetime.utcnow)
