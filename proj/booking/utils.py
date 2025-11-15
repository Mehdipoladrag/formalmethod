from decimal import Decimal
from datetime import datetime, date, time


def parse_date(value):
    if isinstance(value, date):
        return value
    return datetime.strptime(value, "%Y-%m-%d").date()


def parse_time(value):
    if isinstance(value, time):
        return value
    return datetime.strptime(value, "%H:%M").time()


def calculate_cost(hourly_rate, start_time, end_time):
    start_dt = datetime.combine(date.today(), start_time)
    end_dt = datetime.combine(date.today(), end_time)
    minutes = (end_dt - start_dt).total_seconds() / 60
    if minutes <= 0:
        return Decimal("0.00")
    hours = Decimal(str(minutes)) / Decimal("60")
    return (hourly_rate * hours).quantize(Decimal("0.01"))
