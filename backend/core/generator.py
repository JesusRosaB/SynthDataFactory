import random
import uuid
import math
from faker import Faker
from datetime import datetime, timezone

fake = Faker("es_ES")


def _num(field: dict, key: str, default: float) -> float:
    """Numeric param; a missing key, None or blank string all mean `default`."""
    v = field.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        return default
    return float(v)


def _bounds(field: dict) -> tuple[float, float]:
    lo = _num(field, "min", 0)
    hi = _num(field, "max", max(100, lo))
    return lo, hi


def generate_row(schema: list, sensor_pool: list | None = None, step: int = 0, include_firmware: bool = True) -> dict:
    row = {}

    # Lógica Mult-Sensor: Si hay un pool, elegimos uno al azar
    if sensor_pool:
        row["sensor_id"] = random.choice(sensor_pool)
        if include_firmware:
            row["firmware_ver"] = "v1.4.2"  # Dato extra de relleno para realismo

    for field in schema:
        # 1. Gestión de Nulos
        if random.random() * 100 < (field.get("null_percentage", 0)):
            row[field["name"]] = None
            continue

        ftype = field["type"]

        # --- TIPOS DE DATOS ---
        if ftype == "uuid":
            val = str(uuid.uuid4())
        elif ftype == "name":
            val = fake.name()
        elif ftype == "email":
            val = fake.email()
        elif ftype == "city":
            val = fake.city()
        elif ftype == "country":
            val = fake.country()
        elif ftype == "phone":
            val = fake.phone_number()
        elif ftype == "address":
            val = fake.address().replace("\n", ", ")
        elif ftype == "ip_address":
            val = fake.ipv4()
        elif ftype == "latitude":
            val = round(float(fake.latitude()), 6)
        elif ftype == "longitude":
            val = round(float(fake.longitude()), 6)
        elif ftype == "credit_card":
            val = fake.credit_card_number()
        elif ftype == "iban":
            val = fake.iban()
        elif ftype == "company":
            val = fake.company()
        elif ftype == "job":
            val = fake.job()
        elif ftype == "url":
            val = fake.url()
        elif ftype == "int":
            lo, hi = _bounds(field)
            val = random.randint(int(lo), int(hi))
        elif ftype == "float":
            lo, hi = _bounds(field)
            val = round(random.uniform(lo, hi), 2)
        elif ftype == "choice":
            options = field.get("options", [])
            weights = field.get("weights", None)
            if options:
                if weights and len(weights) == len(options):
                    val = random.choices(options, weights=weights, k=1)[0]
                else:
                    val = random.choice(options)
            else:
                val = None
        elif ftype == "datetime":
            val = datetime.now(timezone.utc).isoformat()
        elif ftype == "timeseries":
            # Parámetros de configuración para series temporales
            base_value = _num(field, "base_value", 50.0)
            trend_slope = _num(field, "trend_slope", 0.0)  # pendiente de tendencia
            seasonal_amplitude = _num(field, "seasonal_amplitude", 0.0)  # amplitud estacional
            seasonal_period = _num(field, "seasonal_period", 10)  # período estacional
            noise_level = _num(field, "noise_level", 0.0)  # nivel de ruido

            # Calcular componentes
            trend_component = trend_slope * step
            seasonal_component = (
                seasonal_amplitude * math.sin(2 * math.pi * step / seasonal_period) if seasonal_period > 0 else 0
            )
            noise_component = random.uniform(-noise_level, noise_level) if noise_level > 0 else 0

            val = base_value + trend_component + seasonal_component + noise_component
            val = round(val, 2)
        else:
            val = "N/A"

        row[field["name"]] = val

    # Metadata automática
    if "_timestamp" not in row:
        row["_timestamp"] = datetime.now(timezone.utc).isoformat()

    return row
